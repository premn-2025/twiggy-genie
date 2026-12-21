"""Test setup: a separate twiggy_test database, so tests never touch development data."""
import os
import socket
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import psycopg
import pytest
import uvicorn

ADMIN_URL = os.environ.get("TEST_ADMIN_URL", "postgresql://twiggy:twiggy@localhost:5433/twiggy")
os.environ["DATABASE_URL"] = ADMIN_URL.rsplit("/", 1)[0] + "/twiggy_test"  # must be set before api.db is imported

from fastapi.testclient import TestClient  # noqa: E402

from agent.routes import chat_limit  # noqa: E402
from agent import voice  # noqa: E402
from api import clock, routes, table_routes  # noqa: E402
from api.db import SessionLocal  # noqa: E402
from api.main import app  # noqa: E402
from api.models import Dish, Restaurant  # noqa: E402
from data.importer import import_files  # noqa: E402

DATA = Path(__file__).parent.parent / "data"


@pytest.fixture(scope="session")
def database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS twiggy_test WITH (FORCE)")
        conn.execute("CREATE DATABASE twiggy_test")
    import_files(DATA / "restaurants.json", DATA / "dishes.json")
    with SessionLocal.begin() as db:  # one small, predictable restaurant for exact checks
        db.add(Restaurant(id="T1", name="Test Kitchen", city="Pune", cuisines=["Test"], rating=5, lat=18.52, lng=73.85,
                          opens_at=datetime.min.time(), closes_at=datetime.min.time(), delivery_fee=3000, description="x"))
        db.flush()
        for id, name, price, kind, jain, allergens, known, spice in [
            ("plain", "Zed Plain Rice", 100, "veg", True, [], True, 0),
            ("onion", "Zed Onion Curry", 200, "veg", False, [], True, 3),
            ("nutty", "Zed Secret Sauce", 150, "veg", True, ["peanut"], True, 1),
            ("unknown", "Zed Mystery Bowl", 150, "veg", True, [], False, 1),
            ("egg", "Zed Egg Roll", 120, "egg", False, ["egg"], True, 1),
            ("meat", "Zed Chicken", 300, "nonveg", False, [], True, 2),
            ("edge", "Zed Feast Lite", 1970, "veg", True, [], True, 0),
            ("big", "Zed Feast", 1971, "veg", True, [], True, 0),
        ]:
            db.add(Dish(id=id, restaurant_id="T1", name=name, cuisine="Test", price=price * 100, food_type=kind, jain_ok=jain,
                        allergens=allergens, allergens_known=known, spice=spice, prep_min=10, rating=4))


class Client:
    """A logged-in user calling the REST API."""

    def __init__(self, http, token):
        self.http, self.token, self.headers = http, token, {"Authorization": f"Bearer {token}"}

    def get(self, path, **params):
        return self.http.get("/api" + path, headers=self.headers, params=params)

    def post(self, path, **body):
        return self.http.post("/api" + path, headers=self.headers, json=body)

    def put(self, path, **body):
        return self.http.put("/api" + path, headers=self.headers, json=body)

    def add(self, dish_id, **extra):
        return self.post("/cart", dish_id=dish_id, **extra)

    def preview(self, **body):
        response = self.post("/orders/preview", **body)
        assert response.status_code == 200, response.text
        return response.json()

    def place(self, confirmation_id):
        return self.post("/orders", confirmation_id=confirmation_id)


@pytest.fixture(scope="session")
def url(database):
    """The address of /mcp on a real server, for tests that need real HTTP."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        assert thread.is_alive()
        time.sleep(0.05)
    os.environ["MCP_URL"] = f"http://127.0.0.1:{port}/mcp"  # so Genie finds the test server
    yield os.environ["MCP_URL"]
    server.should_exit = True
    thread.join()


@pytest.fixture
def http(database):
    for limit in (routes.signup_limit, routes.login_limit, routes.email_limit, routes.eval_limit, routes.follow_limit, chat_limit, voice.minute_limit, voice.day_limit,
                  table_routes.start_limit, table_routes.join_limit, table_routes.change_limit):
        limit.counts = {}
    return TestClient(app)


@pytest.fixture
def new_user(http):
    def make(diet="nonveg", allergens=(), city="Pune", budget=1000):
        r = http.post("/api/eval/token", json={"diet": diet, "allergens": list(allergens), "city": city, "budget": budget})
        assert r.status_code == 200, r.text
        return Client(http, r.json()["token"])
    return make


@pytest.fixture
def travel(monkeypatch):
    """travel(minutes=5) moves the app's clock forward."""
    real, offset = clock.now, [timedelta()]
    monkeypatch.setattr(clock, "now", lambda: real() + offset[0])

    def move(**kwargs):
        offset[0] += timedelta(**kwargs)
    return move
