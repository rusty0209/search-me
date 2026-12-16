#!/usr/bin/env python3
"""Render a retrieval comparison table from evaluation JSON reports (numbers are read, not typed)."""
from __future__ import annotations

import json
import sys

METRICS = ["recall@1", "recall@5", "mrr", "ndcg@5", "hit_rate@5"]


def main(paths: list[str]) -> int:
    reports = [(p, json.load(open(p, encoding="utf-8"))) for p in paths]
    header = "| Configuration | Variant | " + " | ".join(METRICS) + " |"
    print(header)
    print("|" + "---|" * (len(METRICS) + 2))
    for path, rep in reports:
        env = rep["environment"]
        label = f"{env['embedding_model']} ({env['embedding_dim']}d) + {env['reranker']}"
        for name, variant in rep["variants"].items():
            row = [f"{variant['retrieval'][m]:.3f}" for m in METRICS]
            print(f"| {label} | {name} | " + " | ".join(row) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
