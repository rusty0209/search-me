"""Evaluation runner for retrieval variants and the offline answer baseline."""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Settings
from ..embeddings import build_embedder
from ..ledger import Ledger
from ..pipeline import ingest
from ..rag.context import select_context
from ..rag.grounding import INSUFFICIENT_ANSWER, assess_evidence, ground_answer
from ..rag.service import RAGService
from ..rag.text import content_tokens, normalize_query, split_sentences
from ..rag.types import ContextChunk, RankedChunk
from ..store import InMemoryVectorStore
from .metrics import (
    answer_relevance,
    citation_correctness,
    citation_coverage,
    claim_support_scores,
    faithfulness,
    has_abstention_language,
    retrieval_metrics,
    unsupported_claim_rate,
)
from .models import DatasetError, EvalQuestion, EvaluationDataset, load_dataset

VARIANTS = (
    {
        "name": "dense",
        "mode": "semantic",
        "rerank": False,
        "description": "Dense retrieval using the configured embedding model.",
    },
    {
        "name": "bm25",
        "mode": "keyword",
        "rerank": False,
        "description": "BM25 keyword retrieval.",
    },
    {
        "name": "hybrid",
        "mode": "hybrid",
        "rerank": False,
        "description": "Weighted reciprocal rank fusion of dense and BM25 retrieval.",
    },
    {
        "name": "hybrid_rerank",
        "mode": "hybrid",
        "rerank": True,
        "description": (
            "Hybrid retrieval plus the offline lexical reranking proxy used in this "
            "sandbox; it is not the cross-encoder from a production configuration."
        ),
    },
)


class OfflineLexicalReranker:
    """Deterministic reranking proxy for environments without a cross-encoder.

    It scores each fused candidate by the share of query content terms present in the
    chunk and preserves fused order for ties. The report labels this as a proxy so a
    lexical reranker result is not confused with a neural cross-encoder result.
    """

    model = "offline-lexical-overlap-v1"

    def rerank(self, query: str, chunks: list[RankedChunk]) -> list[RankedChunk]:
        wanted = set(content_tokens(query))
        scored: list[tuple[float, int, RankedChunk]] = []
        for position, chunk in enumerate(chunks):
            terms = set(content_tokens(chunk.record.text))
            score = len(wanted & terms) / len(wanted) if wanted else 0.0
            chunk.rerank_score = float(score)
            scored.append((score, position, chunk))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in scored]


def _eval_settings(
    knowledge_dir: Path,
    ledger_path: Path,
    top_k: int,
    embedding_provider: str = "hashing",
    embedding_model: str = "hashing-256",
    reranker: str = "offline",
) -> Settings:
    return Settings(
        collection="search_me_evaluation",
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        embedding_dim=256,
        ledger_path=ledger_path,
        batch_size=64,
        chunk_max_chars=1000,
        chunk_min_chars=200,
        knowledge_dir=str(knowledge_dir),
        top_k=top_k,
        dense_limit=30,
        sparse_limit=30,
        rrf_k=60,
        dense_weight=1.0,
        sparse_weight=1.0,
        query_rewrite_enabled=False,
        rerank_enabled=True,
        rerank_model=(
            OfflineLexicalReranker.model
            if reranker == "offline"
            else "cross-encoder/ms-marco-MiniLM-L-6-v2"
        ),
        rerank_candidates=30,
        context_max_tokens=3000,
        context_max_chunks=6,
        context_per_doc_limit=3,
        token_estimate_chars_per_token=4,
        min_term_coverage=0.2,
        partial_term_coverage=0.6,
        min_citation_overlap=0.0,
        allow_private=False,
        llm_api_key="",
        ingest_token="",
    )


