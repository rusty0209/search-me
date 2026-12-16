---
doc_id: project.multi-source-search-evaluation
title: "Multi-Source AI Search Evaluation"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
period: "2026"
technologies:
  - Python
  - LLM relevance judgments
  - IR metrics
tags:
  - evaluation
  - AI search
  - Hit@K
related_docs:
  - evaluation.retrieval-metrics
  - project.query-reformulation-mining
attribution:
  origin: "Master project timeline supplied by Rusty Parker"
  derived_from:
    - timeline.master-2023-2026
---

# Multi-Source AI Search Evaluation

Evaluating an AI search product whose results come from several different source types
rather than a single document index.

## Why single-index evaluation fails

When answers mix knowledge articles, catalog items, skills, incident records and external
content, one aggregate metric hides which source improved or regressed. A ranking change can
look neutral overall while damaging one source badly.

## Work described

- Built evaluation datasets spanning multiple retrieval sources.
- Compared baseline and experimental rankings.
- Calculated source-specific and combined Hit@K metrics.
- Incorporated user clicks and gold-click signals.
- Used LLM relevance judgments alongside strict relevance filters.
- Analyzed gains and losses by source.

## Related infrastructure

Two adjacent efforts supported this: an LLM semantic filtering layer for evaluation (with
cached judgments to avoid repeated calls) and a multi-run evaluation framework that compared
several experimental runs, produced metric deltas, and generated tables and visualizations.

## Evidence status

Timeline-level description. No source-level metric tables were supplied.
