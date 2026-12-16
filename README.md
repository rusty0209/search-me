# Search Me — knowledge base, hybrid retrieval and grounded answers

Search Me is an evidence-first personal engineering knowledge base. It ingests typed
Markdown/TXT/JSON/PDF documents, indexes chunk vectors in Qdrant, and answers questions
through a hybrid retrieval and citation-checked generation pipeline.

The ingestion engine, retrieval pipeline, investigation agent and HTTP API are
implemented here. A minimal no-build trace console is served at `/agent`. The primary
multi-page frontend lives in [`frontend/`](frontend/) and can be deployed to GitHub Pages.

## Deployment at a glance

| Component | Where | Notes |
| --- | --- | --- |
| Frontend | GitHub Pages, `https://rusty0209.github.io/search-me/` | Built by `.github/workflows/pages.yml` |
| API | Render web service from [`render.yaml`](render.yaml) | Health check at `/healthz` |
| Vectors | Qdrant Cloud | Persistent; required in production |
| Relational DB | Not used | The ingest ledger is rebuildable state, see [ARCHITECTURE.md](ARCHITECTURE.md) |

Start with [DEPLOYMENT.md](DEPLOYMENT.md) for the step-by-step runbook and the list of manual
steps, [ARCHITECTURE.md](ARCHITECTURE.md) for design decisions, and
[CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow. Environment variables are
documented in [`.env.example`](.env.example) and in DEPLOYMENT.md. After any deployment, run
`python scripts/deploy_check.py --api <API_URL> --frontend <SITE_URL>`.

## What is implemented

### Knowledge base and ingestion

- Corpus of Markdown knowledge documents with typed metadata, unique document IDs,
  provenance, evidence grades and claim status (see `docs/content-guide.md`).
- Loaders for Markdown, TXT, JSON and PDF, with optional sidecar metadata for
  non-Markdown files (`<filename>.meta.json`).
- Text normalization and heading-aware chunking with exact character offsets.
- Pluggable embeddings: deterministic offline hashing embedder for tests, and
  `sentence-transformers` for real use.
- Vector store interface with a Qdrant adapter and an in-memory fake used by tests.
- Incremental ingestion: unchanged documents are skipped, changed documents are
  re-indexed, removals are pruned, exact duplicates are detected and not indexed.
- SQLite ledger recording the indexed state of every document and each run.
- CLI: `validate`, `ingest`, `reindex`, `status`.

### Retrieval and answer generation

- Query normalization and token extraction.
- Dense retrieval through Qdrant and sparse retrieval through an in-process BM25 index.
- Weighted reciprocal rank fusion of dense, sparse and optional rewrite result lists.
- Optional LLM query rewriting, with non-fatal fallback to the original query.
- Pluggable answer model (`LLM_PROVIDER`): `ollama` for local inference with no API key, or
  `openai_compatible` for hosted and self-hosted endpoints. See "Local LLM with Ollama" below.
- Optional cross-encoder reranking of the fused candidate head.
- Context selection with an approximate token budget, per-document cap and truncation.
- OpenAI-compatible chat-completions client; credentials stay server-side.
- Grounding guard: only sentences that cite a retrieved chunk are returned. Uncited,
  invalidly cited or (optionally) weakly overlapping sentences are withheld.
- Explicit insufficient-evidence answer when retrieval evidence is too weak or the
  answer model reports that the context is insufficient.
- Every answer response includes citations (empty when an answer is withheld or
  insufficient), the retrieved passages, retrieval metadata, an evidence-sufficiency
  assessment and model information.

### Investigation agent

- Plans evidence-oriented subquestions for complex questions about documented experience.
- Retrieves per subquestion, rejects weak matches, checks claim status and evidence grade,
  and separates verified excerpts from reported claims and labelled interpretations.
- Flags possible contradictions without resolving them.
- Returns strengths, limitations, evidence gaps and a complete research trace.

The stage-by-stage design and the reason each stage exists are in
[`docs/retrieval-pipeline.md`](docs/retrieval-pipeline.md). The agent workflow and trace
contract are in [`docs/agent-workflow.md`](docs/agent-workflow.md).

### Transcript console

`GET /agent` serves a no-build page that calls the investigation endpoint and renders the
answer, questions, retrieval results, selected and rejected evidence, cross-checks and
remaining uncertainties.

## HTTP API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/search` | Hybrid retrieval only; ranked chunks with scores |
| POST | `/api/ask` | Retrieve, ground, generate an answer with citations |
| POST | `/api/agent/investigate` | Run the investigation workflow and return its trace |
| POST | `/api/ingest` | Re-run ingestion against the configured knowledge directory |
| GET | `/agent` | No-build research trace console |
| GET | `/api/sources` | Public indexed documents and section inventory |
| GET | `/api/projects` | Public documents with `doc_type: project` |
| GET | `/api/projects/{project_id}` | One project document plus its chunks |
| GET | `/health` | Store, embedding, retrieval and model configuration status |

`/api/ask` returns `answer`, `citations`, `retrieved_chunks`, `retrieval_metadata`,
`evidence_sufficiency`, `model`, plus `status` and `grounding`. `/api/ingest` requires
`X-Ingest-Token` when `INGEST_TOKEN` is set.

Browser origins allowed to call the API are configured with `CORS_ORIGINS` (comma-separated),
for example `CORS_ORIGINS=http://localhost:8080,https://rusty0209.github.io`. CORS is only
enabled when at least one origin is configured.

`/api/agent/investigate` returns `answer`, `citations`, `confirmed_facts`,
`reported_claims`, `interpretations`, `assessment`, `evidence`, `trace` and `model`.
See [`docs/agent-workflow.md`](docs/agent-workflow.md) for the status and trace fields.

## Local LLM with Ollama

Search, projects and sources never call an LLM. `/api/ask` and the agent's optional model
summary do, through a provider abstraction (`src/searchme_kb/rag/llm.py`).

```bash
ollama serve &              # if it is not already running
ollama pull qwen2.5:7b
export LLM_PROVIDER=ollama OLLAMA_BASE_URL=http://localhost:11434 OLLAMA_MODEL=qwen2.5:7b
uvicorn searchme_kb.api.app:app --port 8000
curl localhost:8000/api/llm/status   # provider, model, reachable, model_available
```

To use the Pages frontend against this local backend, serve it and allow its origin:

```bash
CORS_ORIGINS=http://localhost:8080 PYTHONPATH=src uvicorn searchme_kb.api.app:app --port 8000 --reload
python3 -m http.server 8080 --directory frontend    # then open http://localhost:8080/ask.html
```

On `localhost` the frontend calls `http://localhost:8000`. On any other host it uses only
`apiBaseUrl` from `frontend/assets/config.js` (written at deploy time from the
`SEARCH_ME_API_URL` repository variable) and sends no request if that is empty.

No `LLM_API_KEY` is needed. For hosted or self-hosted OpenAI-compatible servers set
`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_MODEL` and optionally `LLM_API_KEY`.
`POST /api/agent/investigate` accepts `"synthesize": true` to add a citation-checked
`model_synthesis` next to the deterministic result. If the model is down, `/api/ask` returns
503 with a message such as "Ollama is not reachable ... run `ollama pull qwen2.5:7b`", the
agent reports `model_synthesis.status = "unavailable"`, and the Ask page shows the error
instead of demo content. `/api/search` is unaffected. Automated tests use a stub Ollama
server, so no model is needed to run them; they do not show how a real model answers.

## Frontend

The frontend is a static multi-page site under `frontend/`. It connects Search and Ask to
this API, keeps project pages crawlable, and falls back to a clearly labeled local corpus
demo when the API is unreachable. Generated files come only from public knowledge records.

```bash
python3 scripts/build_frontend.py
python3 -m http.server 8080 --directory frontend
```

Set `SITE_URL` when generating for a different deployment path and configure `CORS_ORIGINS`
on the API. `.github/workflows/pages.yml` builds and deploys the frontend to GitHub Pages.
Frontend setup and demo behavior are documented in [`frontend/README.md`](frontend/README.md).

## MCP server

`searchme_kb.mcp` exposes the knowledge base to MCP-compatible clients over stdio using the
official Python MCP SDK. It is separate from the frontend and HTTP API, and reuses the same
retrieval service and deterministic investigation agent.

Tools: `search_candidate_knowledge`, `get_project_details`, `get_evidence`,
`investigate_candidate`, `list_projects`, `get_professional_profile`. Every tool forces
the public visibility boundary; private documents and credentials are not returned.

```bash
pip install -e ".[mcp,qdrant,embeddings]"
searchme-mcp
```

Client configuration, architecture, privacy behavior, error handling, and example calls
are in [`docs/mcp-server.md`](docs/mcp-server.md).

## Install

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,api]"
# for real indexing and reranking:
pip install -e ".[qdrant,embeddings]"
# for the MCP server:
pip install -e ".[mcp,qdrant,embeddings]"
```

Copy `.env.example` to `.env` and fill only what you need. Never put `LLM_API_KEY`,
`QDRANT_API_KEY` or `INGEST_TOKEN` in frontend code.

## Commands

```bash
# validate the corpus without touching any store
PYTHONPATH=src python3 -m searchme_kb --knowledge knowledge --json validate

