const searchForm = document.querySelector("#search-form");
const searchInput = document.querySelector("#movie-search");
const suggestions = document.querySelector("#search-suggestions");
const genreList = document.querySelector("#genre-list");
const popularButton = document.querySelector("#popular-button");
const resultsTitle = document.querySelector("#results-title");
const resultsKicker = document.querySelector("#results-kicker");
const resultsDescription = document.querySelector("#results-description");
const resultCount = document.querySelector("#result-count");
const movieGrid = document.querySelector("#movie-grid");
const compareView = document.querySelector("#compare-view");
const messagePanel = document.querySelector("#message-panel");
const profileChips = document.querySelector("#profile-chips");
const profileHint = document.querySelector("#profile-hint");
const picksButton = document.querySelector("#picks-button");
const compareButton = document.querySelector("#compare-button");
const clearProfileButton = document.querySelector("#clear-profile");
const demoProfiles = document.querySelector(".demo-profiles");
const agentForm = document.querySelector("#agent-form");
const agentInput = document.querySelector("#agent-input");
const agentLog = document.querySelector("#agent-log");
const agentFilters = document.querySelector("#agent-filters");
const agentExamples = document.querySelector(".agent-examples");

const PROFILE_KEY = "cinematch-profile";
// DEMO_PROFILES staat in demo-profiles.js (ook gebruikt door het dashboard).

let suggestionMovies = [];
let activeGenre = null;
let searchSequence = 0;
let collectionSequence = 0;
let searchTimer;
let currentView = "popular";
let profile = loadProfile();
let agentPreferences = {};
let lastAgentMessage = null;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function cleanTitle(title) {
  return title.replace(/\s+\(\d{4}\)\s*$/, "");
}

function formatNumber(value) {
  return new Intl.NumberFormat("en-GB").format(value);
}

async function requestJson(url, body) {
  const options = { headers: { Accept: "application/json" } };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
    throw new Error(detail || "Something went wrong while loading movies.");
  }
  return data;
}

const getJson = (url) => requestJson(url);
const postJson = (url, body) => requestJson(url, body);

// ---------- Taste profile (kept in this browser only) ----------
function loadProfile() {
  try {
    const saved = JSON.parse(localStorage.getItem(PROFILE_KEY));
    if (saved && Array.isArray(saved.liked) && Array.isArray(saved.disliked)) return saved;
  } catch {
    // Ignore a damaged profile and start fresh.
  }
  return { liked: [], disliked: [] };
}

function saveProfile() {
  try {
    localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
  } catch {
    // Private mode: the profile then only lives until the page is closed.
  }
  renderProfile();
  updateFeedbackButtons();
}

function profileIds() {
  return {
    liked: profile.liked.map((movie) => movie.movieId),
    disliked: profile.disliked.map((movie) => movie.movieId),
  };
}

function feedbackFor(movieId) {
  if (profile.liked.some((movie) => movie.movieId === movieId)) return "like";
  if (profile.disliked.some((movie) => movie.movieId === movieId)) return "dislike";
  return null;
}

function setFeedback(movieId, title, kind) {
  const previous = feedbackFor(movieId);
  profile.liked = profile.liked.filter((movie) => movie.movieId !== movieId);
  profile.disliked = profile.disliked.filter((movie) => movie.movieId !== movieId);
  if (previous !== kind) {
    profile[kind === "like" ? "liked" : "disliked"].push({ movieId, title });
  }
  saveProfile();
  refreshPersonalView();
}

function renderDemoProfiles() {
  clearProfileButton.insertAdjacentHTML("beforebegin", Object.entries(DEMO_PROFILES).map(([key, demo]) => `
    <button class="demo-chip" type="button" data-demo="${escapeHtml(key)}">${escapeHtml(demo.label)}</button>`).join(""));
}

function renderProfile() {
  const chip = (movie, icon) => `
    <button class="profile-chip" type="button" data-remove-id="${movie.movieId}" aria-label="Remove ${escapeHtml(cleanTitle(movie.title))} from your profile">
      <span aria-hidden="true">${icon}</span> ${escapeHtml(cleanTitle(movie.title))} <span class="chip-remove" aria-hidden="true">×</span>
    </button>`;
  profileChips.innerHTML = [
    ...profile.liked.map((movie) => chip(movie, "👍")),
    ...profile.disliked.map((movie) => chip(movie, "👎")),
  ].join("");

  const isEmpty = profile.liked.length === 0;
  profileHint.textContent = isEmpty
    ? "Rate movies with 👍 or 👎, or load a demo profile, to get personal picks."
    : `${profile.liked.length} liked · ${profile.disliked.length} not for you. Click a movie to remove it.`;
  picksButton.disabled = isEmpty;
  compareButton.disabled = isEmpty;
}

