# Search Me

An evidence-first knowledge base about my professional experience. Questions are answered only from documented, graded evidence, with citations. When the evidence is thin, the app says so instead of guessing.

Two clearly separate modes:

| | PUBLIC | LOCAL |
| --- | --- | --- |
| Runs on | GitHub Pages, `https://rusty0209.github.io/search-me/` | Your machine |
| Search | BM25 keyword search in the browser over a pre-generated export | Semantic (Sentence Transformers + FAISS) and keyword, fused with RRF |
| Answers | None. Static evidence, project pages and citations only | Grounded answers with citations from Ollama (`qwen2.5:7b`), plus agent investigations |
| Needs | Nothing. No server, database or API | FastAPI on port 8000, Ollama, local model files |

Public visitors cannot use Ollama. The public site shows static, searchable content and says so on every page. Full AI generation runs only on a machine where you start the local backend, unless you configure a hosted inference provider yourself (`LLM_PROVIDER=openai_compatible`). No paid API key is needed for anything described here.

## How it works

1. **Ingest.** Typed Markdown, TXT, JSON and PDF documents are validated, chunked by heading and indexed. Unchanged documents are skipped. See [docs/content-guide.md](docs/content-guide.md).
2. **Retrieve.** BM25 and dense vectors are combined with weighted reciprocal rank fusion. An optional cross-encoder reranks the top candidates.
3. **Answer.** An LLM writes an answer from the selected passages. Only sentences that cite a retrieved chunk are kept. If evidence is too weak, the response says so.
4. **Investigate (optional).** `/api/agent/investigate` plans subquestions, rejects weak evidence, separates verified facts from reported claims, and returns a full trace.

Stage-by-stage design: [docs/retrieval-pipeline.md](docs/retrieval-pipeline.md) and [docs/agent-workflow.md](docs/agent-workflow.md).

### Embeddings

Default model: `all-MiniLM-L6-v2` (384 dimensions) through Sentence Transformers, run locally. The index is stored in FAISS under `data/index/` and reloads on restart.

- The index stores its vector dimension and each chunk stores its model name. On a mismatch, ingestion stops, `/health` reports `embedding.reindex_required: true`, and search falls back to BM25.
- Rebuild with `python3 -m searchme_kb reindex --reset` or `POST /api/ingest {"reset": true}`. `AUTO_REINDEX_ON_MISMATCH=true` does it at startup.
- `EMBEDDING_PROVIDER=hashing` is lexical, not semantic. It is used by the tests.
- MiniLM needs about 560 MB of memory in a local measurement. Benchmark: [docs/embedding-benchmark.md](docs/embedding-benchmark.md).

## Run the public website

```bash
python3 scripts/build_frontend.py                    # regenerates frontend/assets/data.js and project pages
python3 -m http.server 8080 --directory frontend     # open http://localhost:8080/search.html
```

On a host other than localhost (GitHub Pages) the site is fully static and sends no API requests. Opened from localhost, it uses the local backend when it is running and falls back to the same browser BM25 search when it is not. Publishing is handled by `.github/workflows/pages.yml` on every push to `main` (Settings > Pages > Source: GitHub Actions). See [DEPLOYMENT.md](DEPLOYMENT.md).

## Run the local RAG backend

1. Install Ollama from [ollama.com/download](https://ollama.com/download), start it (`ollama serve`, or the desktop app), then download the model:

   ```bash
   ollama pull qwen2.5:7b
   ```

2. Install the backend (Python 3.10 or newer):

   ```bash
   python3 -m venv .venv && . .venv/bin/activate
   pip install -e ".[dev,local]"
   ```

   The first ingest downloads `all-MiniLM-L6-v2` from Hugging Face once, then runs offline.

3. Ingest the knowledge base into the local FAISS index:

   ```bash
   PYTHONPATH=src python3 -m searchme_kb validate
   PYTHONPATH=src python3 -m searchme_kb ingest
   PYTHONPATH=src python3 -m searchme_kb status
   ```

   This reads `knowledge/` and writes `data/index/` and `data/state.sqlite3` (both git-ignored). Unchanged documents are skipped on later runs.

4. Start the API on port 8000. The defaults are Sentence Transformers, FAISS and Ollama with `qwen2.5:7b`; `.env.example` lists every setting.

   ```bash
   export CORS_ORIGINS=http://localhost:8080          # only needed for the browser frontend
   PYTHONPATH=src uvicorn searchme_kb.api.app:app --port 8000
   ```

5. Optional: open the UI against it with the static server from the section above, at `http://localhost:8080/ask.html`.

## Test search and answers

```bash
curl -s localhost:8000/health                         # store chunk count, embedding model, reindex_required
curl -s localhost:8000/api/llm/status                 # Ollama reachable, model available

curl -s -X POST localhost:8000/api/search -H 'content-type: application/json' \
  -d '{"query": "hybrid retrieval with reciprocal rank fusion"}'

curl -s -X POST localhost:8000/api/ask -H 'content-type: application/json' \
  -d '{"query": "What did Rusty build with reciprocal rank fusion?"}'

curl -s -X POST localhost:8000/api/agent/investigate -H 'content-type: application/json' \
  -d '{"query": "What evidence exists for hybrid retrieval work?"}'
```

Search needs no LLM. `/api/ask` returns the answer, `citations`, `retrieved_chunks` and an `evidence_sufficiency` verdict. If evidence is weak it returns `insufficient_evidence`. If Ollama is not running it returns 503 and search keeps working. To check persistence, stop and restart uvicorn: `/health` still reports the same chunk count without re-ingesting.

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
PYTHONPATH=src python3 -m searchme_kb ingest --prune              # index into the local FAISS store
PYTHONPATH=src python3 -m searchme_kb reindex --reset             # rebuild from scratch
PYTHONPATH=src python3 -m searchme_kb status
python3 -m pytest                                                 # tests
PYTHONPATH=src python3 scripts/evaluate.py --check-baseline       # offline evaluation regression check
python3 scripts/deploy_check.py --frontend <SITE_URL>      # published static site
python3 scripts/deploy_check.py --api http://localhost:8000   # local backend smoke check
```

## Evaluation

A 23-question offline dataset measures retrieval and answer quality for dense, BM25, hybrid and hybrid-plus-rerank. The committed baseline uses hashing vectors and a deterministic extractive answerer, so it measures the pipeline, not a production LLM system. Results and limits: [docs/evaluation.md](docs/evaluation.md), [docs/embedding-benchmark.md](docs/embedding-benchmark.md), [reports/](reports/).

## Other pieces

- MCP server (six read-only tools, public documents only): [docs/mcp-server.md](docs/mcp-server.md)
- Trace console: `GET /agent`
- Design decisions: [ARCHITECTURE.md](ARCHITECTURE.md). Publishing and modes: [DEPLOYMENT.md](DEPLOYMENT.md). Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).

## Limits

- Grounding checks that citations point to retrieved chunks. It is not entailment checking, so a cited sentence can still misread its source.
- Dedupe is exact. BM25 is rebuilt in process and sized for a personal corpus.
- The test suite uses hashing embeddings and an in-memory or temporary FAISS store, plus a stub for the answer model. A real `qwen2.5:7b` run happens on your machine.
- There is no end-user authentication. Only ingest has an optional shared token, so keep private material out of `knowledge/` and do not expose the backend publicly without reading [DEPLOYMENT.md](DEPLOYMENT.md).
- The agent planner is rule-based and its answers are extractive.
