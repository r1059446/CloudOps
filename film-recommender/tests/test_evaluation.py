import pandas as pd
import pytest

from app.evaluation import score_lists, split_ratings


def test_score_lists_on_a_hand_checked_example():
    top_lists = {
        "a": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],  # 2 treffers (1 en 2)
        "b": [1, 2, 3, 4, 5],                  # maar 5 picks, 1 treffer (5): telt toch als 1 op 10
        "c": [11, 12],                         # geen treffer
    }
    relevant = {"a": {1, 2, 99}, "b": {5, 50}, "c": {50}}
    scores = score_lists(top_lists, relevant, catalogue_size=100)
    assert scores == {
        "precision@10": pytest.approx(0.1),          # (2/10 + 1/10 + 0/10) / 3
        "recall@10": pytest.approx(7 / 18),          # (2/3 + 1/2 + 0/1) / 3
        "hit rate": pytest.approx(2 / 3),            # a en b hadden een treffer, c niet
        "coverage": pytest.approx(0.12),             # films 1 t.e.m. 12 uit een catalogus van 100
        "personalisation": pytest.approx(5 / 6),     # overlap a-b = 5/10, a-c = 0, b-c = 0 -> 1 - (0.5 / 3)
    }


def test_split_keeps_a_fifth_of_every_users_ratings_apart():
    sizes = {1: 10, 2: 5, 3: 20}
    ratings = pd.DataFrame(
        [(user, movie, 4.0) for user, count in sizes.items() for movie in range(count)],
        columns=["userId", "movieId", "rating"],
    )
    train, test = split_ratings(ratings)
    assert test.groupby("userId").size().to_dict() == {1: 2, 2: 1, 3: 4}
    assert train.groupby("userId").size().to_dict() == {1: 8, 2: 4, 3: 16}
    assert not set(train.index) & set(test.index)
