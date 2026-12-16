# Search Me — knowledge base and ingestion

Implementation of the knowledge base for Search Me plus the ingestion pipeline that
loads documents, normalizes and chunks them, generates embeddings, and stores vectors
and metadata in Qdrant.

This repository currently contains **ingestion only**. Answer generation, retrieval
fusion, reranking, the API and the web app are planned in later phases and are not
implemented here.

## What is implemented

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
- Tests covering loaders, normalization, chunking, dedupe, incremental updates,
  deletion, metadata-only changes, failure isolation, and corpus governance.

## Install

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
# for real indexing:
pip install -e ".[qdrant,embeddings]"
```

## Commands

```bash
# validate the corpus without touching any store
PYTHONPATH=src python3 -m searchme_kb validate --knowledge knowledge

# index into Qdrant (requires QDRANT_URL)
PYTHONPATH=src python3 -m searchme_kb ingest --knowledge knowledge --prune

# preview what would change
PYTHONPATH=src python3 -m searchme_kb ingest --knowledge knowledge --dry-run

# drop all vectors and re-index from scratch
PYTHONPATH=src python3 -m searchme_kb reindex --knowledge knowledge

# ledger and store counts
PYTHONPATH=src python3 -m searchme_kb status

# tests
python3 -m pytest
```

Global options: `--collection`, `--store {qdrant,memory}`, `--ledger PATH`, `--json`.
`--strict` exits non-zero when any document fails to load or validate, or when duplicate documents exist (`ingest` reports duplicates as `duplicate` and keeps the smallest `doc_id` as canonical). `reindex` forces re-embedding of every current document and prunes removed ones.

Exit codes: `0` success, `1` at least one document failed, `2` configuration error.

## Layout

```
src/searchme_kb/
  loaders/        markdown, text, json, pdf, sidecar metadata
  frontmatter.py  frontmatter parsing and metadata validation
  normalize.py    text cleaning
  chunking.py     heading-aware and plain chunkers
  embeddings.py   hashing + sentence-transformers providers
  store.py        VectorStore protocol, in-memory and Qdrant adapters
  ledger.py       SQLite state for incremental ingestion
  pipeline.py     discovery, dedupe, diffing, indexing, pruning
  cli.py          validate / ingest / reindex / status
knowledge/        the corpus (see docs/content-guide.md)
docs/             content guide, provenance and exclusion decisions
```

## Design notes

- **Dedupe is exact, by normalized text.** Two documents with identical text are
  indexed once; the later one is recorded as `duplicate` with `duplicate_of`. Near
  duplicates are not detected yet.
- **Change detection uses a fingerprint, not just text.** Editing only frontmatter
  (evidence grade, claim status, tags) re-indexes the document so payload metadata
  cannot drift from the corpus.
- **Chunk text is a slice of normalized text.** `chunk.text == unit_text[char_start:char_end]`
  is a tested invariant, which is what makes server-side quote hydration possible later.
- **The Qdrant adapter is not unit-tested here** because it needs a live server; it is
  covered by an optional integration test that runs only when `QDRANT_URL` is set.
