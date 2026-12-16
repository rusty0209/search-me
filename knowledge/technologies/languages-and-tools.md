---
doc_id: technologies.languages-and-tools
title: "Programming Languages and Technologies"
doc_type: technology
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
technologies:
  - Python
  - Java
  - JavaScript
  - React
  - FastAPI
  - Docker
  - AWS
  - PyTorch
  - scikit-learn
  - SQL
tags:
  - skills
  - tooling
related_docs:
  - experience.service-now-ml-engineer
  - experience.service-now-platform-engineering
attribution:
  origin: "Résumé dated Nov 2026 and master project timeline, supplied by Rusty Parker"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
---

# Programming Languages and Technologies

Grouped by how the skill was used, because "knows Python" and "shipped Python services"
are different claims.

## Primary working language: Python

Used continuously for search ML and data work: data pipelines, dataset generation and
balancing, feature engineering, model training, evaluation scripts, FastAPI services, and
telemetry analysis. Libraries include pandas, scikit-learn, PyTorch, LightGBM, and
sentence-transformers-style embedding tooling.

## Production-adjacent engineering

- Java: platform-layer work including unit tests and cache debugging.
- JavaScript and React: UI component work during an internship.
- REST APIs, SQL, GraphQL: feature generation and service integration.
- Docker, FastAPI, OpenAPI: service packaging and documentation.
- AWS SageMaker and JumpStart: model deployment and invocation.
- JMeter: simulation-based proof of a caching change.

## Search and IR tooling

BM25 and lexical retrieval, dense embeddings and cosine similarity, Dense Passage Retrieval,
Reciprocal Rank Fusion, learning-to-rank libraries, neural ranking in PyTorch, LLM rerankers,
and IR metrics implemented in Python.

## Platform-specific experience

Enterprise search platform work: AI Search, Now Assist for Search, search profiles,
knowledge and catalog sources, GenAI skills, search signal and telemetry data, and
record/aggregate query APIs. Product names are used; internal code, configuration and
documentation are not reproduced.

## Gaps in the toolchain

No production Go, Rust, or TypeScript service work is claimed. No Kubernetes, Terraform or
streaming-infrastructure ownership is claimed. Frontend work is limited to React component
changes during an internship, not application architecture.
