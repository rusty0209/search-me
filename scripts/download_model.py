#!/usr/bin/env python3
"""Prefetch the configured embedding model into the Hugging Face cache (no token required)."""
from __future__ import annotations

import os
import sys

from searchme_kb.config import Settings
from searchme_kb.embeddings import SENTENCE_TRANSFORMER_PROVIDERS, build_embedder


def main() -> int:
    settings = Settings.from_env()
    if settings.embedding_provider not in SENTENCE_TRANSFORMER_PROVIDERS:
        print(f"Provider {settings.embedding_provider!r} needs no download.")
        return 0
    embedder = build_embedder(settings)
    embedder.embed(["warm up"])
    print(f"Prefetched {embedder.model} ({embedder.dim} dimensions) into {os.environ.get('HF_HOME', 'default cache')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
