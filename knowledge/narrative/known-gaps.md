---
doc_id: narrative.known-gaps
title: "Known Gaps and Evidence Status"
doc_type: narrative
evidence_grade: personal
claim_status: needs_evidence
visibility: public
version: "1.0.1"
updated_at: "2026-12-16"
tags:
  - gaps
  - evidence
related_docs:
  - narrative.career-narrative
  - repositories.public-work
  - project.popularity-reranking
  - evaluation.rewrite-evaluation
attribution:
  origin: "Analytical summary of the supplied record by the knowledge base author"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - source.popularity-rrf-paper
    - background.2026-12-16
---

# Known Gaps and Evidence Status

This page exists so that retrieval can surface weaknesses as readily as strengths. A
knowledge base that only returns supporting evidence is a marketing site.

## Claims lacking artifacts

- "Improved recall by 10%" on a popularity-signals boosting epic. Résumé only. The included
  paper does not report that figure, and one of its experiments shows recall falling for
  zero-view documents. See `project.popularity-reranking`.
- "Q2Q metric now used to evaluate query rewriting." Résumé only; no definition, dataset or
  adoption artifact supplied. See `evaluation.rewrite-evaluation`.
- "Co-led the Query Rewrite project." Résumé only; no scope, team size or role definition.
- "Invented the Q2Q metric and a rewrite microjudge." The existence of the metric is
  plausibly supported by the timeline, but priority and adoption are unverified.

## Time-sensitive facts

The ServiceNow role ended on September 28, 2026. Documents dated after that point should
not describe the role in the present tense.

## Areas with no supplied evidence

- Shipped agentic or RAG systems. The closest items are LLM serving infrastructure and
  offline experiment tooling, not an answer-generation product.
- Public retrieval or ranking code. No public repository in the listing is described as a
  search system.
- Scale and latency engineering: no QPS, index size, or serving-cost figures were supplied.
- Production ownership in Go, Rust or TypeScript services. Not claimed.
- Team leadership, mentoring or hiring. Not claimed.
- Coursework detail for current graduate programs. Only program names are known.

## Classification discipline

- Production: work delivered inside an employer's search stack, per the résumé.
- Prototype: LLM serving infrastructure used for experiments.
- Experiment: the sliding-window reranker reproduction and controlled popularity studies.
- Coursework: Cornell degree and undergraduate research; current programs in progress.
- Reference: the included paper, whose numbers are verifiable by reading it.

## How to use this page

When an answer about this background sounds uniformly strong, check whether this page was
retrieved. Its absence from the evidence set is itself a signal.