def _answer_from_chunks(
    question: EvalQuestion,
    chunks: list[RankedChunk],
    settings: Settings,
) -> dict[str, Any]:
    """Produce a deterministic extractive answer and run it through grounding.

    This is an offline baseline, not an LLM. It selects at most one high-overlap sentence
    from each of the two best context documents and cites every selected sentence. The
    generation metrics therefore measure the retrieval and grounding path, while
    faithfulness and citation coverage can be near-ceiling by construction.
    """
    selection = select_context(
        chunks,
        max_chunks=settings.context_max_chunks,
        max_tokens=settings.context_max_tokens,
        per_doc_limit=settings.context_per_doc_limit,
        chars_per_token=settings.token_estimate_chars_per_token,
    )
    normalized = normalize_query(question.question)
    query_terms = content_tokens(normalized)
    texts = [entry.text for entry in selection.chunks]
    assessment = assess_evidence(
        normalized,
        texts,
        query_terms=query_terms,
        min_term_coverage=settings.min_term_coverage,
        partial_term_coverage=settings.partial_term_coverage,
    )
    base = {
        "evidence_level": assessment.level,
        "evidence_score": round(assessment.score, 4),
        "raw_sentences": 0,
        "citations": [],
        "claim_checks": [],
        "grounding": {},
    }
    if assessment.level == "insufficient" or not selection.chunks:
        return {
            **base,
            "status": "insufficient_evidence",
            "answer": INSUFFICIENT_ANSWER,
            "raw_sentences": 0,
        }

    wanted = set(query_terms)
    candidates: list[tuple[float, int, ContextChunk, str]] = []
    seen_docs: set[str] = set()
    for position, entry in enumerate(selection.chunks):
        if entry.record.doc_id in seen_docs:
            continue
        best: tuple[float, str] | None = None
        for sentence in split_sentences(entry.text):
            sentence_terms = set(content_tokens(sentence))
            if not sentence_terms:
                continue
            score = len(wanted & sentence_terms) / len(wanted) if wanted else 0.0
            if best is None or score > best[0]:
                best = (score, sentence)
        if best is not None and best[0] > 0:
            candidates.append((best[0], position, entry, best[1]))
            seen_docs.add(entry.record.doc_id)

    candidates.sort(key=lambda item: (-item[0], item[1]))
    selected = candidates[:2]
    if not selected:
        return {
            **base,
            "status": "insufficient_evidence",
            "answer": INSUFFICIENT_ANSWER,
        }

    # Keep each citation attached to its sentence without whitespace after terminal
    # punctuation. The grounding splitter breaks on ``. `` before reading a marker, which
    # would detach a citation and leave the following sentence with the wrong marker.
    raw = "\n".join(
        f"{sentence}[chunk:{entry.record.chunk_id}]"
        for _score, _position, entry, sentence in selected
    )
    allowed = {entry.record.chunk_id: entry for entry in selection.chunks}
    grounded = ground_answer(
        raw,
        allowed,
        min_citation_overlap=settings.min_citation_overlap,
    )
    return {
        **base,
        "status": "answered" if grounded.status == "answered" else "withheld_unverified",
        "answer": grounded.answer,
        "raw_sentences": len(selected),
        "citations": grounded.citations,
        "claim_checks": grounded.grounding.get("claim_checks", []),
        "grounding": grounded.grounding,
    }


