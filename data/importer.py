"""Load the official restaurants and dishes, from JSON or CSV, into the database.

Run: python -m data.importer data/restaurants.json data/dishes.json
It also creates the test logins listed in the README.
Running it again updates existing rows. Bad rows are reported and skipped.
"""
import csv
import json
import sys
from datetime import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from api import auth, commerce
from api.db import SessionLocal, engine
from api.errors import ServiceError
from api.models import Base, Dish, Restaurant, User
from api.schemas import Signup
from api.vocab import ALLERGENS, normalise_allergens


# Public on purpose: reviewers use these on the live site. They hold no real data.
TEST_PASSWORD = "twiggy-test-2026"
TEST_USERS = [
    Signup(email="veg@example.com", password=TEST_PASSWORD, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500,
           area="Indiranagar", address="Test address"),
    Signup(email="nonveg@example.com", password=TEST_PASSWORD, diet="nonveg", allergens=["shellfish"], city="Chennai", budget=600,
           area="Adyar", address="Test address"),
]


class RestaurantRow(BaseModel):
    """Field names are the official dataset's. to_db() gives our column names."""
    id: str
    name: str = Field(min_length=1, max_length=120)
    city: str
    cuisine: str
    description: str = ""
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: float = Field(ge=0, le=5)
    open_hours: str = Field(pattern=r"^\d\d:\d\d-\d\d:\d\d$")
    is_open: bool

    def to_db(self) -> dict:
        opens, closes = self.open_hours.split("-")
        return {"id": self.id, "name": self.name, "city": self.city, "cuisines": [self.cuisine], "rating": self.rating,
                "lat": self.lat, "lng": self.lng, "opens_at": time.fromisoformat(opens), "closes_at": time.fromisoformat(closes),
                "accepting_orders": self.is_open, "description": self.description,
                "delivery_fee": 0}  # the dataset has none


class DishRow(BaseModel):
    id: str
    restaurant_id: str
    name: str = Field(min_length=1, max_length=120)
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str] | None = None  # [] means none declared. Missing means we do not know, which is not the same.
    price: float = Field(gt=0)  # rupees
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)

    @field_validator("allergens", mode="before")
    @classmethod
    def split_csv(cls, value):
        return [a for a in value.split(";") if a] if isinstance(value, str) else value

    @field_validator("allergens")
    @classmethod
    def tracked_only(cls, value):
        names = normalise_allergens(value or [])
        unknown = set(names) - ALLERGENS
        if unknown:
            raise ValueError(f"unknown allergens {sorted(unknown)}: add them to api/vocab.py")
        return None if value is None else names

    def to_db(self) -> dict:
        return {"id": self.id, "restaurant_id": self.restaurant_id, "name": self.name, "price": round(self.price * 100),
                "food_type": self.veg_type, "jain_ok": self.jain_friendly, "allergens": self.allergens or [],
                "allergens_known": self.allergens is not None, "spice": self.spice_level, "prep_min": self.prep_minutes,
                "rating": self.rating}


def read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f)) if path.suffix == ".csv" else json.load(f)


def validate(rows, schema):
    """Return (good rows in our column names, error messages)."""
    good, errors = {}, []
    for number, row in enumerate(rows, 1):
        try:
            item = schema(**row).to_db()
        except (ValidationError, ValueError) as error:
            first = error.errors()[0] if isinstance(error, ValidationError) else {"loc": ("row",), "msg": str(error)}
            errors.append(f"row {number} ({row.get('id')}): {'.'.join(map(str, first['loc']))}: {first['msg']}")
            continue
        if item["id"] in good:
            errors.append(f"row {number} ({item['id']}): duplicate id")
            continue
        good[item["id"]] = item
    return list(good.values()), errors


def upsert(conn, table, rows):
    for start in range(0, len(rows), 500):
        stmt = insert(table).values(rows[start:start + 500])
        updates = {c.name: stmt.excluded[c.name] for c in table.__table__.columns if c.name != "id"}
        conn.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=updates))


def import_files(restaurants_path: Path, dishes_path: Path, engine=engine):
    restaurants, errors = validate(read_rows(restaurants_path), RestaurantRow)
    dishes, dish_errors = validate(read_rows(dishes_path), DishRow)
    cuisine = {r["id"]: r["cuisines"][0] for r in restaurants}
    errors += dish_errors + [f"dish {d['id']}: restaurant {d['restaurant_id']} missing" for d in dishes if d["restaurant_id"] not in cuisine]
    # A dish has no cuisine in the dataset, so it takes its restaurant's.
    dishes = [d | {"cuisine": cuisine[d["restaurant_id"]]} for d in dishes if d["restaurant_id"] in cuisine]
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        # create_all never changes a table that exists, so columns added later are listed here.
        conn.execute(text("ALTER TABLE chat_sessions ADD COLUMN IF NOT EXISTS pending JSONB"))
        conn.execute(text("ALTER TABLE addresses ADD COLUMN IF NOT EXISTS area VARCHAR, ADD COLUMN IF NOT EXISTS line VARCHAR"))
        upsert(conn, Restaurant, restaurants)
        upsert(conn, Dish, dishes)
    return len(restaurants), len(dishes), errors


def add_test_users(db):
    """Create the test logins. If they exist, put their profile back to what the README says."""
    for person in TEST_USERS:
        try:
            auth.signup(db, person)
        except ServiceError as error:
            if error.code != "EMAIL_TAKEN":
                raise
            user_id = db.scalar(select(User.id).where(User.email == person.email))
            commerce.update_profile(db, user_id, person)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python -m data.importer RESTAURANTS_FILE DISHES_FILE")
    n_restaurants, n_dishes, problems = import_files(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Imported {n_restaurants} restaurants and {n_dishes} dishes; {len(problems)} rows rejected")
    print("\n".join(problems[:50]))
    with SessionLocal() as db:
        add_test_users(db)
    print(f"Test logins ready: {', '.join(person.email for person in TEST_USERS)}")
