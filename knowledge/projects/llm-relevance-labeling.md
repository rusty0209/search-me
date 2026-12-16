---
doc_id: project.llm-relevance-labeling
title: "LLM-Based Search Relevance Labeling and Evaluation"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
period: "2023 – 2025"
technologies:
  - Python
  - Llama-family models
  - JSONL
  - prompt engineering
  - Pandas
tags:
  - relevance labeling
  - LLM-as-judge
  - evaluation
related_docs:
  - evaluation.retrieval-metrics
  - project.neural-reranking
attribution:
  origin: "Master project timeline supplied by Rusty Parker"
  derived_from:
    - timeline.master-2023-2026
---

# LLM-Based Search Relevance Labeling and Evaluation

Using language models to produce relevance judgments at a scale manual labeling cannot
reach, and checking whether those judgments can be trusted.

## Problem

Search ranking models need labeled query-document pairs. Human labeling is slow and
expensive; LLM labeling is fast and biased in ways that are easy to miss. The project sits
on that trade-off.

## Work described

- Designed prompts for query-document relevance judgments.
- Generated relevance labels for search datasets.
- Compared LLM judgments against existing labels.
- Investigated model choice and temperature/determinism.
- Analyzed disagreement and failure cases.
- Built pipelines to parse and store LLM-generated labels.
- Experimented with labeling strategies and thresholds.
- Investigated using LLM labels for both training and evaluation.

## What the judgment is used for

Two uses are distinct and should not be conflated:

1. Training signal — labels expand the training set, where noise is tolerable in aggregate.
2. Evaluation signal — labels decide whether a ranking change ships, where systematic bias
   is dangerous.

The disagreement analysis matters most for the second use.

## Evidence status

Timeline-level description. Agreement rates, dataset sizes and model versions were not
supplied, so no numbers are claimed.