def _generation_metrics(
    question: EvalQuestion,
    answer: dict[str, Any],
    *,
    unsupported_threshold: float,
) -> dict[str, Any]:
    answered = answer["status"] == "answered"
    claims = answer["claim_checks"] if answered else []
    citations = answer["citations"] if answered else []
    supports = claim_support_scores(claims, citations)
    relevance = None
    if question.expects_answer:
        relevance = (
            answer_relevance(answer["answer"], question.reference_answer or "")
            if answered
            else 0.0
        )
    appropriate_abstention = None
    if not question.expects_answer:
        appropriate_abstention = 1.0 if (
            answer["status"] == "insufficient_evidence"
            or has_abstention_language(answer["answer"])
        ) else 0.0

    return {
        "status": answer["status"],
        "evidence_level": answer["evidence_level"],
        "evidence_score": answer["evidence_score"],
        "answer": answer["answer"],
        "citation_doc_ids": [str(item.get("doc_id") or "") for item in citations],
        "citation_count": len(citations),
        "answer_relevance": relevance,
        "appropriate_abstention": appropriate_abstention,
        "faithfulness": faithfulness(supports),
        "citation_correctness": citation_correctness(citations, question.relevant_docs),
        "citation_coverage": citation_coverage(len(claims), answer["raw_sentences"]),
        "unsupported_claim_rate": unsupported_claim_rate(
            supports, threshold=unsupported_threshold
        ),
        "claim_count": len(claims),
    }


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _aggregate_generation(records: list[dict[str, Any]]) -> dict[str, Any]:
    answerable = [record for record in records if record["expected_behavior"] == "answer"]
    abstain = [record for record in records if record["expected_behavior"] == "abstain"]
    return {
        "answer_relevance": _mean(
            [float(record["generation"]["answer_relevance"]) for record in answerable]
        ),
        "faithfulness": _mean(
            [float(record["generation"]["faithfulness"]) for record in answerable]
        ),
        "citation_correctness": _mean(
            [float(record["generation"]["citation_correctness"]) for record in answerable]
        ),
        "citation_coverage": _mean(
            [float(record["generation"]["citation_coverage"]) for record in answerable]
        ),
        "unsupported_claim_rate": _mean(
            [float(record["generation"]["unsupported_claim_rate"]) for record in answerable]
        ),
        "appropriate_abstention": _mean(
            [float(record["generation"]["appropriate_abstention"]) for record in abstain]
        ),
        "answerable_answer_rate": _mean(
            [
                1.0 if record["generation"]["status"] == "answered" else 0.0
                for record in answerable
            ]
        ),
        "answerable_count": len(answerable),
        "abstain_count": len(abstain),
        "answered_count": sum(
            1 for record in records if record["generation"]["status"] == "answered"
        ),
        "insufficient_count": sum(
            1
            for record in records
            if record["generation"]["status"] == "insufficient_evidence"
        ),
    }


def _category_metrics(records: list[dict[str, Any]], primary_k: int) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for category in sorted({record["category"] for record in records}):
        subset = [record for record in records if record["category"] == category]
        answerable = [
            record for record in subset if record["expected_behavior"] == "answer"
        ]
        abstain = [
            record for record in subset if record["expected_behavior"] == "abstain"
        ]
        output[category] = {
            "count": len(subset),
            f"recall@{primary_k}": _mean(
                [float(record["retrieval"][f"recall@{primary_k}"]) for record in subset]
            ),
            f"hit_rate@{primary_k}": _mean(
                [float(record["retrieval"][f"hit_rate@{primary_k}"]) for record in subset]
            ),
            f"ndcg@{primary_k}": _mean(
                [float(record["retrieval"][f"ndcg@{primary_k}"]) for record in subset]
            ),
            "answer_relevance": _mean(
                [float(record["generation"]["answer_relevance"]) for record in answerable]
            ),
            "appropriate_abstention": _mean(
                [
                    float(record["generation"]["appropriate_abstention"])
                    for record in abstain
                ]
            ),
            "answerable_answer_rate": _mean(
                [
                    1.0 if record["generation"]["status"] == "answered" else 0.0
                    for record in answerable
                ]
            ),
        }
    return output


