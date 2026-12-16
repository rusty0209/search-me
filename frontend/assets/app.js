(function () {
  "use strict";

  const DATA = window.SEARCH_ME_DATA || { documents: [], generated_at: null };
  const CONFIG = window.SEARCH_ME_CONFIG || {};
  const DOCS = Array.isArray(DATA.documents) ? DATA.documents : [];
  const DOC_MAP = new Map(DOCS.map((doc) => [doc.doc_id, doc]));
  const ROOT = document.documentElement.dataset.root || "./";
  const API_BASE = String(CONFIG.apiBaseUrl || "").trim().replace(/\/+$/, "");
  const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "0.0.0.0"]);
  const DEFAULT_LOCAL_API = "http://localhost:8000";
  const STOPWORDS = new Set(["a","an","and","are","as","at","be","by","did","do","does","for","from","had","has","have","how","i","in","is","it","its","of","on","or","that","the","their","this","to","was","were","what","when","where","which","who","why","with"]);

  const $ = (selector, scope) => (scope || document).querySelector(selector);
  const $$ = (selector, scope) => Array.from((scope || document).querySelectorAll(selector));

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function escapeRegExp(value) {
    return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function label(value) {
    return String(value || "not recorded").replace(/_/g, " ");
  }

  function isHttp(value) {
    return /^https?:\/\//i.test(String(value || ""));
  }

  function docUrl(doc) {
    if (!doc) return ROOT + "evidence.html";
    if (doc.doc_type === "project" && doc.slug) return ROOT + "projects/" + encodeURIComponent(doc.slug) + ".html";
    return ROOT + "evidence.html?doc=" + encodeURIComponent(doc.doc_id);
  }

  function projectUrl(doc) {
    return doc && doc.slug ? ROOT + "projects/" + encodeURIComponent(doc.slug) + ".html" : docUrl(doc);
  }

  function badge(value, kind) {
    return '<span class="badge badge--' + escapeHtml(kind || "neutral") + '">' + escapeHtml(value) + '</span>';
  }

  function gradeBadge(value) {
    const clean = String(value || "unclassified");
    const kind = ["production", "experiment", "reference"].includes(clean) ? clean : "neutral";
    return badge(label(clean), kind);
  }

  function statusBadge(value) {
    const clean = String(value || "unclassified");
    const kind = clean === "verified" ? "verified" : clean === "user_provided" ? "provided" : clean === "needs_evidence" ? "needs" : "neutral";
    return badge(label(clean), kind);
  }

  function techBadges(items, limit) {
    const chosen = (items || []).slice(0, limit || 99);
    if (!chosen.length) return "";
    return '<ul class="tech-list tech-list--compact" aria-label="Technologies">' + chosen.map((item) => '<li class="tech">' + escapeHtml(item) + "</li>").join("") + "</ul>";
  }

  // Single place that decides where API calls go. A request is never sent to the page's own
  // origin: GitHub Pages is static and answers POST with HTTP 405.
  function apiError(code, message) {
    const error = new Error(message);
    error.code = code;
    return error;
  }

  function apiUrl(path) {
    let base = API_BASE;
    if (!base && LOCAL_HOSTS.has(location.hostname)) base = DEFAULT_LOCAL_API;
    if (!base) {
      throw apiError("not_configured", "No API base URL is configured for this site (set the SEARCH_ME_API_URL repository variable and redeploy).");
    }
    if (!/^https?:\/\/[^/]+$/i.test(base)) {
      throw apiError("not_configured", "The configured API base URL must be an absolute http(s) origin with no path.");
    }
    return base + path;
  }

  function setApiState(state, text) {
    $$("[data-api-state]").forEach((node) => {
      node.dataset.apiState = state;
      if (text) node.textContent = text;
    });
  }

  async function requestJson(path, options) {
    const opts = Object.assign({ method: "GET", headers: {} }, options || {});
    const controller = new AbortController();
    const url = apiUrl(path);
    const timer = setTimeout(() => controller.abort(), opts.timeout || 45000);
    try {
      let response;
      try {
        response = await fetch(url, {
          method: opts.method,
          headers: opts.body ? Object.assign({ "Content-Type": "application/json" }, opts.headers) : opts.headers,
          body: opts.body ? JSON.stringify(opts.body) : undefined,
          signal: controller.signal,
          mode: "cors"
        });
      } catch (cause) {
        if (cause && cause.name === "AbortError") throw apiError("timeout", "The API did not answer in time.");
        throw apiError("network", "The API could not be reached (network error, CORS rejection, or the service is offline).");
      }
      let payload = null;
      try { payload = await response.json(); } catch (_) { /* non-JSON error bodies are not surfaced */ }
      if (!response.ok) {
        const error = new Error("API request failed with status " + response.status);
        error.status = response.status;
        error.payload = payload;
        throw error;
      }
      if (payload == null) throw new Error("API returned an unreadable response");
      setApiState("live", "Live API");
      return payload;
    } finally {
      clearTimeout(timer);
    }
  }

  async function checkApi() {
    if (document.body.dataset.skipApiCheck === "true") return false;
    try {
      await requestJson("/health", { timeout: 8000 });
      return true;
    } catch (_) {
      setApiState("demo", "Demo corpus");
      return false;
    }
  }

  function queryTerms(query) {
    const found = String(query || "").toLowerCase().match(/[a-z0-9][a-z0-9+#.-]*/g) || [];
    return Array.from(new Set(found.filter((term) => term.length > 1 && !STOPWORDS.has(term))));
  }

  function countMatches(text, term) {
    const haystack = String(text || "").toLowerCase();
    if (!term) return 0;
    let count = 0;
    let from = 0;
    while (count < 24) {
      const at = haystack.indexOf(term, from);
      if (at === -1) break;
      count += 1;
      from = at + term.length;
    }
    return count;
  }

  function excerptAround(text, terms, size) {
    const clean = String(text || "").replace(/\s+/g, " ").trim();
    const limit = size || 340;
    if (clean.length <= limit) return clean;
    const lower = clean.toLowerCase();
    let first = -1;
    terms.forEach((term) => {
      const at = lower.indexOf(term);
      if (at !== -1 && (first === -1 || at < first)) first = at;
    });
    let start = first > 70 ? Math.max(0, first - 120) : 0;
    if (start > 0) {
      const sentenceStart = Math.max(clean.lastIndexOf(". ", first), clean.lastIndexOf("? ", first), clean.lastIndexOf("! ", first));
      if (sentenceStart >= start - 40 && sentenceStart < first) start = sentenceStart + 2;
      else {
        const nextSpace = clean.indexOf(" ", start);
        if (nextSpace !== -1 && nextSpace < first) start = nextSpace + 1;
      }
    }
    return (start ? "…" : "") + clean.slice(start, start + limit).trim() + (start + limit < clean.length ? "…" : "");
  }

  function highlight(text, query) {
    const terms = queryTerms(query).slice(0, 12);
    let html = escapeHtml(text);
    if (!terms.length) return html;
    const pattern = new RegExp("(" + terms.map(escapeRegExp).join("|") + ")", "gi");
    return html.replace(pattern, "<mark>$1</mark>");
  }

  function matchesFilters(doc, filters) {
    if (!doc) return false;
    const f = filters || {};
    if (f.docIds && f.docIds.length && !f.docIds.includes(doc.doc_id)) return false;
    if (f.docTypes && f.docTypes.length && !f.docTypes.includes(doc.doc_type)) return false;
    if (f.technologies && f.technologies.length) {
      const techs = (doc.technologies || []).map((item) => item.toLowerCase());
      if (!f.technologies.some((item) => techs.includes(String(item).toLowerCase()))) return false;
    }
    return true;
  }

  function localSearch(query, filters, options) {
    const terms = queryTerms(query);
    if (!terms.length) return [];
    const sectionResults = [];
    DOCS.forEach((doc) => {
      if (!matchesFilters(doc, filters)) return;
      const title = (doc.title || "").toLowerCase();
      const techs = (doc.technologies || []).join(" ").toLowerCase();
      const tags = (doc.tags || []).join(" ").toLowerCase();
      const sections = doc.sections && doc.sections.length ? doc.sections : [{ heading: doc.doc_type || "record", text: doc.body_text || doc.summary || "" }];
      let best = null;
      sections.forEach((section) => {
        const text = String(section.text || "");
        const lower = text.toLowerCase();
        const heading = String(section.heading || "").toLowerCase();
        const matched = terms.filter((term) => lower.includes(term) || title.includes(term) || techs.includes(term) || tags.includes(term));
        if (!matched.length) return;
        let hitCount = 0;
        terms.forEach((term) => {
          hitCount += countMatches(text, term);
          hitCount += countMatches(title, term) * 3;
          hitCount += countMatches(heading, term) * 2;
          hitCount += countMatches(techs, term) * 2;
          hitCount += countMatches(tags, term);
        });
        const coverage = matched.length / terms.length;
        const score = Math.min(0.98, coverage * 0.64 + Math.min(hitCount, 14) * 0.018 + (title.includes(terms[0]) ? 0.08 : 0));
        const candidate = {
          doc_id: doc.doc_id,
          title: doc.title,
          text: excerptAround(text || doc.summary, terms, 360),
          section_path: section.heading ? [section.heading] : [],
          score: Number(score.toFixed(4)),
          score_type: "local_lexical_demo",
          claim_status: doc.claim_status,
          evidence_grade: doc.evidence_grade,
          _doc: doc
        };
        if (!best || candidate.score > best.score) best = candidate;
      });
      if (best) sectionResults.push(best);
    });
    return sectionResults
      .sort((a, b) => b.score - a.score || a.title.localeCompare(b.title))
      .slice(0, (options && options.top_k) || 12)
      .map((item, index) => Object.assign(item, { rank: index + 1 }));
  }

  function renderProjectCard(doc) {
    const docHref = escapeHtml(projectUrl(doc));
    return '<article class="project-card">' +
      '<a class="project-card__link" href="' + docHref + '">' +
        '<div class="project-card__meta"><span>' + escapeHtml(doc.period || "Period not recorded") + '</span><span>' + escapeHtml(doc.doc_type || "record") + '</span></div>' +
        "<h3>" + escapeHtml(doc.title) + "</h3>" +
        "<p>" + escapeHtml(doc.summary || "No summary is recorded.") + "</p>" +
        techBadges(doc.technologies, 4) +
        '<div class="badge-row">' + statusBadge(doc.claim_status) + gradeBadge(doc.evidence_grade) + "</div>" +
        '<span class="text-link">Open project record <span aria-hidden="true">→</span></span>' +
      "</a></article>";
  }

  function resultScore(result) {
    const value = Number(result.score);
    return Number.isFinite(value) ? value.toFixed(value >= 10 ? 2 : 3) : "—";
  }

  function setupNav() {
    const toggle = $(".nav-toggle");
    const header = $(".site-header");
    if (!toggle || !header) return;
    toggle.addEventListener("click", () => {
      const open = !header.classList.contains("is-open");
      header.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && header.classList.contains("is-open")) {
        header.classList.remove("is-open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.focus();
      }
    });
    document.addEventListener("click", (event) => {
      if (!header.contains(event.target) && header.classList.contains("is-open")) {
        header.classList.remove("is-open");
        toggle.setAttribute("aria-expanded", "false");
      }
    });
  }

  window.SearchMe = {
    data: DATA,
    docs: DOCS,
    docMap: DOC_MAP,
    root: ROOT,
    $, $$, escapeHtml, label, isHttp, docUrl, projectUrl, badge, gradeBadge, statusBadge,
    techBadges, requestJson, checkApi, setApiState, queryTerms, highlight, excerptAround,
    localSearch, renderProjectCard, resultScore, setupNav
  };

  document.addEventListener("DOMContentLoaded", () => {
    setupNav();
    checkApi();
  });
})();
