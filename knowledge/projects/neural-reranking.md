---
doc_id: project.neural-reranking
title: "Learning-to-Rank and Pairwise Neural Search Re-ranking"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
period: "2023 – 2024"
technologies:
  - Python
  - scikit-learn
  - PyTorch
  - LightGBM
  - BM25
tags:
  - learning to rank
  - neural ranking
  - feature engineering
related_docs:
  - project.llm-relevance-labeling
  - evaluation.retrieval-metrics
attribution:
  origin: "Master project timeline supplied by Rusty Parker"
  derived_from:
    - timeline.master-2023-2026
---

# Learning-to-Rank and Pairwise Neural Search Re-ranking

The ranking-model thread of the search work: from an initial SVM ranker to gradient-boosted
and pairwise neural models.

## Progression

Early work built an initial ML search ranker over query-document features and relevance
labels, experimenting with SVM-based ranking and feature importance.

Later work became a broader re-ranking effort with several model families compared:

- RankSVM
- Random forest
- LambdaMART / gradient-boosted trees
- MLP regressors
- Neural ranking models

Feature work covered numerical and text-derived ranking features, with comparisons between
lexical and semantic retrieval and BM25 as a ranking feature. Feature-importance and
ablation analysis accompanied model tuning.

## Pairwise neural ranker

A separate track built pairwise learning-to-rank: preparing high/low relevance document
pairs, experimenting with RankNet-style objectives, and training PyTorch models. The
interesting engineering questions there were architecture, feature preprocessing and
training stability rather than the loss function itself.

## Evaluation

Ranking quality was evaluated with MRR, NDCG, precision and recall. See
`evaluation.retrieval-metrics` for how those metrics are used and where they mislead.

## Evidence status

Models and methods are user-provided timeline content. No metric deltas, dataset sizes or
hyperparameters were supplied, so none are reported.
