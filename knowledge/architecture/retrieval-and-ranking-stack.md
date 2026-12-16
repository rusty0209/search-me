---
doc_id: architecture.retrieval-and-ranking-stack
title: "Retrieval and Ranking Stack: How the Pieces Fit"
doc_type: architecture
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
technologies:
  - BM25
  - embeddings
  - RRF
  - learning-to-rank
  - LLM reranking
tags:
  - retrieval
  - ranking architecture
related_docs:
  - project.rrf-hybrid-search
  - project.popularity-reranking
  - project.neural-reranking
  - project.sliding-window-reranker
attribution:
  origin: "Synthesis of the supplied résumé and master project timeline"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
---

# Retrieval and Ranking Stack: How the Pieces Fit

A description of the retrieval and ranking patterns running through the search work. It
describes approaches worked with, not the internal architecture of any employer system.

## Stages

1. Query understanding. Query rewriting for conversational input and reformulation mining
   from telemetry both act before retrieval.
2. Candidate retrieval. Lexical retrieval (BM25-style scoring) and dense semantic retrieval
   using embeddings are treated as complementary rather than competing.
3. Fusion. Reciprocal Rank Fusion combines ranked lists using rank positions only.
4. Re-ranking. Learning-to-rank models over engineered features, pairwise neural rankers,
   and LLM listwise rerankers have all been tried at this stage.
5. Signal adjustment. Popularity and freshness signals adjust scores after relevance
   ranking, under explicit boost limits.

## Design opinions worth recording

- Dense retrieval did not replace lexical retrieval. Hybrid fusion repeatedly beat either
  side alone in the work described.
- Rank fusion is attractive because it needs no score calibration; the trade-off is losing
  score magnitude.
- Any engagement-based signal needs a cold-start story. Popularity boosting that ignores
  zero-view documents is a regression dressed as an improvement.
- LLM rerankers are a latency and cost decision as much as a quality decision.

## What is not specified

No component diagram, service topology, index sizes or traffic figures are supplied. This
page should not be read as a description of a specific production system.
