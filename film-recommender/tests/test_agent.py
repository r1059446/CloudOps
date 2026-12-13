import pandas as pd
import pytest

from app.agent import RefinementAgent, TitleIndex, apply_filters, interpret, normalize_title
from app.personalized import ItemBasedRecommender
from app.recommender import BaselineRecommender
from app.schemas import Preferences

MOVIES = pd.DataFrame(
    [
        {"movieId": 1, "title": "Toy Story (1995)", "genres": ["Animation", "Comedy"], "year": 1995, "rating": 3.9, "votes": 200},
        {"movieId": 2, "title": "Matrix, The (1999)", "genres": ["Action", "Sci-Fi"], "year": 1999, "rating": 4.2, "votes": 270},
        {"movieId": 3, "title": "Scream (1996)", "genres": ["Horror", "Mystery"], "year": 1996, "rating": 3.4, "votes": 80},
        {"movieId": 4, "title": "Groundhog Day (1993)", "genres": ["Comedy", "Romance"], "year": 1993, "rating": 3.9, "votes": 140},
        {"movieId": 5, "title": "Inception (2010)", "genres": ["Action", "Sci-Fi"], "year": 2010, "rating": 4.1, "votes": 140},
        {"movieId": 6, "title": "Star Wars: Episode IV - A New Hope (1977)", "genres": ["Adventure", "Sci-Fi"], "year": 1977, "rating": 4.2, "votes": 250},
        {"movieId": 7, "title": "Little Gem (2005)", "genres": ["Comedy"], "year": 2005, "rating": 4.4, "votes": 25},
    ]
)
TITLES = TitleIndex(MOVIES)
TITLE_OF = dict(zip(MOVIES["movieId"], MOVIES["title"]))


def understand(message, current=None):
    return interpret(message, current or Preferences(), TITLES, TITLE_OF)


# ---------- Interpretatie ----------
def test_genres_and_negation_in_english():
    prefs = understand("No horror, something funny").preferences
    assert prefs.exclude_genres == ["Horror"]
    assert prefs.include_genres == ["Comedy"]


def test_negation_only_applies_to_words_after_it():
    prefs = understand("Iets grappigs zonder horror").preferences
    assert prefs.include_genres == ["Comedy"]
    assert prefs.exclude_genres == ["Horror"]


def test_dutch_conjunction_splits_wishes():
    prefs = understand("geen drama maar wel actie").preferences
    assert prefs.exclude_genres == ["Drama"]
    assert prefs.include_genres == ["Action"]


@pytest.mark.parametrize("message", ["something from the 90s", "iets uit de jaren 90", "nineties please", "the 1990s"])
def test_decades(message):
    prefs = understand(message).preferences
    assert (prefs.year_min, prefs.year_max) == (1990, 1999)


def test_year_range_and_bounds():
    assert (understand("between 1990 and 2000").preferences.year_min,
            understand("between 1990 and 2000").preferences.year_max) == (1990, 2000)
    assert understand("na 2005").preferences.year_min == 2005
    assert understand("before 1990").preferences.year_max == 1989


def test_negated_old_means_not_too_old():
    prefs = understand("niet te oud").preferences
    assert prefs.year_min == 1980 and prefs.year_max is None


def test_comparatives_newer_and_older():
    prefs = understand("iets zoals Toy Story maar nieuwer").preferences  # voorbeeld uit de README
    assert prefs.reference_movies == [1]
    assert (prefs.year_min, prefs.year_max) == (2010, None)
    assert understand("iets ouder").preferences.year_max == 1979


@pytest.mark.parametrize("message, years", [
    ("newer than 2000", (2000, None)),
    ("nieuwer dan 2000", (2000, None)),
    ("older than 1990", (None, 1989)),
    ("ouder dan 1990", (None, 1989)),
    ("90s classics", (1990, 1999)),
])
def test_an_explicit_year_wins_over_a_vague_new_or_old(message, years):
    prefs = understand(message).preferences
    assert (prefs.year_min, prefs.year_max) == years


@pytest.mark.parametrize("message", [
    "horror is niet mijn ding",
    "horror is not my thing",
    "horror isn't for me",
    "horror vind ik niet leuk",
    "ik heb een hekel aan horror",
    "I dislike horror",
    "anything but horror",
])
def test_dislikes_in_everyday_phrasing(message):
    prefs = understand(message).preferences
    assert prefs.exclude_genres == ["Horror"]
    assert prefs.include_genres == []


def test_a_dislike_only_applies_to_its_own_part_of_the_sentence():
    prefs = understand("comedy is fine, but horror is not for me").preferences
    assert prefs.include_genres == ["Comedy"]
    assert prefs.exclude_genres == ["Horror"]


