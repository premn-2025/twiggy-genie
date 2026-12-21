"""Accounts, tokens and keeping users apart."""
from datetime import timedelta

from sqlalchemy import select, update

from api import clock, routes
from api.auth import SHARED_LOGINS, find_token
from api.db import SessionLocal
from api.models import ApiToken, User
from data.importer import TEST_PASSWORD, TEST_USERS, add_test_users
from tests.conftest import Client

PERSON = {"password": "tasty lunch 42", "diet": "veg", "allergens": ["Groundnuts"], "city": "bangalore", "budget": 500}


def sign_up(http, email):
    return Client(http, http.post("/api/signup", json=PERSON | {"email": email}).json()["token"])


def test_signup_login_logout(http):
    user = sign_up(http, "A@example.com")
    assert user.get("/profile").json() == {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "area": None, "address": "", "budget": 500}
    assert http.post("/api/signup", json=PERSON | {"email": "a@example.com"}).json()["code"] == "EMAIL_TAKEN"
    assert http.post("/api/login", json={"email": "a@example.com", "password": "wrong"}).status_code == 401
    assert http.post("/api/login", json={"email": "nobody@example.com", "password": "wrong"}).status_code == 401
    assert http.post("/api/login", json={"email": "a@example.com", "password": PERSON["password"]}).status_code == 200
    assert user.post("/logout").status_code == 204
    assert user.get("/profile").status_code == 401


def test_secrets_are_hashed(http):
    user = sign_up(http, "hash@example.com")
    with SessionLocal() as db:
        assert db.scalar(select(User.password_hash).where(User.email == "hash@example.com")).startswith("$argon2")
        assert db.scalar(select(ApiToken).where(ApiToken.token_hash == user.token)) is None


def test_missing_bad_and_expired_tokens(http, new_user, travel):
    assert http.get("/api/cart").status_code == 401
    assert Client(http, "made-up").get("/cart").status_code == 401
    user = new_user()
    assert user.get("/cart").status_code == 200
    travel(hours=25)
    assert user.get("/cart").status_code == 401


def test_assistant_token_cannot_change_profile_or_approve(http):
    web = sign_up(http, "web@example.com")
    assistant = Client(http, web.post("/mcp-token").json()["token"])
    assert assistant.get("/profile").status_code == 200
    assert assistant.put("/profile", diet="nonveg", allergens=[], city="Pune", budget=1).json()["code"] == "WEB_LOGIN_REQUIRED"
    assert assistant.post("/approvals/anything").json()["code"] == "WEB_LOGIN_REQUIRED"
    assert assistant.post("/mcp-token").status_code == 403
    assert web.get("/profile").json()["allergens"] == ["peanut"]


def test_eval_token_rejects_bad_profiles_and_floods(http, monkeypatch):
    good = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 500}
    assert http.post("/api/eval/token", json=good | {"diet": "keto"}).status_code == 422
    assert http.post("/api/eval/token", json=good | {"city": "Atlantis"}).json()["code"] == "UNKNOWN_CITY"
    routes.eval_limit.counts = {}
    monkeypatch.setattr(routes.eval_limit, "limit", 2)
    assert [http.post("/api/eval/token", json=good).status_code for _ in range(3)] == [200, 200, 429]


def test_budget_is_optional_because_sample_intents_leave_it_out(http):
    response = http.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"})
    assert Client(http, response.json()["token"]).get("/profile").json()["budget"] == 2000


def test_fake_forwarded_addresses_do_not_bypass_limits(http, monkeypatch):
    monkeypatch.setattr(routes.email_limit, "limit", 3)
    monkeypatch.setattr(routes.eval_limit, "limit", 3)
    profile = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 500}

    def statuses(path, body):
        return [http.post(path, json=body, headers={"X-Forwarded-For": f"1.2.3.{i}", "CF-Connecting-IP": f"1.2.3.{i}"}).status_code
                for i in range(5)]
    assert statuses("/api/login", {"email": "victim@example.com", "password": "guess"}) == [401] * 3 + [429] * 2
    assert statuses("/api/eval/token", profile) == [200] * 3 + [429] * 2
    assert http.post("/api/login", json={"email": "other@example.com", "password": "x"}).status_code == 401  # others unaffected


