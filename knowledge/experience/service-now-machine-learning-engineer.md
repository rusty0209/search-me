---
doc_id: experience.service-now-ml-engineer
title: "ServiceNow — Machine Learning Engineer"
doc_type: professional_experience
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.1"
updated_at: "2026-12-16"
period: "Jun 2023 – Sep 2026"
technologies:
  - Python
  - FastAPI
  - Docker
  - AWS SageMaker
  - GraphQL
  - SQL
  - Java
  - React
tags:
  - search relevance
  - ranking
  - query rewriting
  - LLM serving
related_docs:
  - experience.service-now-platform-engineering
  - project.now-assist-search
  - project.query-rewrite
  - project.popularity-reranking
  - project.llm-relevance-labeling
attribution:
  origin: "Résumé dated Nov 2026, supplied by Rusty Parker"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - background.2026-12-16
---

# ServiceNow — Machine Learning Engineer

San Diego, CA. June 2023 until employment ended on September 28, 2026. Search relevance
and applied ML on the company's search stack, with an emphasis on ranking, query
understanding and evaluation.

## Scope of the role

Work centered on search relevance for an enterprise search product: re-ranking results,
generating ranking features, training models against information-retrieval metrics, and
wiring LLM rerankers into automated pipelines.

The résumé describes three years of search relevance work at this employer. No internal
performance review, promotion letter or team-level documentation was supplied, so
seniority, team size and reporting line are not stated here.

## Reported contributions

- Improved recall by 10% on a popularity-signals boosting epic, applying traditional ML
  methods to search re-ranking. This figure comes from the résumé only.
- Co-led a Query Rewrite project; invented a query-to-query (Q2Q) metric and a rewrite
  microjudge, and executed prompt-tuning design changes.
- Designed a framework that automates feature vector generation for search, using Python,
  GraphQL and backend POST requests.
- Trained models to optimize IR metrics such as recall, precision and MRR, and evaluated
  an experimental feature vector set on public IR datasets.
- Built a FastAPI REST endpoint serving multiple LLMs through Docker on AWS SageMaker
  JumpStart, and implemented the sliding-window LLM reranker described in arXiv:2304.09542.
- Curated Router datasets, developed auto-evaluation metrics, and co-designed a unit test
  framework for end-to-end search components.
- Worked on search and retrieval in association with Now Assist for Search; see
  `project.now-assist-search` for what that association does and does not establish.

## Evidence status

Everything on this page is user-provided résumé content. The 10% recall figure and the
claim that the Q2Q metric is "now used" in evaluation are not corroborated by any supplied
artifact; see `project.popularity-reranking` and `evaluation.rewrite-evaluation`.

## Employment status

The role ended on September 28, 2026. Any statement about current employment at this
employer is out of date; see `narrative.known-gaps`.

## What is not claimed

No claims are made here about headcount led, on-call ownership, revenue impact, or
company-wide adoption. Those details were not provided.
