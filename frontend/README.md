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

## API configuration

`assets/config.js` contains a public `apiBaseUrl` and no credentials. Leave it empty for
same-origin deployment. When the frontend runs on `localhost`, it defaults to
`http://localhost:8000`; set an explicit URL for a deployed API.

The backend must allow the frontend origin through `CORS_ORIGINS`, for example:

```bash
CORS_ORIGINS=http://localhost:8080,https://rusty0209.github.io
```

Never put backend API keys, ingest tokens, or private credentials in this directory.
The browser calls only the public search and investigation endpoints.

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