function updateFeedbackButtons() {
  movieGrid.querySelectorAll("[data-feedback]").forEach((button) => {
    const active = feedbackFor(Number(button.dataset.movieId)) === button.dataset.feedback;
    button.setAttribute("aria-pressed", String(active));
  });
}

function refreshPersonalView() {
  if (currentView === "personal") loadPersonal();
  else if (currentView === "compare") loadCompare();
  else if (currentView === "agent" && lastAgentMessage) askAgent(lastAgentMessage, { silent: true });
}

// ---------- Genres and search ----------
function setActiveGenre(genre) {
  activeGenre = genre;
  genreList.querySelectorAll(".genre-chip").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.genre === genre));
  });
}

function renderGenres(genres) {
  const preferredOrder = [
    "Action", "Adventure", "Animation", "Comedy", "Crime", "Drama", "Fantasy",
    "Horror", "Mystery", "Romance", "Sci-Fi", "Thriller", "Documentary",
  ];
  const ordered = [
    ...preferredOrder.filter((genre) => genres.includes(genre)),
    ...genres.filter((genre) => !preferredOrder.includes(genre)),
  ];

  genreList.innerHTML = ordered.map((genre) => `
    <button class="genre-chip" type="button" data-genre="${escapeHtml(genre)}" aria-pressed="false">
      ${escapeHtml(genre)}
    </button>
  `).join("");
}

function renderSuggestions(movies, query) {
  suggestionMovies = movies;
  searchInput.setAttribute("aria-expanded", "true");
  suggestions.hidden = false;

  if (movies.length === 0) {
    suggestions.innerHTML = `<div class="suggestions-empty">No movies found for “${escapeHtml(query)}”.</div>`;
    return;
  }

  suggestions.innerHTML = movies.map((movie, index) => `
    <button class="suggestion" type="button" role="option" aria-selected="false" data-index="${index}">
      <span>
        <span class="suggestion-title">${escapeHtml(cleanTitle(movie.title))}</span>
        <span class="suggestion-meta">${escapeHtml(movie.genres.slice(0, 3).join(" · ") || "Genre unknown")}</span>
      </span>
      <span class="suggestion-year">${movie.year || "—"}</span>
    </button>
  `).join("");
}

function closeSuggestions() {
  suggestions.hidden = true;
  searchInput.setAttribute("aria-expanded", "false");
}

async function searchMovies(query) {
  const sequence = ++searchSequence;
  try {
    const movies = await getJson(`/movies?${new URLSearchParams({ query, limit: "8" })}`);
    if (sequence === searchSequence) renderSuggestions(movies, query);
  } catch (error) {
    if (sequence === searchSequence) {
      suggestions.hidden = false;
      searchInput.setAttribute("aria-expanded", "true");
      suggestions.innerHTML = `<div class="suggestions-empty">${escapeHtml(error.message)}</div>`;
    }
  }
}

// ---------- Results ----------
function makeMovieCard(movie, index) {
  const title = cleanTitle(movie.title);
  const genres = movie.genres.slice(0, 2).join(" · ") || "Genre unknown";
  const rating = Number(movie.rating || 0).toFixed(1);
  const year = movie.year || "Unknown year";
  const feedback = feedbackFor(movie.movieId);

  return `
    <article class="movie-card">
      <button class="poster-button" type="button" data-similar-id="${movie.movieId}" aria-label="Discover movies like ${escapeHtml(title)}">
        <span class="poster-art">
          <span class="poster-topline"><span>${escapeHtml(movie.genres[0] || "Movie")}</span><span>${year}</span></span>
          <span class="poster-film-title">${escapeHtml(title)}</span>
          <span class="poster-bottomline">CineMatch · ${String(index + 1).padStart(2, "0")}</span>
        </span>
      </button>
      <div class="movie-info">
        <h3 class="movie-title" title="${escapeHtml(movie.title)}">${escapeHtml(title)}</h3>
        <div class="movie-subtitle"><span>${escapeHtml(genres)}</span><b class="meta-separator">·</b><span>${year}</span></div>
        ${movie.reason ? `<p class="movie-reason">${escapeHtml(movie.reason)}</p>` : ""}
        <div class="movie-stats">
          <span class="movie-rating">${rating}<span class="rating-scale"> / 5</span></span>
          <span>${formatNumber(movie.votes)} ratings</span>
        </div>
        <div class="feedback-row" role="group" aria-label="Rate ${escapeHtml(title)}">
          <button class="feedback-button" type="button" data-feedback="like" data-movie-id="${movie.movieId}" data-title="${escapeHtml(movie.title)}" aria-pressed="${feedback === "like"}">👍 Like</button>
          <button class="feedback-button" type="button" data-feedback="dislike" data-movie-id="${movie.movieId}" data-title="${escapeHtml(movie.title)}" aria-pressed="${feedback === "dislike"}">👎 Not for me</button>
        </div>
        <button class="similar-link" type="button" data-similar-id="${movie.movieId}">Explore similar movies <span aria-hidden="true">↗</span></button>
      </div>
    </article>
  `;
}

