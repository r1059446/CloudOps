"""Offline evaluatie: baseline (populair) vs. gepersonaliseerd (item-based CF).

Werkwijze (hold-out-test):
1. Per gebruiker houden we willekeurig 20% van zijn ratings apart: de testset.
2. Beide recommenders leren enkel van de andere 80%: de trainset.
3. Elke recommender maakt per gebruiker een top-10 van films die hij in de
   trainset nog niet beoordeelde.
4. Een treffer is een film uit die top-10 die de gebruiker in de testset
   met minstens 4 sterren beoordeelde (= een film die hij echt goed vond).

Uitvoeren vanuit de map film-recommender:  python -m app.evaluation
Met `--json data/evaluation.json` wordt het resultaat ook bewaard. De Dockerfile
doet dat tijdens `docker build`; het dashboard (/dashboard) leest dat bestand.
"""

import argparse
import json
from itertools import combinations
from pathlib import Path

import pandas as pd

from app.data_loader import load_movies, load_ratings
from app.personalized import ItemBasedRecommender
from app.recommender import BaselineRecommender

TOP_K = 10
RELEVANT_RATING = 4.0
TEST_FRACTION = 0.2


def split_ratings(ratings: pd.DataFrame, test_fraction: float = TEST_FRACTION, seed: int = 42):
    """Zet per gebruiker `test_fraction` van zijn ratings opzij als testset."""
    test = ratings.groupby("userId").sample(frac=test_fraction, random_state=seed)
    train = ratings.drop(test.index)
    return train, test


def score_lists(top_lists: dict[int, list[int]], relevant: dict[int, set[int]], catalogue_size: int) -> dict:
    """Bereken de metrieken voor één recommender.

    - precision@10: welk deel van de 10 aanbevelingen was een treffer?
    - recall@10: welk deel van de goede testfilms stond in de top-10?
    - hit rate: bij hoeveel gebruikers zat minstens één treffer?
    - coverage: welk deel van de catalogus wordt ooit aanbevolen?
    - personalisatie: 1 - gemiddelde overlap tussen de lijsten van twee gebruikers
      (0 = iedereen krijgt dezelfde lijst, 1 = geen enkele film gedeeld).
    """
    precision, recall, hits = [], [], 0
    for user, good in relevant.items():
        found = len(set(top_lists.get(user, [])) & good)
        precision.append(found / TOP_K)
        recall.append(found / len(good))
        hits += found > 0

    lists = [set(items) for items in top_lists.values() if items]
    overlaps = [len(a & b) / len(a | b) for a, b in combinations(lists, 2)]
    recommended = set().union(*lists) if lists else set()

    return {
        "precision@10": sum(precision) / len(precision),
        "recall@10": sum(recall) / len(recall),
        "hit rate": hits / len(relevant),
        "coverage": len(recommended) / catalogue_size,
        "personalisation": 1 - sum(overlaps) / len(overlaps) if overlaps else 0.0,
    }


def evaluate(ratings: pd.DataFrame) -> dict:
    """Vergelijk de drie recommenders; het resultaat is ook wat het dashboard toont."""
    train, test = split_ratings(ratings)
    movies = load_movies(train)
    seen = train.groupby("userId")["movieId"].apply(set).to_dict()
    relevant = (
        test[test["rating"] >= RELEVANT_RATING].groupby("userId")["movieId"].apply(set).to_dict()
    )

    def same_list_for_everyone(ranking: list[int]) -> dict[int, list[int]]:
        """Niet-gepersonaliseerd: één ranglijst, enkel zonder de al geziene films."""
        return {user: [m for m in ranking if m not in seen.get(user, set())][:TOP_K] for user in relevant}

    # Baseline van de app: hoogste gemiddelde score (minstens 20 stemmen).
    popular = list(BaselineRecommender(movies).popular(limit=len(movies), min_votes=20)["movieId"])
    # Extra, strengere referentie: gewoon de vaakst beoordeelde films.
    most_rated = list(movies.sort_values("votes", ascending=False)["movieId"])

    # Gepersonaliseerd: item-based CF op de trainset van elke gebruiker.
    model = ItemBasedRecommender(train, movies)
    personalised = {
        user: list(
            model.recommend(model.user_weights(user), limit=TOP_K, exclude=seen.get(user, set()))["movieId"]
        )
        for user in relevant
    }

    catalogue = train["movieId"].nunique()
    top_lists = [
        ("baseline", "Baseline (popular, top rated)", same_list_for_everyone(popular)),
        ("reference", "Reference (most rated)", same_list_for_everyone(most_rated)),
        ("personalised", "Personalised (item-based CF)", personalised),
    ]
    return {
        "users": len(relevant),
        "top_k": TOP_K,
        "test_fraction": TEST_FRACTION,
        "relevant_rating": RELEVANT_RATING,
        "recommenders": [
            {"key": key, "name": name, "metrics": score_lists(lists, relevant, catalogue)}
            for key, name, lists in top_lists
        ],
    }


def as_markdown(results: dict) -> str:
    metrics = list(results["recommenders"][0]["metrics"])
    lines = [
        "| Recommender | " + " | ".join(metrics) + " |",
        "| --- |" + " ---: |" * len(metrics),
    ]
    for recommender in results["recommenders"]:
        values = recommender["metrics"]
        lines.append(f"| {recommender['name']} | " + " | ".join(f"{values[m]:.3f}" for m in metrics) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare the baseline with the personalised recommender offline.")
    parser.add_argument("--json", type=Path, help="also save the results as JSON (read by the dashboard)")
    args = parser.parse_args()

    results = evaluate(load_ratings())
    print(f"Evaluated on {results['users']} users ({TEST_FRACTION:.0%} hold-out, top-{TOP_K}, "
          f"relevant = rating >= {RELEVANT_RATING}).\n")
    print(as_markdown(results))
    if args.json:
        args.json.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(f"\nSaved to {args.json}")
