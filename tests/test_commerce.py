"""Search, menu, cart, opening hours, ETA and the order lifecycle."""
from datetime import datetime, time
from types import SimpleNamespace

import pytest

from api import safety
from api.clock import IST
from api.safety import eta_minutes, is_open


@pytest.mark.parametrize("opens,closes,at,expected", [
    (11, 23, 12, True), (11, 23, 23, False), (11, 23, 3, False),
    (18, 2, 19, True), (18, 2, 1, True), (18, 2, 2, False), (18, 2, 12, False), (0, 0, 4, True)])
def test_opening_hours_when_enforced(monkeypatch, opens, closes, at, expected):
    monkeypatch.setattr(safety, "ENFORCE_OPEN_HOURS", True)
    r = SimpleNamespace(accepting_orders=True, opens_at=time(opens), closes_at=time(closes))
    moment = datetime(2026, 12, 22, at, tzinfo=IST)
    assert is_open(r, moment) == expected
    r.accepting_orders = False
    assert not is_open(r, moment)


def test_night_orders_work_by_default_but_closed_restaurants_never_do():
    r = SimpleNamespace(accepting_orders=True, opens_at=time(10), closes_at=time(23))
    night = datetime(2026, 12, 22, 3, tzinfo=IST)
    assert is_open(r, night)
    r.accepting_orders = False
    assert not is_open(r, night)


def test_official_ids_work_and_closed_restaurant_is_refused(new_user):
    user = new_user(city="Bengaluru")
    menu = user.get("/restaurants/R001/menu").json()
    assert menu["dishes"][0]["dish_id"] == "D0001" and len(menu["dishes"]) == 25
    assert user.add("D0001").json()["total"] == 343
    assert user.add("D0301", replace_cart=True).json()["code"] == "RESTAURANT_CLOSED"  # R013 has is_open: false


def test_words_like_vegetarian_and_jain_filter_one_search(new_user):
    user = new_user()
    for query, field, value in [("vegetarian dinner", "food_type", "veg"), ("jain food", "jain_ok", True)]:
        found = user.get("/restaurants", query=query).json()["restaurants"]
        assert found and all(d[field] == value for r in found for d in r["dishes"])
    assert user.add("meat").status_code == 200


def test_search_says_when_matches_were_hidden(new_user):
    result = new_user(allergens=["shellfish"], city="Chennai").get("/restaurants", query="prawn").json()
    assert result["restaurants"] == [] and "hidden because of" in result["message"]
    allergic = new_user(diet="nonveg", allergens=["egg"]).get("/restaurants", query="zed egg").json()
    assert "the user's allergies." in allergic["message"]
    assert "Prawn" in result["message"] and "contains shellfish" in result["message"]  # the reason, so no assistant has to guess it


def test_unknown_cuisine_says_which_ones_exist(new_user):
    result = new_user(city="Chennai").get("/restaurants", query="biryani", cuisine="Indian").json()
    assert result["restaurants"] == [] and "Search again without a cuisine" in result["message"] and "South Indian" in result["message"]


def test_eta_is_prep_plus_travel():
    here, north = SimpleNamespace(lat=12.9, lng=77.5), SimpleNamespace(lat=12.99, lng=77.5)
    assert eta_minutes(10, here, here) == 10
    assert eta_minutes(10, here, north) == 41  # 10.0 km at 20 km/h is just over 30 minutes


def test_search_filters(new_user):
    user = new_user(city="Mumbai")
    found = user.get("/restaurants", query="biryanis", veg=True, max_price=400, max_eta_min=45, min_rating=3.5).json()["restaurants"]
    assert 0 < len(found) <= 5
    for r in found:
        assert r["rating"] >= 3.5 and 0 < len(r["dishes"]) <= 3
        for d in r["dishes"]:
            assert d["food_type"] == "veg" and d["price"] <= 400 and d["eta_min"] <= 45
    open_flags = [r["open_now"] for r in found]
    assert open_flags == sorted(open_flags, reverse=True)
    chinese = user.get("/restaurants", cuisine="chinese").json()["restaurants"]
    assert chinese and all("Chinese" in r["cuisines"] for r in chinese)
    spicy = user.get("/restaurants", query="something spicy").json()["restaurants"]
    assert spicy and all(d["spice"] >= 3 for r in spicy for d in r["dishes"])
    # A live chat searched for the Hindi word and wrongly said there was nothing.
    assert user.get("/restaurants", query="teekha").json()["restaurants"] == user.get("/restaurants", query="spicy").json()["restaurants"]
    bengaluru = new_user(city="Bengaluru")  # no restaurant in Mumbai sells desserts
    dessert = bengaluru.get("/restaurants", query="dessert").json()["restaurants"]
    assert dessert and bengaluru.get("/restaurants", query="kuch meetha").json()["restaurants"] == dessert


