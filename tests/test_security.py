"""One user against another, oversized requests, headers, and what errors give away."""
import time
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from agent import voice
from api.db import SessionLocal
from api.guard import MAX_BYTES
from tests.test_auth import PERSON, sign_up
from tests.test_table import table  # noqa: F401  (a fixture)


@pytest.fixture
def two(http):
    """Alice has a cart, a preview and a changed profile. Bob is another logged-in user."""
    unique = time.time_ns()
    alice, bob = sign_up(http, f"alice-{unique}@example.com"), sign_up(http, f"bob-{unique}@example.com")
    alice.put("/profile", diet="nonveg", allergens=["soy"], city="Pune", budget=1500)
    alice.add("plain")
    return alice, bob, alice.preview()["confirmation_id"]


def test_cart_and_order_of_another_user(two):
    alice, bob, confirmation = two
    bob.put("/profile", diet="nonveg", allergens=[], city="Pune", budget=900)
    bob.add("onion")
    assert [i["dish_id"] for i in alice.get("/cart").json()["items"]] == ["plain"]
    assert bob.place(confirmation).status_code == 404
    assert bob.get(f"/approvals/{confirmation}").status_code == bob.post(f"/approvals/{confirmation}").status_code == 404
    order = alice.place(confirmation).json()["order_id"]
    assert bob.get(f"/orders/{order}").status_code == bob.post(f"/orders/{order}/cancel").status_code == 404
    assert bob.get("/orders").json() == [] and alice.get(f"/orders/{order}").json()["status"] == "PLACED"


def test_profile_and_limits_of_another_user(two):
    alice, bob, _ = two
    before = alice.get("/profile").json()
    # A user id in the request changes nothing: the user always comes from the token.
    bob.http.put("/api/profile?user_id=1", headers=bob.headers, json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 50, "user_id": 1, "id": 1})
    bob.post("/limits/reset", user_id=1)
    assert alice.get("/profile").json() == before
    assert "soy" not in bob.http.get("/api/profile", headers=bob.headers).text
    assert bob.get("/chat").json() == {"messages": [], "waiting": None}


def test_table_of_another_user(table, two):  # noqa: F811
    _, bob, _ = two
    host, guest = table(("Ravi", {}))
    guest.add("plain")
    path = "/tables/" + host.base.rsplit("/", 1)[1]
    item, seat = host.get()["items"][0]["id"], guest.get()["me"]["id"]
    assert set(bob.get(path).json()) == {"id", "name", "host", "city", "seats_left", "ordered", "joined"}  # what the invite link shows
    assert bob.get("/tables").json() == []
    tries = [bob.get(path + "/menu"), bob.get(path + "/restaurants"), bob.post(path + "/preview"), bob.post(path + "/order", confirmation_id="x"),
             bob.post(path + "/restaurant", restaurant_id="T1"), bob.post(path + "/items", dish_id="plain"),
             bob.post(f"{path}/items/{item}/quantity", quantity=5), bob.post(f"{path}/items/{item}/eating", eating=True),
             bob.put(path + "/me", diet="veg", allergens=[], budget=100), bob.http.delete(f"/api{path}/members/{seat}", headers=bob.headers)]
    assert [r.json()["code"] for r in tries] == ["NOT_JOINED"] * len(tries)
    assert host.get()["items"][0]["quantity"] == 1 and len(host.get()["members"]) == 2


def test_big_requests_are_refused(http, two):
    alice = two[0]
    big = "x" * (MAX_BYTES + 1)
    assert alice.post("/chat", message=big).json()["code"] == "TOO_LARGE"
    assert http.post("/mcp", content=big, headers=alice.headers).status_code == 413

    def pieces():  # no Content-Length, so only counting the bytes can stop it
        for _ in range(100):
            yield b"x" * 1000
    assert http.post("/api/login", content=pieces()).status_code == 413
    # A recording may be bigger, but not from someone without a login.
    assert http.post("/api/voice", content=b"x" * (voice.MAX_BYTES + 1), headers={"Content-Type": "audio/webm"}).status_code == 401


def test_security_headers_on_every_kind_of_answer(http, two):
    for answer in (http.get("/health"), http.get("/api/cart"), http.get("/nothing-here"), two[0].get("/cart"), http.post("/api/login", content=b"x" * (MAX_BYTES + 1))):
        assert answer.headers["X-Content-Type-Options"] == "nosniff" and answer.headers["X-Frame-Options"] == "DENY"
        assert "max-age" in answer.headers["Strict-Transport-Security"] and answer.headers["Referrer-Policy"] == "no-referrer"
        assert "default-src 'none'" in answer.headers["Content-Security-Policy"]


def test_errors_do_not_repeat_secrets(http):
    for body in ({"email": "a@example.com", "password": {"typed": "my-real-secret-1"}}, PERSON | {"email": "bad", "password": "my-real-secret-1"}):
        answer = http.post("/api/signup", json=body)
        assert answer.status_code == 422 and "my-real-secret-1" not in answer.text and answer.json()["detail"][0]["msg"]
    with SessionLocal() as db, pytest.raises(DBAPIError) as problem:  # what the log would show if a query failed
        db.execute(text("SELECT broken FROM nowhere WHERE x = :word"), {"word": "my-real-secret-1"})
    assert "nowhere" in str(problem.value) and "my-real-secret-1" not in str(problem.value)
