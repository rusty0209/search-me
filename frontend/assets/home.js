(function () {
  "use strict";
  const S = window.SearchMe;
  if (!S) return;
  const FEATURED = ["project.query-rewrite", "project.rrf-hybrid-search", "project.llm-relevance-labeling"];
  const projects = S.docs.filter((doc) => doc.doc_type === "project");
  const featured = FEATURED.map((id) => S.docMap.get(id)).filter(Boolean);
  projects.forEach((doc) => { if (featured.length < 3 && !featured.includes(doc)) featured.push(doc); });
  const grid = document.getElementById("featured-projects");
  if (grid) grid.innerHTML = featured.slice(0, 3).map(S.renderProjectCard).join("");

  const recentTypes = new Set(["project", "evaluation", "architecture", "technology", "professional_experience"]);
  const recent = S.docs
    .filter((doc) => recentTypes.has(doc.doc_type))
    .sort((a, b) => String(b.updated_at || "").localeCompare(String(a.updated_at || "")) || a.title.localeCompare(b.title))
    .slice(0, 5);
  const recentList = document.getElementById("recent-work");
  if (recentList) {
    recentList.innerHTML = recent.map((doc) => {
      const href = doc.doc_type === "project" ? S.projectUrl(doc) : S.docUrl(doc);
      return '<div class="recent-row">' +
        '<span class="recent-row__type">' + S.escapeHtml(S.label(doc.doc_type)) + "</span>" +
        '<div class="recent-row__title"><a href="' + S.escapeHtml(href) + '"><strong>' + S.escapeHtml(doc.title) + "</strong></a></div>" +
        '<div class="recent-row__meta">' + S.statusBadge(doc.claim_status) + S.gradeBadge(doc.evidence_grade) + "</div>" +
      "</div>";
    }).join("");
  }

  const docCount = document.getElementById("stat-documents");
  const projectCount = document.getElementById("stat-projects");
  const artifactCount = document.getElementById("stat-artifacts");
  if (docCount) docCount.textContent = String(S.docs.length);
  if (projectCount) projectCount.textContent = String(projects.length);
  if (artifactCount) artifactCount.textContent = String(S.docs.filter((doc) => doc.binary).length);

  S.$$("[data-suggest]").forEach((button) => {
    button.addEventListener("click", () => {
      location.href = S.root + "search.html?q=" + encodeURIComponent(button.dataset.suggest || "");
    });
  });
})();