function showLoading() {
  compareView.hidden = true;
  movieGrid.hidden = false;
  movieGrid.setAttribute("aria-busy", "true");
  movieGrid.innerHTML = Array.from({ length: 8 }, () => '<div class="loading-card" aria-hidden="true"></div>').join("");
  messagePanel.hidden = true;
  resultCount.textContent = "";
}

function showError(error) {
  movieGrid.setAttribute("aria-busy", "false");
  movieGrid.innerHTML = "";
  compareView.hidden = true;
  resultCount.textContent = "";
  messagePanel.innerHTML = `${escapeHtml(error.message)}<br /><span>Check that the server is running, then refresh this page.</span>`;
  messagePanel.hidden = false;
}

function renderResults(movies) {
  movieGrid.setAttribute("aria-busy", "false");
  compareView.hidden = true;
  movieGrid.hidden = false;
  if (movies.length === 0) {
    movieGrid.innerHTML = "";
    messagePanel.textContent = "No movies found for this selection. Try another genre or title.";
    messagePanel.hidden = false;
    resultCount.textContent = "0 MOVIES";
    return;
  }

  messagePanel.hidden = true;
  movieGrid.innerHTML = movies.map(makeMovieCard).join("");
  resultCount.textContent = `${String(movies.length).padStart(2, "0")} MOVIES`;
}

/** Show a heading, load data, and render it, ignoring answers that arrive after a newer request. */
async function runView({ view, kicker, title, description, load, render, onError }) {
  const sequence = ++collectionSequence;
  currentView = view;
  resultsKicker.textContent = kicker;
  resultsTitle.textContent = title;
  resultsDescription.textContent = description;
  showLoading();

  try {
    const body = await load();
    if (sequence !== collectionSequence) return;
    render(body);
  } catch (error) {
    if (sequence !== collectionSequence) return;
    showError(error);
    if (onError) onError(error);
  }
}

function loadCollection({ url, kicker, title, description, view = "baseline" }) {
  return runView({ view, kicker, title, description, load: () => getJson(url), render: (body) => renderResults(body.results || []) });
}

async function loadSearchResults(query) {
  const searchTerm = query.trim();
  if (!searchTerm) return;

  searchSequence += 1;
  setActiveGenre(null);
  closeSuggestions();
  await runView({
    view: "search",
    kicker: "MOVIE SEARCH",
    title: `Search results: ${searchTerm}`,
    description: "Like the movies you know, or choose one to discover titles with similar genres.",
    load: () => getJson(`/movies?${new URLSearchParams({ query: searchTerm, limit: "8" })}`),
    render: (movies) => {
      renderResults(movies);
      if (movies.length === 0) messagePanel.textContent = `No movies found for “${searchTerm}”. Try another title.`;
    },
  });
}

function loadPopular() {
  setActiveGenre(null);
  loadCollection({
    url: "/recommendations/popular?limit=8&min_votes=20",
    kicker: "A GOOD PLACE TO START",
    title: "Popular with movie lovers",
    description: "Top-rated movies, ranked by score and number of ratings. Like a few to get personal picks.",
  });
}

function loadGenre(genre) {
  setActiveGenre(genre);
  loadCollection({
    url: `/recommendations/genre/${encodeURIComponent(genre)}?limit=8`,
    kicker: "PICKED BY GENRE",
    title: `Top ${genre} movies`,
    description: `The highest-rated movies in the ${genre} genre.`,
  });
  scrollToResults();
}

