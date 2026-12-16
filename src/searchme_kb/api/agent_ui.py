"""Minimal no-build research console for the investigation endpoint.

The page is served by the API so the trace can be inspected without a separate frontend
build. It sends only the visitor's question; credentials remain server-side.
"""

AGENT_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Search Me - Investigation Trace</title>
<style>
  :root {
    color-scheme: light dark;
    --bg: #f6f5f1;
    --panel: #fffefb;
    --ink: #1d2523;
    --muted: #5c6763;
    --line: #d7dcd7;
    --accent: #1f5b4b;
    --warn: #8a4b15;
    --bad: #8c2d2d;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font: 15px/1.55 ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif;
  }
  main { max-width: 1180px; margin: 0 auto; padding: 32px 20px 64px; }
  h1 { font-size: 1.7rem; margin: 0 0 6px; letter-spacing: -0.02em; }
  h2 { font-size: 1rem; margin: 0 0 12px; text-transform: uppercase; letter-spacing: .07em; }
  h3 { font-size: .9rem; margin: 0 0 6px; }
  p { margin: 0 0 10px; }
  .lede { color: var(--muted); max-width: 760px; margin-bottom: 22px; }
  form, .panel {
    background: var(--panel); border: 1px solid var(--line); border-radius: 14px;
    padding: 18px; margin-bottom: 18px;
  }
  textarea {
    width: 100%; min-height: 92px; resize: vertical; padding: 12px;
    border: 1px solid var(--line); border-radius: 10px; background: transparent;
    color: inherit; font: inherit;
  }
  .controls { display: flex; gap: 10px; align-items: center; margin-top: 12px; flex-wrap: wrap; }
  button {
    border: 1px solid var(--accent); background: var(--accent); color: #fff;
    padding: 9px 14px; border-radius: 9px; font: inherit; cursor: pointer;
  }
  button.secondary { background: transparent; color: var(--accent); }
  button:disabled { opacity: .55; cursor: wait; }
  .examples { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
  .examples button { background: transparent; color: var(--muted); border-color: var(--line); font-size: .88rem; }
  .meta { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
  .pill { border: 1px solid var(--line); border-radius: 999px; padding: 3px 9px; font-size: .82rem; color: var(--muted); }
  .pill.ok { color: var(--accent); border-color: var(--accent); }
  .pill.partial { color: var(--warn); border-color: var(--warn); }
  .pill.bad { color: var(--bad); border-color: var(--bad); }
  .grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
  .stack { display: grid; gap: 10px; }
  .card { border: 1px solid var(--line); border-radius: 10px; padding: 12px; background: color-mix(in srgb, var(--panel) 88%, var(--bg)); }
  .muted { color: var(--muted); }
  .small { font-size: .84rem; }
  .answer { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; font: inherit; }
  details { border-top: 1px solid var(--line); padding: 10px 0; }
  details:first-child { border-top: 0; }
  summary { cursor: pointer; font-weight: 600; }
  ul { margin: 6px 0 0; padding-left: 20px; }
  code { font-size: .85em; overflow-wrap: anywhere; }
  .ok { color: var(--accent); }
  .warn { color: var(--warn); }
  .bad { color: var(--bad); }
  a { color: var(--accent); }
  @media (max-width: 780px) { .grid { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<main>
  <h1>Investigation trace</h1>
  <p class="lede">Ask a question about Rusty's documented experience. The agent plans research subquestions, retrieves passages, rejects weak matches, cross-checks support, and separates verified facts from interpretation.</p>

  <form id="ask-form">
    <label for="query"><strong>Question</strong></label>
    <textarea id="query" name="query" required maxlength="2000">Why would Rusty be a strong candidate for a search engineering role?</textarea>
    <div class="controls">
      <button id="run" type="submit">Investigate</button>
      <span id="state" class="small muted">Ready</span>
    </div>
    <div class="examples">
      <button type="button" data-q="What evidence demonstrates experience building LLM applications?">LLM applications</button>
      <button type="button" data-q="What has Rusty built involving information retrieval and ranking?">Retrieval and ranking</button>
      <button type="button" data-q="What are the strongest examples of end-to-end software engineering?">End-to-end engineering</button>
      <button type="button" data-q="What technical gaps should an interviewer investigate?">Evidence gaps</button>
    </div>
  </form>

  <section id="result" hidden>
    <div class="panel">
      <div id="meta" class="meta"></div>
      <h2>Answer</h2>
      <pre id="answer" class="answer"></pre>
    </div>
    <div class="panel">
      <h2>Final assessment</h2>
      <div class="grid">
        <div><h3 class="ok">Strengths</h3><div id="strengths" class="stack"></div></div>
        <div><h3 class="warn">Limitations</h3><div id="limitations" class="stack"></div></div>
        <div><h3 class="bad">Evidence gaps</h3><div id="gaps" class="stack"></div></div>
      </div>
    </div>
    <div class="panel"><h2>Questions and retrieval results</h2><div id="questions" class="stack"></div></div>
    <div class="panel"><h2>Evidence selected</h2><div id="selected" class="stack"></div></div>
    <div class="panel"><h2>Evidence rejected</h2><div id="rejected" class="stack"></div></div>
    <div class="panel"><h2>Cross-checks</h2><div id="checks" class="stack"></div></div>
    <div class="panel"><h2>Remaining uncertainties</h2><div id="uncertainties" class="stack"></div></div>
    <div class="panel"><h2>Raw response</h2><details><summary>Show JSON</summary><pre id="raw" class="answer small"></pre></details></div>
  </section>
</main>
<script>
const $ = (id) => document.getElementById(id);
const form = $("ask-form");
const query = $("query");
const run = $("run");
const state = $("state");

function node(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}
function add(parent, tag, className, text) {
  const item = node(tag, className, text);
  parent.appendChild(item);
  return item;
}
function pill(text, kind) {
  return node("span", "pill " + (kind || ""), text);
}
function list(items, fallback) {
  const wrap = node("div", "stack");
  if (!items || !items.length) {
    add(wrap, "p", "muted small", fallback || "None.");
    return wrap;
  }
  for (const item of items) {
    const text = typeof item === "string" ? item : (item.statement || item.reason || JSON.stringify(item));
    add(wrap, "p", "small", text);
  }
  return wrap;
}
function evidenceCard(evidence, reason) {
  const card = node("div", "card");
  add(card, "h3", "", evidence.title || evidence.doc_id || "Untitled document");
  const labels = [
    evidence.claim_status || "unknown claim status",
    evidence.evidence_grade || "unknown grade",
    evidence.support_label || "unknown support"
  ];
  if (reason) labels.push("rejected: " + reason);
  add(card, "p", "small muted", labels.join(" · "));
  add(card, "p", "small", "Chunk " + evidence.chunk_id + " · " + (evidence.section_heading || evidence.locator || "no section"));
  add(card, "p", "small", (evidence.text || "").slice(0, 520));
  if (evidence.source_url) {
    const p = add(card, "p", "small");
    const a = add(p, "a", "", evidence.source_url);
    a.href = /^https?:\/\//.test(evidence.source_url) ? evidence.source_url : "#";
    a.target = "_blank";
    a.rel = "noreferrer";
  }
  return card;
}

function render(data) {
  $("result").hidden = false;
  const meta = $("meta");
  meta.replaceChildren();
  const kind = data.status === "answered" ? "ok" : (data.status === "partial" ? "partial" : "bad");
  meta.appendChild(pill(data.status.replaceAll("_", " "), kind));
  meta.appendChild(pill((data.counts.subquestions || 0) + " subquestions"));
  meta.appendChild(pill((data.counts.retrieved_results || 0) + " retrieved"));
  meta.appendChild(pill((data.counts.evidence_selected || 0) + " selected"));
  meta.appendChild(pill((data.counts.evidence_rejected || 0) + " rejected"));
  meta.appendChild(pill((data.counts.conflicts || 0) + " conflicts"));
  $("answer").textContent = data.answer || "";

  $("strengths").replaceChildren(list(data.assessment && data.assessment.strengths, "No supportable strengths found."));
  $("limitations").replaceChildren(list(data.assessment && data.assessment.limitations));
  $("gaps").replaceChildren(list(data.assessment && data.assessment.evidence_gaps));

  const questions = $("questions");
  questions.replaceChildren();
  const rounds = (data.trace && data.trace.retrieval_rounds) || [];
  if (!rounds.length) add(questions, "p", "muted small", "No questions were run.");
  for (const round of rounds) {
    const details = node("details");
    const summary = node("summary", "", round.subquestion_id + ": " + round.question + " (" + round.selected_chunk_ids.length + " selected)");
    details.appendChild(summary);
    add(details, "p", "small muted", "Query: " + round.retrieval_query);
    for (const hit of round.retrieved || []) {
      const row = add(details, "p", "small");
      row.textContent = "#" + hit.rank + " " + hit.doc_id + " · " + hit.support_label + " · score " + hit.score + (hit.selected ? " · selected" : " · rejected (" + hit.rejection_reason + ")");
    }
    questions.appendChild(details);
  }

  const selected = $("selected");
  selected.replaceChildren();
  for (const evidence of (data.evidence && data.evidence.selected) || []) selected.appendChild(evidenceCard(evidence));

  const rejected = $("rejected");
  rejected.replaceChildren();
  for (const entry of (data.evidence && data.evidence.rejected) || []) rejected.appendChild(evidenceCard(entry.evidence, entry.reason));
  if (!rejected.children.length) add(rejected, "p", "muted small", "No retrieved chunk was rejected.");

  const checks = $("checks");
  checks.replaceChildren();
  for (const check of (data.trace && data.trace.cross_checks) || []) {
    add(checks, "p", "small", check.claim_ref + " · " + check.result + " · " + check.check);
  }

  $("uncertainties").replaceChildren(list((data.trace && data.trace.remaining_uncertainties) || []));
  $("raw").textContent = JSON.stringify(data, null, 2);
}

async function investigate(question) {
  run.disabled = true;
  state.textContent = "Investigating...";
  state.className = "small muted";
  try {
    const response = await fetch("/api/agent/investigate", {
      method: "POST",
      headers: {"content-type": "application/json"},
      body: JSON.stringify({query: question, top_k_per_question: 4, max_subquestions: 6})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || ("HTTP " + response.status));
    render(data);
    state.textContent = "Complete";
  } catch (error) {
    state.textContent = error.message;
    state.className = "small bad";
  } finally {
    run.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = query.value.trim();
  if (question) investigate(question);
});
for (const button of document.querySelectorAll("[data-q]")) {
  button.addEventListener("click", () => {
    query.value = button.getAttribute("data-q");
    query.focus();
  });
}
</script>
</body>
</html>
"""
