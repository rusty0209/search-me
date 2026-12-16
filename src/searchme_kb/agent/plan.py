"""Deterministic question interpretation and research planning.

The planner is deliberately inspectable. It does not invent a research plan from
outside knowledge; it maps the visitor's wording to a small set of evidence-oriented
questions and records why each one was added.
"""

from __future__ import annotations

import re

from ..rag.text import normalize_query
from .types import ResearchSubquestion

# Words that describe the research request rather than a topic in the corpus. They are
# ignored when deciding whether a retrieved passage is relevant to a subquestion.
GENERIC_RESEARCH_TERMS = frozenset(
    """
    address addresses appear appearing application applications best build building builds
    built candidate candidates claim claims demonstrate demonstrated demonstrates describe
    describes directly distinguish distinguishes document documented documents evidence
    example examples experience experiences good history interviewer investigate involving
    know knows only parker passage passages question questions relevant role roles rusty should
    solely strong strongest technical work worked working works
    """.split()
)


_INTENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "candidate_fit",
        re.compile(
            r"\b(candidate|candidates|hire|hiring|fit for)\b"
            r"|\bwhy\b.*\bstrong\b"
        ),
    ),
    (
        "llm_applications",
        re.compile(
            r"\b(llm|llms|language models?|generative|rag|agentic|agent|agents)\b"
        ),
    ),
    (
        "retrieval_ranking",
        re.compile(
            r"\b(retrieval|search|ranking|rerank|reranking|bm25|information retrieval)\b"
        ),
    ),
    (
        "end_to_end_engineering",
        re.compile(
            r"\b(end[- ]to[- ]end|software engineering|built|build|architecture|"
            r"backend|frontend|fastapi|system|systems)\b"
        ),
    ),
    (
        "evidence_gaps",
        re.compile(
            r"\b(gaps?|missing|limitations?|weakness(?:es)?|verify|investigate|"
            r"concern|concerns|uncertain|uncertainty)\b"
        ),
    ),
]

_INTENT_LABELS = {
    "candidate_fit": "candidate fit",
    "llm_applications": "LLM applications",
    "retrieval_ranking": "information retrieval and ranking",
    "end_to_end_engineering": "end-to-end software engineering",
    "evidence_gaps": "evidence gaps and verification",
}

_TEMPLATES: dict[str, list[tuple[str, str, str, str]]] = {
    "candidate_fit": [
        (
            "What documented work is most relevant to candidate fit?",
            "search retrieval ranking LLM project production evaluation",
            "Broad evidence for a fit judgment, without assuming the conclusion.",
            "candidate_fit",
        ),
        (
            "What evidence limits a candidate-fit conclusion?",
            "prototype experiment coursework needs evidence limitation",
            "Look for scope and verification limits before making a fit claim.",
            "evidence_gaps",
        ),
        (
            "What roles, ownership, or responsibilities are explicitly documented?",
            "role responsibility owned built production project",
            "Separate documented responsibilities from inferred seniority or impact.",
            "scope",
        ),
    ],
    "llm_applications": [
        (
            "Which documents describe LLM applications or language-model work?",
            "LLM language model generation application RAG agent",
            "Find concrete LLM work rather than technology names alone.",
            "llm_applications",
        ),
        (
            "What maturity level is documented for that LLM work?",
            "production prototype experiment deployment LLM",
            "Distinguish production work from prototypes and experiments.",
            "scope",
        ),
        (
            "What evidence is missing for LLM application claims?",
            "LLM evidence missing limitation prototype experiment",
            "Identify unsupported scope before drawing conclusions.",
            "evidence_gaps",
        ),
    ],
    "retrieval_ranking": [
        (
            "Which documents describe information retrieval or ranking work?",
            "information retrieval ranking search reranking evaluation",
            "Find direct evidence of retrieval and ranking work.",
            "retrieval_ranking",
        ),
        (
            "What distinguishes shipped retrieval work from experiments or prototypes?",
            "production prototype experiment retrieval search evaluation",
            "Keep evidence grades attached to every retrieval claim.",
            "scope",
        ),
        (
            "What evaluation evidence exists for retrieval or ranking work?",
            "evaluation metric benchmark human judgment retrieval ranking",
            "Separate evaluation artifacts from general search experience.",
            "evidence",
        ),
    ],
    "end_to_end_engineering": [
        (
            "Which documents describe end-to-end system work?",
            "architecture API backend integration deployment system built",
            "Look for implementation and integration evidence, not titles alone.",
            "end_to_end_engineering",
        ),
        (
            "What ownership or implementation scope is explicitly documented?",
            "owned built implemented responsibility architecture",
            "Avoid turning a team project into individual ownership.",
            "scope",
        ),
        (
            "What separates production work from prototypes or coursework?",
            "production prototype experiment coursework",
            "Keep professional, prototype, experiment and coursework evidence apart.",
            "scope",
        ),
    ],
    "evidence_gaps": [
        (
            "Which claims are marked as needing evidence?",
            "needs evidence missing limitation scope",
            "Surface documents whose claims the corpus cannot establish.",
            "evidence_gaps",
        ),
        (
            "Where is production or ownership evidence thin?",
            "prototype experiment coursework production ownership",
            "Find scope labels that weaken a professional-experience reading.",
            "scope",
        ),
        (
            "Which questions returned no supporting passage?",
            "unsupported missing evidence no supporting passage",
            "Record absence of evidence without treating it as proof of absence.",
            "evidence_gaps",
        ),
    ],
}