function loadSimilar(movie) {
  const movieTitle = cleanTitle(movie.title || searchInput.value.trim()) || "this movie";
  setActiveGenre(null);
  closeSuggestions();
  searchInput.value = movie.title || movieTitle;
  loadCollection({
    url: `/recommendations/similar/${movie.movieId}?limit=8`,
    kicker: "BASED ON YOUR MOVIE",
    title: `More movies like ${movieTitle}`,
    description: `Movies that share genres with ${movieTitle}.`,
  });
  scrollToResults();
}

function loadPersonal() {
  setActiveGenre(null);
  runView({
    view: "personal",
    kicker: "MADE FOR YOU",
    title: "Your personal picks",
    description: "Ranked with item-based collaborative filtering: movies that people who liked yours also rated highly.",
    load: () => postJson("/recommendations/personalized", { ...profileIds(), limit: 8 }),
    render: (body) => {
      if (body.strategy === "popular:cold-start") {
        resultsDescription.textContent = profile.liked.length === 0
          ? "Your profile is empty, so these are popular picks. Like a few movies to personalise."
          : "None of your liked movies has enough ratings to compare with yet, so these are popular picks. Like a better-known movie to personalise.";
      }
      renderResults(body.results || []);
    },
  });
}

// ---------- Baseline vs. personalised ----------
function compareColumn(heading, subtitle, movies, shared, personal) {
  const items = movies.map((movie, index) => `
    <li class="compare-item${shared.has(movie.movieId) ? " is-shared" : ""}">
      <span class="compare-rank">${String(index + 1).padStart(2, "0")}</span>
      <span class="compare-main">
        <span class="compare-title">${escapeHtml(cleanTitle(movie.title))}</span>
        <span class="compare-meta">${escapeHtml(movie.genres.slice(0, 2).join(" · ") || "Genre unknown")} · ${movie.year || "—"} · ${Number(movie.rating).toFixed(1)} / 5</span>
        ${personal && movie.reason ? `<span class="compare-reason">${escapeHtml(movie.reason)}</span>` : ""}
      </span>
    </li>`).join("");
  return `
    <section class="compare-column${personal ? " is-personal" : ""}">
      <h3>${heading}</h3>
      <p>${subtitle}</p>
      <ol class="compare-list">${items}</ol>
    </section>`;
}

function renderCompare(body) {
  const baseline = body.baseline.results;
  const personal = body.personalized.results;
  const personalIds = new Set(personal.map((movie) => movie.movieId));
  const shared = new Set(baseline.map((movie) => movie.movieId).filter((id) => personalIds.has(id)));
  const coldStart = body.personalized.strategy === "popular:cold-start";

  movieGrid.setAttribute("aria-busy", "false");
  movieGrid.hidden = true;
  movieGrid.innerHTML = "";
  messagePanel.hidden = true;
  compareView.hidden = false;
  compareView.innerHTML = `
    <p class="compare-summary"><strong>${body.overlap} of ${baseline.length}</strong> movies appear in both lists${shared.size ? " (marked)" : ""}. ${coldStart ? "Your liked movies have too few ratings to personalise yet." : "Everything else is chosen for your profile."}</p>
    <div class="compare-columns">
      ${compareColumn("Baseline", "Same list for everyone: highest average rating (≥ 20 ratings).", baseline, shared, false)}
      ${compareColumn("Personalised", "Item-based collaborative filtering on your taste profile.", personal, shared, true)}
    </div>`;
  resultCount.textContent = `${String(personal.length).padStart(2, "0")} VS ${String(baseline.length).padStart(2, "0")}`;
}

function loadCompare() {
  setActiveGenre(null);
  runView({
    view: "compare",
    kicker: "BASELINE VS. PERSONALISED",
    title: "What your profile changes",
    description: "Left: what every visitor sees. Right: what CineMatch picks for you.",
    load: () => postJson("/recommendations/compare", { ...profileIds(), limit: 8 }),
    render: renderCompare,
  });
}

// ---------- Agent ----------
function appendChat(from, text) {
  const message = document.createElement("p");
  message.className = `chat-message from-${from}`;
  message.textContent = text;
  agentLog.append(message);
  while (agentLog.children.length > 7) agentLog.firstElementChild.remove();
  agentLog.scrollTop = agentLog.scrollHeight;
}

