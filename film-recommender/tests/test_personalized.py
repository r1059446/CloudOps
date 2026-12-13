import pandas as pd
from app.personalized import ItemBasedRecommender


def make_data():
    """Twee 'smaakgroepen': gebruikers 1-4 houden van films 1 en 2,
    gebruikers 5-8 van films 3 en 4. Film 5 vindt iedereen gemiddeld."""
    rows = []
    for user in range(1, 5):
        rows += [(user, 1, 5.0), (user, 2, 5.0), (user, 3, 1.0), (user, 4, 1.0), (user, 5, 3.0)]
    for user in range(5, 9):
        rows += [(user, 1, 1.0), (user, 2, 1.0), (user, 3, 5.0), (user, 4, 5.0), (user, 5, 3.0)]
    ratings = pd.DataFrame(rows, columns=["userId", "movieId", "rating"])
    movies = pd.DataFrame(
        [
            {"movieId": i, "title": f"Movie {i}", "genres": ["Drama"], "year": 2000, "rating": 3.0, "votes": 8}
            for i in range(1, 6)
        ]
    )
    return ratings, movies


def test_liking_a_movie_recommends_movies_liked_by_the_same_people():
    rec = ItemBasedRecommender(*make_data(), min_votes=1)
    result = rec.recommend(rec.profile_weights(liked=[1]))
    ranking = list(result["movieId"])
    assert ranking[0] == 2
    assert ranking.index(3) > ranking.index(5)  # door de andere groep geliefd -> lager
    assert result.loc[0, "reason"] == "Because you liked Movie 1"


def test_different_profiles_get_different_recommendations():
    rec = ItemBasedRecommender(*make_data(), min_votes=1)
    fan_of_1 = list(rec.recommend(rec.profile_weights(liked=[1]))["movieId"])
    fan_of_3 = list(rec.recommend(rec.profile_weights(liked=[3]))["movieId"])
    assert fan_of_1[0] == 2
    assert fan_of_3[0] == 4


def test_dislike_pushes_similar_movies_down():
    rec = ItemBasedRecommender(*make_data(), min_votes=1)
    scored = rec.score_all(rec.profile_weights(liked=[1], disliked=[3]))
    scores = dict(zip(scored["movieId"], scored["score"]))
    assert scores[4] < 0 < scores[2]  # 4 lijkt op de film die ik niet goed vond
    assert 4 not in set(rec.recommend(rec.profile_weights(liked=[1], disliked=[3]))["movieId"])


def test_profile_movies_are_never_recommended_back():
    rec = ItemBasedRecommender(*make_data(), min_votes=1)
    scored = rec.score_all(rec.profile_weights(liked=[1], disliked=[3]))
    assert not {1, 3} & set(scored["movieId"])


def test_unknown_movies_give_empty_result():
    rec = ItemBasedRecommender(*make_data(), min_votes=1)
    assert rec.recommend(rec.profile_weights(liked=[999])).empty


def test_min_votes_keeps_rare_movies_out_of_the_model():
    ratings, movies = make_data()
    ratings = pd.concat([ratings, pd.DataFrame([(1, 6, 5.0)], columns=ratings.columns)])
    rec = ItemBasedRecommender(ratings, movies, min_votes=2)
    assert rec.known_movies([1, 6]) == [1]


def test_user_weights_only_count_movies_above_the_users_own_average():
    rec = ItemBasedRecommender(*make_data(), min_votes=1)
    # Gebruiker 1: 5, 5, 1, 1, 3 -> gemiddelde 3.0; enkel films 1 en 2 liggen erboven.
    assert rec.user_weights(1) == {1: 2.0, 2: 2.0}
    assert rec.user_weights(999) == {}
