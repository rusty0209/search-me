---
doc_id: project.search-signal-mining
title: "Query-Document Signal Mining and Suggested Utterances"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
period: "2026"
technologies:
  - Python
  - platform record APIs
  - search telemetry
tags:
  - search signals
  - telemetry
  - data engineering
related_docs:
  - project.query-reformulation-mining
  - project.popularity-reranking
attribution:
  origin: "Master project timeline supplied by Rusty Parker"
  derived_from:
    - timeline.master-2023-2026
---

# Query-Document Signal Mining and Suggested Utterances

Finding repeatedly occurring query-document relationships in search telemetry and turning
them into reusable search signals.

## Work described

- Investigated search signal and search event data.
- Traced relationships between signal events and search events to extract query, document
  identifier and source table.
- Counted repeated query-document pairs and set frequency thresholds for meaningful
  repetition.
- Investigated duplicate insertion into suggested-utterance and search-signal data.
- Optimized record and aggregate processing.
- Connected search telemetry to suggested utterances, generating records marked with a
  query-document-pair generation source.
- Established configurable frequency thresholds and rebuilt generated records to support
  iterative experiments.

## Engineering shape

This is data engineering more than modelling: joins across telemetry tables, frequency
counting, threshold selection, idempotent regeneration of derived records, and debugging
identifier and reference-field behaviour that makes counts wrong in subtle ways.

## Evidence status

Timeline-level description. No pair counts, thresholds or adoption metrics were supplied.
Internal table and field identifiers are intentionally omitted.
