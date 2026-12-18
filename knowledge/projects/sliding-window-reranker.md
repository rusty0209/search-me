---
doc_id: project.sliding-window-reranker
title: "Sliding-Window LLM Reranker (arXiv:2304.09542)"
doc_type: project
evidence_grade: experiment
claim_status: needs_evidence
visibility: public
version: "1.0.1"
updated_at: "2026-12-18"
period: "2023 – 2024"
technologies:
  - Python
  - LLM inference
  - Docker
  - AWS SageMaker
tags:
  - LLM reranking
  - reproduction
related_docs:
  - project.llm-model-serving
  - experience.service-now-ml-engineer
attribution:
  origin: "Résumé supplied by Rusty Parker; paper reference arXiv:2304.09542"
  derived_from:
    - resume.nov-2026
---

# Sliding-Window LLM Reranker (arXiv:2304.09542)

An implementation of the sliding-window rank-list approach from arXiv:2304.09542, built to
test whether LLM-based listwise reranking was practical inside an existing search stack.

## What was built

The résumé states that the sliding-window LLM reranker from arXiv:2304.09542 was
implemented, in the context of a FastAPI service that served multiple LLMs through Docker
on SageMaker JumpStart.

## Added detail from the candidate (user provided, 2026-12-18)

During an internal Innovation Week hackathon the candidate's team extended one-pair-at-a-time
labeling to batched comparisons, so several passages could be compared and re-ranked in one
pass. The candidate states they wrote the code that calls the LLMs in the resulting reranker
evaluation tool. This describes a hackathon prototype built with teammates.

## Classification

This is an implementation of published work, not a novel method. It belongs in the
"experiment / reproduction" bucket when describing experience, alongside the model-serving
infrastructure, and should not be described as a production ranking system.

## Evidence status

No evaluation of reranking quality, latency or cost was supplied. The claim is that the
method was implemented and served, not that it improved a metric.
