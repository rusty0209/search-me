# Search Me

An evidence-first knowledge base about my professional experience. Visitors ask a question and get a cited answer drawn only from documented, graded evidence. When the evidence is thin, the app says so instead of guessing.

- Frontend: static site on GitHub Pages, `https://rusty0209.github.io/search-me/`
- Backend: FastAPI (`/api/ask`, `/api/search`, `/api/agent/investigate`), deployed from [`render.yaml`](render.yaml)
- Vectors: Qdrant Cloud in production, an in-memory store for development and tests

Status: the frontend is live. The backend is not deployed yet, so the live site shows a labeled local demo until you complete [DEPLOYMENT.md](DEPLOYMENT.md).

## How it works

1. **Ingest.** Typed Markdown, TXT, JSON and PDF documents are validated, chunked by heading and indexed. Unchanged documents are skipped. See [docs/content-guide.md](docs/content-guide.md).
2. **Retrieve.** BM25 and dense vectors are combined with weighted reciprocal rank fusion. An optional cross-encoder reranks the top candidates.
3. **Answer.** An LLM writes an answer from the selected passages. Only sentences that cite a retrieved chunk are kept. If evidence is too weak, the response says so.
4. **Investigate (optional).** `/api/agent/investigate` plans subquestions, rejects weak evidence, separates verified facts from reported claims, and returns a full trace.

Stage-by-stage design: [docs/retrieval-pipeline.md](docs/retrieval-pipeline.md) and [docs/agent-workflow.md](docs/agent-workflow.md).

### Embeddings

Default model: `all-MiniLM-L6-v2` (384 dimensions) through Sentence Transformers. It runs locally, so no embedding API key is needed. Set `EMBEDDING_PROVIDER` and `EMBEDDING_MODEL` to change it.

- The collection stores its vector dimension and each chunk stores its model name. On a mismatch, ingestion stops, `/health` reports `embedding.reindex_required: true`, and search falls back to BM25.
- Rebuild with `python -m searchme_kb reindex --reset` or `POST /api/ingest {"reset": true}`. `AUTO_REINDEX_ON_MISMATCH=true` does it at startup.
- `EMBEDDING_PROVIDER=hashing` is lexical, not semantic. It is for tests, and production refuses it unless `ALLOW_HASHING_EMBEDDINGS=true`.
- MiniLM needs about 560 MB of memory in a local measurement, so Render needs the Standard plan.
- Benchmark against the lexical-only baseline: [docs/embedding-benchmark.md](docs/embedding-benchmark.md).

## Quick start (local)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,api]"          # add ,qdrant,embeddings for real vectors
cp .env.example .env

# Ollama (local, no API key)
ollama pull qwen2.5:7b
export LLM_PROVIDER=ollama OLLAMA_BASE_URL=http://localhost:11434 OLLAMA_MODEL=qwen2.5:7b
export CORS_ORIGINS=http://localhost:8080

PYTHONPATH=src uvicorn searchme_kb.api.app:app --port 8000 --reload
python3 -m http.server 8080 --directory frontend     # open http://localhost:8080/ask.html
curl localhost:8000/api/llm/status                    # provider, model, reachable
```

Search works without any LLM. Only `/api/ask` needs one. Hosted or self-hosted servers use `LLM_PROVIDER=openai_compatible` with `LLM_BASE_URL`, `LLM_MODEL` and optionally `LLM_API_KEY`.

## Frontend and API URL

The site in [`frontend/`](frontend/) is static and never receives secrets. API calls go to one place: `apiBaseUrl` in `frontend/assets/config.js`.

- On `localhost` the default is `http://localhost:8000`.
- On Pages the Pages workflow writes it from the `SEARCH_ME_API_URL` repository variable (a bare `https` origin).
- If it is empty, no request is sent and the page says the API is not configured. GitHub Pages cannot handle POST requests, which is why this guard exists.

More: [frontend/README.md](frontend/README.md).

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/ask` | Retrieve, generate and ground an answer. Body: `{"query": "..."}` |
| POST | `/api/search` | Ranked passages only, no LLM |
| POST | `/api/agent/investigate` | Investigation workflow with trace |
| POST | `/api/ingest` | Re-ingest (needs `X-Ingest-Token` when `INGEST_TOKEN` is set) |
| GET | `/api/sources`, `/api/projects`, `/api/projects/{id}` | Public documents |
| GET | `/api/llm/status` | Answer-model provider and reachability |
| GET | `/health`, `/healthz` | Readiness and liveness |

`/api/ask` returns `status`, `answer`, `citations`, `retrieved_chunks`, `retrieval_metadata`, `evidence_sufficiency`, `model` and `grounding`. If the answer model is down it returns 503 and search keeps working. Browser origins come from `CORS_ORIGINS`; CORS is off when it is empty.

## Commands

```bash
PYTHONPATH=src python3 -m searchme_kb validate                    # check the corpus
PYTHONPATH=src python3 -m searchme_kb ingest --prune              # index (needs QDRANT_URL, or --store memory)
PYTHONPATH=src python3 -m searchme_kb reindex --reset             # rebuild from scratch
PYTHONPATH=src python3 -m searchme_kb status
python3 -m pytest                                                 # tests
PYTHONPATH=src python3 scripts/evaluate.py --check-baseline       # offline evaluation regression check
python3 scripts/deploy_check.py --api <API_URL> --frontend <SITE_URL>
```

## Evaluation

A 23-question offline dataset measures retrieval and answer quality for dense, BM25, hybrid and hybrid-plus-rerank. The committed baseline uses hashing vectors and a deterministic extractive answerer, so it measures the pipeline, not a production LLM system. Results and limits: [docs/evaluation.md](docs/evaluation.md), [docs/embedding-benchmark.md](docs/embedding-benchmark.md), [reports/](reports/).

## Other pieces

- MCP server (six read-only tools, public documents only): [docs/mcp-server.md](docs/mcp-server.md)
- Trace console: `GET /agent`
- Design decisions: [ARCHITECTURE.md](ARCHITECTURE.md). Deployment runbook: [DEPLOYMENT.md](DEPLOYMENT.md). Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).

## Limits

- Grounding checks that citations point to retrieved chunks. It is not entailment checking, so a cited sentence can still misread its source.
- Dedupe is exact. BM25 is rebuilt in process and sized for a personal corpus.
- The Qdrant adapter has only an optional integration test. The default suite uses the in-memory store.
- There is no end-user authentication. Only ingest has an optional shared token, so do not index private material on a public deployment.
- The agent planner is rule-based and its answers are extractive.
