---
doc_id: evaluation.rewrite-evaluation
title: "Evaluation Methodologies: Query Rewrite and Q2Q"
doc_type: evaluation
evidence_grade: production
claim_status: needs_evidence
visibility: public
version: "1.0.1"
updated_at: "2026-12-16"
technologies:
  - Python
  - LLM judges
  - semantic similarity
tags:
  - evaluation
  - query rewriting
related_docs:
  - project.query-rewrite
  - evaluation.retrieval-metrics
attribution:
  origin: "Résumé and master project timeline, supplied by Rusty Parker"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - background.2026-12-16
---

# Evaluation Methodologies: Query Rewrite and Q2Q

Evaluating a rewrite is not the same as evaluating retrieval. There is no single gold
document; the question is whether the rewrite preserved intent well enough to retrieve well.

## Approaches described

- Query-to-query (Q2Q) similarity between a generated rewrite and a reference rewrite.
- An LLM-based rewrite judge (a "microjudge") scoring rewrites against criteria.
- Comparison of generated rewrites against reference rewrites on curated datasets.
- Investigation of what counts as a "perfect rewrite".
- Prompt tuning as an evaluation-driven loop: rewrite prompts changed, then re-scored.
- Human labeling of rewrites, used alongside the automated judges.
- Manual analysis of difficult and failed rewrite cases.

## Why query-to-query

Document-level metrics cannot score a rewrite whose retrieval downstream is unobserved.
Comparing rewrites to reference rewrites gives a cheaper signal, at the cost of penalizing
valid alternatives that differ in wording from the reference.

## Open questions recorded

- Whether "perfect rewrite" should mean intent-equivalent or reference-identical.
- How to handle rewrites that are better than the reference.
- How to keep judge behaviour deterministic across runs.

## Evidence status

The résumé states the Q2Q metric was invented and is now used to evaluate query rewriting.
No metric definition, dataset, or adoption evidence was supplied. This document is marked
`needs_evidence`: the method description is user-provided, and the adoption claim requires
an artifact such as a design doc or evaluation report.
