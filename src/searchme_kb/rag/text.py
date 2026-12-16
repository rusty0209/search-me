"""Deterministic query preprocessing and token utilities.

These functions are intentionally dependency-free. They are used for BM25, lexical
support checks and evidence sufficiency, so they must be stable across processes.
"""

from __future__ import annotations

import math
import re
import unicodedata

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACE = re.compile(r"\s+")
_TOKEN = re.compile(r"[a-z0-9]+")

# Small, explicit list. It removes question scaffolding without hiding domain terms.
STOPWORDS = frozenset(
    """
    a an and are as at be been but by can could did do does for from had has have how
    i if in into is it its me my of on or our please should so than that the their them
    then there these they this those to was we were what when where which who why will
    with would you your
    """.split()
)


def normalize_query(raw: str) -> str:
    """Normalize a query without changing its wording.

    NFKC, control-character removal, smart-quote folding and whitespace collapsing are
    safe for both BM25 and embedding models. We deliberately do not lowercase the
    stored query text: some embedding models are case sensitive.
    """
    if not isinstance(raw, str):
        raise ValueError("query must be a string")
    text = unicodedata.normalize("NFKC", raw)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u00a0", " ")
    text = _CONTROL.sub("", text)
    return _SPACE.sub(" ", text).strip()


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens. Underscores and dots split into terms."""
    return _TOKEN.findall(text.lower())


def content_tokens(text: str) -> list[str]:
    """Tokens that carry retrieval signal: no stopwords, no single characters."""
    return [token for token in tokenize(text) if len(token) > 1 and token not in STOPWORDS]


def estimate_tokens(text: str, chars_per_token: int = 4) -> int:
    """Approximate token count for budgeting, not a model tokenizer.

    A character-based estimate avoids a tokenizer dependency and is deliberately
    conservative enough for context packing. It is documented as an estimate in API
    metadata.
    """
    width = chars_per_token if chars_per_token > 0 else 4
    return max(1, math.ceil(len(text) / width))


def split_sentences(text: str) -> list[str]:
    """Split generated text into citation-checkable sentences.

    Newlines and sentence punctuation are boundaries. The result keeps markdown list
    markers so an answer that passes grounding still reads like a list.
    """
    sentences: list[str] = []
    for line in text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        for part in re.split(r"(?<=[.!?])\s+", clean):
            part = part.strip()
            if part:
                sentences.append(part)
    return sentences


def term_coverage(
    query_terms: list[str], texts: list[str]
) -> tuple[float, list[str], list[str]]:
    """Fraction of unique query terms present anywhere in the supplied texts."""
    wanted = {term for term in query_terms if term}
    if not wanted:
        return 0.0, [], []
    present: set[str] = set()
    for text in texts:
        present.update(content_tokens(text))
    matched = sorted(wanted & present)
    missing = sorted(wanted - present)
    return len(matched) / len(wanted), matched, missing


def lexical_overlap(sentence: str, passages: list[str]) -> float:
    """Share of the sentence's content terms found in the cited passages.

    This is a cheap misattribution signal, not entailment. It is surfaced in grounding
    metadata and is only enforced when ``MIN_CITATION_OVERLAP`` is above zero.
    """
    sentence_terms = set(content_tokens(sentence))
    if not sentence_terms:
        return 1.0
    passage_terms: set[str] = set()
    for passage in passages:
        passage_terms.update(content_tokens(passage))
    return len(sentence_terms & passage_terms) / len(sentence_terms)
