# Contributing

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,api]"
cp .env.example .env   # local values only; .env is git-ignored
```

## Checks before opening a pull request

```bash
PYTHONPATH=src python -m pytest -q
PYTHONPATH=src python -m searchme_kb --knowledge knowledge --json validate
PYTHONPATH=src python scripts/evaluate.py --check-baseline
git diff --check
```

The same three checks run in `.github/workflows/kb-ci.yml`. Render deploys the API only when
these checks pass (`autoDeployTrigger: checksPass`), so a red CI run blocks a backend deploy.

## Rules

- Never commit secrets, `.env`, private source documents or generated ledgers. Only
  `.env.example` with empty or placeholder values belongs in Git.
- Content changes follow [docs/content-guide.md](docs/content-guide.md). Do not invent metrics,
  responsibilities or results; mark unverified claims accordingly. Evaluation numbers must come
  from running the evaluation, not from editing a report by hand.
- Add a test with each behavior change. API changes need coverage in `tests/test_api_protection.py`
  or the relevant API test file.
- Do not log queries, request bodies or headers. Log metadata only.
- A new environment variable needs an entry in `Settings`, `.env.example` and DEPLOYMENT.md.
- Frontend changes must work under the `/search-me/` Pages path and must not embed API keys.
- If you change retrieval behavior, rerun the evaluation and update the baseline deliberately,
  explaining the change in the pull request.

## Commits

Use short imperative subjects. Keep one logical change per commit.
