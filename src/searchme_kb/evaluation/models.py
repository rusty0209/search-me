"""Versioned evaluation dataset models and validation.

The dataset is intentionally plain JSON so labels can be reviewed independently of the
runner. Validation here protects both the evaluation CLI and the regression tests from
silently skipping a question or accepting a malformed relevance label.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CATEGORIES = (
    "simple_factual",
    "multi_hop",
    "multiple_projects",
    "insufficient_evidence",
    "coursework_vs_professional",
    "misleading_assumption",
)
EXPECTED_BEHAVIORS = ("answer", "abstain")


class DatasetError(ValueError):
    """The evaluation dataset is missing required labels or has invalid values."""


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    category: str
    question: str
    expected_behavior: str
    relevant_docs: dict[str, int]
    reference_answer: str | None
    rationale: str

    @property
    def expects_answer(self) -> bool:
        return self.expected_behavior == "answer"


@dataclass(frozen=True)
class EvaluationDataset:
    schema_version: int
    dataset_version: str
    created_at: str
    description: str
    knowledge_dir: str
    k_values: tuple[int, ...]
    primary_k: int
    unsupported_support_threshold: float
    questions: tuple[EvalQuestion, ...]

    def by_category(self) -> dict[str, list[EvalQuestion]]:
        grouped: dict[str, list[EvalQuestion]] = {category: [] for category in CATEGORIES}
        for question in self.questions:
            grouped[question.category].append(question)
        return grouped


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DatasetError(f"{field} must be a non-empty string")
    return value.strip()


def _parse_question(raw: Any, index: int) -> EvalQuestion:
    if not isinstance(raw, dict):
        raise DatasetError(f"questions[{index}] must be an object")
    question_id = _require_text(raw.get("id"), f"questions[{index}].id")
    category = _require_text(raw.get("category"), f"{question_id}.category")
    if category not in CATEGORIES:
        raise DatasetError(f"{question_id}.category must be one of {list(CATEGORIES)}")
    behavior = _require_text(raw.get("expected_behavior"), f"{question_id}.expected_behavior")
    if behavior not in EXPECTED_BEHAVIORS:
        raise DatasetError(
            f"{question_id}.expected_behavior must be one of {list(EXPECTED_BEHAVIORS)}"
        )

    relevant = raw.get("relevant_docs")
    if not isinstance(relevant, dict) or not relevant:
        raise DatasetError(f"{question_id}.relevant_docs must be a non-empty object")
    parsed_relevant: dict[str, int] = {}
    for doc_id, grade in relevant.items():
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise DatasetError(f"{question_id}.relevant_docs has an invalid doc id")
        if not isinstance(grade, int) or grade not in {1, 2}:
            raise DatasetError(f"{question_id}.relevant_docs[{doc_id!r}] must be 1 or 2")
        parsed_relevant[doc_id.strip()] = grade

    reference = raw.get("reference_answer")
    if behavior == "answer":
        reference = _require_text(reference, f"{question_id}.reference_answer")
    elif reference is not None:
        reference = _require_text(reference, f"{question_id}.reference_answer")

    return EvalQuestion(
        id=question_id,
        category=category,
        question=_require_text(raw.get("question"), f"{question_id}.question"),
        expected_behavior=behavior,
        relevant_docs=parsed_relevant,
        reference_answer=reference,
        rationale=_require_text(raw.get("rationale"), f"{question_id}.rationale"),
    )


def load_dataset(path: str | Path) -> EvaluationDataset:
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DatasetError(f"dataset not found: {source}") from exc
    except json.JSONDecodeError as exc:
        raise DatasetError(f"dataset is not valid JSON: {source}: {exc}") from exc
    if not isinstance(payload, dict):
        raise DatasetError("dataset root must be an object")

    schema_version = payload.get("schema_version")
    if schema_version != 1:
        raise DatasetError("schema_version must be 1")

    evaluation = payload.get("evaluation")
    if not isinstance(evaluation, dict):
        raise DatasetError("evaluation must be an object")
    raw_k = evaluation.get("k_values")
    if not isinstance(raw_k, list) or not raw_k:
        raise DatasetError("evaluation.k_values must be a non-empty list")
    if any(not isinstance(value, int) or value <= 0 for value in raw_k):
        raise DatasetError("evaluation.k_values must contain positive integers")
    k_values = tuple(sorted(set(raw_k)))
    primary_k = evaluation.get("primary_k")
    if not isinstance(primary_k, int) or primary_k not in k_values:
        raise DatasetError("evaluation.primary_k must be one of evaluation.k_values")
    threshold = evaluation.get("unsupported_support_threshold")
    if not isinstance(threshold, (int, float)) or not 0 <= float(threshold) <= 1:
        raise DatasetError("evaluation.unsupported_support_threshold must be between 0 and 1")

    corpus = payload.get("corpus")
    if not isinstance(corpus, dict):
        raise DatasetError("corpus must be an object")

    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise DatasetError("questions must be a non-empty list")
    questions = tuple(_parse_question(raw, index) for index, raw in enumerate(raw_questions))
    ids = [question.id for question in questions]
    if len(ids) != len(set(ids)):
        raise DatasetError("question ids must be unique")
    missing_categories = set(CATEGORIES) - {question.category for question in questions}
    if missing_categories:
        raise DatasetError(f"dataset is missing categories: {sorted(missing_categories)}")

    return EvaluationDataset(
        schema_version=1,
        dataset_version=_require_text(payload.get("dataset_version"), "dataset_version"),
        created_at=_require_text(payload.get("created_at"), "created_at"),
        description=_require_text(payload.get("description"), "description"),
        knowledge_dir=_require_text(corpus.get("knowledge_dir"), "corpus.knowledge_dir"),
        k_values=k_values,
        primary_k=primary_k,
        unsupported_support_threshold=float(threshold),
        questions=questions,
    )
