// Dashboard: haalt /stats op (data, model en offline evaluatie) en vergelijkt live de
// baseline met de persoonlijke picks van de demoprofielen (demo-profiles.js).
// Tekst uit de API komt altijd via textContent in de pagina, nooit via innerHTML.

const kpiRow = document.querySelector("#kpis");
const evalSetup = document.querySelector("#eval-setup");
const metricGrid = document.querySelector("#metric-grid");
const evalTable = document.querySelector("#eval-table");
const viewToggle = document.querySelector("#view-toggle");
const tooltip = document.querySelector("#chart-tooltip");
const liveTable = document.querySelector("#live-table");

const percent = (value) => `${(value * 100).toFixed(1)}%`;
const formatNumber = (value) => new Intl.NumberFormat("en-GB").format(value);
const cleanTitle = (title) => title.replace(/\s+\(\d{4}\)\s*$/, "");

// Per metriek: titel, wat ze meet en een zin voor de tooltip. Elke metriek krijgt een
// eigen kaartje met een eigen schaal: de waarden liggen te ver uiteen voor één as.
const METRICS = [
  {
    key: "precision@10",
    title: "Precision@10",
    about: "Share of the 10 picks that the user later rated 4★ or higher.",
    explain: (v) => `${(v * 10).toFixed(1)} of the 10 picks were hits.`,
  },
  {
    key: "recall@10",
    title: "Recall@10",
    about: "Share of each user's hidden favourites that made the top 10.",
    explain: (v) => `Found ${percent(v)} of the movies the user liked.`,
  },
  {
    key: "hit rate",
    title: "Hit rate",
    about: "Users with at least one hit in their top 10.",
    explain: (v) => `${percent(v)} of users got at least one good pick.`,
  },
  {
    key: "coverage",
    title: "Coverage",
    about: "Share of the catalogue that is recommended to anyone at all.",
    explain: (v) => `${percent(v)} of the movies appear in someone's top 10.`,
  },
  {
    key: "personalisation",
    title: "Personalisation",
    about: "How different two users' lists are: 0% = identical, 100% = nothing shared.",
    explain: (v) => `Two users' lists overlap ${percent(1 - v)} on average.`,
  },
];
const SHORT_NAMES = { baseline: "Baseline", reference: "Most rated", personalised: "Personalised" };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function requestJson(url, body) {
  const options = { headers: { Accept: "application/json" } };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.json();
}

// ---------- Kerncijfers ----------
function kpi(label, value, note, isHero = false) {
  const tile = el("div", isHero ? "kpi is-hero" : "kpi");
  tile.append(el("p", "kpi-label", label), el("p", "kpi-value", value), el("p", "kpi-note", note));
  return tile;
}

function renderKpis({ dataset, model, evaluation }) {
  const scores = Object.fromEntries(evaluation.recommenders.map((r) => [r.key, r.metrics]));
  const personal = scores.personalised["precision@10"];
  const baseline = scores.baseline["precision@10"];
  kpiRow.replaceChildren(
    kpi(
      "Higher precision@10 than the baseline",
      baseline > 0 ? `${(personal / baseline).toFixed(1)}×` : "—",
      `Of every 10 personal picks, ${(personal * 10).toFixed(1)} were movies the user later rated 4★ or higher. The baseline found ${(baseline * 10).toFixed(1)}.`,
      true,
    ),
    kpi("Ratings", formatNumber(dataset.ratings), `by ${formatNumber(dataset.users)} MovieLens users`),
    kpi("Movies", formatNumber(dataset.movies), `${formatNumber(model.movies)} have ≥ ${model.min_votes} ratings and are in the model`),
    kpi("Grid filled", percent(dataset.density), "of all user × movie pairs have a rating: the model learns from very sparse data"),
    kpi("Similarity matrix", `${model.similarity_mb.toFixed(1)} MB`, `${formatNumber(model.movies)} × ${formatNumber(model.movies)} movies, built once when the server starts`),
  );
  kpiRow.setAttribute("aria-busy", "false");
}

// ---------- Offline evaluatie ----------
function renderSetup(evaluation) {
  evalSetup.textContent = `${formatNumber(evaluation.users)} users · ${Math.round(evaluation.test_fraction * 100)}% of each user's ratings hidden · top ${evaluation.top_k} · a hit is a hidden movie the user rated ${evaluation.relevant_rating}★ or higher.`;
}

function renderMetrics(evaluation) {
  metricGrid.replaceChildren(...METRICS.map((metric) => {
    const values = evaluation.recommenders.map((r) => r.metrics[metric.key] ?? 0);
    const max = Math.max(...values) || 1;
    const card = el("article", "metric-card");
    card.append(el("h3", "", metric.title), el("p", "", metric.about));

    evaluation.recommenders.forEach((recommender, i) => {
      const value = values[i];
      const row = el("div", "bar-row");
      row.tabIndex = 0;
      row.setAttribute("role", "img");
      row.setAttribute("aria-label", `${metric.title}, ${recommender.name}: ${percent(value)}. ${metric.explain(value)}`);
      Object.assign(row.dataset, { value: percent(value), name: recommender.name, explain: metric.explain(value) });

      const bar = el("span", recommender.key === "personalised" ? "bar is-personal" : "bar");
      bar.style.width = `${(value / max) * 100}%`;
      const track = el("span", "bar-track");
      track.append(bar);
      row.append(el("span", "bar-name", SHORT_NAMES[recommender.key] || recommender.name), track, el("span", "bar-value", percent(value)));
      card.append(row);
    });
    return card;
  }));
}

