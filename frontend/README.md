# Search Me frontend

A static, multi-page frontend for the Search Me knowledge and investigation API. It is
designed to be served from a GitHub Pages repository path such as `/search-me/`, not from
the domain root.

## Pages

- `index.html` — search-first home, suggested questions, featured projects, recent work.
- `search.html` — ranked evidence results, project/technology/record-type filters.
- `ask.html` — investigation responses with citations, source passages, sufficiency status,
  and the research trace.
- `projects/index.html` and `projects/<slug>.html` — generated project catalog and static,
  crawlable project detail pages.
- `evidence.html` — searchable technical evidence with capability lenses, evidence grades,
  and expandable public records.
- `about.html` — professional background, education, career narrative, known gaps, and
  public links.

`robots.txt`, `sitemap.xml`, and `404.html` are generated too.

## Build

The generated data and project pages come only from public knowledge records:

```bash
python3 scripts/build_frontend.py
```

Set `SITE_URL` when the deployment origin or repository path is not the default:

```bash
SITE_URL=https://example.com/search-me python3 scripts/build_frontend.py
```

The build writes `assets/data.js`, every `projects/*.html` page, `sitemap.xml`,
`robots.txt`, `.nojekyll`, and `404.html`. Do not hand-edit generated files.

## Public mode and local mode

The site has no required backend. `assets/config.js` holds a public `apiBaseUrl`, empty by
default, and no credentials.

- Public (any host other than localhost, such as GitHub Pages): fully static. Search is BM25
  in the browser over `assets/data.js`. No request is sent to any API. The Ask page shows
  keyword evidence and says plainly that it is not an AI answer.
- Local (opened from `localhost`): the page calls the FastAPI backend at
  `http://localhost:8000` for semantic search, `/api/ask` and the investigation trace. If the
  backend is not running it falls back to the same static BM25 search and says so.
- Hosted backend (optional, your own): set `apiBaseUrl` to its bare https origin and allow the
  site origin in the backend's `CORS_ORIGINS`.

For local mode the backend must allow the frontend origin:

```bash
CORS_ORIGINS=http://localhost:8080
```

Never put API keys, ingest tokens, or private credentials in this directory.

## Local preview

```bash
python3 -m http.server 8080 --directory frontend
```

Then start the API from the repository root with the matching CORS origin. If the API is
unreachable, Search falls back to a clearly labeled local keyword scan of the generated
public corpus. Ask falls back to a local evidence brief with no generated answer, no
sufficiency assessment, and no research trace. Local demo scores are not backend relevance
scores.

The API does not stream answers, so the Ask page does not claim token streaming.

## What is intentionally not here

- No fabricated testimonials, metrics, logos, or project screenshots.
- No private knowledge records in the generated data.
- No client-side API keys.
- No claim that a local demo is a live retrieval, reranking, or agent result.
