"""Regression checks against the checked-in evaluation baseline."""

from __future__ import annotations

from pathlib import Path

from searchme_kb.evaluation.baseline import (
    baseline_from_report,
    compare_to_baseline,
    load_baseline,
)
from searchme_kb.evaluation.runner import run_evaluation

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evaluation" / "datasets" / "professional-experience.v1.json"
BASELINE = ROOT / "evaluation" / "baselines" / "professional-experience.v1.json"


def test_full_evaluation_matches_checked_in_baseline() -> None:
    report = run_evaluation(dataset_path=DATASET, knowledge_dir=ROOT / "knowledge")
    issues = compare_to_baseline(report, load_baseline(BASELINE))

    assert issues == [], issues


def test_comparison_detects_a_changed_metric() -> None:
    report = {
        "dataset_version": "1.0.0",
        "environment": {},
        "variants": {
            "dense": {
                "retrieval": {"recall@5": 0.5},
                "generation": {
                    "answer_relevance": 0.5,
                    "faithfulness": 1.0,
                    "citation_correctness": 1.0,
                    "citation_coverage": 1.0,
                    "unsupported_claim_rate": 0.0,
                    "appropriate_abstention": 1.0,
                    "answerable_answer_rate": 1.0,
                },
            }
        },
    }
    baseline = baseline_from_report(report)
    report["variants"]["dense"]["retrieval"]["recall@5"] = 0.4

    issues = compare_to_baseline(report, baseline)

    assert issues == [
        {
            "scope": "dense.retrieval.recall@5",
            "baseline": 0.5,
            "current": 0.4,
            "delta": -0.09999999999999998,
        }
    ]
