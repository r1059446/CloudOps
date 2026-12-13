from typing import Literal

from pydantic import BaseModel, Field


class MovieOut(BaseModel):
    movieId: int
    title: str
    genres: list[str]
    year: int | None = None
    rating: float
    votes: int
    score: float | None = None  # enkel bij gepersonaliseerde aanbevelingen
    reason: str | None = None   # bv. "Because you liked Toy Story (1995)"


class RecommendationResponse(BaseModel):
    strategy: str
    count: int
    results: list[MovieOut]


class ProfileIn(BaseModel):
    """Smaakprofiel van een bezoeker; de browser bewaart dit zelf (localStorage)."""
    liked: list[int] = Field(default_factory=list, max_length=200)
    disliked: list[int] = Field(default_factory=list, max_length=200)
    limit: int = Field(10, ge=1, le=50)


class CompareResponse(BaseModel):
    baseline: RecommendationResponse
    personalized: RecommendationResponse
    overlap: int = Field(description="Number of movies that appear in both lists.")


class UserProfileOut(BaseModel):
    userId: int
    ratings: int
    average_rating: float
    favourite_genres: list[str]
    top_movies: list[MovieOut]


class Preferences(BaseModel):
    """Wensen die de agent uit eerdere berichten onthoudt."""
    include_genres: list[str] = Field(default_factory=list, max_length=20)
    exclude_genres: list[str] = Field(default_factory=list, max_length=20)
    year_min: int | None = Field(None, ge=1800, le=2100)
    year_max: int | None = Field(None, ge=1800, le=2100)
    min_rating: float | None = Field(None, ge=0, le=5)
    popularity: Literal["popular", "hidden"] | None = None
    reference_movies: list[int] = Field(default_factory=list, max_length=10)


class AgentRequest(ProfileIn):
    message: str = Field(min_length=1, max_length=300)
    preferences: Preferences = Field(default_factory=Preferences)
    limit: int = Field(8, ge=1, le=50)


class AgentResponse(BaseModel):
    reply: str
    understood: list[str]
    active_filters: list[str]
    preferences: Preferences
    strategy: str
    count: int
    results: list[MovieOut]


# ---------- Dashboard ----------
class DatasetStats(BaseModel):
    ratings: int
    users: int
    movies: int
    density: float = Field(description="Share of all (user, movie) pairs that have a rating.")


class ModelStats(BaseModel):
    movies: int = Field(description="Movies in the collaborative-filtering model.")
    min_votes: int = Field(description="Ratings a movie needs to enter the model.")
    similarity_mb: float = Field(description="Size of the movie x movie similarity matrix in MB.")


class RecommenderScores(BaseModel):
    key: str
    name: str
    metrics: dict[str, float]


class EvaluationOut(BaseModel):
    users: int
    top_k: int
    test_fraction: float
    relevant_rating: float
    recommenders: list[RecommenderScores]


class StatsResponse(BaseModel):
    dataset: DatasetStats
    model: ModelStats
    evaluation: EvaluationOut
