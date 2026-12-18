---
doc_id: project.llm-model-serving
title: "LLM Model Serving on FastAPI and SageMaker"
doc_type: project
evidence_grade: prototype
claim_status: user_provided
visibility: public
version: "1.0.1"
updated_at: "2026-12-18"
period: "2023"
technologies:
  - Python
  - FastAPI
  - Docker
  - AWS SageMaker
  - SageMaker JumpStart
  - Hugging Face
tags:
  - model serving
  - infrastructure
related_docs:
  - project.sliding-window-reranker
attribution:
  origin: "Résumé and master project timeline, supplied by Rusty Parker"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
---

# LLM Model Serving on FastAPI and SageMaker

Infrastructure built so that search experiments could call language models through a
uniform interface instead of bespoke scripts.

## What was built

- A FastAPI REST interface for NLP and LLM inference, containerized with Docker and
  documented through Swagger/OpenAPI.
- Deployment and invocation of large models through AWS SageMaker and JumpStart, including
  Llama 2 70B, Falcon 180B and Mistral-family models.
- Investigation of GPU and memory requirements, endpoint configuration and request
  payloads.
- Integration with an internal AI toolkit and downstream inference workflows.

## Added detail from the candidate (user provided, 2026-12-18)

- The endpoint was built after a labeling benchmark and deployed as a job on an internal
  cluster management tool to automate labeling of query-document pairs (see
  `project.llm-relevance-labeling`).
- Models ranged from small open-source models to large private models hosted on AWS
  SageMaker, which meant learning several deployment environments and the transformers
  library.
- The candidate also wrote the class that managed LLM API calls in the team's search
  evaluation tool. The candidate states that tool was later adopted and productionized by
  another team for benchmark evaluations and experiments. No artifact supports the adoption
  statement.

## Classification

Résumé language calls this a FastAPI endpoint serving multiple LLMs via Docker on SageMaker
JumpStart. Nothing supplied documents production traffic, SLA or cost characteristics, so
this is classified as a prototype/service used for experimentation rather than a production
serving platform.

## Evidence status

User-provided résumé and timeline content. No load tests, latency measurements or
deployment manifests were supplied.
