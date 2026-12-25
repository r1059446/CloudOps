"""End-to-end tests op de echte MovieLens-data via de API."""
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app

client = TestClient(app)

TOY_STORY, LION_KING, MATRIX, STAR_WARS, ALIEN = 1, 364, 2571, 260, 1214


def ids(response):
    return [movie["movieId"] for movie in response.json()["results"]]


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_browsers_always_check_for_a_newer_version():
    """Anders combineert een browser na een deploy de nieuwe HTML met een oud, bewaard app.js: geen films."""
    for path in ("/", "/dashboard", "/static/app.js", "/static/styles.css"):
        assert client.get(path).headers.get("cache-control") == "no-cache", path


def test_model_is_built_once_at_startup_not_per_request(monkeypatch):
    """Op een koude container stuurt het dashboard 6 aanvragen tegelijk; die mogen niet elk een model bouwen."""
    builds = []

    class CountingRecommender(main.ItemBasedRecommender):
        def __init__(self, *args, **kwargs):
            builds.append(1)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(main, "ItemBasedRecommender", CountingRecommender)
    main.get_personalizer.cache_clear()
    try:
        with TestClient(app) as started:  # `with` voert het opstarten (lifespan) uit
            assert len(builds) == 1       # al gebouwd vóór de eerste aanvraag
            started.post("/recommendations/personalized", json={"liked": [TOY_STORY]})
            started.post("/recommendations/compare", json={"liked": [TOY_STORY]})
        assert len(builds) == 1           # de aanvragen hergebruiken dat ene model
    finally:
        main.get_personalizer.cache_clear()


def test_personalized_picks_differ_per_profile_and_explain_themselves():
    family = client.post("/recommendations/personalized", json={"liked": [TOY_STORY, LION_KING], "limit": 10})
    scifi = client.post("/recommendations/personalized", json={"liked": [MATRIX, STAR_WARS, ALIEN], "limit": 10})
    assert family.status_code == scifi.status_code == 200
    assert family.json()["strategy"] == "personalized:item-cf"
    assert not set(ids(family)) & {TOY_STORY, LION_KING}  # profielfilms komen niet terug
    assert len(set(ids(family)) & set(ids(scifi))) <= 2   # andere smaak -> (bijna) andere lijst
    assert family.json()["results"][0]["reason"].startswith("Because you liked")


def test_empty_profile_falls_back_to_the_baseline():
    response = client.post("/recommendations/personalized", json={"liked": []})
    assert response.json()["strategy"] == "popular:cold-start"
    assert response.json()["count"] == 10


def test_compare_shows_baseline_next_to_personal_picks():
    body = client.post("/recommendations/compare", json={"liked": [MATRIX, ALIEN], "limit": 8}).json()
    assert body["baseline"]["strategy"] == "popular"
    assert body["personalized"]["strategy"] == "personalized:item-cf"
    assert body["overlap"] < 8


def test_movielens_users_get_their_own_recommendations():
    user_1 = client.get("/users/1/recommendations?limit=10")
    user_2 = client.get("/users/2/recommendations?limit=10")
    assert user_1.status_code == user_2.status_code == 200
    assert ids(user_1) != ids(user_2)
    profile = client.get("/users/1").json()
    assert profile["ratings"] > 0 and profile["favourite_genres"]
    assert client.get("/users/999999").status_code == 404
    assert client.get("/users/999999/recommendations").status_code == 404


def test_genres_no_longer_contain_the_no_genres_placeholder():
    assert "(no genres listed)" not in client.get("/genres").json()


# ---------- Dashboard ----------
def test_dashboard_page_is_served():
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_stats_use_the_evaluation_saved_during_the_docker_build(tmp_path, monkeypatch):
    # Staat bewust vóór de andere /stats-tests: die delen daarna één echte berekening (±6 s).
    saved = {
        "users": 3, "top_k": 10, "test_fraction": 0.2, "relevant_rating": 4.0,
        "recommenders": [
            {"key": "baseline", "name": "Baseline", "metrics": {"precision@10": 0.01}},
            {"key": "personalised", "name": "Personalised", "metrics": {"precision@10": 0.02}},
        ],
    }
    path = tmp_path / "evaluation.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    monkeypatch.setattr(main, "EVALUATION_FILE", path)
    main.get_evaluation.cache_clear()
    try:
        assert client.get("/stats").json()["evaluation"] == saved  # gelezen, niet opnieuw berekend
    finally:
        main.get_evaluation.cache_clear()


def test_stats_describe_the_dataset_and_the_model():
    body = client.get("/stats").json()
    # MovieLens "latest-small": 100.836 ratings van 610 gebruikers over 9.742 films.
    assert {k: body["dataset"][k] for k in ("ratings", "users", "movies")} == {
        "ratings": 100836, "users": 610, "movies": 9742,
    }
    assert body["dataset"]["density"] == pytest.approx(0.0170, abs=1e-4)  # 1,7% van alle (gebruiker, film)-paren
    # 2.269 films hebben minstens 10 ratings; hun gelijkenismatrix is 2.269 x 2.269 float32's.
    assert body["model"]["movies"] == 2269
    assert body["model"]["min_votes"] == 10
    assert body["model"]["similarity_mb"] == pytest.approx(2269 * 2269 * 4 / 1e6, abs=0.1)


def test_offline_evaluation_shows_personalisation_beats_both_baselines():
    """Kwaliteitspoort in CI: wordt de personalisatie slechter dan de baseline, dan faalt de pipeline."""
    evaluation = client.get("/stats").json()["evaluation"]
    scores = {r["key"]: r["metrics"] for r in evaluation["recommenders"]}
    assert set(scores) == {"baseline", "reference", "personalised"}
    for metric in ("precision@10", "recall@10", "hit rate", "coverage", "personalisation"):
        assert scores["personalised"][metric] > scores["reference"][metric], metric
        assert scores["personalised"][metric] > scores["baseline"][metric], metric