# index into Qdrant (requires QDRANT_URL)
PYTHONPATH=src python3 -m searchme_kb ingest --knowledge knowledge --prune

# preview what would change
PYTHONPATH=src python3 -m searchme_kb ingest --knowledge knowledge --dry-run

# drop all vectors and re-index from scratch
PYTHONPATH=src python3 -m searchme_kb reindex --knowledge knowledge

# ledger and store counts
PYTHONPATH=src python3 -m searchme_kb status

# API
PYTHONPATH=src uvicorn searchme_kb.api.app:app --host 127.0.0.1 --port 8000

# tests (unit + API integration)
python3 -m pytest
```

CLI global options: `--knowledge`, `--ledger PATH`, `--json`; ingest subcommands add
`--collection`, `--store {qdrant,memory}`, `--dry-run`, `--prune`, `--public-only`.
`--strict` exits non-zero when any document fails to load or validate. Exit codes:
`0` success, `1` at least one document failed, `2` configuration error.

Example requests:

```bash
curl -s localhost:8000/api/search \
  -H 'content-type: application/json' \
  -d '{"query":"query rewrite evaluation","top_k":5,"filters":{"doc_types":["evaluation"]}}'

curl -s localhost:8000/api/ask \
  -H 'content-type: application/json' \
  -d '{"query":"How was query rewrite evaluated?"}'

