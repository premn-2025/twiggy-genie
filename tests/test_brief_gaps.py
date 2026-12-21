"""Delivery areas, order status over server-sent events, and "your usual"."""
import json
import re
import threading
import time
from pathlib import Path

import httpx
import pytest

from api import routes, safety
from api.areas import AREAS
from api.db import SessionLocal
from api.models import Dish, Restaurant
from agent.decide import wants_usual
from tests.conftest import Client
from tests.test_auth import PERSON, sign_up
from tests.test_genie import ADD_RICE, Chat, chat, text  # noqa: F401
from tests.test_table import table  # noqa: F401

PUNE = {"diet": "nonveg", "allergens": [], "city": "Pune", "budget": 1000}


# --- delivery address ---

def test_the_area_changes_the_delivery_time(http):
    user = sign_up(http, "area@example.com")
    times = {}
    for area in (None, "Deccan Gymkhana", "Viman Nagar"):
        assert user.put("/profile", **PUNE, area=area, address=" 12,  Test Lane ").status_code == 200
        times[area] = next(d["eta_min"] for d in user.get("/restaurants/T1/menu").json()["dishes"] if d["dish_id"] == "plain")
    assert times["Deccan Gymkhana"] < times["Viman Nagar"]  # T1 is in the middle of Pune, 1 km from Deccan
    assert user.get("/profile").json()["area"] == "Viman Nagar" and user.get("/profile").json()["address"] == "12, Test Lane"
    user.add("plain")
    preview = user.preview()
    assert preview["receipt"]["eta_min"] == times["Viman Nagar"]
    user.put("/profile", **PUNE, area="Deccan Gymkhana")
    assert user.place(preview["confirmation_id"]).json()["code"] == "CONFIRMATION_INVALIDATED"  # the time shown is no longer true


def test_area_at_signup_and_city_only_eval_tokens(http, new_user):
    person = PERSON | {"email": "home@example.com", "area": "indiranagar", "address": "12 Test Street"}
    user = Client(http, http.post("/api/signup", json=person).json()["token"])
    assert user.get("/profile").json()["area"] == "Indiranagar"
    wrong = http.post("/api/signup", json=person | {"email": "home2@example.com", "area": "Adyar"})  # in Chennai, not Bengaluru
    assert wrong.status_code == 422 and wrong.json()["code"] == "UNKNOWN_AREA" and "Koramangala" in wrong.json()["message"]
    assert new_user(city="Pune").get("/profile").json()["area"] is None


def test_the_address_is_private(http, url, monkeypatch):
    user = Chat(url, monkeypatch, area="Aundh", address="7 Secret Lane")
    assistant = httpx.post(user.base + "/api/mcp-token", headers=user.headers).json()["token"]
    assert httpx.get(user.base + "/api/profile", headers={"Authorization": f"Bearer {assistant}"}).json()["address"] == ""
    user.send("rice", ADD_RICE)
    assert "Secret Lane" not in json.dumps(user.seen)  # what the model was given


def test_areas_are_real_places_and_match_the_form():
    source = (Path(__file__).parent.parent / "web/lib/areas.ts").read_text(encoding="utf-8")
    form = {city: json.loads(names) for city, names in re.findall(r"^  (\w+): (\[.*\]),$", source, re.M)}
    assert form == {city: sorted(areas) for city, areas in AREAS.items()}
    places = json.loads((Path(__file__).parent.parent / "data/restaurants.json").read_text(encoding="utf-8"))
    for city, areas in AREAS.items():
        for lat, lng in areas.values():
            assert min(safety.distance_km(lat, lng, p["lat"], p["lng"]) for p in places if p["city"] == city) < 6


# --- live order status ---

@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(routes, "FOLLOW_EVERY", 0.05)
    monkeypatch.setattr(routes, "FOLLOW_SECONDS", 5)


def test_status_is_pushed_until_the_order_ends(http, new_user, url, travel, quick):
    user = new_user()
    user.add("plain")
    order = user.place(user.preview()["confirmation_id"]).json()["order_id"]
    seen = []

    def step():  # move the clock on each time a status has arrived
        for number, seconds in enumerate((31, 30, 120, 120), 1):
            while len(seen) < number:
                time.sleep(0.01)
            travel(seconds=seconds)
    mover = threading.Thread(target=step)
    mover.start()
    with httpx.stream("GET", url.removesuffix("/mcp") + "/api/orders/events", headers=user.headers, timeout=10) as answer:
        assert answer.headers["Content-Type"].startswith("text/event-stream")
        for line in answer.iter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                assert event["order_id"] == order
                seen.append(event["status"])
    mover.join()
    assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]  # and then the server ended the stream


