from __future__ import annotations

from searchme_kb.normalize import normalize_text, slugify


def test_normalize_line_endings_and_spaces():
    raw = "line one   \r\nline two\r\n\r\n\r\n\r\nline three\u00a0end"
    assert normalize_text(raw) == "line one\nline two\n\nline three end"


def test_normalize_strips_zero_width_and_controls():
    assert normalize_text("a\u200bb\x07c") == "abc"


def test_normalize_is_idempotent():
    once = normalize_text("x\n\n\nY  ")
    assert normalize_text(once) == once


def test_slugify_path_like_values():
    assert slugify("Experience/Service Now .md") == "experience-service-now-md"
    assert slugify("Popularity-Aware_Reciprocal Rank Fusion") == "popularity-aware-reciprocal-rank-fusion"