def test_old_eval_users_are_deleted_with_their_orders(new_user):
    old = new_user()
    old.add("plain")
    assert old.place(old.preview()["confirmation_id"]).status_code == 200
    with SessionLocal.begin() as db:
        user_id = find_token(db, old.token).user_id
        db.execute(update(User).where(User.id == user_id).values(created_at=clock.now() - timedelta(days=3)))
    new_user()
    with SessionLocal() as db:
        assert db.get(User, user_id) is None


def test_users_cannot_reach_each_others_data(new_user):
    a, b = new_user(), new_user()
    a.add("plain")
    confirmation = a.preview()["confirmation_id"]
    assert b.get("/cart").json()["items"] == []
    assert b.place(confirmation).json()["code"] == "INVALID_CONFIRMATION"
    order = a.place(confirmation).json()["order_id"]
    assert b.get(f"/orders/{order}").status_code == 404
    assert b.post(f"/orders/{order}/cancel").status_code == 404
    assert a.get(f"/orders/{order}").json()["status"] == "PLACED"


def test_test_logins_work_and_are_put_back(http):
    for person in TEST_USERS:  # conftest has only one city
        person.city, person.area = "Pune", None
    with SessionLocal() as db:
        add_test_users(db)
    login = {"email": "nonveg@example.com", "password": TEST_PASSWORD}
    user = Client(http, http.post("/api/login", json=login).json()["token"])
    assert user.get("/profile").json()["allergens"] == ["shellfish"]
    user.put("/profile", diet="veg", allergens=[], city="Pune", budget=1)
    with SessionLocal() as db:
        add_test_users(db)
    assert user.get("/profile").json() == {"diet": "nonveg", "allergens": ["shellfish"], "city": "Pune", "area": None, "address": "Test address", "budget": 600}


def test_weak_passwords_are_refused_at_signup(http):
    def problem(password, email="priya.nair+food@example.com"):
        return http.post("/api/signup", json=PERSON | {"email": email, "password": password}).json()
    for weak in ("short1", "onlyletters", "1234567890", "password1", "Password@1", "Welcome123!", "PriyaNair2026", "my-priya.nair-9"):
        assert problem(weak)["code"] == "WEAK_PASSWORD", weak
    assert "token" in problem("mango lassi 7")
    assert "token" in problem("alpaca-hill-9", email="al@example.com")  # a two-letter name is too short to count


def test_change_password(http):
    user = sign_up(http, "changer@example.com")
    other = Client(http, http.post("/api/login", json={"email": "changer@example.com", "password": PERSON["password"]}).json()["token"])
    assistant = Client(http, user.post("/mcp-token").json()["token"])

    def change(current, new, who=user):
        return who.post("/password", current_password=current, new_password=new)
    assert change("wrong", "mango lassi 7").status_code == 403
    assert change(PERSON["password"], "password1").json()["code"] == "WEAK_PASSWORD"
    assert change(PERSON["password"], PERSON["password"]).status_code == 422
    assert change(PERSON["password"], "mango lassi 7", who=assistant).json()["code"] == "WEB_LOGIN_REQUIRED"
    assert change(PERSON["password"], "mango lassi 7").status_code == 204
    assert user.get("/cart").status_code == 200  # this login stays
    assert other.get("/cart").status_code == assistant.get("/cart").status_code == 401  # everything else is logged out
    assert http.post("/api/login", json={"email": "changer@example.com", "password": PERSON["password"]}).status_code == 401
    assert http.post("/api/login", json={"email": "changer@example.com", "password": "mango lassi 7"}).status_code == 200


def test_current_password_cannot_be_guessed_quickly(http, monkeypatch):
    user = sign_up(http, "guess@example.com")
    monkeypatch.setattr(routes.email_limit, "limit", 3)
    assert [user.post("/password", current_password="no", new_password="mango lassi 7").status_code for _ in range(4)] == [403] * 3 + [429]


def test_shared_test_logins_keep_their_password(http):
    assert SHARED_LOGINS == {person.email for person in TEST_USERS}
    for person in TEST_USERS:
        person.city, person.area = "Pune", None
    with SessionLocal() as db:
        add_test_users(db)
    user = Client(http, http.post("/api/login", json={"email": "veg@example.com", "password": TEST_PASSWORD}).json()["token"])
    assert user.post("/password", current_password=TEST_PASSWORD, new_password="mango lassi 7").json()["code"] == "SHARED_LOGIN"