curl -s localhost:8000/api/agent/investigate \
  -H 'content-type: application/json' \
  -d '{"query":"What technical gaps should an interviewer investigate?"}'

curl -s -X POST localhost:8000/api/ingest \
  -H 'content-type: application/json' -H "X-Ingest-Token: $INGEST_TOKEN" \
  -d '{"prune":false}'
```

## Semantic retrieval

Retrieval combines BM25 (lexical) and dense vectors from a local Sentence Transformers model
(default `all-MiniLM-L6-v2`, 384 dimensions) with weighted reciprocal rank fusion. A cross-encoder
reranker is optional (`RERANK_ENABLED`). If the embedder or index is unusable, search falls back to
BM25 and reports `retrieval_strategy: lexical_fallback` and the reason. No embedding API key is
needed; the model is downloaded once from the public Hugging Face Hub.

- Set the model with `EMBEDDING_PROVIDER=sentence-transformers` and `EMBEDDING_MODEL` (any
  Sentence Transformers model name or short alias). Dimensions are detected automatically.
- The collection records its vector dimension, and each chunk records its `embedding_model`.
  On a mismatch, ingestion and dense search refuse to continue, `/health` reports
  `embedding.reindex_required: true`, and search uses BM25 until you reindex:
  `python -m searchme_kb reindex --reset` or `POST /api/ingest {"reset": true}`. Set
  `AUTO_REINDEX_ON_MISMATCH=true` to rebuild at startup (safe because the index is derived from Git).
- Benchmark against the lexical-only baseline: [docs/embedding-benchmark.md](docs/embedding-benchmark.md).

## Retrieval configuration

All parameters are environment variables, documented with defaults in
`docs/retrieval-pipeline.md` and `.env.example`. The most important:

- `DENSE_LIMIT`, `SPARSE_LIMIT` — candidates per retriever per query.
- `DENSE_WEIGHT`, `SPARSE_WEIGHT`, `RRF_K` — fusion behaviour.
- `QUERY_REWRITE_ENABLED`, `QUERY_REWRITE_WEIGHT` — optional rewrite lists.
- `RERANK_ENABLED`, `RERANK_MODEL`, `RERANK_CANDIDATES` — optional cross-encoder.
- `CONTEXT_MAX_TOKENS`, `CONTEXT_MAX_CHUNKS`, `CONTEXT_PER_DOC_LIMIT` — prompt budget.
- `MIN_TERM_COVERAGE`, `PARTIAL_TERM_COVERAGE` — sufficiency thresholds.
- `MIN_CITATION_OVERLAP` — optional lexical support floor for cited sentences.
- `ALLOW_PRIVATE_DOCUMENTS` — private documents are excluded by default.

## Evaluation

A versioned offline evaluation measures retrieval and answer quality across dense, BM25,
hybrid, and hybrid-plus-reranking variants. It uses a 23-question dataset covering simple
facts, multi-hop questions, multiple projects, insufficient evidence, coursework versus
professional work, and misleading assumptions.

```bash
PYTHONPATH=src python3 scripts/evaluate.py
PYTHONPATH=src python3 scripts/evaluate.py --check-baseline
```

The measured report is `reports/evaluation-v1.md`, the full results are
`reports/evaluation-v1.json`, and the regression baseline is
`evaluation/baselines/professional-experience.v1.json`. Dataset version, metric
definitions, baseline workflow, and limits are documented in `docs/evaluation.md`.

The baseline environment has no Qdrant, sentence-transformer model, cross-encoder, or LLM
key. It uses the in-memory store, `hashing-256` embeddings, an offline lexical reranking
proxy, and a deterministic extractive answerer. The report measures that configuration,
not a production semantic or LLM system.

## Layout

```
src/searchme_kb/
  loaders/        markdown, text, json, pdf, sidecar metadata
  frontmatter.py  frontmatter parsing and metadata validation
  normalize.py    text cleaning
  chunking.py     heading-aware and plain chunkers
  embeddings.py   hashing + sentence-transformers providers
  store.py        VectorStore protocol, in-memory and Qdrant adapters, search
  ledger.py       SQLite state for incremental ingestion
  pipeline.py     discovery, dedupe, diffing, indexing, pruning
  cli.py          validate / ingest / reindex / status
  rag/            query text, BM25, fusion, rerank, context, LLM, grounding, service
  agent/          question planning, evidence analysis, investigation service
  api/            FastAPI request models, app factory, trace console, ASGI entry point
  evaluation/     dataset models, metrics, runner, report, baseline comparison
