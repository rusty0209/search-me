---
doc_id: narrative.career-narrative
title: "Career Narrative and Professional Interests"
doc_type: narrative
evidence_grade: personal
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
tags:
  - narrative
  - career
related_docs:
  - narrative.known-gaps
  - project.now-assist-search
  - experience.service-now-ml-engineer
attribution:
  origin: "Synthesis of the supplied résumé, master project timeline, and the author's paper"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - source.popularity-rrf-paper
---

# Career Narrative and Professional Interests

## The arc

Platform engineering first, then search relevance, then search ML and evaluation.

- 2021–2023: platform and frontend engineering, caching internals, debugging in a large
  codebase. The foundation.
- 2023: search relevance datasets and labeling, embeddings, Dense Passage Retrieval, an
  initial learning-to-rank model, and early LLM labeling experiments.
- 2024: heavier learning-to-rank and pairwise neural re-ranking, LLM relevance labeling at
  scale, automated evaluation, and conversational query rewriting.
- 2025: hybrid retrieval with Reciprocal Rank Fusion, ranking-signal optimization,
  popularity and freshness boosting, personalized recommendations, and a production GenAI
  labeling workflow.
- 2026: multi-source evaluation, LLM semantic judges, an experiment framework, query
  reformulation mining, and query-document signal mining.

The product surface most of this work is associated with is Now Assist for Search,
according to Rusty's own description. See `project.now-assist-search`.

## The through-line

Each step moves from producing a ranking to judging whether the ranking is any good. The
later work is mostly evaluation infrastructure and behavioral data, not new model families.
That is a deliberate direction: the bottleneck in search quality is usually measurement, not
another ranker.

## Interests this record supports

- Evidence-first evaluation: baselines, slices, and gain/loss reporting instead of a single
  headline delta.
- Cold-start and fairness of ranking signals, learned from popularity boosting that helped
  popular documents and hurt zero-view ones.
- Query understanding from real telemetry rather than invented examples.
- Hybrid retrieval over single-method loyalty.

## Interests this record does not support

No claim is made about interest or experience in answer synthesis, agent orchestration, or
consumer-scale web search. Those would be extrapolations from the work above.
