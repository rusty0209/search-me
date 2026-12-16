(function () {
  "use strict";
  const S = window.SearchMe;
  if (!S) return;
  const search = document.getElementById("evidence-search");
  const grade = document.getElementById("evidence-grade");
  const type = document.getElementById("evidence-type");
  const list = document.getElementById("evidence-list");
  const count = document.getElementById("evidence-count");
  const empty = document.getElementById("evidence-empty");
  const lenses = S.$$(".lens");
  const docMode = document.getElementById("doc-mode");
  if (!search || !list) return;

  const LANGUAGES = new Set(["python", "java", "javascript", "typescript", "sql", "go", "rust", "cirq", "qiskit"]);
  const FRAMEWORKS = new Set(["react", "fastapi", "pytorch", "scikit-learn", "lightgbm", "pandas", "sentence-transformers", "openapi"]);
  const ML_TERMS = ["machine learning", "ml", "llm", "ranking", "ranker", "re-ranking", "reranking", "relevance", "labeling", "model", "training", "embedding", "neural", "pytorch", "scikit", "lightgbm", "sagemaker", "classifier", "experiment"];
  const RETRIEVAL_TERMS = ["retrieval", "search", "ranking", "rank", "rerank", "re-ranking", "rrf", "reciprocal rank", "query rewrite", "reformulation", "evaluation", "recall", "precision", "ndcg", "mrr", "bm25", "dense passage", "relevance"];
  const params = new URLSearchParams(location.search);
  const selectedDoc = params.get("doc") ? S.docMap.get(params.get("doc")) : null;
  let activeLens = "all";

  const grades = Array.from(new Set(S.docs.map((doc) => doc.evidence_grade).filter(Boolean))).sort();
  grades.forEach((item) => {
    const option = document.createElement("option");
    option.value = item;
    option.textContent = S.label(item);
    grade.appendChild(option);
  });
  const types = Array.from(new Set(S.docs.map((doc) => doc.doc_type).filter(Boolean))).sort();
  types.forEach((item) => {
    const option = document.createElement("option");
    option.value = item;
    option.textContent = S.label(item);
    type.appendChild(option);
  });

  if (selectedDoc) {
    docMode.hidden = false;
    docMode.innerHTML = '<span>Viewing one public record: <strong>' + S.escapeHtml(selectedDoc.title) + '</strong></span><a href="' + S.root + 'evidence.html">Show all records</a>';
  }

  function haystack(doc) {
    return [doc.title, doc.summary, (doc.tags || []).join(" "), (doc.technologies || []).join(" ")].join(" ").toLowerCase();
  }

  function matchesLens(doc, lens) {
    if (lens === "all") return true;
    const text = haystack(doc);
    const techs = (doc.technologies || []).map((item) => item.toLowerCase());
    if (lens === "languages") return doc.doc_id === "technologies.languages-and-tools" || techs.some((item) => LANGUAGES.has(item));
    if (lens === "frameworks") return techs.some((item) => FRAMEWORKS.has(item));
    if (lens === "ml") return ML_TERMS.some((term) => text.includes(term));
    if (lens === "retrieval") return RETRIEVAL_TERMS.some((term) => text.includes(term));
    return true;
  }

  function recordHtml(doc, open) {
    let body = "";
    if (doc.binary) {
      body = '<div class="evidence-binary">This is a public binary source artifact. Its text is not reproduced in this static view.' +
        (doc.notes ? " " + S.escapeHtml(doc.notes) : "") + "</div>";
    } else if (doc.sections && doc.sections.length) {
      body = doc.sections.map((section) =>
        '<section class="record-section"><h3>' + S.escapeHtml(section.heading) + '</h3><div class="prose">' + (section.html || "<p class=\"record-empty\">No content recorded under this heading.</p>") + "</div></section>"
      ).join("");
    } else {
      body = '<div class="prose">' + (doc.body_html || "<p class=\"record-empty\">No text is available in this export.</p>") + "</div>";
    }
    return '<details' + (open ? " open" : "") + '><summary>Read public record</summary><div class="evidence-record">' + body +
      '<p class="evidence-record__source">Source: ' + S.escapeHtml(doc.source_path || "not recorded") +
      (doc.attribution_origin ? " · " + S.escapeHtml(doc.attribution_origin) : "") + "</p></div></details>";
  }

  function render() {
    const query = search.value.trim();
    const terms = S.queryTerms(query);
    const wantedGrade = grade.value;
    const wantedType = type.value;
    let docs = selectedDoc ? [selectedDoc] : S.docs.slice();
    docs = docs.filter((doc) => matchesLens(doc, activeLens));
    if (wantedGrade) docs = docs.filter((doc) => doc.evidence_grade === wantedGrade);
    if (wantedType) docs = docs.filter((doc) => doc.doc_type === wantedType);
    if (terms.length) {
      docs = docs.filter((doc) => {
        const text = (doc.title + " " + doc.summary + " " + (doc.body_text || "") + " " + (doc.tags || []).join(" ") + " " + (doc.technologies || []).join(" ")).toLowerCase();
        return terms.some((term) => text.includes(term));
      }).sort((a, b) => {
        const ac = terms.reduce((sum, term) => sum + (a.title.toLowerCase().includes(term) ? 3 : 0) + (a.summary.toLowerCase().includes(term) ? 1 : 0), 0);
        const bc = terms.reduce((sum, term) => sum + (b.title.toLowerCase().includes(term) ? 3 : 0) + (b.summary.toLowerCase().includes(term) ? 1 : 0), 0);
        return bc - ac || a.title.localeCompare(b.title);
      });
    } else {
      docs.sort((a, b) => a.doc_type.localeCompare(b.doc_type) || a.title.localeCompare(b.title));
    }
    if (count) count.textContent = docs.length + (docs.length === 1 ? " record" : " records");
    if (empty) empty.hidden = docs.length !== 0;
    list.innerHTML = docs.map((doc) => {
      const project = doc.doc_type === "project" && doc.slug;
      const title = project ? '<a href="' + S.escapeHtml(S.projectUrl(doc)) + '">' + S.escapeHtml(doc.title) + "</a>" : S.escapeHtml(doc.title);
      return '<article class="evidence-card">' +
        '<div class="evidence-card__top"><div>' +
          "<h2>" + title + "</h2>" +
          '<div class="evidence-card__meta">' +
            S.statusBadge(doc.claim_status) + S.gradeBadge(doc.evidence_grade) +
            "<span>" + S.escapeHtml(S.label(doc.doc_type)) + "</span>" +
            (doc.period ? "<span>" + S.escapeHtml(doc.period) + "</span>" : "") +
          "</div>" +
          '<p class="evidence-card__summary">' + S.highlight(doc.summary || "No summary is recorded.", query) + "</p>" +
          S.techBadges(doc.technologies, 5) +
        '</div><div class="evidence-card__side"><span class="mono">' + S.escapeHtml(doc.doc_id) + "</span>" +
          (project ? '<a href="' + S.escapeHtml(S.projectUrl(doc)) + '">Project page →</a>' : '<a href="' + S.root + "evidence.html?doc=" + encodeURIComponent(doc.doc_id) + '">Permalink →</a>') +
        "</div></div>" +
        recordHtml(doc, Boolean(selectedDoc)) +
      "</article>";
    }).join("");
  }

  lenses.forEach((button) => {
    button.addEventListener("click", () => {
      activeLens = button.dataset.lens || "all";
      lenses.forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
      render();
    });
  });
  [search, grade, type].forEach((control) => control.addEventListener("input", render));
  [grade, type].forEach((control) => control.addEventListener("change", render));
  render();
})();
