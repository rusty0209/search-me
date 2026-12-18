"""Markdown rendering for generated evaluation reports."""

from __future__ import annotations

from typing import Any

GENERATION_ROWS = (
    ("answer_relevance", "Answer relevance"),
    ("faithfulness", "Faithfulness"),
    ("citation_correctness", "Citation correctness"),
    ("citation_coverage", "Citation coverage"),
    ("unsupported_claim_rate", "Unsupported claim rate"),
    ("appropriate_abstention", "Appropriate abstention"),
    ("answerable_answer_rate", "Answer rate on answerable"),
)


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _cell(value: Any) -> str:
    return _fmt(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(report: dict[str, Any]) -> str:
    dataset = report["dataset"]
    primary = dataset["primary_k"]
    k_values = dataset["k_values"]
    variants = report["variants"]
    lines: list[str] = [
        "# Search Me evaluation report",
        "",
        f"- Dataset version: `{report['dataset_version']}`",
        f"- Questions: {dataset['question_count']}",
        f"- Primary cutoff: K={primary}",
        f"- Generated: {report['generated_at']}",
        "",
        "This report is generated from an actual run. It does not use an external LLM, "
        "a persistent vector index, or a cross-encoder model unless the environment below says so.",
        "",
        "## Measured environment",
        "",
    ]
    for key, value in report["environment"].items():
        lines.append(f"- `{key}`: {value}")
    lines.extend(
        [
            "",
            "Dense retrieval uses the embedder named above (the default offline run uses the "
            "deterministic hashing embedder, which is lexical rather than semantic). The "
            "reranking variant uses the reranker named above. Generation metrics measure a "
            "deterministic extractive answerer, not an LLM.",
            "",
            "## Summary at primary K",
            "",
            "| Variant | Recall | Precision | MRR | NDCG | Hit rate | Answer relevance | Faithfulness | Citation correctness | Citation coverage | Unsupported claim rate | Appropriate abstention | Answer rate |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for name, variant in variants.items():
        retrieval = variant["retrieval"]
        generation = variant["generation"]
        lines.append(
            "| "
            + " | ".join(
                [
                    name,
                    _cell(retrieval.get(f"recall@{primary}")),
                    _cell(retrieval.get(f"precision@{primary}")),
                    _cell(retrieval.get("mrr")),
                    _cell(retrieval.get(f"ndcg@{primary}")),
                    _cell(retrieval.get(f"hit_rate@{primary}")),
                    _cell(generation.get("answer_relevance")),
                    _cell(generation.get("faithfulness")),
                    _cell(generation.get("citation_correctness")),
                    _cell(generation.get("citation_coverage")),
                    _cell(generation.get("unsupported_claim_rate")),
                    _cell(generation.get("appropriate_abstention")),
                    _cell(generation.get("answerable_answer_rate")),
                ]
            )
            + " |"
        )

    lines.extend(["", "## Retrieval by K", ""])
    for metric, title in (
        ("recall", "Recall@K"),
        ("precision", "Precision@K"),
        ("ndcg", "NDCG@K"),
        ("hit_rate", "Hit rate@K"),
    ):
        lines.append(f"### {title}")
        lines.append("")
        lines.append("| Variant | " + " | ".join(f"K={k}" for k in k_values) + " |")
        lines.append("| --- | " + " | ".join("---:" for _ in k_values) + " |")
        for name, variant in variants.items():
            lines.append(
                "| "
                + name
                + " | "
                + " | ".join(
                    _cell(variant["retrieval"].get(f"{metric}@{k}")) for k in k_values
                )
                + " |"
            )
        lines.append("")

    lines.extend(
        [
            "## Generation metrics",
            "",
            "Answer relevance, faithfulness, citation correctness, citation coverage, and "
            "unsupported claim rate are averaged over questions with an expected answer. "
            "Appropriate abstention is averaged over questions whose expected behavior is "
            "to abstain. Answer rate is averaged over answerable questions. `n/a` means the "
            "variant had no questions in that scope.",
            "",
            "| Variant | Metric | Value |",
            "| --- | --- | ---: |",
        ]
    )
    for name, variant in variants.items():
        for key, title in GENERATION_ROWS:
            lines.append(f"| {name} | {title} | {_cell(variant['generation'].get(key))} |")

    lines.extend(
        [
            "",
            "## Category slices",
            "",
            f"| Variant | Category | Count | Recall@{primary} | Hit rate@{primary} | NDCG@{primary} | Answer relevance | Appropriate abstention | Answer rate |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for name, variant in variants.items():
        for category, values in variant["by_category"].items():
            lines.append(
                "| "
                + " | ".join(
                    [
                        name,
                        category,
                        _cell(values.get("count")),
                        _cell(values.get(f"recall@{primary}")),
                        _cell(values.get(f"hit_rate@{primary}")),
                        _cell(values.get(f"ndcg@{primary}")),
                        _cell(values.get("answer_relevance")),
                        _cell(values.get("appropriate_abstention")),
                        _cell(values.get("answerable_answer_rate")),
                    ]
                )
                + " |"
            )

    lines.extend(["", "## Failure cases", ""])
    lines.append(
        "Failure counts are per variant and per failure type. The table shows at most 40 "
        "records; the complete list is in the JSON report."
    )
    lines.extend(["", "### Failure counts", ""])
    if report["failure_counts"]:
        lines.extend(["| Type | Count |", "| --- | ---: |"])
        for failure_type, count in sorted(report["failure_counts"].items()):
            lines.append(f"| {failure_type} | {count} |")
    else:
        lines.append("No failures were recorded.")
    lines.extend(
        [
            "",
            "### Sample failures",
            "",
            "| Variant | Question | Category | Type | Detail |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for failure in report["failures"][:40]:
        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(failure["variant"]),
                    _cell(failure["question_id"]),
                    _cell(failure["category"]),
                    _cell(failure["type"]),
                    _cell(failure["detail"]),
                ]
            )
            + " |"
        )
    if not report["failures"]:
        lines.append("| n/a | n/a | n/a | n/a | No failures recorded. |")

    lines.extend(["", "## Recommended improvements", ""])
    for index, recommendation in enumerate(report["recommendations"], start=1):
        lines.append(f"{index}. {recommendation}")

    lines.extend(
        [
            "",
            "## Metric definitions and limits",
            "",
            "- Retrieval metrics use unique document IDs in rank order. A document appears at "
            "the rank of its first retrieved chunk.",
            "- Recall@K and precision@K use document-level labels; precision uses K as the "
            "denominator. NDCG@K uses grades 2 (primary) and 1 (supporting).",
            "- Answer relevance is token F1 against a labeled reference answer. It penalizes "
            "omissions and extra unrelated text but does not understand paraphrase.",
            "- Faithfulness is mean lexical overlap between kept answer sentences and their "
            "cited passages. It is not entailment verification.",
            "- Citation correctness is the share of returned citations whose document is in "
            "the labeled evidence set. Citation coverage is cited sentences divided by "
            "sentences selected by the extractive answerer.",
            "- Unsupported claim rate is the share of kept claims with lexical support below "
            "the configured threshold. The extractive answerer copies cited sentences, so a "
            "zero value is expected and is not evidence about LLM faithfulness.",
            "- Appropriate abstention accepts an `insufficient_evidence` status or explicit "
            "absence language. It is cue-based, not entailment.",
            "- The dataset has 23 questions. Small slices make differences noisy, and the "
            "labels are document-level rather than sentence-level gold citations.",
            "",
        ]
    )
    return "\n".join(lines)
