"""CLI for the repeatable Search Me evaluation run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .baseline import compare_to_baseline, load_baseline, write_baseline
from .report import render_markdown
from .runner import run_evaluation


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the versioned Search Me retrieval and answer evaluation."
    )
    parser.add_argument(
        "--dataset",
        default="evaluation/datasets/professional-experience.v1.json",
        help="versioned evaluation dataset",
    )
    parser.add_argument(
        "--knowledge",
        default="knowledge",
        help="knowledge directory to index",
    )
    parser.add_argument(
        "--report",
        default="reports/evaluation-v1.md",
        help="Markdown report output path",
    )
    parser.add_argument(
        "--json-report",
        default="reports/evaluation-v1.json",
        help="complete JSON result output path",
    )
    parser.add_argument(
        "--baseline",
        default="evaluation/baselines/professional-experience.v1.json",
        help="baseline JSON path",
    )
    parser.add_argument(
        "--embedding-provider",
        default="hashing",
        help="hashing (offline default) or sentence-transformers",
    )
    parser.add_argument(
        "--embedding-model",
        default="hashing-256",
        help="for example all-MiniLM-L6-v2 when using sentence-transformers",
    )
    parser.add_argument(
        "--reranker",
        choices=["offline", "cross-encoder"],
        default="offline",
        help="offline lexical proxy (default) or the real cross-encoder",
    )
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="replace the baseline with this run",
    )
    parser.add_argument(
        "--check-baseline",
        action="store_true",
        help="exit non-zero when metrics differ from the baseline",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report = run_evaluation(
        dataset_path=args.dataset,
        knowledge_dir=args.knowledge,
        embedding_provider=args.embedding_provider,
        embedding_model=args.embedding_model,
        reranker=args.reranker,
    )

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_markdown(report), encoding="utf-8")

    json_path = Path(args.json_report)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"Evaluated {report['dataset']['question_count']} questions across "
        f"{len(report['variants'])} variants."
    )
    for name, variant in report["variants"].items():
        primary = report["dataset"]["primary_k"]
        print(
            f"{name}: recall@{primary}="
            f"{variant['retrieval'][f'recall@{primary}']:.4f}, "
            f"mrr={variant['retrieval']['mrr']:.4f}, "
            f"answer_relevance={variant['generation']['answer_relevance']:.4f}, "
            f"appropriate_abstention={variant['generation']['appropriate_abstention']:.4f}"
        )
    print(f"Markdown report: {report_path}")
    print(f"JSON report: {json_path}")

    non_default = (
        args.embedding_provider != "hashing" or args.reranker != "offline"
    )
    if non_default and (args.update_baseline or args.check_baseline):
        print(
            "The committed baseline is for the offline hashing configuration; "
            "do not combine it with --embedding-provider or --reranker."
        )
        return 2

    if args.update_baseline:
        write_baseline(report, args.baseline)
        print(f"Baseline updated: {args.baseline}")

    if args.check_baseline:
        baseline_path = Path(args.baseline)
        if not baseline_path.exists():
            print(f"Baseline check failed: {baseline_path} does not exist")
            return 2
        issues = compare_to_baseline(report, load_baseline(baseline_path))
        if issues:
            print(f"Baseline check failed with {len(issues)} difference(s):")
            for issue in issues[:50]:
                print(f"  {issue}")
            return 1
        print("Baseline check passed.")
    return 0