knowledge/        the corpus (see docs/content-guide.md)
evaluation/       versioned datasets and metric baselines
reports/          generated evaluation reports
scripts/          evaluation, frontend build, deployment check
docs/             content guide, provenance, retrieval pipeline, evaluation
tests/            ingestion, retrieval, agent, MCP and evaluation tests
```

## Design notes and limits

- **Dedupe is exact, by normalized text.** Near duplicates are not detected.
- **Change detection uses a fingerprint over text and payload metadata.** The payload
  schema version is part of the fingerprint, so a payload contract change re-indexes
  existing vectors instead of serving stale fields.
- **Chunk text is a slice of normalized text.** `chunk.text == unit_text[char_start:char_end]`
  is a tested invariant.
- **BM25 is in-process and rebuilt from chunk payloads.** That keeps the knowledge base
  single-sourced but costs a payload scan per process and after ingestion. It is sized
  for a personal corpus, not a large multi-tenant index.
- **Qdrant is covered by an optional integration test only.** The default suite uses
  the in-memory store; set `QDRANT_URL` to exercise the real adapter.
- **Hashing is not semantic.** `EMBEDDING_PROVIDER=hashing` exists for tests and offline
  dry runs. Production refuses it unless `ALLOW_HASHING_EMBEDDINGS=true`. Real retrieval uses
  `sentence-transformers` with `all-MiniLM-L6-v2`, which truncates input at 256 word pieces.
- **Reranking is disabled by default.** Enabling it downloads a cross-encoder model; a
  load failure is reported in `retrieval_metadata.errors` and fusion results are kept.
- **Token counts are estimates**, based on characters per token, not a model tokenizer.
- **Grounding is not entailment verification.** It verifies that cited chunk IDs were in
  the context and can measure lexical overlap. A cited sentence can still misread its
  source; citations make that auditable rather than impossible.
- **The agent answer is extractive.** It quotes selected passages and labels inferences;
  it does not use an LLM to write candidate assessments. Technology tags are never used
  as evidence of applied experience.
- **The agent planner is rule-based.** It is deterministic and testable, but can miss a
  useful research angle outside its templates.
- **No end-user authentication.** Only the ingest endpoint has an optional shared token.
  Deploy behind an authenticated proxy if the knowledge base contains private material.
