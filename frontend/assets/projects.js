(function () {
  "use strict";
  const S = window.SearchMe;
  if (!S) return;
  const search = document.getElementById("project-search");
  const tech = document.getElementById("project-tech");
  const grade = document.getElementById("project-grade");
  const grid = document.getElementById("project-grid");
  const empty = document.getElementById("project-empty");
  const count = document.getElementById("project-count");
  if (!search || !grid) return;
  const cards = S.$$(".project-card", grid);

  function apply() {
    const query = search.value.trim().toLowerCase();
    const wantedTech = tech.value;
    const wantedGrade = grade.value;
    let visible = 0;
    cards.forEach((card) => {
      const text = card.textContent.toLowerCase();
      const techs = (card.dataset.tech || "").split("|");
      const ok = (!query || text.includes(query)) &&
        (!wantedTech || techs.includes(wantedTech)) &&
        (!wantedGrade || card.dataset.grade === wantedGrade);
      card.hidden = !ok;
      if (ok) visible += 1;
    });
    if (count) count.textContent = visible + (visible === 1 ? " record" : " records");
    if (empty) empty.hidden = visible !== 0;
  }
  search.addEventListener("input", apply);
  tech.addEventListener("change", apply);
  grade.addEventListener("change", apply);
  apply();
})();
