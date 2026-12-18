# Evaluation

Search Me has a repeatable offline evaluation for retrieval and generated answer quality.
The dataset is versioned independently of the code, the run is deterministic in the
default environment, and the metrics are saved as a baseline for regression comparison.

The current measured output is in:

- `reports/evaluation-v1.md` — reviewable report with metric tables, category slices,
  failure counts, sample failures, and recommendations.
- `reports/evaluation-v1.json` — complete per-question results.
- `evaluation/baselines/professional-experience.v1.json` — metric baseline.

These files are generated from an actual run. Do not hand-edit metric values.

## Dataset

`evaluation/datasets/professional-experience.v1.json` is dataset version `1.0.0`.
It contains 23 questions about the public professional corpus, with document-level
relevance grades:

- grade `2`: primary evidence
- grade `1`: supporting evidence

Every question has an expected behavior (`answer` or `abstain`), labeled documents, and a
rationale. Answerable questions also have a reference answer. The six required question
categories are:

- `simple_factual`
- `multi_hop`
- `multiple_projects`
- `insufficient_evidence`
- `coursework_vs_professional`
- `misleading_assumption`

The dataset validation rejects unknown categories, invalid grades, duplicate question
IDs, missing categories, empty labels, and answer questions without reference answers.
The runner also checks every labeled document ID against the public corpus that was
actually ingested, so a corpus rename cannot silently turn a label into a guaranteed miss.

## Retrieval metrics

Retrieval metrics operate on unique document IDs in rank order. A document appears at the
rank of its first retrieved chunk. This avoids rewarding multiple chunks from the same
document and matches the document-level labels.

- **Recall@K**: relevant documents found in the top K divided by all labeled relevant
  documents.
- **Precision@K**: relevant documents found in the top K divided by K. The denominator is
  always K, including when the run returns fewer than K documents.
- **MRR**: reciprocal rank of the first relevant document.
- **NDCG@K**: graded gain using grades 2 and 1, divided by the ideal ordering at K.
- **Hit rate@K**: 1 when at least one relevant document appears in the top K, otherwise 0.

The dataset evaluates K = 1, 3, 5, and 10. K = 5 is the primary cutoff used in the
summary and category slices.

## Generation metrics

The default run has no LLM key. Generation is a deterministic extractive baseline: it
selects at most one sentence from each of the two best context documents, cites each
sentence, and sends the result through the existing grounding path. These metrics measure
that path; they are not an LLM quality evaluation.

- **Answer relevance**: token F1 between the final answer and the labeled reference
  answer, after removing citation markers and the evidence note. It penalizes omissions
  and unrelated text but does not understand paraphrase.
- **Faithfulness**: mean lexical overlap between each kept answer sentence and its cited
  passages, after removing citation markers.
- **Citation correctness**: share of returned citations whose document is in the labeled
  evidence set.
- **Citation coverage**: cited sentences divided by sentences the extractive answerer
  selected.
- **Unsupported claim rate**: share of kept claims whose lexical support is below the
  dataset threshold (0.2 in version 1.0.0).
- **Appropriate abstention**: for questions whose expected behavior is `abstain`, 1 when
  the answer has `insufficient_evidence` status or explicit absence language, otherwise 0.
- **Answer rate on answerable**: share of answerable questions that returned an answered
  status. This is a guard against a system that abstains everywhere.

Answer relevance, faithfulness, citation correctness, citation coverage, and unsupported
claim rate are averaged over answerable questions. Appropriate abstention is averaged
over questions expected to abstain.

## Run and compare

Run from the repository root with the source tree on `PYTHONPATH`:

```bash
PYTHONPATH=src python3 scripts/evaluate.py
PYTHONPATH=src python3 scripts/evaluate.py --check-baseline
PYTHONPATH=src python3 scripts/evaluate.py --update-baseline
```

The installed entry point is equivalent:

```bash
searchme-eval --check-baseline
```

`--check-baseline` exits non-zero when any baseline metric differs beyond `1e-9` or when
a metric is missing. `--update-baseline` must be a deliberate change after reviewing the
report and understanding why a metric moved. The regression test
`tests/test_evaluation_regression.py` runs the full evaluation and performs the same
comparison, so ordinary test runs protect the baseline.

Focused tests:

```bash
PYTHONPATH=src python3 -m pytest -o addopts="" -q \
  tests/test_evaluation_metrics.py \
  tests/test_evaluation_dataset.py \
  tests/test_evaluation_regression.py
```

## Compared variants

1. **Dense**: `semantic` retrieval mode with the configured embedder.
2. **BM25**: `keyword` retrieval mode.
3. **Hybrid**: weighted reciprocal rank fusion of dense and BM25 candidates.
4. **Hybrid with reranking**: hybrid candidates plus the reranker in use.

In the checked-in baseline environment, the fourth variant is an offline lexical
overlap proxy (`offline-lexical-overlap-v1`), not a cross-encoder. Treat its result as a
harness check, not as production reranker performance.

## Limits

- **The FAISS store was not used.** The run uses the in-memory store.
- **No sentence-transformer model was used.** “Dense” uses the deterministic
  `hashing-256` embedder, so it is a pipeline baseline rather than semantic retrieval.
- **No cross-encoder was used.** The reranking variant is an explicitly labeled offline
  lexical proxy.
- **No LLM was called.** Answers are deterministic and extractive, not generated prose.
- **Faithfulness and unsupported claim rate are near-trivial for copied sentences.** A
  zero unsupported rate here does not predict LLM faithfulness. Rerun these metrics on
  real generated answers before making a generation-quality claim.
- **Citation metrics are document-level.** A citation can point at a labeled document and
  still support the sentence poorly; the metrics do not prove passage-level correctness.
- **Lexical metrics under-credit paraphrase.** Answer relevance and faithfulness are
  inspectable heuristics, not entailment or human judgment.
- **The dataset is small.** There are 23 questions and some categories have only three or
  four examples, so small metric differences are noisy.
- **The questions and labels are authored for this corpus.** They do not establish
  generalization to other candidates, corpora, or query distributions.
