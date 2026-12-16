"""Baseline extraction and regression comparison for evaluation runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GENERATION_METRICS = (
    "answer_relevance",
    "faithfulness",
    "citation_correctness",
    "citation_coverage",
    "unsupported_claim_rate",
    "appropriate_abstention",
    "answerable_answer_rate",
)


def baseline_from_report(report: dict[str, Any]) -> dict[str, Any]:
    variants: dict[str, Any] = {}
    for name, variant in report["variants"].items():
        variants[name] = {
            "retrieval": {
                key: float(value)
                for key, value in variant["retrieval"].items()
                if value is not None
            },
            "generation": {
                key: float(variant["generation"][key])
                for key in GENERATION_METRICS
                if variant["generation"].get(key) is not None
            },
        }
    return {
        "schema_version": 1,
        "dataset_version": report["dataset_version"],
        "environment": report["environment"],
        "variants": variants,
    }


def write_baseline(report: dict[str, Any], path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(baseline_from_report(report), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def load_baseline(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    payload = json.loads(source.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("baseline schema_version must be 1")
    return payload


def compare_to_baseline(
    report: dict[str, Any],
    baseline: dict[str, Any],
    *,
    tolerance: float = 1e-9,
) -> list[dict[str, Any]]:
    """Return per-metric differences outside tolerance, plus missing keys."""
    issues: list[dict[str, Any]] = []
    if report["dataset_version"] != baseline.get("dataset_version"):
        issues.append(
            {
                "scope": "dataset_version",
                "baseline": baseline.get("dataset_version"),
                "current": report["dataset_version"],
            }
        )
    current = baseline_from_report(report)
    for variant_name, baseline_variant in baseline.get("variants", {}).items():
        current_variant = current["variants"].get(variant_name)
        if current_variant is None:
            issues.append({"scope": f"{variant_name}", "issue": "variant missing"})
            continue
        for section in ("retrieval", "generation"):
            for key, baseline_value in baseline_variant.get(section, {}).items():
                current_value = current_variant.get(section, {}).get(key)
                if current_value is None:
                    issues.append(
                        {
                            "scope": f"{variant_name}.{section}.{key}",
                            "issue": "metric missing",
                        }
                    )
                    continue
                if abs(float(current_value) - float(baseline_value)) > tolerance:
                    issues.append(
                        {
                            "scope": f"{variant_name}.{section}.{key}",
                            "baseline": float(baseline_value),
                            "current": float(current_value),
                            "delta": float(current_value) - float(baseline_value),
                        }
                    )
    return issues