def interpret_question(query: str) -> dict[str, object]:
    normalized = normalize_query(query)
    if not normalized:
        raise ValueError("query is empty after normalization")
    lowered = normalized.lower()
    intents = [name for name, pattern in _INTENT_PATTERNS if pattern.search(lowered)]
    if not intents:
        intents = ["general"]
    return {
        "original": query,
        "normalized": normalized,
        "intents": intents,
        "intent_labels": [_INTENT_LABELS.get(name, "general research") for name in intents],
        "assumptions": [
            "Only the indexed knowledge corpus is searched.",
            "Document claim status and evidence grade are treated as scope metadata.",
            "Technology tags alone are not evidence of expertise.",
            "Absence of a passage is not proof that an experience did not happen.",
        ],
    }


def plan_subquestions(query: str, *, max_subquestions: int = 6) -> list[ResearchSubquestion]:
    normalized = normalize_query(query)
    if not normalized:
        raise ValueError("query is empty after normalization")
    if max_subquestions < 1:
        raise ValueError("max_subquestions must be at least 1")

    interpretation = interpret_question(normalized)
    intents = [str(intent) for intent in interpretation["intents"]]

    candidates: list[tuple[str, str, str, str]] = [
        (
            f"What evidence directly addresses: {normalized}?",
            normalized,
            "Start from the visitor's own wording before adding narrower questions.",
            "direct",
        )
    ]
    for intent in intents:
        candidates.extend(_TEMPLATES.get(intent, []))

    planned: list[ResearchSubquestion] = []
    seen_questions: set[str] = set()
    seen_queries: set[str] = set()
    for question, retrieval_query, rationale, focus in candidates:
        key = question.lower().strip()
        query_key = retrieval_query.lower().strip()
        if key in seen_questions or query_key in seen_queries:
            continue
        seen_questions.add(key)
        seen_queries.add(query_key)
        planned.append(
            ResearchSubquestion(
                id=f"q{len(planned) + 1}",
                question=question,
                retrieval_query=retrieval_query,
                rationale=rationale,
                focus=focus,
            )
        )
        if len(planned) >= max_subquestions:
            break
    return planned


def research_terms(*texts: str) -> list[str]:
    """Specific terms used for evidence relevance, with request scaffolding removed."""

    from ..rag.text import content_tokens

    terms: list[str] = []
    for text in texts:
        for token in content_tokens(text):
            if token in GENERIC_RESEARCH_TERMS:
                continue
            if token not in terms:
                terms.append(token)
    return terms