function renderTable(evaluation) {
  const table = el("table", "data-table");
  table.setAttribute("aria-label", "Offline evaluation: every metric per recommender");
  const head = table.createTHead().insertRow();
  head.append(el("th", "", "Recommender"), ...METRICS.map((metric) => el("th", "num", metric.title)));
  const body = table.createTBody();
  for (const recommender of evaluation.recommenders) {
    const row = body.insertRow();
    if (recommender.key === "personalised") row.className = "is-personal";
    const name = el("th", "", recommender.name);
    name.scope = "row";
    row.append(name, ...METRICS.map((metric) => el("td", "num", percent(recommender.metrics[metric.key] ?? 0))));
  }
  evalTable.replaceChildren(table);
}

// Tooltip bij aanwijzen of focus; dezelfde waarden staan ook naast de balk en in de tabel.
function showTooltip(row) {
  tooltip.replaceChildren(el("strong", "", row.dataset.value), el("span", "", row.dataset.name), el("span", "tooltip-note", row.dataset.explain));
  tooltip.hidden = false;
  const rect = row.getBoundingClientRect();
  const below = rect.bottom + 6 + tooltip.offsetHeight <= window.innerHeight;
  tooltip.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - tooltip.offsetWidth - 8))}px`;
  tooltip.style.top = `${below ? rect.bottom + 6 : rect.top - tooltip.offsetHeight - 6}px`;
}

function hideTooltip() {
  tooltip.hidden = true;
}

metricGrid.addEventListener("pointerover", (event) => {
  const row = event.target.closest(".bar-row");
  if (row) showTooltip(row);
});
metricGrid.addEventListener("pointerout", (event) => {
  const row = event.target.closest(".bar-row");
  if (row && !row.contains(event.relatedTarget)) hideTooltip();
});
metricGrid.addEventListener("focusin", (event) => {
  const row = event.target.closest(".bar-row");
  if (row) showTooltip(row);
});
metricGrid.addEventListener("focusout", hideTooltip);
window.addEventListener("scroll", hideTooltip, { passive: true });

viewToggle.addEventListener("click", () => {
  const showTable = viewToggle.getAttribute("aria-pressed") !== "true";
  viewToggle.setAttribute("aria-pressed", String(showTable));
  metricGrid.hidden = showTable;
  evalTable.hidden = !showTable;
  hideTooltip();
});

// ---------- Live: dezelfde API als de app ----------
async function renderLive() {
  const demos = Object.values(DEMO_PROFILES);
  try {
    const [popular, ...answers] = await Promise.all([
      requestJson("/recommendations/popular?limit=8&min_votes=20"),
      ...demos.map((demo) => requestJson("/recommendations/compare", { liked: demo.movies.map(([movieId]) => movieId), limit: 8 })),
    ]);
    const topThree = (movies) => movies.slice(0, 3).map((movie) => cleanTitle(movie.title)).join(" · ");

    const table = el("table", "data-table");
    table.setAttribute("aria-label", "The baseline and the personal top 3 for each demo profile");
    const head = table.createTHead().insertRow();
    head.append(el("th", "", "Profile"), el("th", "", "Liked movies"), el("th", "", "Top 3 picks"), el("th", "num", "Also in the baseline top 8"));
    const body = table.createTBody();
    const addRow = (profile, liked, picks, shared) => {
      const row = body.insertRow();
      const name = el("th", "", profile);
      name.scope = "row";
      row.append(name, el("td", "muted", liked), el("td", "", picks), el("td", "num", shared));
    };

    addRow("Everyone (baseline)", "—", topThree(popular.results), "—");
    demos.forEach((demo, i) => {
      const answer = answers[i];
      addRow(
        demo.label,
        demo.movies.map(([, title]) => cleanTitle(title)).join(", "),
        topThree(answer.personalized.results),
        `${answer.overlap} of ${answer.baseline.count}`,
      );
    });
    liveTable.replaceChildren(table);
  } catch (error) {
    liveTable.replaceChildren(el("p", "dash-error", `Could not load the live comparison (${error.message}).`));
  }
  liveTable.setAttribute("aria-busy", "false");
}

async function loadStats() {
  try {
    const stats = await requestJson("/stats");
    renderKpis(stats);
    renderSetup(stats.evaluation);
    renderMetrics(stats.evaluation);
    renderTable(stats.evaluation);
  } catch (error) {
    kpiRow.replaceChildren(el("p", "dash-error", `Could not load the dashboard numbers (${error.message}). Check that the server is running, then refresh this page.`));
    kpiRow.setAttribute("aria-busy", "false");
  }
}

loadStats();
renderLive();
