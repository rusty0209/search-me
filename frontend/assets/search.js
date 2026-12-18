(function () {
  "use strict";
  const S = window.SearchMe;
  if (!S) return;
  const form = document.getElementById("search-form");
  const input = document.getElementById("search-input");
  const projectSelect = document.getElementById("filter-project");
  const typeSelect = document.getElementById("filter-type");
  const techSelect = document.getElementById("filter-tech");
  const results = document.getElementById("search-results");
  const status = document.getElementById("search-status");
  const meta = document.getElementById("results-meta");
  const empty = document.getElementById("search-empty");
  const reset = document.getElementById("filter-reset");
  const filterToggle = document.getElementById("filters-toggle");
  const filterPanel = document.querySelector(".filters");
  if (!form || !input || !results) return;
  if (filterToggle && filterPanel) {
    filterToggle.addEventListener("click", () => {
      const open = !filterPanel.classList.contains("is-open");
      filterPanel.classList.toggle("is-open", open);
      filterToggle.setAttribute("aria-expanded", String(open));
    });
  }

  const projects = S.docs.filter((doc) => doc.doc_type === "project").sort((a, b) => a.title.localeCompare(b.title));
  projects.forEach((doc) => {
    const option = document.createElement("option");
    option.value = doc.doc_id;
    option.textContent = doc.title;
    projectSelect.appendChild(option);
  });
  const types = Array.from(new Set(S.docs.map((doc) => doc.doc_type))).sort();
  types.forEach((type) => {
    const option = document.createElement("option");
    option.value = type;
    option.textContent = S.label(type);
    typeSelect.appendChild(option);
  });
  const technologies = Array.from(new Set(S.docs.flatMap((doc) => doc.technologies || []))).sort((a, b) => a.localeCompare(b));
  technologies.forEach((item) => {
    const option = document.createElement("option");
    option.value = item;
    option.textContent = item;
    techSelect.appendChild(option);
  });

  function filterBody() {
    const filters = {};
    if (projectSelect.value) filters.doc_ids = [projectSelect.value];
    if (typeSelect.value) filters.doc_types = [typeSelect.value];
    if (techSelect.value) filters.technologies = [techSelect.value];
    return filters;
  }

  function sectionPath(item) {
    if (Array.isArray(item.section_path)) return item.section_path.join(" › ");
    return item.section_path || item.section_heading || "";
  }

  function renderRows(items, query, isDemo) {
    if (!items.length) {
      results.innerHTML = "";
      if (empty) {
        empty.hidden = false;
        empty.innerHTML = "<strong>No evidence matched.</strong>Try a broader query, remove a filter, or inspect the project catalog.";
      }
      return;
    }
    if (empty) empty.hidden = true;
    results.innerHTML = items.map((item) => {
      const doc = S.docMap.get(item.doc_id);
      const href = doc ? S.docUrl(doc) : S.root + "evidence.html?doc=" + encodeURIComponent(item.doc_id || "");
      const claim = item.claim_status || (doc && doc.claim_status);
      const grade = item.evidence_grade || (doc && doc.evidence_grade);
      const path = sectionPath(item);
      return '<article class="result-card">' +
        '<span class="result-rank">' + String(item.rank || "").padStart(2, "0") + "</span>" +
        '<div class="result-main">' +
          '<h3 class="result-title"><a href="' + S.escapeHtml(href) + '">' + S.highlight(item.title || item.doc_id || "Untitled record", query) + "</a></h3>" +
          '<div class="result-meta">' +
            (claim ? S.statusBadge(claim) : "") + (grade ? S.gradeBadge(grade) : "") +
            (doc && doc.period ? "<span>" + S.escapeHtml(doc.period) + "</span>" : "") +
            "<span>" + S.escapeHtml(path || S.label(item.doc_id)) + "</span>" +
          "</div>" +
          '<p class="result-excerpt">' + S.highlight(item.text || "", query) + "</p>" +
          '<p class="result-source">Source: <a href="' + S.escapeHtml(href) + '">' + S.escapeHtml(item.doc_id || "record") + "</a>" +
            (item.score_type ? " · " + S.escapeHtml(item.score_type) : "") + "</p>" +
        "</div>" +
        '<div class="result-score"><span class="score-num">' + S.escapeHtml(S.resultScore(item)) + '</span><span class="score-label">' + (isDemo ? "BM25" : "Relevance") + "</span></div>" +
      "</article>";
    }).join("");
  }

  function setLoading(loading) {
    form.setAttribute("aria-busy", String(loading));
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = loading;
    if (loading) {
      if (empty) empty.hidden = true;
      results.innerHTML = '<div class="search-loading" aria-label="Searching"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>';
      if (status) status.innerHTML = "";
      if (meta) meta.textContent = "Searching";
    }
  }

  // Browser-side BM25 over the pre-generated public export. No server and no AI model is involved.
  function showStatic(query, filters, reason) {
    const items = S.localSearch(query, filters, { top_k: 12 });
    renderRows(items, query, true);
    if (status) {
      status.innerHTML = reason === "fallback"
        ? '<div class="status-banner status-banner--demo" role="status"><div><strong>Local API not reachable.</strong> Showing static BM25 keyword results from the public export instead. Start the local backend (see the README) for semantic search and AI answers.</div></div>'
        : '<div class="status-banner status-banner--demo" role="status"><div><strong>Static keyword search.</strong> Results are BM25 matches computed in your browser over the public knowledge export. This site has no backend and generates no AI answers.</div></div>';
    }
    if (meta) meta.textContent = items.length + (items.length === 1 ? " result" : " results") + " · static BM25 in your browser";
  }

  async function runSearch() {
    const query = input.value.trim();
    if (!query) {
      results.innerHTML = "";
      if (status) status.innerHTML = "";
      if (meta) meta.textContent = "Waiting for a query";
      if (empty) {
        empty.hidden = false;
        empty.innerHTML = "<strong>Search the public record.</strong>Try a technology, project, or claim you want to inspect.";
      }
      return;
    }
    const filters = filterBody();
    if (location.protocol === "http:" || location.protocol === "https:") {
      const url = new URL(location.href);
      url.searchParams.set("q", query);
      history.replaceState(null, "", url);
    }
    setLoading(true);
    if (S.mode === "static") {
      showStatic(query, filters, "static");
      setLoading(false);
      return;
    }
    try {
      const payload = await S.requestJson("/api/search", {
        method: "POST",
        body: { query, top_k: 12, filters: Object.keys(filters).length ? filters : null },
        timeout: 20000
      });
      const items = Array.isArray(payload.results) ? payload.results : [];
      renderRows(items, query, false);
      if (status) status.innerHTML = "";
      const type = payload.retrieval_metadata && payload.retrieval_metadata.retrieval_method;
      if (meta) meta.textContent = items.length + (items.length === 1 ? " result" : " results") + " · live API" + (type ? " · " + type : "");
    } catch (error) {
      S.setApiState("demo", "Static fallback");
      showStatic(query, filters, "fallback");
    } finally {
      setLoading(false);
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    runSearch();
  });
  [projectSelect, typeSelect, techSelect].forEach((select) => {
    if (select) select.addEventListener("change", () => { if (input.value.trim()) runSearch(); });
  });
  if (reset) {
    reset.addEventListener("click", () => {
      projectSelect.value = "";
      typeSelect.value = "";
      techSelect.value = "";
      if (input.value.trim()) runSearch();
      input.focus();
    });
  }

  const params = new URLSearchParams(location.search);
  const initial = params.get("q");
  if (initial) {
    input.value = initial;
    runSearch();
  } else if (empty) {
    empty.hidden = false;
    empty.innerHTML = "<strong>Search the public record.</strong>Try a technology, project, or claim you want to inspect.";
  }
})();
