---
doc_id: evaluation.retrieval-metrics
title: "Evaluation Methodologies: Retrieval and Ranking Metrics"
doc_type: evaluation
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
technologies:
  - Python
  - IR metrics
tags:
  - evaluation
  - metrics
related_docs:
  - project.multi-source-search-evaluation
  - project.neural-reranking
  - project.popularity-reranking
attribution:
  origin: "Synthesis of the supplied résumé, master project timeline and the popularity RRF paper"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - source.popularity-rrf-paper
---

# Evaluation Methodologies: Retrieval and Ranking Metrics

## Metrics used

- Precision and recall
- Recall@K and Hit@K
- MRR
- NDCG
- F1 and log loss for classifier-style relevance models
- LLM-as-judge judgments, with disagreement analysis against ground truth

## Slicing rules

Aggregate metrics hide regressions. Two slicing habits recur in the work described:

1. Report per source type when results come from several retrieval sources.
2. Report per document population when a ranking signal is unevenly distributed. For
   popularity work that means zero-view, low-view and popular documents separately.

The popularity paper is the clearest example: an aggregate recall figure and a zero-view
figure can move in opposite directions, and only the split makes the trade-off visible.

## Baseline discipline

Every change is compared against a baseline ranking on the same query set, with gains and
losses reported rather than a single delta. LLM judgments are cached so repeated runs are
comparable and cheap.

## Known limits

- Offline relevance judgments only approximate user satisfaction.
- LLM judges inherit prompt sensitivity and position bias.
- Click-based signals conflate relevance with presentation.
- Small query sets make Recall@K differences noisy.

## Evidence status

Method-level description. No metric values are claimed here except where a source document
is cited; the paper's own tables should be read directly.