def _failures(name: str, records: list[dict[str, Any]], primary_k: int) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    for record in records:
        generation = record["generation"]
        common = {
            "variant": name,
            "question_id": record["question_id"],
            "category": record["category"],
            "expected_behavior": record["expected_behavior"],
        }
        if float(record["retrieval"][f"hit_rate@{primary_k}"]) == 0.0:
            failures.append(
                {
                    **common,
                    "type": "retrieval_miss",
                    "detail": (
                        f"No labeled document in top {primary_k}; ranked docs: "
                        f"{', '.join(record['ranked_doc_ids'][:primary_k]) or 'none'}"
                    ),
                }
            )
        if record["expected_behavior"] == "abstain":
            if float(generation["appropriate_abstention"] or 0.0) < 1.0:
                failures.append(
                    {
                        **common,
                        "type": "missed_abstention",
                        "detail": (
                            f"status={generation['status']}; answer={generation['answer'][:240]!r}"
                        ),
                    }
                )
            continue

        if generation["status"] != "answered":
            failures.append(
                {
                    **common,
                    "type": "over_abstention",
                    "detail": f"status={generation['status']}; answer={generation['answer'][:240]!r}",
                }
            )
            continue
        if float(generation["answer_relevance"] or 0.0) < 0.5:
            failures.append(
                {
                    **common,
                    "type": "low_answer_relevance",
                    "detail": (
                        f"answer_relevance={generation['answer_relevance']:.4f}; "
                        f"answer={generation['answer'][:240]!r}"
                    ),
                }
            )
        if float(generation["unsupported_claim_rate"]) > 0.0:
            failures.append(
                {
                    **common,
                    "type": "unsupported_claim",
                    "detail": (
                        "unsupported_claim_rate="
                        f"{generation['unsupported_claim_rate']:.4f}"
                    ),
                }
            )
        if float(generation["citation_correctness"]) < 1.0:
            failures.append(
                {
                    **common,
                    "type": "citation_doc_mismatch",
                    "detail": (
                        "citation_doc_ids="
                        f"{generation['citation_doc_ids']}; relevant docs="
                        f"{sorted(record['relevant_docs'])}"
                    ),
                }
            )
        if float(generation["citation_coverage"]) < 1.0:
            failures.append(
                {
                    **common,
                    "type": "citation_coverage_gap",
                    "detail": f"citation_coverage={generation['citation_coverage']:.4f}",
                }
            )
    return failures


