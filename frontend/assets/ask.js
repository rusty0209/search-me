(function () {
  "use strict";
  const S = window.SearchMe;
  if (!S) return;
  const form = document.getElementById("ask-form");
  const input = document.getElementById("ask-question");
  const submit = document.getElementById("ask-submit");
  const traceBox = document.getElementById("ask-synthesize");
  const conversation = document.getElementById("conversation");
  const initial = document.getElementById("ask-initial");
  if (!form || !input || !conversation) return;

  const HEADINGS = new Set([
    "confirmed facts (documents marked verified)",
    "reported claims (user-provided; not independently verified)",
    "candidate passages (local keyword matches)",
    "reasonable interpretation (not a source claim)",
    "cross-check warning (unresolved)",
    "limitations",
    "evidence gaps"
  ]);

  function markerIndexMap(citations) {
    const map = new Map();
    (citations || []).forEach((citation, index) => {
      if (citation && citation.marker) map.set(citation.marker, index + 1);
    });
    return map;
  }

  function answerHtml(text, citations) {
    const markers = markerIndexMap(citations);
    const lines = String(text || "").split(/\r?\n/);
    const out = [];
    let inList = false;
    const closeList = () => { if (inList) { out.push("</ul>"); inList = false; } };
    lines.forEach((line) => {
      const trimmed = line.trim();
      if (!trimmed) { closeList(); return; }
      if (/^evidence brief:/i.test(trimmed)) { closeList(); out.push("<h4>" + S.escapeHtml(trimmed) + "</h4>"); return; }
      if (HEADINGS.has(trimmed.toLowerCase())) { closeList(); out.push("<h4>" + S.escapeHtml(trimmed) + "</h4>"); return; }
      const withCitations = S.escapeHtml(trimmed).replace(/\[chunk:([^\]]+)\]/g, (whole, id) => {
        const n = markers.get("[chunk:" + id + "]");
        if (!n) return '<span class="cite cite--unknown" title="Citation was not returned for this marker">?</span>';
        return '<a class="cite" href="#citation-' + n + '" data-cite-open="' + n + '" aria-label="Jump to citation ' + n + '">' + n + "</a>";
      });
      if (/^[-*]\s+/.test(trimmed)) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push("<li>" + withCitations.replace(/^[-*]\s+/, "") + "</li>");
      } else {
        closeList();
        out.push("<p>" + withCitations + "</p>");
      }
    });
    closeList();
    return out.join("");
  }

  function itemText(item) {
    if (item == null) return "";
    if (typeof item === "string") return item;
    if (typeof item === "object") {
      const value = item.statement || item.description || item.summary || item.reason || item.text || item.check;
      if (value) return String(value);
      try { return JSON.stringify(item); } catch (_) { return "Structured item"; }
    }
    return String(item);
  }

  function itemList(items, fallback) {
    if (!Array.isArray(items) || !items.length) return '<p class="muted">' + S.escapeHtml(fallback || "None returned.") + "</p>";
    return items.map((item) => "<p>" + S.escapeHtml(itemText(item)) + "</p>").join("");
  }

  function citationCard(citation, index) {
    const number = index + 1;
    const section = citation.section_heading || (Array.isArray(citation.section_path) ? citation.section_path.join(" › ") : citation.section_path) || "section not recorded";
    const external = citation.source_url && S.isHttp(citation.source_url) ? citation.source_url : "";
    const doc = S.docMap.get(citation.doc_id);
    const recordHref = doc ? S.docUrl(doc) : S.root + "evidence.html?doc=" + encodeURIComponent(citation.doc_id || "");
    return '<article class="citation-card" id="citation-' + number + '">' +
      '<div class="citation-card__top"><span class="citation-card__num">' + number + "</span><div>" +
        "<h4>" + S.escapeHtml(citation.title || citation.doc_id || "Untitled source") + "</h4>" +
        '<div class="citation-card__meta">' +
          (citation.claim_status ? S.statusBadge(citation.claim_status) : "") +
          (citation.evidence_grade ? S.gradeBadge(citation.evidence_grade) : "") +
          (citation.support_label ? S.badge(S.label(citation.support_label), "neutral") : "") +
        "</div>" +
        '<p class="citation-card__source">' + S.escapeHtml(section) +
          (citation.locator ? " · " + S.escapeHtml(citation.locator) : "") +
          ' · <a href="' + S.escapeHtml(recordHref) + '">' + S.escapeHtml(citation.doc_id || "record") + "</a></p>" +
      "</div></div>" +
      '<details class="source-passage"><summary>Open source passage</summary><p>' + S.escapeHtml(citation.passage || "No passage was returned.") + "</p>" +
        (external ? '<p><a href="' + S.escapeHtml(external) + '" rel="noopener noreferrer">External source</a></p>' : "") +
        (Array.isArray(citation.scope_warnings) && citation.scope_warnings.length ? "<p>" + S.escapeHtml(citation.scope_warnings.join(" ")) + "</p>" : "") +
      "</details></article>";
  }

  function traceHtml(data) {
    const trace = data.trace || {};
    const rounds = Array.isArray(trace.retrieval_rounds) ? trace.retrieval_rounds : [];
    const rejected = (data.evidence && Array.isArray(data.evidence.rejected)) ? data.evidence.rejected : [];
    const checks = Array.isArray(trace.cross_checks) ? trace.cross_checks : [];
    const conflicts = Array.isArray(trace.conflicts) ? trace.conflicts : [];
    const uncertainties = Array.isArray(trace.remaining_uncertainties) ? trace.remaining_uncertainties : [];
    const notes = trace.notes && typeof trace.notes === "object" ? trace.notes : {};
    let body = '<div class="trace-body">';
    body += '<p class="trace-note"><strong>Selection rule.</strong> ' + S.escapeHtml(notes.selection_rule || "The investigation workflow selected and rejected evidence before producing the brief.") + "</p>";
    rounds.forEach((round, index) => {
      const hits = Array.isArray(round.retrieved) ? round.retrieved : [];
      body += '<details class="trace-round"><summary>Question ' + (index + 1) + ": " + S.escapeHtml(round.question || "untitled question") + " · " + (Array.isArray(round.selected_chunk_ids) ? round.selected_chunk_ids.length : 0) + " selected</summary>" +
        '<div class="trace-round__body"><p class="trace-round__query">Retrieval query: ' + S.escapeHtml(round.retrieval_query || "not recorded") + "</p><div class=\"trace-hits\">" +
        hits.map((hit) => '<div class="trace-hit" data-selected="' + (hit.selected ? "true" : "false") + '">' +
          '<span class="trace-hit__rank">#' + S.escapeHtml(hit.rank == null ? "?" : hit.rank) + "</span>" +
          '<span class="trace-hit__id">' + S.escapeHtml(hit.doc_id || "unknown") + " · " + S.escapeHtml(hit.support_label || "unlabeled") + " · score " + S.escapeHtml(hit.score == null ? "—" : hit.score) + "</span>" +
          '<span class="trace-hit__state">' + (hit.selected ? "selected" : "rejected" + (hit.rejection_reason ? ": " + S.escapeHtml(hit.rejection_reason) : "")) + "</span>" +
        "</div>").join("") +
        "</div></div></details>";
    });
    if (!rounds.length) body += '<p class="trace-note">No retrieval rounds were returned.</p>';
    if (rejected.length) {
      body += '<details class="trace-round"><summary>Rejected evidence · ' + rejected.length + "</summary><div class=\"trace-round__body\"><div class=\"trace-list\">" +
        rejected.map((entry) => '<p class="trace-note"><strong>' + S.escapeHtml(entry.evidence && entry.evidence.title || "Untitled record") + ".</strong> " + S.escapeHtml(entry.reason || "No reason returned.") + "</p>").join("") +
        "</div></div></details>";
    }
    if (checks.length) {
      body += '<details class="trace-round"><summary>Cross-checks · ' + checks.length + "</summary><div class=\"trace-round__body\"><div class=\"trace-list\">" +
        checks.map((check) => '<p class="trace-note"><strong>' + S.escapeHtml(check.claim_ref || check.chunk_id || "claim") + ".</strong> " + S.escapeHtml(check.check || "") + " · " + S.escapeHtml(check.result || "no result") + (check.independent_verification === false ? " · no independent verification" : "") + "</p>").join("") +
        "</div></div></details>";
    }
    if (conflicts.length || uncertainties.length) {
      body += '<details class="trace-round"><summary>Uncertainties · ' + (conflicts.length + uncertainties.length) + "</summary><div class=\"trace-round__body\"><div class=\"trace-list\">" +
        conflicts.map((item) => '<p class="trace-note"><strong>Conflict.</strong> ' + S.escapeHtml(itemText(item)) + "</p>").join("") +
        uncertainties.map((item) => '<p class="trace-note"><strong>Uncertainty.</strong> ' + S.escapeHtml(itemText(item)) + "</p>").join("") +
        "</div></div></details>";
    }
    const noteKeys = Object.keys(notes).filter((key) => key !== "selection_rule" && typeof notes[key] === "string" && notes[key]);
    if (noteKeys.length) {
      body += '<details class="trace-round"><summary>Workflow notes</summary><div class="trace-round__body"><div class="trace-list">' +
        noteKeys.map((key) => '<p class="trace-note"><strong>' + S.escapeHtml(S.label(key)) + ".</strong> " + S.escapeHtml(typeof notes[key] === "string" ? notes[key] : itemText(notes[key])) + "</p>").join("") +
        "</div></div></details>";
    }
    body += "</div>";
    return '<details class="trace"><summary>Research trace · ' + rounds.length + (rounds.length === 1 ? " round" : " rounds") + " · " + rejected.length + " rejected</summary>" + body + "</details>";
  }

  function sufficiency(data) {
    const status = data.status || "unknown";
    const labels = {
      answered: ["Answered from selected evidence", "The workflow returned a brief. Check the cited passages, limitations, and evidence gaps before treating it as complete."],
      partial: ["Partial evidence", "The workflow found some support, but the evidence does not cover the whole question. Read the gaps before relying on the answer."],
      insufficient_evidence: ["Insufficient evidence", "No selected passage supported an answer. The absence of an answer is the result, not a failure to hide."]
    };
    const chosen = labels[status] || [S.label(status), "The workflow returned a status this interface does not map. Inspect the assessment and trace below."];
    return '<div class="sufficiency" data-level="' + S.escapeHtml(status) + '"><span class="sufficiency__mark" aria-hidden="true"></span><div><h3>Evidence sufficiency · ' + S.escapeHtml(chosen[0]) + "</h3><p>" + S.escapeHtml(chosen[1]) + " This is the workflow status, not a truth score.</p></div></div>";
  }

  function assessmentHtml(data) {
    const assessment = data.assessment || {};
    return '<section class="answer-section" aria-labelledby="assessment-heading"><div class="answer-section__head"><h3 id="assessment-heading">Assessment</h3></div><div class="assessment-grid">' +
      "<div><h4>Strengths</h4>" + itemList(assessment.strengths, "No supportable strengths found.") + "</div>" +
      "<div><h4>Limitations</h4>" + itemList(assessment.limitations, "None returned.") + "</div>" +
      "<div><h4>Evidence gaps</h4>" + itemList(assessment.evidence_gaps, "None returned.") + "</div>" +
    "</div></section>";
  }

  function citationsHtml(citations) {
    if (!citations || !citations.length) return '<section class="answer-section"><div class="answer-section__head"><h3>Citations</h3></div><p class="muted">No citations were returned.</p></section>';
    return '<section class="answer-section" aria-labelledby="citations-heading"><div class="answer-section__head"><h3 id="citations-heading">Citations <span class="muted">' + citations.length + "</span></h3></div><div class=\"citation-list\">" + citations.map(citationCard).join("") + "</div></section>";
  }

  function synthesisHtml(data) {
    const synth = data.model_synthesis;
    if (!synth) return "";
    if (synth.status === "ok") {
      return '<section class="answer-body" aria-label="Model summary"><h4>Model summary</h4><p>' + S.escapeHtml(synth.text || "") + '</p><p class="muted">Written by ' + S.escapeHtml((synth.provider || "model") + " / " + (synth.model || "")) + '. ' + S.escapeHtml(synth.note || "") + "</p></section>";
    }
    const reason = synth.status === "skipped" ? "Skipped" : synth.status === "withheld_unverified" ? "Summary withheld" : "Model summary unavailable";
    return '<div class="status-banner status-banner--error" role="alert"><div><strong>' + reason + ".</strong> " + S.escapeHtml(synth.error || "The answer model did not respond.") + " The evidence investigation above is unaffected; no summary was generated.</div></div>";
  }

  function apiErrorHtml(error) {
    const body = error && error.payload || {};
    const message = (body.error && body.error.message) || (typeof body.detail === "string" ? body.detail : "") || "The API returned an error.";
    const requestId = body.error && body.error.request_id;
    return '<div class="assistant-head"><div class="assistant-head__title">Request failed</div></div><div class="assistant-body"><div class="status-banner status-banner--error" role="alert"><div><strong>The API answered with an error (HTTP ' + S.escapeHtml(String(error.status)) + ").</strong> " + S.escapeHtml(message) + (requestId ? " Request ID: " + S.escapeHtml(requestId) + "." : "") + " No answer was generated, and no demo content is shown in its place.</div></div></div>";
  }

  function agentHtml(data) {
    const citations = Array.isArray(data.citations) ? data.citations : [];
    const counts = data.counts || {};
    return '<div class="assistant-head"><div class="assistant-head__title"><span class="signal-dot" aria-hidden="true"></span>Evidence investigation</div><div class="assistant-meta">' +
        S.statusBadge(data.status || "unknown") +
        S.badge((counts.evidence_selected || 0) + " selected", "neutral") +
        S.badge((counts.conflicts || 0) + " conflicts", "neutral") +
      "</div></div><div class=\"assistant-body\">" +
      sufficiency(data) +
      '<div class="answer-body">' + answerHtml(data.answer, citations) + "</div>" +
      synthesisHtml(data) +
      assessmentHtml(data) +
      citationsHtml(citations) +
      traceHtml(data) +
    "</div>";
  }

  function demoCitation(result, index) {
    const doc = result._doc || S.docMap.get(result.doc_id) || {};
    return {
      marker: "[chunk:demo-" + (index + 1) + "]",
      chunk_id: "demo-" + (index + 1),
      doc_id: result.doc_id,
      title: result.title,
      section_heading: Array.isArray(result.section_path) ? result.section_path.join(" › ") : result.section_path,
      section_path: result.section_path,
      passage: result.text,
      claim_status: result.claim_status || doc.claim_status,
      evidence_grade: result.evidence_grade || doc.evidence_grade,
      support_label: "static BM25 match",
      scope_warnings: ["Static keyword match only. Not generated, grounded, or assessed by a language model."]
    };
  }

  function demoHtml(query, reason, isStatic) {
    const results = S.localSearch(query, {}, { top_k: 4 });
    const citations = results.map(demoCitation);
    const lines = [];
    lines.push("Static evidence brief: " + query, "");
    lines.push("Candidate passages (local keyword matches)", "- These are records to inspect, not confirmed facts or generated claims.");
    if (results.length) {
      results.forEach((result, index) => {
        const section = Array.isArray(result.section_path) ? result.section_path.join(" › ") : (result.section_path || "section");
        lines.push("- “" + result.text + "” — " + result.title + ", " + section + " " + citations[index].marker);
      });
    } else {
      lines.push("- No public record shared enough specific terms with the question.");
    }
    lines.push("", "Limitations", "- No AI answer was generated and no agent trace exists. These are keyword matches only.");
    lines.push("- This is a BM25 keyword search over the static public corpus. It does not use embeddings, a language model, grounding, or cross-checks.");
    lines.push("", "Evidence gaps", "- Evidence sufficiency was not assessed by the backend.");
    const body = lines.join("\n");
    return '<div class="assistant-head"><div class="assistant-head__title"><span class="signal-dot" aria-hidden="true"></span>Static evidence · no AI answer</div><div class="assistant-meta">' + S.statusBadge("needs_evidence") + S.badge("static", "neutral") + "</div></div><div class=\"assistant-body\">" +
      '<div class="status-banner status-banner--demo ask-demo-note" role="status"><div><strong>' + (isStatic ? "Static search, not an AI answer." : "Local backend not reachable.") + "</strong> " + S.escapeHtml(isStatic ? "This public site has no backend, so it cannot generate answers. Below are the best keyword matches (BM25) from the public knowledge export. Grounded AI answers run only on the local RAG backend; see the README." : (reason || "The local API could not be reached.") + " Showing static keyword matches instead. Start the backend as described in the README.") + '</div></div>' +
      '<div class="sufficiency" data-level="demo"><span class="sufficiency__mark" aria-hidden="true"></span><div><h3>Evidence sufficiency · Not assessed</h3><p>No backend evidence checks ran. Treat the records as leads to inspect, not as a supported conclusion.</p></div></div>' +
      '<div class="answer-body">' + answerHtml(body, citations) + "</div>" +
      citationsHtml(citations) +
      '<details class="trace"><summary>Research trace · unavailable in demo</summary><div class="trace-body"><p class="trace-note">No trace exists because the backend investigation workflow did not run. Run the local backend to get the investigation workflow and its trace.</p></div></details>' +
    "</div>";
  }

  function addUserTurn(question) {
    const turn = document.createElement("div");
    turn.className = "turn turn--user";
    turn.innerHTML = '<span class="turn__label">You</span><p>' + S.escapeHtml(question) + "</p>";
    conversation.appendChild(turn);
  }

  function addAssistantLoading() {
    const turn = document.createElement("div");
    turn.className = "turn turn--assistant";
    turn.setAttribute("role", "status");
    turn.innerHTML = '<div class="assistant-head"><div class="assistant-head__title"><span class="signal-dot" aria-hidden="true"></span>Investigating public records</div></div><div class="ask-loading"><span>Selecting evidence and checking the record…</span><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>';
    conversation.appendChild(turn);
    turn.scrollIntoView({ behavior: "smooth", block: "nearest" });
    return turn;
  }

  function addAssistantHtml(html) {
    const turn = document.createElement("div");
    turn.className = "turn turn--assistant";
    turn.innerHTML = html;
    conversation.appendChild(turn);
    turn.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function failureReason(error) {
    if (error && error.code === "not_configured") return "This site has no API base URL configured, so no request was sent.";
    if (error && error.code === "timeout") return "The API did not answer within the time limit.";
    return "The API could not be reached (it may be offline, waking up, or blocking this site by CORS).";
  }

  function askHtml(data) {
    const citations = Array.isArray(data.citations) ? data.citations : [];
    const model = data.model || {};
    const suff = data.evidence_sufficiency || {};
    const status = data.status || "unknown";
    const label = status === "withheld_unverified" ? "Answer withheld: not verified against the cited passages" : null;
    const by = model.answer_model ? "Written by " + (model.answer_provider || "model") + " / " + model.answer_model + " from the cited passages." : "";
    return '<div class="assistant-head"><div class="assistant-head__title"><span class="signal-dot" aria-hidden="true"></span>Answer from the record</div><div class="assistant-meta">' +
        S.statusBadge(status) + S.badge(citations.length + " citations", "neutral") +
      '</div></div><div class="assistant-body">' +
      sufficiency({ status: status === "withheld_unverified" ? "partial" : status }) +
      (label ? '<div class="status-banner status-banner--error" role="alert"><div><strong>' + S.escapeHtml(label) + ".</strong> " + S.escapeHtml((data.grounding && data.grounding.limitations) || "") + "</div></div>" : "") +
      '<div class="answer-body">' + answerHtml(data.answer, citations) + "</div>" +
      (by ? '<p class="muted">' + S.escapeHtml(by) + "</p>" : "") +
      (suff.reasons && suff.reasons.length ? '<p class="muted">Evidence check: ' + S.escapeHtml(suff.reasons.join("; ")) + "</p>" : "") +
      citationsHtml(citations) +
    "</div>";
  }

  function searchOnlyHtml(results, reason) {
    const citations = results.slice(0, 6).map((r, i) => ({
      marker: "[chunk:" + (r.chunk_id || i) + "]", chunk_id: r.chunk_id, doc_id: r.doc_id, title: r.title,
      section_path: r.section_path, section_heading: r.section_heading, source_url: r.source_url,
      locator: r.locator, passage: r.text, claim_status: r.claim_status, evidence_grade: r.evidence_grade,
      support_label: "search result"
    }));
    return '<div class="assistant-head"><div class="assistant-head__title">Search results only</div></div><div class="assistant-body">' +
      '<div class="status-banner status-banner--error" role="alert"><div><strong>No answer was generated.</strong> ' + S.escapeHtml(reason) + " Retrieval still works without the answer model, so the matching passages are listed below.</div></div>" +
      citationsHtml(citations) + "</div>";
  }

  async function answerWithoutModel(question, reason) {
    try {
      const found = await S.requestJson("/api/search", { method: "POST", body: { query: question, top_k: 6 }, timeout: 20000 });
      const results = Array.isArray(found.results) ? found.results : [];
      if (results.length) return searchOnlyHtml(results, reason);
    } catch (_) { /* fall through to the plain error */ }
    return null;
  }

  async function investigate(question) {
    if (!question) return;
    if (initial) initial.hidden = true;
    addUserTurn(question);
    const loading = addAssistantLoading();
    submit.disabled = true;
    input.setAttribute("aria-busy", "true");
    const traceMode = !!(traceBox && traceBox.checked);
    if (S.mode === "static") {
      loading.remove();
      addAssistantHtml(demoHtml(question, "", true));
      submit.disabled = false;
      input.removeAttribute("aria-busy");
      input.value = "";
      input.focus();
      return;
    }
    try {
      // Default: POST /api/ask (retrieval + answer model + citation grounding).
      // Optional: the slower investigation workflow, which returns a research trace.
      const payload = traceMode
        ? await S.requestJson("/api/agent/investigate", { method: "POST", body: { query: question }, timeout: 120000 })
        : await S.requestJson("/api/ask", { method: "POST", body: { query: question }, timeout: 120000 });
      loading.remove();
      addAssistantHtml(traceMode ? agentHtml(payload) : askHtml(payload));
    } catch (error) {
      loading.remove();
      if (error && error.status) {
        // The API is up but refused or failed the request (503 when the answer model is down,
        // 422, 429). Show the real reason. Offer search results when only generation failed.
        const body = error.payload || {};
        const message = (body.error && body.error.message) || (typeof body.detail === "string" ? body.detail : "") || "The API returned an error.";
        const fallback = !traceMode && error.status === 503 ? await answerWithoutModel(question, message) : null;
        addAssistantHtml(fallback || apiErrorHtml(error));
      } else {
        if (S.mode !== "static") S.setApiState("demo", "Static fallback");
        addAssistantHtml(demoHtml(question, failureReason(error), S.mode === "static"));
      }
    } finally {
      submit.disabled = false;
      input.removeAttribute("aria-busy");
      input.value = "";
      input.focus();
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    investigate(input.value.trim());
  });
  S.$$("[data-question]").forEach((button) => {
    button.addEventListener("click", () => {
      input.value = button.dataset.question || "";
      if (form.requestSubmit) form.requestSubmit();
      else form.dispatchEvent(new Event("submit", { cancelable: true }));
    });
  });
  document.addEventListener("click", (event) => {
    const link = event.target.closest("[data-cite-open]");
    if (!link) return;
    const card = document.getElementById("citation-" + link.dataset.citeOpen);
    const details = card && card.querySelector("details");
    if (details) details.open = true;
  });
  input.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      if (form.requestSubmit) form.requestSubmit();
    }
  });
})();
