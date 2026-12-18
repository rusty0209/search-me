# Retrieval and answer pipeline

This document describes the implemented retrieval-augmented generation path in
`src/searchme_kb/rag` and why each stage exists. The pipeline is deliberately split
into small objects so retrieval can be tested without generation and generation can be
tested without a vector store.

## Request flow

`POST /api/search` runs stages 1–6 (rewriting and reranking only when enabled).
`POST /api/ask` runs all stages:

1. query normalization
2. optional query rewriting
3. dense retrieval (local FAISS index)
4. sparse retrieval (BM25)
5. hybrid fusion (weighted RRF)
6. optional cross-encoder reranking
7. context selection and token budgeting
8. answer generation
9. citation validation and evidence sufficiency

```
query
  -> normalize
  -> [optional rewrite -> extra query variants]
  -> dense (FAISS) + sparse (BM25) per query variant
  -> weighted reciprocal rank fusion
  -> [optional cross-encoder rerank of the fused head]
  -> context selection under a token budget
  -> evidence sufficiency gate
       insufficient -> canned insufficient answer, no LLM call
       otherwise    -> LLM answer with chunk ids in the prompt
  -> citation guard (drop uncited / invalidly cited sentences)
  -> response with citations, passages, scores, metadata and model info
```

## 1. Query preprocessing and normalization

**Why:** queries arrive with smart quotes, non-breaking spaces, control characters and
collapsed or repeated whitespace. Normalizing once means BM25, the embedder, evidence
coverage and logs all see the same string. The normalized text is stored separately
from the original query so callers can see what was actually retrieved.

**Implementation:** `rag/text.py:normalize_query` applies NFKC, folds smart quotes,
removes control characters and collapses whitespace. It does not lowercase the stored
query because some embedding models are case sensitive. `content_tokens` lowercases for
BM25 and lexical comparisons, drops a small stopword list and single characters, and
splits identifiers such as `sys_view_count` into `sys`, `view`, `count`.

**Failure:** an empty query after normalization returns HTTP 400.

## 2. Optional query expansion or rewriting

**Why:** conversational or ambiguous queries can retrieve better after being turned
into standalone search queries. The original query always remains in the result set and
keeps full weight, so a bad rewrite cannot remove the original retrieval.

**Implementation:** `rag/llm.py:LLMQueryRewriter` asks the configured LLM for up to
`QUERY_REWRITE_MAX_QUERIES` standalone queries. Rewrites are additional ranked lists
with `QUERY_REWRITE_WEIGHT` (default 0.5). This stage is off by default
(`QUERY_REWRITE_ENABLED=false`).

**Failure:** rewriting is non-fatal. An LLM error is recorded as
`retrieval_metadata.errors[].stage = "rewrite"` and retrieval continues with the
original query. Rewrites are not trusted as facts; they only produce more candidates.

## 3. Dense vector retrieval with FAISS

**Why:** dense retrieval finds paraphrases and semantic neighbours that do not share
literal terms. It is the only stage that uses the embedding model.

**Implementation:** the retriever embeds each normalized query variant and calls the
repository, which asks the vector store for `DENSE_LIMIT` nearest chunks. The store filters
are built from the request metadata filter, so filtering happens server-side. The
in-memory store implements the same interface for tests.

**Failure:** a store error becomes HTTP 503 at the API boundary. There is no silent
fallback to an unfiltered search.

## 4. Sparse keyword retrieval with BM25

**Why:** embeddings smooth over identifiers, field names and rare exact terms. BM25
scores literal term occurrence with inverse document frequency and length
normalization, so `sys_view_count`, `q2q` or a model name remain retrievable when their
embedding neighbours are noisy.

**Implementation:** `rag/bm25.py` builds an index over chunk payload text. It is
rebuilt lazily from chunk payloads and invalidated after ingestion. Metadata filtering
is applied as a predicate, after scoring candidates. The index reports document, term
and average-length statistics in retrieval metadata.

**Failure:** no matching terms returns no sparse hits; dense results still flow. The
index is in-process, so it is sized for a personal corpus, not a large index.

## 5. Hybrid fusion with weighted RRF

**Why:** cosine similarity, BM25 and cross-encoder scores are not comparable numbers.
Adding them directly lets whichever stage has the largest scale dominate. Reciprocal
rank fusion combines ranks instead. Weights let an operator bias dense or sparse
retrieval without rescaling scores.

**Implementation:** `rag/fusion.py` implements weighted RRF. Each dense list, sparse
list and rewritten-query list contributes `weight / (RRF_K + rank)`. The fused chunk
keeps the best dense score and rank and the best sparse score and rank it saw, plus the
fused score. The final `score_type` is `fused_rrf` unless reranking replaced the score.

