"""Weather suggestions: the rule, the cache, and that a failed call or a blocked dish never gets through."""
import httpx
import pytest

from api import weather
from tests.test_auth import sign_up


@pytest.fixture(autouse=True)
def empty_cache():
    weather.cache.clear()


@pytest.mark.parametrize("temperature,code,mood", [(25, 61, "Rainy"), (35, 95, "Rainy"), (35, 0, "Hot"), (12, 3, "Cool"), (25, 0, None), (18, 45, None)])
def test_rule(temperature, code, mood):
    found = weather.suggest(temperature, code)
    assert (found and found["mood"]) == mood


def test_answer_is_kept_and_knows_nothing_about_the_user(new_user, monkeypatch):
    calls = []
    monkeypatch.setattr(weather, "fetch", lambda lat, lng: calls.append((lat, lng)) or (36.4, 0))
    first = new_user(diet="jain").get("/weather").json()
    assert first["mood"] == "Hot" and first["temperature"] == 36
    assert new_user(diet="nonveg").get("/weather").json() == first and len(calls) == 1


def test_a_failed_call_gives_no_suggestion(new_user, monkeypatch):
    def fail(lat, lng):
        raise httpx.ConnectTimeout("slow")
    monkeypatch.setattr(weather, "fetch", fail)
    response = new_user().get("/weather")
    assert response.status_code == 200 and response.json() is None


def test_every_mood_finds_only_allowed_dishes(new_user):
    user = new_user(diet="jain", allergens=["dairy"], city="Bengaluru", budget=400)
    for temperature, code in ((25, 61), (35, 0), (10, 0)):
        found = [user.get("/restaurants", query=words).json() for words in weather.suggest(temperature, code)["searches"]]
        dishes = [d for result in found for r in result["restaurants"] for d in r["dishes"]]
        assert dishes and all(d["jain_ok"] and "dairy" not in d["allergens"] for d in dishes)


def test_only_the_city_centre_is_sent(http, monkeypatch):
    sent = []
    monkeypatch.setattr(weather, "fetch", lambda lat, lng: sent.append((lat, lng)) or (25, 0))
    for number, area in enumerate((None, "Viman Nagar")):
        weather.cache.clear()
        user = sign_up(http, f"sky{number}@example.com")
        user.put("/profile", diet="veg", allergens=[], city="Pune", budget=500, area=area)
        user.get("/weather")
    assert sent[0] == sent[1]


def test_ready_says_why_the_last_call_failed(http, new_user, monkeypatch):
    def fail(lat, lng):
        request = httpx.Request("GET", "https://example.com")
        raise httpx.HTTPStatusError("x", request=request, response=httpx.Response(429, text='{"reason":"limit used up"}', request=request))
    monkeypatch.setattr(weather, "fetch", fail)
    new_user().get("/weather")
    assert "429" in http.get("/ready").json()["weather"] and "limit used up" in http.get("/ready").json()["weather"]
