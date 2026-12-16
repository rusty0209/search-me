---
doc_id: project.popularity-reranking
title: "Popularity and Freshness Search Re-ranking"
doc_type: project
evidence_grade: production
claim_status: needs_evidence
visibility: public
version: "1.0.1"
updated_at: "2026-12-16"
period: "Late 2025 – 2026"
technologies:
  - Python
  - ranking functions
  - feature engineering
  - IR evaluation
tags:
  - ranking signals
  - popularity
  - freshness
  - cold start
related_docs:
  - source.popularity-rrf-paper
  - project.rrf-hybrid-search
  - experience.service-now-ml-engineer
attribution:
  origin: "Résumé, master project timeline, and the author's popularity-aware RRF paper"
  derived_from:
    - resume.nov-2026
    - timeline.master-2023-2026
    - source.popularity-rrf-paper
    - background.2026-12-16
---

# Popularity and Freshness Search Re-ranking

Boosting useful, frequently used content in search results without suppressing new or
rarely viewed content. This is the project most directly tied to the included paper.

## Product constraint

Improve ranking for popular and relevant documents while leaving new or zero-view
documents unharmed. A naive boost fails exactly here: popular documents win, and cold-start
content disappears from the first page.

## Signals investigated

- View counts
- Use counts
- Helpful-vote counts
- Document creation timestamps
- Document update timestamps

Signal field names as supplied by Rusty: `sys_view_count`, `use_count`, `helpful_count`,
`sys_created_on`, `sys_updated_on`. These are field names only. No internal documentation,
proprietary code or customer data is reproduced anywhere in this corpus.

## Work described

- Designed popularity features and tested log-scaled view counts.
- Added document-age normalization and freshness decay.
- Experimented with popularity weights and maximum boost limits.
- Tested zero-view and low-view documents as separate populations rather than reporting a
  single aggregate.
- Compared baseline and boosted rankings, and investigated cold-start behaviour.
- Used controlled, synthetic popularity distributions to isolate ranking effects.

## What the paper adds

The included paper, `source.popularity-rrf-paper`, formalizes the approach as
popularity-aware Reciprocal Rank Fusion and reports six structured experiments with
Recall@K. Read the paper itself for its tables; this document does not restate its numbers.

Its results are not uniformly positive: at least one configuration improves recall for
non-zero-view documents while reducing it for zero-view documents. That trade-off is the
central finding to discuss, not a footnote.

## Evidence status

The résumé's "improved recall by 10%" line refers to a popularity-signals boosting epic.
That figure is not reproduced in the paper and no experiment artifact was supplied, so this
document is marked `needs_evidence`. Treat the paper's own tables as the verifiable
evidence, and treat the 10% figure as a claim requiring a supporting artifact.