**Failure:** an empty list contributes nothing. If every list is empty the response has
no results and `/api/ask` returns the insufficient-evidence answer.

## 6. Cross-encoder reranking

**Why:** bi-encoders and BM25 score query and chunk separately or with bag-of-words
assumptions. A cross-encoder reads the query and chunk together and is better at
rejecting a topically similar but non-answering chunk. It is slower, so it only sees
the fused head (`RERANK_CANDIDATES`).

**Implementation:** `rag/rerank.py` defines a `Reranker` protocol,
`CrossEncoderReranker` (lazy `sentence-transformers` load) and `NoopReranker`. When
enabled, the reranker sets `rerank_score` on candidates and sorts them; the final
response exposes both `rerank_score` and `fused_score`. Reranking is off by default.

**Failure:** a missing model or reranker runtime error is recorded in
`retrieval_metadata.errors[].stage = "rerank"` and the fused ranking is kept. The
response does not claim a rerank score it did not compute.

## 7. Context selection and token budgeting

**Why:** retrieval returns candidates for ranking, not a prompt. A prompt has a hard
budget, and several chunks from one document can crowd out other evidence. This stage
bounds tokens, caps chunks per document and records what was dropped.

**Implementation:** `rag/context.py:select_context` takes chunks in ranked order,
enforces `CONTEXT_MAX_CHUNKS` and `CONTEXT_PER_DOC_LIMIT`, and adds chunks until
`CONTEXT_MAX_TOKENS`. Token counts use `TOKEN_ESTIMATE_CHARS_PER_TOKEN` and are labelled
as estimates. If the first chunk alone exceeds the budget it is truncated at a word
boundary and marked `truncated: true`; the untruncated text remains in
`retrieved_chunks[].original_text`.

**Failure:** if nothing fits or no candidates exist, the answer path stops at the
evidence gate. Dropped chunks are listed with a reason in
`retrieval_metadata.context_selection.dropped`.

## 8. LLM answer generation

**Why:** the answer should read as prose, not a list of chunks, while staying inside the
retrieved evidence. The prompt supplies chunk IDs, titles, sections, evidence grades and
claim statuses, and requires a `[chunk:<chunk_id>]` marker on every factual sentence.

**Implementation:** `rag/llm.py:OpenAICompatibleClient` posts to an OpenAI-compatible
`/chat/completions` endpoint with the API key read from server settings. The system
prompt forbids outside knowledge, requires citation markers and requires the exact
token `INSUFFICIENT_EVIDENCE` when the context is insufficient.

**Failure:** if the model is not configured or the call fails, `/api/ask` returns HTTP
503. The API never returns an ungrounded answer as a fallback.

## 9. Citation generation and grounding policy

**Why:** a citation marker is only useful if it points at a passage that was actually
retrieved, and an uncited sentence should not be shown as fact. The guard is a
withholding policy, not a proof of correctness.

**Implementation:** `rag/grounding.py:ground_answer` splits generated text into
sentences. A sentence is kept only when it contains at least one marker naming a chunk
in the selected context. Invalid markers are removed; sentences with only invalid
markers are dropped. Each kept sentence records its cited chunk IDs and a lexical
overlap score. `MIN_CITATION_OVERLAP` above zero additionally drops sentences whose
content terms barely overlap their cited passages.

`citations` is built from the chunks that kept sentences actually cite:
chunk ID, document ID, title, section path and heading, source path, source URL(s),
locator, character offsets, version, evidence grade, claim status and the passage text
that was in the prompt. If any cited document has claim status `user_provided` or
`needs_evidence`, the answer gets an evidence note and the citation carries the status.

If no sentence survives, `status` is `withheld_unverified`, the answer is a fixed
withholding message and `citations` is empty. If retrieval evidence is too weak, or the
model reports `INSUFFICIENT_EVIDENCE`, `status` is `insufficient_evidence` and the
answer is: "The knowledge base does not contain enough information to answer this
question." The response includes `evidence_sufficiency` either way.

**Limit:** grounding does not check entailment. A sentence can cite a retrieved passage
and still misread it. The citation makes that auditable; it does not make it impossible.

## Evidence sufficiency

`rag/grounding.py:assess_evidence` computes the share of unique query content terms
present in the selected context.

| Level | Condition | Answer behaviour |
| --- | --- | --- |
| `insufficient` | no context, no query terms, or coverage < `MIN_TERM_COVERAGE` | no LLM call; fixed insufficient answer |
| `partial` | coverage < `PARTIAL_TERM_COVERAGE` | LLM may answer; level is returned |
| `sufficient` | coverage ≥ `PARTIAL_TERM_COVERAGE` | LLM may answer; level is returned |

This is a conservative lexical signal. It can under-answer a paraphrase that shares no
terms with the corpus, which is preferred to answering from unsupported text. The
thresholds are configurable and the metrics include query terms, matched terms, missing
terms and the coverage score.

