"""Gepersonaliseerde aanbevelingen met item-based collaborative filtering.

Het idee in één zin: twee films lijken op elkaar als dezelfde mensen ze
beoordelen en goed vinden ("wie Toy Story goed vond, vond ook Monsters, Inc. goed").

Stappen bij het opstarten (= het "trainen" van het model):
1. We houden enkel films met minstens MIN_VOTES ratings over; met minder ratings
   is een gelijkenis te toevallig.
2. We bouwen een matrix: één rij per gebruiker, één kolom per film, met in elke
   cel de rating (0 = niet beoordeeld).
3. Cosine similarity tussen alle filmkolommen geeft een film x film-matrix met
   waarden tussen 0 (niemand beoordeelde beide) en 1 (exact hetzelfde patroon).

Een aanbeveling maken (per verzoek):
- Een profiel is een gewicht per film: positief = vond ik goed, negatief = niet.
- score(film) = som over je profielfilms van gewicht x gelijkenis.
- We tonen de films met de hoogste positieve score, met als uitleg de profielfilm
  die het meest bijdroeg ("Because you liked ...").

Waarom deze keuzes? Zie docs/personalisatie.md: we hebben varianten (o.a.
"adjusted cosine" en negatieve gewichten) offline vergeleken en deze variant
haalde de beste precision@10.
"""

import numpy as np
import pandas as pd

MIN_VOTES = 10


class ItemBasedRecommender:

    def __init__(self, ratings: pd.DataFrame, movies: pd.DataFrame, min_votes: int = MIN_VOTES):
        self.movies = movies
        self.ratings = ratings
        self.min_votes = min_votes
        self.user_means = ratings.groupby("userId")["rating"].mean()
        self._titles = dict(zip(movies["movieId"], movies["title"]))

        # Stap 1: enkel films met genoeg ratings komen in het model.
        votes = ratings.groupby("movieId").size()
        self.movie_ids = np.array(sorted(votes[votes >= min_votes].index))
        self._column = {int(movie_id): i for i, movie_id in enumerate(self.movie_ids)}

        # Stap 2: gebruiker x film-matrix met de ratings.
        data = ratings[ratings["movieId"].isin(self._column)]
        user_ids = sorted(data["userId"].unique())
        row = {user_id: i for i, user_id in enumerate(user_ids)}
        matrix = np.zeros((len(user_ids), len(self.movie_ids)), dtype=np.float32)
        rows = data["userId"].map(row).to_numpy()
        columns = data["movieId"].map(self._column).to_numpy()
        matrix[rows, columns] = data["rating"].to_numpy(dtype=np.float32)

        # Stap 3: cosine similarity tussen elk paar films.
        norms = np.linalg.norm(matrix, axis=0)
        norms[norms == 0] = 1.0
        normalized = matrix / norms
        self.similarity = normalized.T @ normalized
        np.fill_diagonal(self.similarity, 0.0)  # een film beveelt zichzelf niet aan

    # ---------- Profielen ----------
    @staticmethod
    def profile_weights(liked: list[int], disliked: list[int] | None = None) -> dict[int, float]:
        """Profiel van een bezoeker: duimpje omhoog = +1, duimpje omlaag = -1."""
        weights = {int(movie_id): 1.0 for movie_id in liked}
        weights.update({int(movie_id): -1.0 for movie_id in disliked or []})
        return weights

    def user_weights(self, user_id: int) -> dict[int, float]:
        """Profiel van een bestaande MovieLens-gebruiker.

        Enkel films die hij beter vond dan zijn eigen gemiddelde tellen mee, en
        hoe hoger boven dat gemiddelde, hoe zwaarder.
        """
        own = self.ratings[self.ratings["userId"] == user_id]
        if own.empty:
            return {}
        above_average = own["rating"] - self.user_means[user_id]
        liked = own[above_average > 0]
        return dict(zip(liked["movieId"].astype(int), above_average[above_average > 0].astype(float)))

    def seen_by(self, user_id: int) -> set[int]:
        """Alle films die deze gebruiker al beoordeelde."""
        return set(self.ratings.loc[self.ratings["userId"] == user_id, "movieId"].astype(int))

    def known_movies(self, movie_ids) -> list[int]:
        """Welke van deze films zitten in het model (en kunnen dus meetellen)?"""
        return [int(m) for m in movie_ids if int(m) in self._column]

    # ---------- Scoren ----------
    def score_all(self, weights: dict[int, float], exclude=()) -> pd.DataFrame:
        """Geef elke modelfilm een score voor dit profiel.

        Profielfilms en films in `exclude` (bv. al gezien) komen niet in het resultaat.
        Lege tabel als geen enkele profielfilm in het model zit (cold start).
        """
        seeds = [(self._column[m], m, w) for m, w in weights.items() if m in self._column and w != 0]
        if not seeds:
            return self.movies.iloc[0:0].assign(score=[], because=[], reason=[])

        positions = np.array([position for position, _, _ in seeds])
        seed_ids = np.array([movie_id for _, movie_id, _ in seeds])
        seed_weights = np.array([weight for _, _, weight in seeds], dtype=np.float32)

        # contributions[i, j] = hoeveel profielfilm i bijdraagt aan film j.
        contributions = self.similarity[positions] * seed_weights[:, None]
        scores = contributions.sum(axis=0)
        strongest = contributions.argmax(axis=0)
        because = np.where(contributions.max(axis=0) > 0, seed_ids[strongest], -1)

        scored = pd.DataFrame({"movieId": self.movie_ids, "score": scores.astype(float), "because": because})
        scored = scored[~scored["movieId"].isin([*weights, *exclude])]
        scored = scored.merge(self.movies, on="movieId", how="inner")
        scored["reason"] = scored["because"].map(self._reason)
        return scored.sort_values("score", ascending=False).reset_index(drop=True)

    def recommend(self, weights: dict[int, float], limit: int = 10, exclude=()) -> pd.DataFrame:
        """Top-`limit` films met een positieve score voor dit profiel."""
        scored = self.score_all(weights, exclude)
        return scored[scored["score"] > 0].head(limit).reset_index(drop=True)

    def _reason(self, movie_id: int) -> str | None:
        if movie_id < 0:
            return None
        return f"Because you liked {self._titles.get(movie_id, 'a movie in your profile')}"
