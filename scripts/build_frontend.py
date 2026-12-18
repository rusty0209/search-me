#!/usr/bin/env python3
"""Build the static Search Me frontend data, project pages, and crawl files.

Only documents marked ``visibility: public`` are read. The generated ``data.js``
powers local demo search and the evidence catalog when the FastAPI service is not
reachable. Project detail pages are emitted as static HTML so they remain
crawlable on GitHub Pages.
"""

from __future__ import annotations

import html
import json
import os
import re
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "knowledge"
FRONTEND = ROOT / "frontend"
SITE_URL = os.environ.get("SITE_URL", "https://rusty0209.github.io/search-me").rstrip("/")
BASE_PATH = urlparse(SITE_URL).path.rstrip("/") + "/"
SITE_NAME = "Search Me"
OWNER = "Rusty Parker"

SECTION_PATTERNS = {
    "problem": ("problem", "product constraint", "why single-index evaluation fails"),
    "approach": (
        "approach",
        "work described",
        "what was built",
        "mining",
        "progression",
        "signals investigated",
    ),
    "architecture": ("related infrastructure", "engineering shape"),
    "verification": ("evidence status", "classification", "what this document does not establish"),
}


def plain(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "section"


def inline_markdown(value: str) -> str:
    escaped = html.escape(value, quote=False)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        lambda m: f'<a href="{m.group(2)}" rel="noopener noreferrer">{m.group(1)}</a>',
        escaped,
    )
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def parse_markdown(body: str) -> tuple[str, str, list[dict[str, Any]]]:
    """Small, deliberately limited Markdown renderer for the public corpus."""
    lines = body.splitlines()
    blocks: list[str] = []
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    paragraph: list[str] = []
    bullets: list[str] = []
    numbered: list[str] = []
    code: list[str] = []
    in_code = False
    plain_parts: list[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            text = " ".join(part.strip() for part in paragraph).strip()
            if text:
                rendered = f"<p>{inline_markdown(text)}</p>"
                blocks.append(rendered)
                plain_parts.append(text)
                if current is not None:
                    current["parts"].append(text)
                    current["html"].append(rendered)
            paragraph = []

    def flush_list() -> None:
        nonlocal bullets, numbered
        if bullets:
            items = "".join(f"<li>{inline_markdown(item)}</li>" for item in bullets)
            rendered = f"<ul>{items}</ul>"
            blocks.append(rendered)
            if current is not None:
                current["parts"].extend(bullets)
                current["html"].append(rendered)
            bullets = []
        if numbered:
            items = "".join(f"<li>{inline_markdown(item)}</li>" for item in numbered)
            rendered = f"<ol>{items}</ol>"
            blocks.append(rendered)
            if current is not None:
                current["parts"].extend(numbered)
                current["html"].append(rendered)
            numbered = []

    def close_section() -> None:
        nonlocal current
        if current is not None:
            content_html = "\n".join(current["html"])
            content_text = plain(" ".join(current["parts"]))
            sections.append(
                {
                    "heading": current["heading"],
                    "level": current["level"],
                    "id": current["id"],
                    "html": content_html,
                    "text": content_text,
                }
            )
            current = None

    for raw in lines:
        line = raw.rstrip()
        if line.strip().startswith("```"):
            if in_code:
                rendered = f"<pre><code>{html.escape(chr(10).join(code))}</code></pre>"
                blocks.append(rendered)
                if current is not None:
                    current["parts"].append(" ".join(code))
                    current["html"].append(rendered)
                code = []
                in_code = False
            else:
                flush_paragraph()
                flush_list()
                in_code = True
            continue
        if in_code:
            code.append(raw)
            continue
        heading = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if heading:
            flush_paragraph()
            flush_list()
            level = len(heading.group(1))
            label = plain(heading.group(2))
            ident = slugify(label)
            if level == 1:
                blocks.append(f'<h1 id="{ident}">{inline_markdown(label)}</h1>')
                continue
            close_section()
            blocks.append(f'<h{level} id="{ident}">{inline_markdown(label)}</h{level}>')
            current = {"heading": label, "level": level, "id": ident, "parts": [], "html": []}
            continue
        if not line.strip():
            flush_paragraph()
            flush_list()
            continue
        bullet = re.match(r"^\s*[-*]\s+(.+)$", line)
        bullet = re.match(r"^\s*[-*]\s+(.+)$", line)
        if bullet:
            flush_paragraph()
            bullets.append(bullet.group(1).strip())
            continue
        numbered_item = re.match(r"^\s*\d+\.\s+(.+)$", line)
        if numbered_item:
            flush_paragraph()
            numbered.append(numbered_item.group(1).strip())
            continue
        if bullets and line.startswith(("  ", "\t")):
            bullets[-1] = (bullets[-1] + " " + line.strip()).strip()
            continue
        if numbered and line.startswith(("  ", "\t")):
            numbered[-1] = (numbered[-1] + " " + line.strip()).strip()
            continue
        paragraph.append(line)
    flush_paragraph()
    flush_list()
    if code:
        blocks.append(f"<pre><code>{html.escape(chr(10).join(code))}</code></pre>")
    close_section()
    return "\n".join(blocks), plain(" ".join(plain_parts)), sections


def extract_intro(body: str) -> str:
    lines = body.splitlines()
    started = False
    parts: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not started:
            if re.match(r"^#\s+", line):
                started = True
            continue
        if re.match(r"^#{2,4}\s+", line):
            break
        if not line:
            if parts:
                break
            continue
        if re.match(r"^[-*]\s+", line):
            continue
        parts.append(line)
    return plain(" ".join(parts))


def get_section(doc: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any] | None:
    wanted = {key.lower() for key in keys}
    for section in doc["sections"]:
        if section["heading"].strip().lower() in wanted:
            return section
    return None


def doc_url(doc: dict[str, Any]) -> str:
    if doc["doc_type"] == "project":
        return f"{SITE_URL}/projects/{doc['slug']}.html"
    return ""


def normalise_document(meta: dict[str, Any], *, source_path: str, body: str, binary: bool) -> dict[str, Any]:
    doc = {key: meta.get(key) for key in (
        "doc_id",
        "title",
        "doc_type",
        "evidence_grade",
        "claim_status",
        "visibility",
        "period",
        "version",
        "updated_at",
        "technologies",
        "tags",
        "related_docs",
        "attribution",
        "notes",
        "source_url",
        "urls",
    )}
    doc["doc_id"] = plain(doc["doc_id"])
    doc["title"] = plain(doc["title"]) or doc["doc_id"]
    doc["doc_type"] = plain(doc["doc_type"]) or "document"
    doc["evidence_grade"] = plain(doc["evidence_grade"]) or "unclassified"
    doc["claim_status"] = plain(doc["claim_status"]) or "unclassified"
    doc["visibility"] = plain(doc["visibility"]) or "unknown"
    doc["period"] = plain(doc["period"])
    doc["version"] = plain(doc["version"])
    doc["updated_at"] = plain(doc["updated_at"])
    doc["technologies"] = [plain(item) for item in (doc["technologies"] or []) if plain(item)]
    doc["tags"] = [plain(item) for item in (doc["tags"] or []) if plain(item)]
    doc["related_docs"] = [plain(item) for item in (doc["related_docs"] or []) if plain(item)]
    doc["urls"] = [plain(item) for item in (doc["urls"] or []) if plain(item)]
    attribution = doc["attribution"] or {}
    doc["attribution_origin"] = plain(attribution.get("origin") if isinstance(attribution, dict) else attribution)
    doc["notes"] = plain(doc["notes"])
    doc["source_url"] = plain(doc["source_url"])
    doc["source_path"] = source_path
    doc["binary"] = binary
    doc["slug"] = doc["doc_id"].split(".", 1)[-1] if doc["doc_type"] == "project" else ""
    if binary:
        doc["body_html"] = ""
        doc["body_text"] = doc["notes"]
        doc["sections"] = []
        doc["summary"] = doc["notes"] or "Public binary source artifact. Text is not reproduced in this static view."
    else:
        body_html, body_text, sections = parse_markdown(body)
        doc["body_html"] = body_html
        doc["body_text"] = body_text
        doc["sections"] = sections
        intro = extract_intro(body)
        first = next((section["text"] for section in sections if section["text"]), "")
        doc["summary"] = (intro or first or plain(doc["notes"]))[:360]
    return doc


def load_documents() -> list[dict[str, Any]]:
    docs_by_id: dict[str, dict[str, Any]] = {}
    for path in sorted(KNOWLEDGE.rglob("*.md")):
        raw = path.read_text(encoding="utf-8", errors="replace")
        if not raw.startswith("---"):
            continue
        parts = raw.split("---", 2)
        if len(parts) != 3:
            continue
        try:
            meta = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(meta, dict) or plain(meta.get("visibility")).lower() != "public":
            continue
        doc = normalise_document(
            meta,
            source_path=str(path.relative_to(ROOT)),
            body=parts[2].lstrip("\n"),
            binary=False,
        )
        if doc["doc_id"]:
            docs_by_id[doc["doc_id"]] = doc

    for path in sorted(KNOWLEDGE.rglob("*.meta.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(meta, dict) or plain(meta.get("visibility")).lower() != "public":
            continue
        if plain(meta.get("doc_id")) in docs_by_id:
            continue
        artifact = path.with_suffix("").with_suffix("")
        if not artifact.exists():
            continue
        doc = normalise_document(
            meta,
            source_path=str(artifact.relative_to(ROOT)),
            body="",
            binary=True,
        )
        if doc["doc_id"]:
            docs_by_id[doc["doc_id"]] = doc
    return sorted(docs_by_id.values(), key=lambda item: (item["doc_type"], item["title"].lower()))


def attrs(doc: dict[str, Any]) -> str:
    return " ".join(
        [
            f'data-grade="{html.escape(doc["evidence_grade"], quote=True)}"',
            f'data-status="{html.escape(doc["claim_status"], quote=True)}"',
            f'data-tech="{html.escape("|".join(item.lower() for item in doc["technologies"]), quote=True)}"',
        ]
    )


def badge(label: str, kind: str) -> str:
    return f'<span class="badge badge--{kind}">{html.escape(label)}</span>'


def grade_badge(value: str) -> str:
    safe = {"production": "production", "experiment": "experiment", "reference": "reference"}.get(value, "neutral")
    return badge(value.replace("_", " "), safe)


def status_badge(value: str) -> str:
    safe = {"verified": "verified", "user_provided": "provided", "needs_evidence": "needs"}.get(value, "neutral")
    return badge(value.replace("_", " "), safe)


def tech_list(items: list[str], limit: int | None = None) -> str:
    chosen = items[:limit] if limit else items
    return "".join(f'<li class="tech">{html.escape(item)}</li>' for item in chosen)


def project_card(doc: dict[str, Any], prefix: str = "") -> str:
    return textwrap.dedent(
        f"""
        <article class="project-card" {attrs(doc)}>
          <a class="project-card__link" href="{prefix}projects/{html.escape(doc['slug'])}.html">
            <div class="project-card__meta">
              <span>{html.escape(doc['period'] or 'Period not recorded')}</span>
              <span>{html.escape(doc['doc_type'])}</span>
            </div>
            <h3>{html.escape(doc['title'])}</h3>
            <p>{html.escape(doc['summary'][:220])}</p>
            <ul class="tech-list tech-list--compact" aria-label="Technologies">{tech_list(doc['technologies'], 4)}</ul>
            <div class="badge-row">{status_badge(doc['claim_status'])}{grade_badge(doc['evidence_grade'])}</div>
            <span class="text-link">Open project record <span aria-hidden="true">→</span></span>
          </a>
        </article>
        """
    ).strip()


def shell(*, title: str, description: str, canonical: str, body_class: str, header: str, main: str, prefix: str) -> str:
    return textwrap.dedent(
        f"""<!doctype html>
<html lang="en" data-root="{prefix}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <meta name="robots" content="index,follow">
  <meta name="theme-color" content="#101110">
  <link rel="icon" href="data:,">
  <link rel="canonical" href="{html.escape(canonical)}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:url" content="{html.escape(canonical)}">
  <meta name="twitter:card" content="summary">
  <link rel="stylesheet" href="{prefix}assets/base.css">
  <link rel="stylesheet" href="{prefix}assets/site.css">
  <script src="{prefix}assets/config.js" defer></script>
  <script src="{prefix}assets/data.js" defer></script>
  <script src="{prefix}assets/app.js" defer></script>
</head>
<body class="{body_class}">
  <a class="skip-link" href="#main">Skip to content</a>
  {header}
  <main id="main">{main}</main>
  <footer class="site-footer">
    <div class="shell footer-grid">
      <div><p class="wordmark">Search Me</p><p class="muted">An evidence-first view of Rusty Parker's engineering work.</p></div>
      <nav aria-label="Footer"><a href="{prefix}projects/index.html">Projects</a><a href="{prefix}evidence.html">Evidence</a><a href="{prefix}about.html">About</a><a href="https://github.com/rusty0209" rel="noopener noreferrer">GitHub</a></nav>
      <p class="footer-note">Project records state their evidence status. Missing details are marked, not filled in.</p>
    </div>
  </footer>
</body>
</html>
"""
    )


def site_header(prefix: str, current: str) -> str:
    def item(label: str, href: str, key: str) -> str:
        active = ' aria-current="page"' if key == current else ""
        return f'<a href="{prefix}{href}"{active}>{label}</a>'

    return textwrap.dedent(
        f"""
        <header class="site-header">
          <div class="shell header-inner">
            <a class="brand" href="{prefix}index.html" aria-label="Search Me home"><span class="brand-mark" aria-hidden="true"></span><span>Search Me</span></a>
            <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav">Menu</button>
            <nav id="site-nav" class="site-nav" aria-label="Primary">
              {item("Search", "search.html", "search")}
              {item("Ask", "ask.html", "ask")}
              {item("Projects", "projects/index.html", "projects")}
              {item("Evidence", "evidence.html", "evidence")}
              {item("About", "about.html", "about")}
            </nav>
            <span class="api-state" data-api-state="checking">Static search</span>
          </div>
        </header>
        """
    ).strip()


def find(doc: dict[str, Any], key: str) -> dict[str, Any] | None:
    return get_section(doc, SECTION_PATTERNS[key])


def section_panel(label: str, section: dict[str, Any] | None, empty: str, ident: str) -> str:
    if section is None:
        body = f'<p class="record-empty">{html.escape(empty)}</p>'
    else:
        body = section["html"] or f'<p class="record-empty">{html.escape(empty)}</p>'
    return textwrap.dedent(
        f"""
        <section class="record-panel" aria-labelledby="{ident}">
          <div class="record-panel__head"><h2 class="eyebrow" id="{ident}">{html.escape(label)}</h2><span class="record-panel__rule"></span></div>
          <div class="prose">{body}</div>
        </section>
        """
    ).strip()


def project_page(doc: dict[str, Any], all_docs: dict[str, dict[str, Any]]) -> str:
    prefix = "../"
    title = doc["title"]
    description = doc["summary"][:180] or f"Public project record for {title}."
    canonical = f"{SITE_URL}/projects/{doc['slug']}.html"
    problem = find(doc, "problem")
    approach = find(doc, "approach")
    architecture = find(doc, "architecture")
    verification = find(doc, "verification")
    links = doc["urls"] + ([doc["source_url"]] if doc["source_url"] else [])
    links_html = "".join(
        f'<li><a href="{html.escape(url)}" rel="noopener noreferrer">{html.escape(url)}</a></li>'
        for url in links
    ) or '<li class="muted">No public repository or external link is recorded in this document.</li>'
    related = [all_docs[item] for item in doc["related_docs"] if item in all_docs and all_docs[item]["doc_type"] != "project"]
    related_html = "".join(
        f'<li><a href="{prefix}evidence.html?doc={html.escape(item["doc_id"])}">{html.escape(item["title"])}</a></li>'
        for item in related[:4]
    ) or '<li class="muted">No related public records are listed.</li>'

    if doc["claim_status"] == "verified":
        outcome_lead = "The corpus marks this record verified. Only outcomes written in the record are repeated here."
    elif doc["claim_status"] == "needs_evidence":
        outcome_lead = "No independently verified outcome metrics are recorded. The source is marked needs_evidence."
    else:
        outcome_lead = "No independently verified outcome metrics are recorded. The claims in this source are user-provided."
    verification_html = verification["html"] if verification else '<p class="record-empty">No separate verification note is recorded.</p>'

    used_ids = {section["id"] for section in [problem, approach, architecture, verification] if section}
    extra_sections = [section for section in doc["sections"] if section["id"] not in used_ids]
    extra_html = "".join(
        f'<section class="record-section"><h2 id="{section["id"]}">{html.escape(section["heading"])}</h2><div class="prose">{section["html"]}</div></section>'
        for section in extra_sections
    ) or '<p class="record-empty">The selected record panels contain the full document.</p>'

    main = textwrap.dedent(
        f"""
        <article class="project-detail">
          <header class="project-hero shell">
            <nav class="breadcrumb" aria-label="Breadcrumb"><a href="{prefix}projects/index.html">Projects</a><span aria-hidden="true">/</span><span>{html.escape(title)}</span></nav>
            <div class="project-hero__grid">
              <div>
                <p class="eyebrow"><span class="signal-dot"></span>Project record · {html.escape(doc['period'] or 'period not recorded')}</p>
                <h1>{html.escape(title)}</h1>
                <p class="lede">{html.escape(doc['summary'])}</p>
                <div class="badge-row">{status_badge(doc['claim_status'])}{grade_badge(doc['evidence_grade'])}<span class="badge badge--neutral">{html.escape(doc['doc_type'])}</span></div>
              </div>
              <aside class="project-facts" aria-label="Project facts">
                <div><span class="fact-label">Claim status</span><strong>{html.escape(doc['claim_status'].replace('_', ' '))}</strong></div>
                <div><span class="fact-label">Evidence grade</span><strong>{html.escape(doc['evidence_grade'])}</strong></div>
                <div><span class="fact-label">Last updated</span><strong>{html.escape(doc['updated_at'] or 'not recorded')}</strong></div>
                <div><span class="fact-label">Public source</span><strong>{html.escape(doc['source_path'])}</strong></div>
              </aside>
            </div>
          </header>

          <div class="shell project-layout">
            <div class="project-main">
              {section_panel("Problem", problem, "No separate problem statement is recorded in this public source.", "problem-panel")}
              {section_panel("Approach", approach, "No separate approach section is recorded. Read the complete record below.", "approach-panel")}
              {section_panel("Architecture", architecture, "No architecture section is recorded in this document.", "architecture-panel")}
              <section class="record-panel" aria-labelledby="outcomes-heading">
                <div class="record-panel__head"><h2 class="eyebrow" id="outcomes-heading">Verified outcomes</h2><span class="record-panel__rule"></span></div>
                <div class="prose">
                  <p class="outcome-callout">{html.escape(outcome_lead)}</p>
                  {verification_html}
                </div>
              </section>

              <section class="record-panel" aria-labelledby="complete-record-heading">
                <div class="record-panel__head"><h2 class="eyebrow" id="complete-record-heading">Complete public record</h2><span class="record-panel__rule"></span></div>
                <div>{extra_html}</div>
              </section>
            </div>

            <aside class="project-aside">
              <section class="aside-card" aria-labelledby="tech-heading">
                <h2 id="tech-heading">Technologies</h2>
                <ul class="tech-list">{tech_list(doc['technologies']) or '<li class="muted">None recorded.</li>'}</ul>
              </section>
              <section class="aside-card" aria-labelledby="links-heading">
                <h2 id="links-heading">Public links</h2>
                <ul class="link-list">{links_html}</ul>
              </section>
              <section class="aside-card" aria-labelledby="related-heading">
                <h2 id="related-heading">Related evidence</h2>
                <ul class="link-list">{related_html}</ul>
              </section>
              <p class="aside-note">This page is generated from a public knowledge record. It does not add outcomes, repository links, or production claims that the record does not contain.</p>
            </aside>
          </div>
        </article>
        <script type="application/ld+json">{json.dumps({
            "@context": "https://schema.org",
            "@type": "TechArticle",
            "headline": title,
            "description": description,
            "dateModified": doc["updated_at"] or None,
            "author": {"@type": "Person", "name": OWNER},
            "keywords": doc["technologies"],
            "url": canonical,
        }, ensure_ascii=False)}</script>
        """
    ).strip()
    return shell(
        title=f"{title} · {SITE_NAME}",
        description=description,
        canonical=canonical,
        body_class="page-project",
        header=site_header(prefix, "projects"),
        main=main,
        prefix=prefix,
    )


def project_index(projects: list[dict[str, Any]]) -> str:
    prefix = "../"
    cards = "\n".join(project_card(doc, prefix) for doc in projects)
    techs = sorted({tech for doc in projects for tech in doc["technologies"]}, key=str.lower)
    options = "".join(f'<option value="{html.escape(tech.lower(), quote=True)}">{html.escape(tech)}</option>' for tech in techs)
    main = textwrap.dedent(
        f"""
        <header class="page-hero shell">
          <p class="eyebrow"><span class="signal-dot"></span>Project catalog</p>
          <h1>Work you can inspect,<br><span class="muted">not just a list of claims.</span></h1>
          <p class="lede">Each record states its evidence grade and claim status. Open one to see the problem, approach, architecture, and what the record does or does not verify.</p>
        </header>
        <section class="shell catalog" aria-labelledby="catalog-heading">
          <h2 id="catalog-heading" class="sr-only">All projects</h2>
          <div class="filter-bar">
            <label class="field"><span class="sr-only">Search projects</span><input id="project-search" type="search" placeholder="Search projects, technologies, or periods" autocomplete="off"></label>
            <label class="field field--select"><span class="sr-only">Filter by technology</span><select id="project-tech"><option value="">All technologies</option>{options}</select></label>
            <label class="field field--select"><span class="sr-only">Filter by evidence grade</span><select id="project-grade"><option value="">All evidence grades</option><option>production</option><option>experiment</option><option>reference</option></select></label>
            <p class="result-count" id="project-count" aria-live="polite">{len(projects)} records</p>
          </div>
          <div id="project-grid" class="project-grid">{cards}</div>
          <p class="empty-state" id="project-empty" hidden>No project records match those filters.</p>
        </section>
        <script src="{prefix}assets/projects.js" defer></script>
        """
    ).strip()
    return shell(
        title=f"Project catalog · {SITE_NAME}",
        description="A searchable catalog of Rusty Parker's engineering project records, each labeled by evidence grade and claim status.",
        canonical=f"{SITE_URL}/projects/",
        body_class="page-projects",
        header=site_header(prefix, "projects"),
        main=main,
        prefix=prefix,
    )


def write_site_files(docs: list[dict[str, Any]]) -> None:
    FRONTEND.mkdir(parents=True, exist_ok=True)
    (FRONTEND / "projects").mkdir(parents=True, exist_ok=True)
    data = {
        "schema_version": 1,
        "site_name": SITE_NAME,
        "owner": OWNER,
        "site_url": SITE_URL,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "documents": docs,
    }
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (FRONTEND / "assets" / "data.js").write_text(
        "/* Generated by scripts/build_frontend.py from public knowledge records. */\n"
        f"window.SEARCH_ME_DATA={payload};\n",
        encoding="utf-8",
    )
    projects = sorted([doc for doc in docs if doc["doc_type"] == "project"], key=lambda item: item["title"].lower())
    by_id = {doc["doc_id"]: doc for doc in docs}
    (FRONTEND / "projects" / "index.html").write_text(project_index(projects), encoding="utf-8")
    for doc in projects:
        (FRONTEND / "projects" / f"{doc['slug']}.html").write_text(project_page(doc, by_id), encoding="utf-8")

    urls = [
        f"{SITE_URL}/",
        f"{SITE_URL}/search.html",
        f"{SITE_URL}/ask.html",
        f"{SITE_URL}/projects/",
        f"{SITE_URL}/evidence.html",
        f"{SITE_URL}/about.html",
    ] + [f"{SITE_URL}/projects/{doc['slug']}.html" for doc in projects]
    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    sitemap += "".join(f"  <url><loc>{html.escape(url)}</loc></url>\n" for url in urls)
    sitemap += "</urlset>\n"
    (FRONTEND / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (FRONTEND / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (FRONTEND / ".nojekyll").write_text("", encoding="utf-8")
    (FRONTEND / "404.html").write_text(NO_404.replace("__BASE__", BASE_PATH), encoding="utf-8")
    print(f"Wrote {len(docs)} documents, {len(projects)} project pages, sitemap, robots.txt")


NO_404 = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page not found · Search Me</title><meta name="robots" content="noindex">
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#101110;color:#f1eee5;font:16px/1.6 ui-sans-serif,system-ui,sans-serif}.wrap{max-width:34rem;padding:2rem}a{color:#ff8b5b}h1{font-size:clamp(2rem,7vw,4rem);line-height:.95;letter-spacing:-.05em;margin:.4rem 0 1rem}p{color:#aaa69b}</style>
</head><body><main class="wrap"><p>404 · Search Me</p><h1>That record isn't here.</h1><p>The page may have moved, or the project record does not exist. Return to the <a href="__BASE__">search home</a> or browse the <a href="__BASE__projects/">project catalog</a>.</p></main></body></html>
"""


if __name__ == "__main__":
    documents = load_documents()
    write_site_files(documents)
