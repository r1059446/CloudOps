import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from functools import lru_cache
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent import RefinementAgent
from app.data_loader import DATA_DIR, load_movies, load_ratings
from app.evaluation import evaluate
from app.personalized import ItemBasedRecommender
from app.recommender import BaselineRecommender
from app.schemas import (
    AgentRequest,
    AgentResponse,
    CompareResponse,
    DatasetStats,
    ModelStats,
    MovieOut,
    ProfileIn,
    RecommendationResponse,
    StatsResponse,
    UserProfileOut,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bij het opstarten één keer data, model en agent klaarzetten, vóór de eerste aanvraag.

    Zonder deze stap bouwt elke gelijktijdige eerste aanvraag (het dashboard stuurt er
    zes tegelijk) haar eigen model: op 0,25 vCPU in Azure is dat meerdere keren trager.
    """
    get_agent()
    yield


app = FastAPI(
    title="CineMatch",
    version="2.0.0",
    description=(
        "Discover movies by genre, ratings, and popularity (baseline), get personal picks "
        "from item-based collaborative filtering, and refine them with the CineMatch agent."
    ),
    lifespan=lifespan,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
EVALUATION_FILE = DATA_DIR / "evaluation.json"  # gemaakt tijdens `docker build`
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    return FileResponse(STATIC_DIR / "dashboard.html")


# ---------- Eenmalig laden en hergebruiken ----------
@lru_cache
def get_ratings():
    return load_ratings()


@lru_cache
def get_recommender() -> BaselineRecommender:
    """Load the movie data once and reuse the recommender."""
    return BaselineRecommender(load_movies(get_ratings()))


@lru_cache
def get_personalizer() -> ItemBasedRecommender:
    """Build the item-item similarity matrix once (the 'training' step)."""
    return ItemBasedRecommender(get_ratings(), get_recommender().movies)


@lru_cache
def get_agent() -> RefinementAgent:
    return RefinementAgent(get_personalizer(), get_recommender())


@lru_cache
def get_evaluation() -> dict:
    """Resultaat van de offline evaluatie (app/evaluation.py) voor het dashboard.

    De Dockerfile rekent dit al uit tijdens `docker build` en bewaart het in
    data/evaluation.json, zodat de container in Azure (0,25 vCPU) dat niet zelf
    moet doen. Zonder dat bestand (lokaal ontwikkelen) rekenen we het hier één
    keer uit (±7 s).
    """
    if EVALUATION_FILE.exists():
        return json.loads(EVALUATION_FILE.read_text(encoding="utf-8"))
    return evaluate(get_ratings())


def _to_movie(r) -> MovieOut:
    score = getattr(r, "score", None)
    reason = getattr(r, "reason", None)
    return MovieOut(
        movieId=int(r.movieId),
        title=str(r.title),
        genres=list(r.genres),
        year=int(r.year) if r.year == r.year else None,
        rating=float(r.rating),
        votes=int(r.votes),
        score=round(float(score), 4) if score is not None and score == score else None,
        reason=reason if isinstance(reason, str) else None,
    )


def _to_response(strategy: str, df) -> RecommendationResponse:
    results = [_to_movie(row) for row in df.itertuples()]
    return RecommendationResponse(
        strategy=strategy, count=len(results), results=results
    )


def _popular_excluding(exclude: list[int], limit: int):
    """De baseline-lijst (voor iedereen dezelfde), zonder de films uit het profiel."""
    ranking = get_recommender().popular(limit=limit + len(exclude), min_votes=20)
    return ranking[~ranking["movieId"].isin(exclude)].head(limit)


def _personal_or_popular(profile: ProfileIn):
    """Persoonlijke aanbevelingen; zonder bruikbaar profiel (cold start) de baseline."""
    personal = get_personalizer()
    df = personal.recommend(personal.profile_weights(profile.liked, profile.disliked), limit=profile.limit)
    if df.empty:
        return _popular_excluding([*profile.liked, *profile.disliked], profile.limit), "popular:cold-start"
    return df, "personalized:item-cf"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/genres", response_model=list[str])
def genres():
    """Return the genres available in the movie dataset."""
    all_genres = {
        genre
        for movie_genres in get_recommender().movies["genres"]
        for genre in movie_genres
    }
    return sorted(all_genres)


@app.get("/movies", response_model=list[MovieOut])
def search_movies(
    query: str = Query(min_length=1, max_length=100),
    limit: int = Query(8, ge=1, le=20),
):
    """Search for movies by title."""
    movies = get_recommender().movies
    search_term = query.strip()
    if not search_term:
        return []
    matches = movies[
        movies["title"].str.contains(search_term, case=False, regex=False)
    ]
    matches = matches.sort_values(["votes", "rating"], ascending=False).head(limit)
    return [_to_movie(row) for row in matches.itertuples()]


# ---------- Baseline ----------
@app.get("/recommendations/popular", response_model=RecommendationResponse)
def popular(
    limit: int = Query(10, ge=1, le=50),
    min_votes: int = Query(20, ge=0),
):
    df = get_recommender().popular(limit=limit, min_votes=min_votes)
    return _to_response("popular", df)


@app.get("/recommendations/genre/{genre}", response_model=RecommendationResponse)
def by_genre(genre: str, limit: int = Query(10, ge=1, le=50)):
    df = get_recommender().by_genre(genre, limit=limit)
    if df.empty:
        raise HTTPException(status_code=404, detail=f"No movies found for genre '{genre}'.")
    return _to_response(f"genre:{genre}", df)


@app.get("/recommendations/similar/{movie_id}", response_model=RecommendationResponse)
def similar(movie_id: int, limit: int = Query(10, ge=1, le=50)):
    df = get_recommender().similar_to(movie_id, limit=limit)
    if df.empty:
        raise HTTPException(status_code=404, detail=f"Movie {movie_id} was not found.")
    return _to_response(f"similar:{movie_id}", df)


# ---------- Gepersonaliseerd ----------
@app.post("/recommendations/personalized", response_model=RecommendationResponse)
def personalized(profile: ProfileIn):
    """Personal picks for a taste profile (liked and disliked movie IDs).

    Uses item-based collaborative filtering. When none of the liked movies has
    enough ratings to compare with (cold start), the popular baseline is returned.
    """
    df, strategy = _personal_or_popular(profile)
    return _to_response(strategy, df)


@app.post("/recommendations/compare", response_model=CompareResponse)
def compare(profile: ProfileIn):
    """The baseline (same list for everyone) next to the personal picks for this profile."""
    baseline = _popular_excluding([*profile.liked, *profile.disliked], profile.limit)
    personal, strategy = _personal_or_popular(profile)
    return CompareResponse(
        baseline=_to_response("popular", baseline),
        personalized=_to_response(strategy, personal),
        overlap=len(set(baseline["movieId"]) & set(personal["movieId"])),
    )


@app.get("/users/{user_id}", response_model=UserProfileOut)
def user_profile(user_id: int):
    """An existing MovieLens user: favourite genres and highest-rated movies."""
    own = get_ratings()[get_ratings()["userId"] == user_id]
    if own.empty:
        raise HTTPException(status_code=404, detail=f"User {user_id} was not found.")
    movies = get_recommender().movies
    rated = own.rename(columns={"rating": "user_rating"}).merge(movies, on="movieId")
    liked = rated[rated["user_rating"] > own["rating"].mean()]
    favourite = liked["genres"].explode().value_counts().head(3).index.tolist()
    top = rated.sort_values(["user_rating", "votes"], ascending=False).head(5)
    top = top.assign(reason=top["user_rating"].map(lambda r: f"Rated {r:.1f} by user {user_id}"))
    return UserProfileOut(
        userId=user_id,
        ratings=len(own),
        average_rating=round(float(own["rating"].mean()), 2),
        favourite_genres=favourite,
        top_movies=[_to_movie(row) for row in top.itertuples()],
    )


@app.get("/users/{user_id}/recommendations", response_model=RecommendationResponse)
def user_recommendations(user_id: int, limit: int = Query(10, ge=1, le=50)):
    """Personal picks for an existing MovieLens user, without movies they already rated."""
    personal = get_personalizer()
    seen = personal.seen_by(user_id)
    if not seen:
        raise HTTPException(status_code=404, detail=f"User {user_id} was not found.")
    df = personal.recommend(personal.user_weights(user_id), limit=limit, exclude=seen)
    return _to_response(f"personalized:user:{user_id}", df)


# ---------- Dashboard ----------
@app.get("/stats", response_model=StatsResponse)
def stats():
    """Numbers behind the dashboard: the data, the model and the offline evaluation."""
    ratings = get_ratings()
    users, movies = ratings["userId"].nunique(), len(get_recommender().movies)
    personal = get_personalizer()
    return StatsResponse(
        dataset=DatasetStats(
            ratings=len(ratings), users=users, movies=movies, density=len(ratings) / (users * movies)
        ),
        model=ModelStats(
            movies=len(personal.movie_ids),
            min_votes=personal.min_votes,
            similarity_mb=round(personal.similarity.nbytes / 1e6, 1),
        ),
        evaluation=get_evaluation(),
    )


# ---------- Agent ----------
@app.post("/agent/refine", response_model=AgentResponse)
def refine(request: AgentRequest):
    """Refine recommendations with a message such as 'no horror, something from the 90s'.

    The browser sends the profile and the wishes from earlier messages
    (`preferences`) along each time; the reply contains the updated wishes.
    """
    answer = get_agent().respond(
        request.message, request.liked, request.disliked, request.preferences, request.limit
    )
    results = [_to_movie(row) for row in answer.results.itertuples()]
    return AgentResponse(
        reply=answer.reply,
        understood=answer.understood,
        active_filters=answer.active_filters,
        preferences=answer.preferences,
        strategy=answer.strategy,
        count=len(results),
        results=results,
    )
