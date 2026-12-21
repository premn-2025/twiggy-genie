"""Safe Table: each person's own limits, privacy, the bill, and one order by the host."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from api.db import SessionLocal
from api.models import Restaurant
from api.table import split


class Seat:
    """One person at a table: the host with a login, or a guest with a table token."""

    def __init__(self, http, table_id, headers):
        self.http, self.base, self.headers = http, f"/api/tables/{table_id}", headers

    def get(self, path=""):
        return self.http.get(self.base + path, headers=self.headers).json()

    def post(self, path, **body):
        return self.http.post(self.base + path, headers=self.headers, json=body)

    def add(self, dish_id, shared=False):
        return self.post("/items", dish_id=dish_id, shared=shared)

    def share(self, item_id, eating=True):
        return self.post(f"/items/{item_id}/eating", eating=eating)

    def code(self, response):
        return response.json()["code"]


@pytest.fixture
def table(http):
    """table(host profile, guest, guest...) returns the seats, with the test restaurant already chosen."""
    def make(*guests, choose=True, **profile):
        person = {"email": f"host-{time.time_ns()}@example.com", "password": "tasty lunch 42", "diet": "nonveg", "allergens": [], "city": "Pune", "budget": 1000}
        token = http.post("/api/signup", json=person | profile).json()["token"]
        login = {"Authorization": f"Bearer {token}"}
        table_id = http.post("/api/tables", headers=login, json={"name": "Friday lunch", "host_name": "Asha"}).json()["id"]
        host = Seat(http, table_id, login)
        seats = [host]
        for name, limits in guests:
            token = http.post(f"/api/tables/{table_id}/join", json={"name": name, "diet": "nonveg", "allergens": [], "budget": 1000} | limits).json()["token"]
            seats.append(Seat(http, table_id, {"X-Table-Token": token}))
        if choose:
            assert host.post("/restaurant", restaurant_id="T1").status_code == 204
        return seats
    return make


def test_one_dish_is_refused_for_the_allergic_guest_and_allowed_for_another(table):
    host, allergic, other = table(("Ravi", {"allergens": ["moongphali"]}), ("Meera", {}))
    refused = allergic.add("nutty")
    assert refused.json() == {"code": "DISH_NOT_ALLOWED", "message": "Zed Secret Sauce contains peanut."}
    assert other.add("nutty", shared=True).status_code == 204
    item = host.get()["items"][0]["id"]
    assert allergic.code(allergic.share(item)) == "DISH_NOT_ALLOWED"  # sharing it is refused too
    assert host.share(item).status_code == 204
    blocked = {d["dish_id"]: d["blocked"] for d in allergic.get("/menu")}
    assert blocked["nutty"] == "contains peanut" and blocked["plain"] == ""
    assert not next(d for d in other.get("/menu") if d["dish_id"] == "nutty")["blocked"]


def test_limits_stay_private(table):
    host, ravi = table(("Ravi", {"allergens": ["soy"], "diet": "jain", "budget": 777}))
    ravi.add("plain")
    seen = host.http.get(host.base, headers=host.headers).text
    assert "soy" not in seen and "jain" not in seen.lower() and "777" not in seen
    assert set(host.http.get(host.base).json()) == {"id", "name", "host", "city", "seats_left", "ordered", "joined"}  # with only the link
    assert ravi.get()["me"]["allergens"] == ["soy"]


def test_people_change_only_their_own(table):
    host, ravi, meera = table(("Ravi", {}), ("Meera", {}))
    ravi.add("plain")
    item = host.get()["items"][0]["id"]
    for person in (host, meera):
        assert person.code(person.post(f"/items/{item}/quantity", quantity=3)) == "NOT_YOURS"
        assert person.code(person.share(item)) == "NOT_SHARED"
        person.share(item, eating=False)  # they are not eating it, so nothing changes
    assert host.get()["items"][0]["quantity"] == 1
    ids = {m["name"]: m["id"] for m in host.get()["members"]}
    assert ravi.http.delete(f"{ravi.base}/members/{ids['Meera']}", headers=ravi.headers).status_code == 404
    for path, body in (("/restaurant", {"restaurant_id": "T1"}), ("/preview", {}), ("/order", {"confirmation_id": "x"})):
        assert ravi.code(ravi.post(path, **body)) == "HOST_ONLY"
    assert ravi.get("/restaurants")["code"] == "HOST_ONLY"
    assert ravi.http.post(ravi.base + "/items", json={"dish_id": "plain"}).json()["code"] == "NOT_JOINED"


def test_a_token_opens_only_its_own_table(table):
    _, ravi = table(("Ravi", {}))
    other = table()[0]
    assert ravi.http.get(other.base, headers=ravi.headers).json()["joined"] is False
    assert ravi.http.post(other.base + "/items", headers=ravi.headers, json={"dish_id": "plain"}).status_code == 401


def test_split_always_adds_up():
    assert split(10000, [3, 1, 2]) == {1: 3334, 2: 3333, 3: 3333}
    assert all(sum(split(amount, list(range(n))).values()) == amount for amount in range(0, 500, 7) for n in range(1, 7))


def test_shared_dish_and_fee_are_divided(table):
    host, ravi, meera = table(("Ravi", {}), ("Meera", {}))
    host.add("onion", shared=True)  # ₹200
    item = host.get()["items"][0]["id"]
    ravi.share(item), meera.share(item)
    ravi.add("plain")  # ₹100, his alone
    seen = host.get()
    assert [m["share"] for m in seen["members"]] == [76.67, 176.67, 76.66]  # 200/3 each, plus 30/3 for delivery
    assert round(sum(m["share"] for m in seen["members"]), 2) == seen["cart"]["total"] == 330


def test_a_share_is_kept_within_the_persons_limit(table):
    host, ravi = table(("Ravi", {"budget": 150}))
    assert ravi.code(ravi.add("onion", shared=True)) == "OVER_SHARE"  # ₹200 alone
    assert ravi.get()["items"] == []
    host.add("onion", shared=True)
    item = host.get()["items"][0]["id"]
    assert ravi.share(item).status_code == 204  # ₹115 with the fee
    host.share(item, eating=False)  # now Ravi would pay for all of it
    seen = host.get()
    assert [m["ok"] for m in seen["members"]] == [True, False]
    assert host.post("/preview").json() == {"code": "PERSON_NOT_OK", "message": "Something no longer fits for Ravi. They can see why on their own screen, and change it there."}
    assert any(c["state"] == "warn" and c["label"] == "Budget" for c in ravi.get()["me"]["checks"])


def test_host_places_one_order_and_a_guest_change_stops_an_old_preview(table):
    host, ravi = table(("Ravi", {"diet": "veg"}))
    host.add("meat"), ravi.add("plain")
    old = host.post("/preview").json()
    assert [(p["name"], p["share"]) for p in old["people"]] == [("Asha", 315.0), ("Ravi", 115.0)]
    ravi.add("onion")
    assert host.code(host.post("/order", confirmation_id=old["confirmation_id"])) == "CONFIRMATION_INVALIDATED"
    new = host.post("/preview").json()
    solo = host.http.post("/api/orders", headers=host.headers, json={"confirmation_id": new["confirmation_id"]})
    assert solo.status_code == 404  # a table's preview does not work as a solo one
    order = host.post("/order", confirmation_id=new["confirmation_id"]).json()
    assert order["total"] == 630 and order["status"] == "PLACED"
    assert host.code(host.post("/order", confirmation_id=new["confirmation_id"])) == "CONFIRMATION_USED"
    assert ravi.code(ravi.add("plain")) == "TABLE_ORDERED" and ravi.get()["order"]["order_id"] == order["order_id"]
    assert [o["order_id"] for o in host.http.get("/api/orders", headers=host.headers).json()] == [order["order_id"]]


def test_new_limits_are_checked_again_before_ordering(table):
    host, ravi = table(("Ravi", {}))
    ravi.add("meat")
    ravi.http.put(ravi.base + "/me", headers=ravi.headers, json={"diet": "veg", "allergens": [], "budget": 1000})
    assert host.code(host.post("/preview")) == "PERSON_NOT_OK"


def test_above_2000_needs_the_hosts_second_yes(table):
    host, ravi = table(("Ravi", {"budget": 2000}), budget=2000)
    host.add("edge"), ravi.add("plain")  # ₹1,970 + ₹100 + ₹30
    preview = host.post("/preview").json()
    assert preview["approval_reasons"] == ["high_value"]
    assert host.code(host.post("/order", confirmation_id=preview["confirmation_id"])) == "APPROVAL_REQUIRED"
    assert host.http.post(f"/api/approvals/{preview['confirmation_id']}", headers=host.headers).status_code == 204
    assert host.post("/order", confirmation_id=preview["confirmation_id"]).status_code == 200


def test_six_seats_even_when_everyone_joins_at_once(table):
    host = table()[0]
    guest = {"name": "G", "diet": "veg", "allergens": [], "budget": 500}
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: host.http.post(host.base + "/join", json=guest).status_code, range(8)))
    assert codes.count(200) == 5 and len(host.get()["members"]) == 6


def test_an_allergy_we_cannot_check_is_refused_at_the_door(table):
    host = table()[0]
    refused = host.http.post(host.base + "/join", json={"name": "Kia", "diet": "veg", "allergens": ["kiwi"], "budget": 500})
    assert refused.status_code == 422 and "kiwi" in refused.json()["message"] and len(host.get()["members"]) == 1


def test_restaurants_work_for_everyone_and_say_why_when_none_do(table):
    host, _ = table(("Ravi", {"diet": "jain", "allergens": ["dairy"], "budget": 300}), choose=False)
    found = host.get("/restaurants")
    assert found["restaurants"] and all(r["fewest_options"] > 0 for r in found["restaurants"])
    host.http.post(host.base + "/join", json={"name": "Broke", "diet": "veg", "allergens": [], "budget": 50})
    none = host.get("/restaurants")
    assert none["restaurants"] == [] and "1 person has nothing there because of spending limit" in none["message"]
    assert "Broke" not in none["message"]


def test_changing_the_restaurant_asks_first(table):
    host, ravi = table(("Ravi", {}))
    ravi.add("plain")
    other = next(r["restaurant_id"] for r in host.get("/restaurants")["restaurants"] if r["restaurant_id"] != "T1")
    assert host.code(host.post("/restaurant", restaurant_id=other)) == "WOULD_CLEAR" and host.get()["items"]
    assert host.post("/restaurant", restaurant_id=other, replace=True).status_code == 204 and host.get()["items"] == []


def test_leaving_takes_their_dishes(table):
    host, ravi = table(("Ravi", {}))
    ravi.add("plain"), host.add("onion", shared=True)
    ravi.share(host.get()["items"][1]["id"])
    ravi_id = host.get()["members"][1]["id"]
    assert host.http.delete(f"{host.base}/members/{ravi_id}", headers=host.headers).status_code == 204
    seen = host.get()
    assert [i["dish_id"] for i in seen["items"]] == ["onion"] and len(seen["items"][0]["eaters"]) == 1
    assert ravi.get()["joined"] is False


def test_a_table_closes_after_two_hours(table, travel):
    host, ravi = table(("Ravi", {}))
    travel(hours=2, minutes=1)
    assert ravi.get()["code"] == "TABLE_EXPIRED" and ravi.code(ravi.add("plain")) == "TABLE_EXPIRED"


def test_a_closed_restaurant_cannot_be_ordered(table):
    host = table()[0]
    host.add("plain")
    preview = host.post("/preview").json()
    with SessionLocal.begin() as db:
        db.get(Restaurant, "T1").accepting_orders = False
    try:
        assert host.code(host.post("/order", confirmation_id=preview["confirmation_id"])) == "RESTAURANT_CLOSED"
    finally:
        with SessionLocal.begin() as db:
            db.get(Restaurant, "T1").accepting_orders = True