## Metadata filters

`RetrievalFilters` supports `doc_types`, `evidence_grades`, `claim_statuses`, `doc_ids`,
`technologies`, `tags` and `visibilities`. Values within a field are OR; fields are AND.
Filters are applied in the vector store and again again in the repository and BM25 predicate.
Private documents are forced to `visibilities: ["public"]` unless
`ALLOW_PRIVATE_DOCUMENTS=true`. `/api/sources`, `/api/projects` and project detail only
expose public documents.

## API response fields

`POST /api/search`:

- `query`
- `results[]` — chunk/document IDs, title, section heading, source path and URL, text,
  rank, final score, `score_type`, fused/dense/sparse/rerank scores, dense/sparse ranks
- `retrieval_metadata` — normalized query, rewrites, effective filters, parameters,
  stage counts and timings, fusion method, BM25 statistics, model names, errors

`POST /api/ask` adds:

- `status` — `answered`, `insufficient_evidence` or `withheld_unverified`
- `answer` — grounded answer text with citation markers
- `citations[]` — citations with source passage and provenance
- `retrieved_chunks[]` — context entries with `text`, `original_text`, truncation flag,
  token estimate and scores
- `evidence_sufficiency` — level, sufficient flag, score, reasons, metrics
- `model` — answer provider/model actually used, configured model, embedding model,
  reranker and rewrite models, usage
- `grounding` — policy, kept/dropped sentence counts, drop reasons, invalid marker count,
  per-sentence claim checks, evidence note and limitations

## Configuration reference

| Variable | Default | Effect |
| --- | --- | --- |
| `RETRIEVAL_TOP_K` | 8 | default results/context candidates requested |
| `DENSE_LIMIT` | 30 | dense candidates per query variant |
| `SPARSE_LIMIT` | 30 | BM25 candidates per query variant |
| `RRF_K` | 60 | RRF damping constant |
| `DENSE_WEIGHT` | 1.0 | dense list weight in fusion |
| `SPARSE_WEIGHT` | 1.0 | sparse list weight in fusion |
| `QUERY_REWRITE_ENABLED` | false | enable LLM query rewriting |
| `QUERY_REWRITE_WEIGHT` | 0.5 | weight of rewrite lists |
| `QUERY_REWRITE_MAX_QUERIES` | 2 | rewrites per request |
| `RERANK_ENABLED` | false | enable cross-encoder reranking |
| `RERANK_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | reranker model |
| `RERANK_CANDIDATES` | 30 | fused candidates sent to the reranker |
| `CONTEXT_MAX_TOKENS` | 3000 | approximate prompt context budget |
| `CONTEXT_MAX_CHUNKS` | 6 | maximum context chunks |
| `CONTEXT_PER_DOC_LIMIT` | 3 | maximum chunks per document |
| `TOKEN_ESTIMATE_CHARS_PER_TOKEN` | 4 | token estimate divisor |
| `MIN_TERM_COVERAGE` | 0.2 | insufficient-evidence floor |
| `PARTIAL_TERM_COVERAGE` | 0.6 | sufficient/partial boundary |
| `MIN_CITATION_OVERLAP` | 0.0 | optional lexical support floor |
| `ALLOW_PRIVATE_DOCUMENTS` | false | allow private docs in retrieval filters |
| `LLM_PROVIDER` | `openai-compatible` | `none` disables answer calls |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible base URL |
| `LLM_MODEL` | `gpt-4o-mini` | answer model |
| `LLM_API_KEY` | empty | server-side key, never returned by the API |
| `INGEST_TOKEN` | empty | when set, required as `X-Ingest-Token` on ingest |
| `KNOWLEDGE_DIR` | `knowledge` | directory used by `/api/ingest` |

## Source URLs

Source URLs are preserved from `attribution.urls` in document frontmatter into chunk
payloads, search results, source listings and citations. The current knowledge corpus
declares no `attribution.urls`, so `source_url` is `null` today; adding a URL to a
document and re-indexing populates the field without a code change.

## Tests

- `tests/test_rag_text_bm25.py` — normalization, tokenization, coverage, BM25 ranking,
  metadata predicate
- `tests/test_rag_fusion_context.py` — weighted RRF, signal scores, token budget,
  per-document cap, truncation
- `tests/test_rag_retriever.py` — hybrid retrieval, forced public filters, rewrite
  failure fallback, rerank ordering, metadata filters
- `tests/test_rag_grounding.py` — citation validation, withholding, weak overlap,
  evidence thresholds, insufficient marker
- `tests/test_api.py` — integration: ingestion into a store, search filters, ask
  response contract, insufficient evidence, withheld uncited content, unavailable model,
  ingest token, sources/projects/health
