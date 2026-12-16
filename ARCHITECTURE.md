# Architecture

## System overview

```
Browser ──► GitHub Pages (static frontend, no secrets)
   │
   │  HTTPS, CORS-restricted to the Pages origin
   ▼
Render web service (FastAPI, uvicorn)
   │  request guard: request ID, size limit, rate limit, security headers
   │  RAG service: hybrid retrieval, grounding, optional LLM
   ├──► Qdrant Cloud (persistent vectors and payloads)
   ├──► SQLite ledger in /tmp (ephemeral, rebuildable)
   └──► optional LLM provider: Ollama (local, no key) or OpenAI-compatible (server-side key)
```

The knowledge corpus lives in `knowledge/` in Git, which is the source of truth. Qdrant is a
derived index of that corpus.

## Components

- Frontend (`frontend/`): static pages generated from public knowledge records. It talks to the
  API using `apiBaseUrl` from `assets/config.js`, which the Pages workflow writes at build time
  from the public repository variable `SEARCH_ME_API_URL`. If the API is unreachable it falls
  back to a clearly labeled local demo corpus.
- API (`src/searchme_kb/api/`): FastAPI app built by `create_app`. Endpoints: `/healthz`
  (liveness), `/health` (readiness), `/api/search`, `/api/ask`, `/api/agent/investigate`,
  `/api/projects`, `/api/sources`, `/api/ingest` (token), `/api/metrics` (token).
- Request guard (`api/protection.py`): pure ASGI middleware that assigns a request ID, rejects
  oversized bodies with 413 (including streamed bodies), applies a sliding-window rate limit
  (stricter for the three expensive POST routes), returns a generic JSON 500, and adds
  security headers. It sits inside the CORS middleware so error responses still carry CORS
  headers and the browser can read them.
- Observability (`api/observability.py`): structured JSON logs (one line per request with
  request ID, method, route label, status and duration) and in-process counters at
  `/api/metrics`. Logs never contain queries, request bodies, headers or secrets.
- Retrieval and ingestion: see [docs/retrieval-pipeline.md](docs/retrieval-pipeline.md) and
  [docs/content-guide.md](docs/content-guide.md).

## Decisions

### Semantic embeddings with lexical fallback
Dense retrieval uses a configurable local Sentence Transformers model (default all-MiniLM-L6-v2) and
is fused with BM25 by reciprocal rank fusion; a cross-encoder rerank is optional. BM25 remains the
fallback when the embedder is unavailable or the index was built with a different model or dimension.
The collection dimension and per-chunk model name are checked on every ingest and in `/health`;
a mismatch requires `reindex --reset`. On Render the model needs about 560 MB of memory in a local
measurement, so the blueprint uses the Standard plan.

### Persistent vector storage
Production requires `QDRANT_URL` and the app refuses to start without it, so a misconfigured
deploy cannot silently serve from an in-memory store. Point IDs are deterministic UUIDv5 values
derived from chunk IDs, so re-indexing is idempotent.

### Startup sync instead of a database-backed ledger
Render Free instances have an ephemeral filesystem and spin down when idle. The ingest ledger
(SQLite) therefore starts empty on every cold start. Rather than add PostgreSQL to persist it,
the startup sync runs the pipeline in authoritative mode: each public document is replaced in
Qdrant, and any document in Qdrant that is not in the checked-out corpus (including private or
removed ones) is deleted. This keeps Qdrant equal to the deployed commit without trusting the
ledger. The sync runs in a background thread so the port opens immediately; during it, the
previously synced vectors keep serving, with a brief window while each document is replaced.

### PostgreSQL
Not required, so none is provisioned. Nothing in the application needs durable relational
state: the corpus is in Git, vectors are in Qdrant, and the ledger is rebuildable. Revisit this
if you add user accounts, saved searches, feedback storage or audit logs.

### Embeddings
Production defaults to the deterministic hashing embedder (256 dimensions) because the Free
plan has 512 MB of memory, too little for sentence-transformers. Hashing vectors are lexical,
not semantic, so retrieval quality relies mostly on the BM25 half of the hybrid search. The
Qdrant collection dimension must match `EMBEDDING_DIM`; changing the embedder needs a reindex.

### Public API protections
- Fail-closed production validation (`Settings.production_problems`): https bare CORS origins,
  no wildcard, Qdrant configured, private documents disabled, ingest token of at least 24 chars.
  Problem messages name the variable but never print values.
- Public routes only see documents with public visibility.
- Strict request models (`extra="forbid"`, bounded lengths and list sizes), rejecting control
  characters, and a 422 envelope that does not echo the input.
- Error envelope: `{"detail": ..., "error": {"code", "message", "request_id"}}`.
- Docs (`/docs`, `/redoc`, OpenAPI) are off in production.
- `/api/ingest` and `/api/metrics` need secret tokens compared in constant time.

## Known limits

- Rate limiting is per process, in memory, keyed by client IP. With more than one instance the
  effective limit multiplies, and a restart resets counters. Use a shared store or an edge
  service (for example Cloudflare) if you scale out or face real abuse.
- Client IP uses the right-most `X-Forwarded-For` entry, only when `TRUST_PROXY_HEADERS=true`.
  Enable it only behind a proxy you trust, such as Render.
- Metrics are per process and reset on restart.
- Free plan cold starts take about a minute, during which the frontend may show its demo
  corpus fallback.
- Search, project and source endpoints need no LLM and keep working when the LLM is down. Answer generation (`/api/ask`) and the agent's optional summary (`synthesize: true`) use the `LLMClient` abstraction in `rag/llm.py` (`ollama` or `openai_compatible`). When the provider is unreachable, `/api/ask` returns 503 with an actionable message, and the agent still returns its deterministic investigation with `model_synthesis.status = "unavailable"`; neither substitutes generated text. The agent's default synthesis is deterministic and extractive. A model summary is opt-in, citation-checked, and withheld if its citations do not match the selected evidence.