def test_search_ranks_the_dish_above_the_restaurant_name(new_user):
    def top(city, query):
        result = new_user(city=city).get("/restaurants", query=query).json()
        return result["restaurants"][0], result["message"]
    restaurant, message = top("Mumbai", "chicken biryani")
    assert "Chicken Biryani" in restaurant["dishes"][0]["name"] and message == ""
    restaurant, message = top("Delhi", "chicken biryani")  # Delhi has none, though it has a "Biryani Express 93"
    assert "Chicken" in restaurant["dishes"][0]["name"] and "closest" in message
    restaurant, _ = top("Bengaluru", "Chaat Hub 1")
    assert restaurant["restaurant_id"] == "R001"


def test_search_with_no_match(new_user):
    result = new_user().get("/restaurants", query="biryani", max_price=1).json()
    assert result["restaurants"] == [] and result["message"]


def test_cart_quantity_total_and_remove(new_user):
    user = new_user()
    assert user.add("plain").json()["total"] == 130  # 100 + 30 delivery
    cart = user.add("plain", quantity=2).json()
    assert cart["items"][0]["quantity"] == 2 and cart["total"] == 230
    assert user.add("plain", quantity=0).json()["items"] == []
    assert user.add("plain", quantity=0).json()["code"] == "NOT_IN_CART"
    assert user.add("plain", quantity=-1).json()["code"] == "BAD_QUANTITY"
    assert user.add("no-such-dish").status_code == 404
    assert user.post("/orders/preview").json()["code"] == "EMPTY_CART"


def test_one_restaurant_per_cart(new_user):
    user = new_user()
    user.add("plain")
    other = next(r for r in user.get("/restaurants", query="paneer").json()["restaurants"] if r["open_now"])
    dish = other["dishes"][0]["dish_id"]
    assert user.add(dish).json()["code"] == "DIFFERENT_RESTAURANT"
    assert user.get("/cart").json()["items"][0]["dish_id"] == "plain"
    assert [i["dish_id"] for i in user.add(dish, replace_cart=True).json()["items"]] == [dish]


def test_swap_keeps_quantity_and_failed_swap_changes_nothing(new_user):
    user = new_user(diet="veg")
    user.add("onion", quantity=2)
    before = user.get("/cart").json()
    assert user.add("meat", replace_dish_id="onion").json()["code"] == "DISH_NOT_ALLOWED"
    assert user.get("/cart").json() == before
    after = user.add("plain", replace_dish_id="onion").json()
    assert [(i["dish_id"], i["quantity"]) for i in after["items"]] == [("plain", 2)]


def test_other_city_is_refused(new_user):
    assert new_user(city="Delhi").add("plain").json()["code"] == "OUT_OF_AREA"


def test_lifecycle_and_cancel(new_user, travel):
    user = new_user()

    def order():
        user.add("plain")
        return user.place(user.preview()["confirmation_id"]).json()

    first, second = order(), order()
    assert first["status"] == "PLACED"
    travel(seconds=31)
    assert user.get(f"/orders/{first['order_id']}").json()["status"] == "ACCEPTED"
    assert user.post(f"/orders/{first['order_id']}/cancel").json()["status"] == "CANCELLED"
    for seconds, status in [(30, "PREPARING"), (120, "OUT_FOR_DELIVERY"), (120, "DELIVERED")]:
        travel(seconds=seconds)
        assert user.get(f"/orders/{second['order_id']}").json()["status"] == status
    assert user.post(f"/orders/{second['order_id']}/cancel").json()["code"] == "CANNOT_CANCEL"
    timeline = user.get(f"/orders/{first['order_id']}").json()["timeline"]
    assert [t["status"] for t in timeline] == ["PLACED", "ACCEPTED", "CANCELLED"]
