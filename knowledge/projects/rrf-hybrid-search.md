---
doc_id: project.rrf-hybrid-search
title: "RRF and Hybrid Search Result Reordering"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
period: "2025"
technologies:
  - Python
  - BM25
  - semantic search
  - RRF
tags:
  - hybrid retrieval
  - rank fusion
related_docs:
  - project.popularity-reranking
  - source.popularity-rrf-paper
attribution:
  origin: "Master project timeline supplied by Rusty Parker"
  derived_from:
    - timeline.master-2023-2026
---

# RRF and Hybrid Search Result Reordering

Combining lexical and semantic retrieval rankings with Reciprocal Rank Fusion, and measuring
whether the combination beats either signal alone.

## Work described

- Implemented and evaluated Reciprocal Rank Fusion.
- Combined lexical (BM25-style) and semantic rankings.
- Investigated weighted RRF and tuned ranking weights.
- Compared baseline rankings against hybrid rankings.
- Evaluated changes with Recall@K, MRR and related metrics.
- Investigated how individual retrieval signals contributed to final rankings.

## Why RRF

RRF needs only rank positions, not calibrated scores, so it can fuse retrievers whose scores
are on incomparable scales. The cost is that it discards score magnitude, which matters when
one retriever is much more confident than the other.

## Relationship to the popularity work

The popularity paper reuses this fusion frame and adds a popularity-derived ranking as an
additional input. Reading the two together shows the progression: first fuse retrievers,
then ask what happens when one fused list encodes engagement rather than relevance.

## Evidence status

Timeline-level description only. No fusion weights, dataset sizes or metric values were
supplied, so none are stated.
