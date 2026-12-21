"""Load restaurants and dishes from JSON or CSV into the database.

Run: python -m data.importer data/restaurants.json data/dishes.json
Running it again updates existing rows. Bad rows are reported and skipped.
If the official files use other column names, add them to RENAME.
"""
import csv
import json
import sys
from datetime import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.dialects.postgresql import insert

from api.db import engine
from api.models import Base, Dish, Restaurant
from api.vocab import ALLERGENS, normalise_allergens

RENAME: dict[str, str] = {}  # {"official column": "our column"}


def split_list(value):
    return [v.strip() for v in value.split(";") if v.strip()] if isinstance(value, str) else value


class RestaurantRow(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=120)
    city: str
    cuisines: list[str]
    rating: float = Field(ge=0, le=5)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    opens_at: time
    closes_at: time
    accepting_orders: bool
    delivery_fee: float = Field(ge=0)  # rupees in the file
    description: str = ""

    _split = field_validator("cuisines", mode="before")(split_list)


class DishRow(BaseModel):
    id: str
    restaurant_id: str
    name: str = Field(min_length=1, max_length=120)
    cuisine: str
    price: float = Field(gt=0)  # rupees in the file
    food_type: Literal["veg", "egg", "nonveg"]
    jain_ok: bool
    allergens: list[str]
    allergens_known: bool  # required: a missing value must not be read as "no allergens"
    spice: int = Field(ge=0, le=3)
    prep_min: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)

    _split = field_validator("allergens", mode="before")(split_list)

    @field_validator("allergens")
    @classmethod
    def known_words_only(cls, value):
        value = normalise_allergens(value)
        unknown = set(value) - ALLERGENS
        if unknown:
            raise ValueError(f"unknown allergens {sorted(unknown)}: add them to api/vocab.py")
        return value


def read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f)) if path.suffix == ".csv" else json.load(f)
    return [{RENAME.get(key, key): value for key, value in row.items()} for row in rows]


def validate(rows, schema):
    """Return (good rows, error messages)."""
    good, errors = {}, []
    for number, row in enumerate(rows, 1):
        try:
            item = schema(**row).model_dump()
        except ValidationError as e:
            first = e.errors()[0]
            errors.append(f"row {number} ({row.get('id')}): {'.'.join(map(str, first['loc']))}: {first['msg']}")
            continue
        if item["id"] in good:
            errors.append(f"row {number} ({item['id']}): duplicate id")
            continue
        for field in ("price", "delivery_fee"):
            if field in item:
                item[field] = round(item[field] * 100)  # rupees to paise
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
    ids = {r["id"] for r in restaurants}
    errors += dish_errors + [f"dish {d['id']}: restaurant {d['restaurant_id']} missing" for d in dishes if d["restaurant_id"] not in ids]
    dishes = [d for d in dishes if d["restaurant_id"] in ids]
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        upsert(conn, Restaurant, restaurants)
        upsert(conn, Dish, dishes)
    return len(restaurants), len(dishes), errors


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python -m data.importer RESTAURANTS_FILE DISHES_FILE")
    n_restaurants, n_dishes, problems = import_files(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Imported {n_restaurants} restaurants and {n_dishes} dishes; {len(problems)} rows rejected")
    print("\n".join(problems[:50]))