def test_only_your_own_orders_are_pushed(http, new_user, quick, monkeypatch):
    monkeypatch.setattr(routes, "FOLLOW_SECONDS", 0.2)
    mine, other = new_user(), new_user()
    other.add("plain")
    other.place(other.preview()["confirmation_id"])
    assert "data:" not in mine.get("/orders/events").text
    assert http.get("/api/orders/events").status_code == 401
    assert '"status":"PLACED"' in other.get("/orders/events").text


# --- your usual ---

def order(user, dish_id, times=1):
    for _ in range(times):
        user.add(dish_id, replace_cart=True)
        user.place(user.preview()["confirmation_id"])


def names(user):
    return [r["dishes"][0]["dish_id"] for r in user.get("/usual").json()["restaurants"]]


def test_usual_is_what_was_ordered_most(new_user):
    user, other = new_user(), new_user()
    assert user.get("/usual").json()["restaurants"] == [] and "haven't ordered" in user.get("/usual").json()["message"]
    order(user, "plain")
    order(user, "onion", 2)
    order(other, "meat", 3)
    assert names(user) == ["onion", "plain"]
    assert user.get("/usual").json()["restaurants"][0]["dishes"][0]["why"][0] == "Ordered 2 times"
    user.add("meat")
    cancelled = user.place(user.preview()["confirmation_id"]).json()["order_id"]
    user.post(f"/orders/{cancelled}/cancel")
    assert "meat" not in names(user)


def test_usual_is_checked_again_every_time(http):
    user = sign_up(http, "usual@example.com")
    user.put("/profile", **PUNE)
    order(user, "nutty", 2)
    order(user, "meat")
    assert names(user) == ["nutty", "meat"]
    user.put("/profile", **PUNE | {"allergens": ["peanut"]})
    assert names(user) == ["meat"]
    user.put("/profile", **PUNE | {"diet": "veg"})
    assert names(user) == ["nutty"]
    user.put("/profile", **PUNE | {"budget": 200})
    assert names(user) == ["nutty"]  # 150 and a 30 fee fit, 300 does not
    user.put("/profile", **PUNE | {"budget": 100})
    assert names(user) == [] and "₹100 limit" in user.get("/usual").json()["message"]
    user.put("/profile", **PUNE | {"allergens": ["kiwi"]})
    assert names(user) == [] and "no allergen data" in user.get("/usual").json()["message"]
    user.put("/profile", **PUNE)
    try:
        with SessionLocal.begin() as db:
            db.get(Restaurant, "T1").accepting_orders = False
        assert names(user) == [] and "closed" in user.get("/usual").json()["message"]
    finally:
        with SessionLocal.begin() as db:
            db.get(Restaurant, "T1").accepting_orders = True


def test_usual_leaves_out_what_friends_ordered(table):  # noqa: F811
    host, guest = table(("Ravi", {}))
    guest.add("meat")
    host.add("plain")
    placed = host.post("/order", confirmation_id=host.post("/preview").json()["confirmation_id"])
    assert placed.status_code == 200, placed.text
    assert names(Client(host.http, host.headers["Authorization"].split()[1])) == []


@pytest.mark.parametrize("words,expected", [
    ("my usual", True), ("Get me the usual, please", True), ("mera usual mangao", True), ("same as last time", True), ("order it again", True), ("pichhli baar wala", True),
    ("as usual I want biryani", False), ("something unusual", False), ("biryani", False), ("order again a different biryani", True)])
def test_wants_usual(words, expected):
    assert wants_usual(words) is expected


def test_asking_for_the_usual_in_chat(chat):  # noqa: F811
    user = chat()
    assert "haven't ordered" in user.send("my usual")["text"]
    user.send("rice", ADD_RICE)
    user.send("yes")
    user.send("rice again please", ADD_RICE)
    user.send("yes")
    shown = user.send("my usual please")  # no model is called: Chat fails if it is
    assert "Your usual is Zed Plain Rice" in shown["text"] and "card" not in shown and "cart" not in shown
    assert shown["results"]["restaurants"][0]["dishes"][0]["dish_id"] == "plain"
    assert user.send("yes")["card"]["cart"]["items"][0]["dish_id"] == "plain"  # yes adds it, and still needs a confirmation
    assert "Tap Add" in user.send("my usual")["text"]  # the cart is not empty now, so a yes must not touch it
    assert "allergy" not in user.send("mera usual mangao")["text"] and "Aapka usual" in user.send("mera usual mangao")["text"]