def _recommendations(
    variants: dict[str, dict[str, Any]],
    failure_counts: dict[str, int],
    semantic: bool = False,
    real_reranker: bool = False,
) -> list[str]:
    recommendations: list[str] = []
    primary = "5"
    dense = variants["dense"]
    bm25 = variants["bm25"]
    hybrid = variants["hybrid"]
    rerank = variants["hybrid_rerank"]

    def metric(value: dict[str, Any], section: str, key: str) -> float:
        raw = value[section].get(key)
        return float(raw) if raw is not None else 0.0

    hybrid_recall = metric(hybrid, "retrieval", f"recall@{primary}")
    dense_recall = metric(dense, "retrieval", f"recall@{primary}")
    bm25_recall = metric(bm25, "retrieval", f"recall@{primary}")
    if hybrid_recall >= max(dense_recall, bm25_recall):
        recommendations.append(
            f"Hybrid retrieval matched or beat both single retrievers on Recall@{primary} "
            f"(hybrid {hybrid_recall:.3f}, dense {dense_recall:.3f}, BM25 {bm25_recall:.3f}); "
            "keep it as the default candidate generator and evaluate changes against this baseline."
        )
    else:
        recommendations.append(
            f"Hybrid retrieval did not lead on Recall@{primary} (hybrid {hybrid_recall:.3f}, "
            f"dense {dense_recall:.3f}, BM25 {bm25_recall:.3f}); inspect the per-question misses "
            "before changing fusion weights."
        )

    if dense_recall < hybrid_recall and semantic:
        recommendations.append(
            "Dense retrieval trails hybrid in this run even with a real embedding model, so the "
            "BM25 half of the fusion is contributing recall the embeddings miss on this corpus."
        )
    elif dense_recall < hybrid_recall:
        recommendations.append(
            "Dense retrieval trails hybrid in this run. The sandbox used the deterministic "
            "hashing embedder, not a sentence-transformer model, so treat this as a pipeline "
            "baseline and rerun with the deployment embedding model before drawing semantic "
            "retrieval conclusions."
        )

    rerank_recall = metric(rerank, "retrieval", f"recall@{primary}")
    rerank_mrr = metric(rerank, "retrieval", "mrr")
    hybrid_mrr = metric(hybrid, "retrieval", "mrr")
    if real_reranker:
        recommendations.append(
            f"Cross-encoder reranking moved Recall@{primary} from {hybrid_recall:.3f} to "
            f"{rerank_recall:.3f} and MRR from {hybrid_mrr:.3f} to {rerank_mrr:.3f} against plain "
            "hybrid retrieval on this small, self-authored dataset. Enable it only if the gain "
            "justifies its extra latency and memory."
        )
    elif rerank_recall <= hybrid_recall and rerank_mrr <= hybrid_mrr:
        recommendations.append(
            "The offline lexical reranking proxy did not improve Recall@5 or MRR over plain "
            "hybrid retrieval. Do not ship the proxy as a quality improvement; run the real "
            "cross-encoder or LLM reranker in an environment where that model is available."
        )
    else:
        recommendations.append(
            "The offline lexical reranking proxy changed ranking metrics. Because it is not the "
            "production cross-encoder, use the direction of change only to choose which cases to "
            "inspect, then rerun with the real reranker."
        )

    abstention = metric(hybrid, "generation", "appropriate_abstention")
    if abstention < 1.0:
        recommendations.append(
            f"Appropriate abstention on insufficient-evidence questions is {abstention:.3f}. "
            "Review the missed-abstention cases before relying on the evidence gate for "
            "questions whose answer requires admitting that a value is absent."
        )

    citation = metric(hybrid, "generation", "citation_correctness")
    if citation < 1.0:
        recommendations.append(
            f"Citation correctness for hybrid is {citation:.3f}; some returned citations point "
            "outside the labeled evidence set. Inspect citation_doc_mismatch failures rather than "
            "treating citation presence as correctness."
        )

    unsupported = metric(hybrid, "generation", "unsupported_claim_rate")
    if unsupported > 0.0:
        recommendations.append(
            f"Unsupported claim rate for hybrid is {unsupported:.3f}; lower the lexical-support "
            "threshold only with a stronger entailment check, not by assumption."
        )
    else:
        recommendations.append(
            "Unsupported claim rate is zero for the extractive baseline because every answer "
            "sentence is copied from a cited passage. This is not evidence that an LLM answerer "
            "will be faithful; run the same metrics on real generated answers."
        )

    if failure_counts.get("retrieval_miss", 0):
        recommendations.append(
            f"{failure_counts['retrieval_miss']} retrieval-miss failures remain across variants. "
            "Start with the insufficient-evidence and multi-hop slices, where relevant evidence "
            "may be spread across documents."
        )
    return recommendations


