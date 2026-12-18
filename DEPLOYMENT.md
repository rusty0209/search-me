# Deployment

Search Me has two modes. See [ARCHITECTURE.md](ARCHITECTURE.md) for the diagram.

| | PUBLIC | LOCAL |
| --- | --- | --- |
| Where | GitHub Pages | Your machine |
| Search | BM25 in the browser over a pre-generated export | Semantic (MiniLM + FAISS) plus BM25, fused with RRF |
| AI answers | None | Ollama (`qwen2.5:7b`) through `/api/ask` |
| Backend, database, API key | None | FastAPI on port 8000, local files, none |

There is nothing else to host. No Render service, no Qdrant, no repository variables or secrets.

## Publishing the public site

`.github/workflows/pages.yml` runs on every push to `main` that touches `frontend/`, `knowledge/`,
`scripts/build_frontend.py` or the workflow itself. It runs `python scripts/build_frontend.py`,
checks that `assets/config.js` has an empty `apiBaseUrl`, uploads `frontend/`, deploys it and then
runs `python scripts/deploy_check.py --frontend <site>` against the published URL.

One-time setup: in the repository open Settings > Pages and set Source to GitHub Actions.

Preview the exact build locally:

```bash
python3 scripts/build_frontend.py
python3 -m http.server 8080 --directory frontend    # open http://localhost:8080/
```

Check a published site:

```bash
python3 scripts/deploy_check.py --frontend https://rusty0209.github.io/search-me/
```

Note: served from `localhost` the page tries the local backend first. The public site on Pages
never does.

## Changing the public knowledge base

Edit files in `knowledge/` (see [docs/content-guide.md](docs/content-guide.md)), run
`python3 -m searchme_kb validate`, rebuild with `python3 scripts/build_frontend.py`, commit the
regenerated `frontend/` files and push. Only documents with public visibility are exported.
Never place private source documents in `knowledge/`.

## Running the local backend

Follow the README (install, `ollama pull qwen2.5:7b`, ingest, `uvicorn`). Optional extras:

- A hosted or self-hosted inference server instead of Ollama: `LLM_PROVIDER=openai_compatible`
  with `LLM_BASE_URL`, `LLM_MODEL` and optionally `LLM_API_KEY`. Keep keys in the backend
  environment only, never in the frontend.
- Exposing your own backend to the public site is not part of this setup. If you choose to,
  set `apiBaseUrl` in `frontend/assets/config.js` to its bare https origin, set `CORS_ORIGINS` to
  the Pages origin, set `APP_ENV=production` (fail-closed checks: https CORS origins, ingest token
  of at least 24 characters, private documents disabled) and read [ARCHITECTURE.md](ARCHITECTURE.md)
  for the rate-limit limits first.

## Smoke check for the local backend

```bash
python3 scripts/deploy_check.py --api http://localhost:8000
```