def test_an_unknown_word_after_a_negation_leaves_the_wish_alone():
    prefs = understand("comedy without Adam Sandler").preferences  # acteurs kent de agent niet
    assert prefs.include_genres == ["Comedy"]
    assert prefs.exclude_genres == []


def test_quality_and_hidden_gems():
    prefs = understand("hidden gems with a high rating").preferences
    assert prefs.popularity == "hidden"
    assert prefs.min_rating == 4.0
    assert understand("at least 3.5 stars").preferences.min_rating == 3.5
    assert understand("niet bekend").preferences.popularity == "hidden"


def test_reference_movie_is_found_and_not_read_as_genre():
    result = understand("More like The Matrix but less violent")
    assert result.preferences.reference_movies == [2]
    assert "Action" in result.preferences.exclude_genres  # "less violent"
    star_wars = understand("iets zoals star wars").preferences
    assert star_wars.reference_movies == [6]


def test_unknown_reference_is_reported():
    assert understand("movies like Nonexistent Film Title").unknown_reference == "Nonexistent Film Title"


def test_wishes_accumulate_and_reset_clears_them():
    first = understand("no horror").preferences
    second = understand("from the 90s", first).preferences
    assert second.exclude_genres == ["Horror"] and second.year_min == 1990
    assert understand("reset", second).preferences == Preferences()


def test_including_a_genre_removes_it_from_the_exclusions():
    prefs = understand("ok, horror after all", Preferences(exclude_genres=["Horror"])).preferences
    assert prefs.exclude_genres == [] and prefs.include_genres == ["Horror"]


def test_message_without_wishes_changes_nothing():
    result = understand("hmm, I don't know")
    assert result.understood == []
    assert result.preferences == Preferences()


def test_normalize_title_moves_articles_to_the_front():
    assert normalize_title("Matrix, The (1999)") == "the matrix"
    assert normalize_title("Monsters, Inc. (2001)") == "monsters inc"


# ---------- Filters ----------
def test_apply_filters():
    prefs = Preferences(include_genres=["Comedy"], exclude_genres=["Romance"], year_max=2000)
    assert list(apply_filters(MOVIES, prefs)["movieId"]) == [1]


# ---------- Volledige agent ----------
def make_agent():
    # Gebruikers 1-5 houden van sci-fi (2, 5, 6), gebruikers 6-10 van komedie (1, 4, 7).
    rows = []
    for user in range(1, 6):
        rows += [(user, 2, 5.0), (user, 5, 5.0), (user, 6, 4.5), (user, 1, 2.0), (user, 3, 3.0)]
    for user in range(6, 11):
        rows += [(user, 1, 5.0), (user, 4, 4.5), (user, 7, 5.0), (user, 3, 2.0), (user, 2, 2.0)]
    ratings = pd.DataFrame(rows, columns=["userId", "movieId", "rating"])
    baseline = BaselineRecommender(MOVIES)
    return RefinementAgent(ItemBasedRecommender(ratings, MOVIES, min_votes=1), baseline)


def test_agent_ranks_for_the_profile_and_applies_wishes():
    answer = make_agent().respond("no horror", liked=[2], disliked=[], preferences=Preferences(), limit=3)
    ids = list(answer.results["movieId"])
    assert answer.strategy == "agent:personalized"
    assert ids[0] in {5, 6}            # lijkt het meest op The Matrix
    assert 3 not in ids and 2 not in ids  # geen horror, geen film uit het profiel
    assert answer.results.loc[0, "reason"].startswith("Because you liked")
    assert "No Horror" in answer.active_filters


def test_agent_without_profile_falls_back_to_popular():
    answer = make_agent().respond("comedy", liked=[], disliked=[], preferences=Preferences(), limit=2)
    assert answer.strategy == "agent:popular"
    assert all("Comedy" in g for g in answer.results["genres"])
    assert "profile is still empty" in answer.reply


def test_agent_tops_up_when_soft_wishes_are_too_strict():
    answer = make_agent().respond("hidden gems", liked=[], disliked=[], preferences=Preferences(), limit=3)
    assert list(answer.results["movieId"])[0] == 7  # de enige minder bekende film komt eerst
    assert len(answer.results) == 3
    assert "ignore the rating/popularity wish" in answer.reply


def test_agent_says_when_nothing_matches():
    answer = make_agent().respond("western from the 1920s", liked=[], disliked=[], preferences=Preferences())
    assert answer.results.empty
    assert "No movies match" in answer.reply
