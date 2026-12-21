"""Search, menu, cart, opening hours, ETA and the order lifecycle."""
from datetime import datetime, time
from types import SimpleNamespace

import pytest

from api.clock import IST
from api.safety import eta_minutes, is_open


@pytest.mark.parametrize("opens,closes,at,expected", [
    (11, 23, 12, True), (11, 23, 23, False), (11, 23, 3, False),
    (18, 2, 19, True), (18, 2, 1, True), (18, 2, 2, False), (18, 2, 12, False), (0, 0, 4, True)])
def test_opening_hours(opens, closes, at, expected):
    r = SimpleNamespace(accepting_orders=True, opens_at=time(opens), closes_at=time(closes))
    moment = datetime(2026, 12, 22, at, tzinfo=IST)
    assert is_open(r, moment) == expected
    r.accepting_orders = False
    assert not is_open(r, moment)


def test_eta_is_prep_plus_travel():
    here, north = SimpleNamespace(lat=12.9, lng=77.5), SimpleNamespace(lat=12.99, lng=77.5)
    assert eta_minutes(10, here, here) == 10
    assert eta_minutes(10, here, north) == 41  # 10.0 km at 20 km/h is just over 30 minutes


def test_search_filters(new_user):
    user = new_user()
    found = user.get("/restaurants", query="biryani", veg=True, max_price=300, max_eta_min=45, min_rating=3.5).json()["restaurants"]
    assert 0 < len(found) <= 5
    for r in found:
        assert r["rating"] >= 3.5 and 0 < len(r["dishes"]) <= 3
        for d in r["dishes"]:
            assert d["food_type"] == "veg" and d["price"] <= 300 and d["eta_min"] <= 45
    open_flags = [r["open_now"] for r in found]
    assert open_flags == sorted(open_flags, reverse=True)
    chinese = user.get("/restaurants", cuisine="chinese").json()["restaurants"]
    assert chinese and all("Chinese" in r["cuisines"] for r in chinese)
    spicy = user.get("/restaurants", query="something spicy").json()["restaurants"]
    assert spicy and all(d["spice"] >= 2 for r in spicy for d in r["dishes"])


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
    other = next(r for r in user.get("/restaurants", query="biryani").json()["restaurants"] if r["open_now"])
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
