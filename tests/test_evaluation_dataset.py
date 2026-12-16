"""Validation tests for the versioned evaluation dataset."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from searchme_kb.evaluation.models import CATEGORIES, DatasetError, load_dataset
from searchme_kb.pipeline import load_knowledge

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evaluation" / "datasets" / "professional-experience.v1.json"


def _payload() -> dict:
    return json.loads(DATASET.read_text(encoding="utf-8"))


def _write(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "dataset.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_checked_in_dataset_is_valid_and_covers_every_category() -> None:
    dataset = load_dataset(DATASET)
    grouped = dataset.by_category()

    assert dataset.schema_version == 1
    assert dataset.dataset_version == "1.0.0"
    assert len(dataset.questions) == 23
    assert dataset.primary_k == 5
    assert set(grouped) == set(CATEGORIES)
    assert all(grouped[category] for category in CATEGORIES)
    assert {question.expected_behavior for question in dataset.questions} == {
        "answer",
        "abstain",
    }


def test_every_labeled_document_exists_in_the_public_corpus() -> None:
    dataset = load_dataset(DATASET)
    docs, errors = load_knowledge(ROOT / dataset.knowledge_dir)
    public_ids = {doc.doc_id for doc in docs if doc.meta.visibility == "public"}

    assert errors == []
    labeled = {
        doc_id for question in dataset.questions for doc_id in question.relevant_docs
    }
    assert labeled <= public_ids


def test_answer_questions_have_references_and_abstain_questions_do_not_require_one() -> None:
    dataset = load_dataset(DATASET)
    for question in dataset.questions:
        if question.expected_behavior == "answer":
            assert question.reference_answer
        assert question.rationale
        assert all(grade in {1, 2} for grade in question.relevant_docs.values())


def test_invalid_category_is_rejected(tmp_path: Path) -> None:
    payload = _payload()
    payload["questions"][0]["category"] = "vibes"
    with pytest.raises(DatasetError, match="category"):
        load_dataset(_write(tmp_path, payload))


def test_invalid_relevance_grade_is_rejected(tmp_path: Path) -> None:
    payload = _payload()
    payload["questions"][0]["relevant_docs"] = {"project.rrf-hybrid-search": 3}
    with pytest.raises(DatasetError, match="must be 1 or 2"):
        load_dataset(_write(tmp_path, payload))


def test_duplicate_question_id_is_rejected(tmp_path: Path) -> None:
    payload = copy.deepcopy(_payload())
    payload["questions"][1]["id"] = payload["questions"][0]["id"]
    with pytest.raises(DatasetError, match="unique"):
        load_dataset(_write(tmp_path, payload))


def test_missing_category_is_rejected(tmp_path: Path) -> None:
    payload = _payload()
    payload["questions"] = [
        question
        for question in payload["questions"]
        if question["category"] != "misleading_assumption"
    ]
    with pytest.raises(DatasetError, match="missing categories"):
        load_dataset(_write(tmp_path, payload))