def run_evaluation(
    *,
    dataset_path: str | Path,
    knowledge_dir: str | Path,
    dataset: EvaluationDataset | None = None,
    embedding_provider: str = "hashing",
    embedding_model: str = "hashing-256",
    reranker: str = "offline",
) -> dict[str, Any]:
    """Run every retrieval variant.

    The defaults reproduce the committed offline baseline (hashing vectors and a lexical
    reranking proxy). Pass ``embedding_provider="sentence-transformers"`` and
    ``reranker="cross-encoder"`` to benchmark real models.
    """
    if reranker not in {"offline", "cross-encoder"}:
        raise ValueError("reranker must be 'offline' or 'cross-encoder'")
    dataset = dataset or load_dataset(dataset_path)
    knowledge = Path(knowledge_dir)
    top_k = max(dataset.k_values)
    variants_output: dict[str, dict[str, Any]] = {}
    all_failures: list[dict[str, Any]] = []
    failure_counts: dict[str, int] = {}
    corpus_info: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="searchme-eval-") as temp:
        settings = _eval_settings(
            knowledge,
            Path(temp) / "ledger.sqlite3",
            top_k,
            embedding_provider,
            embedding_model,
            reranker,
        )
        store = InMemoryVectorStore()
        embedder = build_embedder(settings)
        with Ledger(settings.ledger_path) as ledger:
            result = ingest(
                knowledge,
                settings=settings,
                store=store,
                ledger=ledger,
                embedder=embedder,
                include_private=False,
            )
        if result.stats.errors:
            raise DatasetError(f"corpus ingestion failed: {result.stats.errors}")
        available_docs = store.doc_ids()
        unknown = sorted(
            {
                doc_id
                for question in dataset.questions
                for doc_id in question.relevant_docs
                if doc_id not in available_docs
            }
        )
        if unknown:
            raise DatasetError(f"dataset labels unknown doc ids: {unknown}")

        service = RAGService(
            settings,
            store,
            embedder,
            reranker=OfflineLexicalReranker() if reranker == "offline" else None,
        )
        corpus_info = {
            "documents": len(available_docs),
            "chunks": store.count(),
            "knowledge_dir": str(knowledge),
        }

        for variant in VARIANTS:
            records: list[dict[str, Any]] = []
            for question in dataset.questions:
                outcome = service.retriever.search(
                    question.question,
                    top_k=top_k,
                    mode=str(variant["mode"]),
                    rerank=bool(variant["rerank"]),
                    rewrite=False,
                )
                ranked_doc_ids = list(
                    dict.fromkeys(chunk.record.doc_id for chunk in outcome.chunks)
                )
                retrieval = retrieval_metrics(
                    ranked_doc_ids,
                    question.relevant_docs,
                    dataset.k_values,
                )
                answer = _answer_from_chunks(question, outcome.chunks, settings)
                generation = _generation_metrics(
                    question,
                    answer,
                    unsupported_threshold=dataset.unsupported_support_threshold,
                )
                records.append(
                    {
                        "question_id": question.id,
                        "category": question.category,
                        "question": question.question,
                        "expected_behavior": question.expected_behavior,
                        "relevant_docs": question.relevant_docs,
                        "retrieval": retrieval,
                        "ranked_doc_ids": ranked_doc_ids,
                        "generation": generation,
                    }
                )

            retrieval_mean = {
                key: _mean([float(record["retrieval"][key]) for record in records])
                for key in records[0]["retrieval"]
            }
            failures = _failures(str(variant["name"]), records, dataset.primary_k)
            all_failures.extend(failures)
            for failure in failures:
                failure_counts[failure["type"]] = failure_counts.get(failure["type"], 0) + 1
            variants_output[str(variant["name"])] = {
                "config": {
                    "mode": variant["mode"],
                    "rerank": variant["rerank"],
                    "description": (
                        variant["description"]
                        if reranker == "offline" or variant["name"] != "hybrid_rerank"
                        else "Hybrid retrieval plus the cross-encoder reranker."
                    ),
                },
                "retrieval": retrieval_mean,
                "generation": _aggregate_generation(records),
                "by_category": _category_metrics(records, dataset.primary_k),
                "failure_count": len(failures),
                "questions": records,
            }

    return {
        "schema_version": 1,
        "dataset_version": dataset.dataset_version,
        "dataset_path": str(dataset_path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "store": "in-memory",
            "embedding_provider": embedding_provider,
            "embedding_model": embedder.model,
            "embedding_dim": embedder.dim,
            "reranker": service.reranker.model,
            "reranker_kind": (
                "offline lexical reranking proxy"
                if reranker == "offline"
                else "cross-encoder (sentence-transformers)"
            ),
            "answer_mode": "offline deterministic extractive",
            "llm": "not configured or called",
            "qdrant": "not used",
        },
        "dataset": {
            "question_count": len(dataset.questions),
            "categories": {
                category: len(questions)
                for category, questions in dataset.by_category().items()
            },
            "k_values": list(dataset.k_values),
            "primary_k": dataset.primary_k,
            "unsupported_support_threshold": dataset.unsupported_support_threshold,
        },
        "corpus": corpus_info,
        "variants": variants_output,
        "failures": all_failures,
        "failure_counts": failure_counts,
        "recommendations": _recommendations(
            variants_output,
            failure_counts,
            semantic=embedding_provider != "hashing",
            real_reranker=reranker != "offline",
        ),
    }
