# Investigation agent

`POST /api/agent/investigate` runs an evidence-first research workflow over the same
hybrid retrieval pipeline as `/api/search`. It is designed for questions about Rusty's
documented experience, not for open-domain research.

A minimal no-build trace console is served at `GET /agent`. It calls the investigate
endpoint and renders the answer, subquestions, retrieval rounds, selected and rejected
evidence, cross-checks, conflicts and remaining uncertainties.

## Workflow

```
interpret question
  -> plan research subquestions
  -> retrieve evidence for each subquestion
  -> select or reject passages using specific query-term overlap
  -> cross-check claim status and scope
  -> detect possible contradictions
  -> identify missing and weak evidence
  -> synthesize an extractive answer with citations
  -> return assessment and trace
```

### 1. Interpret the question

`agent/plan.py:interpret_question` records the original and normalized question, detected
intents, and the assumptions applied. Intents cover candidate fit, LLM applications,
retrieval and ranking, end-to-end engineering, and evidence gaps. Unknown questions get
one direct subquestion rather than a generic candidate pitch.

### 2. Plan subquestions

Each intent maps to a small set of evidence-oriented subquestions. Every subquestion has
a human-readable question, a retrieval query, a rationale and a focus. The visitor's own
question is always the first subquestion. `max_subquestions` caps the plan.

This is a fixed, inspectable plan rather than an LLM-generated decomposition. It makes
the same question produce the same research path and keeps the endpoint testable without
an external model.

### 3. Retrieve and select evidence

Each subquestion calls the existing hybrid retriever. A result is selected only when
specific question terms cover at least `0.2` of the passage's content vocabulary and at
least one specific term matches. Candidate names and request scaffolding (`Rusty`,
`candidate`, `evidence`, `strong`, and similar) do not count as specific terms.

This rule is intentionally conservative. A question about a subject absent from the
corpus can still receive dense-vector neighbours; those neighbours are rejected rather
than used as support.

Technology and reference documents are not evidence of applied experience. A technology
inventory is admitted only for a subquestion focused on gaps and only when its passage
contains an explicit gap cue. This prevents a tool name in a list from becoming an
expertise claim.

### 4. Cross-check claims and scope

Every factual line in the answer is a verbatim excerpt from a selected passage. The
response separates:

- `confirmed_facts` — excerpts from documents whose claim status is `verified`;
- `reported_claims` — excerpts from `user_provided` documents, explicitly not
  independently verified;
- `interpretations` — labelled synthesis statements that are not source claims.

`needs_evidence` passages are never promoted to confirmed or reported facts. They appear
in evidence gaps and scope limitations instead.

Cross-check records state whether each excerpt matches its cited passage, whether the
document is independently verified, and which scope warnings apply. This is provenance
and lexical checking, not entailment verification.

### 5. Detect conflicts

`agent/analysis.py:detect_conflicts` compares sentences from different documents. A
potential conflict requires two shared content terms, opposing negation and an
affirmative action in both sentences. Requiring the action avoids treating two statements
of absence as a contradiction.

Conflicts are never resolved automatically. They set the overall status to `partial` and
are returned under `trace.conflicts` and `trace.remaining_uncertainties`.

### 6. Synthesize the answer

The answer is extractive. It quotes selected passages and appends a citation marker
`[chunk:<chunk_id>]`. It does not generate metrics, responsibilities, ownership or
production claims. The fixed interpretation text only states what the selected evidence
does and does not establish.

Status values:

| Status | Meaning |
| --- | --- |
| `answered` | At least one relevant passage was selected; conflicts are absent |
| `partial` | Evidence exists but has conflicts or only `needs_evidence` support |
| `insufficient_evidence` | No retrieved passage met the selection rule |

An insufficient report includes: "The knowledge base does not contain enough information
to answer this question." It does not infer that an undocumented experience is false.

## Response shape

The response includes:

- `status`, `question`, `answer`
- `interpretation` — intents and assumptions
- `confirmed_facts`, `reported_claims`, `interpretations`
- `citations` — selected source passages used in factual lines, conflicts or assessment
- `assessment.strengths`, `assessment.limitations`, `assessment.evidence_gaps`
- `evidence.selected`, `evidence.rejected`
- `trace.questions_investigated`, `trace.retrieval_rounds`
- `trace.evidence_selected`, `trace.evidence_rejected`
- `trace.cross_checks`, `trace.conflicts`, `trace.remaining_uncertainties`
- `model` — synthesis and retrieval model information
- `counts` — subquestion, retrieval, evidence and conflict totals

Each selected or rejected evidence item preserves document ID, chunk ID, title, section,
source path, source URL, claim status, evidence grade, rank score and the original chunk
text.

## Request

```json
{
  "query": "What technical gaps should an interviewer investigate?",
  "filters": {"doc_types": ["project"]},
  "top_k_per_question": 4,
  "max_subquestions": 6
}
```

Metadata filters use the same fields as `/api/search`. Private documents remain excluded
unless the server enables private retrieval.

## Why not LangGraph

This workflow is a single deterministic pass with one conditional evidence gate. It has
no tool-selection loop, no cyclic graph and no multi-agent handoff. LangGraph would add a
runtime dependency without improving state visibility, because the full state is already
returned in `trace`. If later iterations add retry loops, parallel subgraphs or
human-in-the-loop branching, a graph runtime becomes a better fit.

## Limits

- The planner is rule-based and can miss a useful angle not covered by its templates.
- Selection uses term overlap and can reject a relevant paraphrase with no shared terms.
- Conflict detection finds negation patterns only; it does not resolve them.
- Cross-checks do not verify truth, entailment or personal ownership.
- The answer is extractive, so it is cautious and less fluent than free-form generation.
- Absence from the corpus is not evidence that an experience did not occur.
