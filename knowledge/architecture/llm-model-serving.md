---
doc_id: architecture.llm-model-serving
title: "Architecture Notes: Serving LLMs for Search Experiments"
doc_type: architecture
evidence_grade: prototype
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
technologies:
  - FastAPI
  - Docker
  - AWS SageMaker
  - OpenAPI
tags:
  - inference
  - architecture
related_docs:
  - project.llm-model-serving
  - project.sliding-window-reranker
attribution:
  origin: "Résumé and master project timeline, supplied by Rusty Parker"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
---

# Architecture Notes: Serving LLMs for Search Experiments

## Shape

A single HTTP surface in front of several models, so that experiment code does not need to
know which provider or endpoint serves a given model.

- Clients call a REST interface for inference.
- The service is containerized, with OpenAPI documentation generated from the app.
- Models are hosted and invoked through a managed platform, with GPU and memory sizing
  handled per model.
- Downstream experiment code calls the service rather than loading models itself.

## Decisions and consequences

A uniform interface makes swapping models cheap, which matters when comparing a 70B model
against a mixture-of-experts alternative on the same task. It also hides per-model quirks
(context limits, tokenizer differences) behind a shared schema, which is where most of the
debugging went.

Containerizing the service keeps local and hosted behaviour close, at the cost of matching
GPU drivers and image sizes across environments.

## Failure modes observed

Request payload and endpoint configuration issues, model loading and memory limits, and
timeouts on long generations. Batching and caching were the usual mitigations.

## Scope

Prototype and experimentation infrastructure. No autoscaling, rate limiting or multi-tenant
isolation is claimed.
