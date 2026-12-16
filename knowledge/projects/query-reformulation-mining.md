---
doc_id: project.query-reformulation-mining
title: "Search Query Reformulation Mining and Detection"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.0"
updated_at: "2026-12-16"
period: "2026"
technologies:
  - Python
  - search telemetry
  - textual similarity
  - LLM classification
tags:
  - query understanding
  - telemetry
  - reformulation
related_docs:
  - project.query-rewrite
  - project.search-signal-mining
attribution:
  origin: "Master project timeline supplied by Rusty Parker"
  derived_from:
    - timeline.master-2023-2026
---

# Search Query Reformulation Mining and Detection

Deriving how real users reformulate their searches from search telemetry, instead of
guessing at rewrite patterns from synthetic examples.

## Mining

- Mined search event data for query sequences.
- Grouped queries into sessions and subsessions, applying time-window logic to identify
  related searches.
- Identified sessions containing multiple queries and incorporated click behaviour.
- Distinguished identical from non-identical queries.
- Built datasets of candidate reformulations.

## Detection

- Developed approaches for deciding whether two sequential queries represent a
  reformulation.
- Investigated lexical similarity and its limits.
- Explored character-trigram containment.
- Investigated LLM-based reformulation classification.
- Studied reformulation types: expansion, clarification, correction, paraphrase,
  specification.
- Validated detection results against manually reviewed examples.

## Finding worth keeping

Plain Jaccard similarity under-scores short-to-long reformulations, because the longer query
contains the shorter one but adds many tokens. A containment-based measure fits the
short-to-long case better. That is a small result but a real one, and it generalizes to any
similarity scoring where length asymmetry is common.

## Example

A one-word query such as "vpn" followed by "vpn troubleshooting windows 11" is a
specification-style reformulation, not a new intent.

## Evidence status

Timeline-level description; thresholds and validation-set sizes were not supplied.
