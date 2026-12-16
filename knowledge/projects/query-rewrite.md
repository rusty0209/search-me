---
doc_id: project.query-rewrite
title: "Conversational Query Rewrite"
doc_type: project
evidence_grade: production
claim_status: user_provided
visibility: public
version: "1.0.1"
updated_at: "2026-12-16"
period: "2024"
technologies:
  - Python
  - LLM prompting
  - NLP
tags:
  - query understanding
  - conversational search
  - prompt engineering
related_docs:
  - evaluation.rewrite-evaluation
  - experience.service-now-ml-engineer
attribution:
  origin: "Résumé and master project timeline, supplied by Rusty Parker"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - background.2026-12-16
---

# Conversational Query Rewrite

A production search project on converting conversational user messages into standalone
search queries, so that a follow-up message retrieves the right documents without the user
restating context.

## Problem

Conversational assistants receive messages like "How do I fix it?" that are meaningless to
a retrieval system on their own. The rewrite step has to decide whether earlier turns carry
the missing intent, and produce a query that stands alone.

## Approach

- Compared classical query-reformulation approaches (lexical overlap and similarity-based
  matching) against LLM-based rewriting.
- Designed rewriting logic that conditions on conversation history.
- Decided when prior context should be incorporated at all.
- Distinguished follow-up questions, new intents, queries that need rewriting, and queries
  that should pass through unchanged.
- Developed LLM prompts for rewriting and worked on deterministic model behaviour and
  structured outputs.
- Built datasets for rewrite evaluation and tested coreferential, difficult queries.

## Design tension

The hard part is not generating fluent rewrites; it is deciding when not to rewrite. A
rewrite that pulls in stale context can silently change the user's intent, which is worse
than leaving the query alone.

## Measurement

Evaluation is described separately in `evaluation.rewrite-evaluation`, covering Q2Q
metrics, a rewrite microjudge, prompt tuning and human labeling. The résumé states that a
Q2Q metric and a rewrite microjudge were created during this work; that claim is
user-provided.

## Scope boundary

Production deployment details, traffic volume and business metrics are not documented here
because they were not supplied. The rewrite quality claims should be read alongside the
known evidence gaps in `narrative.known-gaps`.