function renderFilters(labels) {
  agentFilters.innerHTML = labels.map((label) => `<span class="filter-chip">${escapeHtml(label)}</span>`).join("");
}

function askAgent(message, { silent = false } = {}) {
  if (!silent) appendChat("user", message);
  lastAgentMessage = message;
  setActiveGenre(null);
  return runView({
    view: "agent",
    kicker: "REFINED BY CINEMATCH",
    title: "Picks for your wishes",
    description: "Thinking…",
    load: () => postJson("/agent/refine", { message, ...profileIds(), preferences: agentPreferences, limit: 8 }),
    render: (body) => {
      agentPreferences = body.preferences;
      if (!silent) appendChat("agent", body.reply);
      renderFilters(body.active_filters);
      resultsDescription.textContent = body.active_filters.length
        ? `Your wishes: ${body.active_filters.join(" · ")}.`
        : "No wishes yet — ranked for your profile only.";
      renderResults(body.results || []);
      if (body.results.length === 0) messagePanel.textContent = "No movies match all of these wishes. Remove one, or type “reset”.";
    },
    onError: (error) => appendChat("agent", `Sorry, that didn't work: ${error.message}`),
  });
}

function scrollToResults() {
  document.querySelector("#results").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------- Events ----------
searchInput.addEventListener("input", () => {
  window.clearTimeout(searchTimer);
  const query = searchInput.value.trim();
  if (query.length < 2) {
    searchSequence += 1;
    closeSuggestions();
    return;
  }
  searchTimer = window.setTimeout(() => searchMovies(query), 220);
});

searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const query = searchInput.value.trim();
  if (query.length >= 2) {
    loadSearchResults(query);
    scrollToResults();
  }
});

suggestions.addEventListener("click", (event) => {
  const option = event.target.closest("[data-index]");
  if (!option) return;
  const movie = suggestionMovies[Number(option.dataset.index)];
  if (movie) loadSimilar(movie);
});

genreList.addEventListener("click", (event) => {
  const button = event.target.closest("[data-genre]");
  if (button) loadGenre(button.dataset.genre);
});

movieGrid.addEventListener("click", (event) => {
  const feedback = event.target.closest("[data-feedback]");
  if (feedback) {
    setFeedback(Number(feedback.dataset.movieId), feedback.dataset.title, feedback.dataset.feedback);
    return;
  }
  const button = event.target.closest("[data-similar-id]");
  if (!button) return;
  const movieId = Number(button.dataset.similarId);
  const movieTitle = button.closest(".movie-card")?.querySelector(".movie-title")?.textContent || "this movie";
  loadSimilar({ movieId, title: movieTitle });
});

popularButton.addEventListener("click", () => {
  loadPopular();
  scrollToResults();
});

profileChips.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-remove-id]");
  if (!chip) return;
  const movieId = Number(chip.dataset.removeId);
  profile.liked = profile.liked.filter((movie) => movie.movieId !== movieId);
  profile.disliked = profile.disliked.filter((movie) => movie.movieId !== movieId);
  saveProfile();
  refreshPersonalView();
});

demoProfiles.addEventListener("click", (event) => {
  const button = event.target.closest("[data-demo]");
  if (!button) return;
  profile = { liked: DEMO_PROFILES[button.dataset.demo].movies.map(([movieId, title]) => ({ movieId, title })), disliked: [] };
  saveProfile();
  loadPersonal();
  scrollToResults();
});

clearProfileButton.addEventListener("click", () => {
  profile = { liked: [], disliked: [] };
  saveProfile();
  if (currentView === "personal" || currentView === "compare") loadPopular();
  else refreshPersonalView();
});

picksButton.addEventListener("click", () => {
  loadPersonal();
  scrollToResults();
});

compareButton.addEventListener("click", () => {
  loadCompare();
  scrollToResults();
});

agentForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = agentInput.value.trim();
  if (!message) return;
  agentInput.value = "";
  askAgent(message);
});

agentExamples.addEventListener("click", (event) => {
  const example = event.target.closest("[data-example]");
  if (example) askAgent(example.dataset.example);
});

document.addEventListener("click", (event) => {
  if (!searchForm.contains(event.target)) closeSuggestions();
});

getJson("/genres")
  .then(renderGenres)
  .catch(() => { genreList.innerHTML = '<span class="genre-loading">Could not load genres.</span>'; });

renderDemoProfiles();
renderProfile();
if (profile.liked.length > 0) loadPersonal();
else loadPopular();
