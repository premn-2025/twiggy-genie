"""Checks on the synthetic dataset and the importer's validation. No database needed."""
import json
from pathlib import Path

import pytest

from api.vocab import ALLERGENS, normalise_allergens
from data.generate import build
from data.importer import DishRow, RestaurantRow, read_rows, validate

DATA = Path(__file__).parent.parent / "data"
RESTAURANTS, DISHES = build()


def test_sizes_and_unique_ids():
    assert len(RESTAURANTS) == len({r["id"] for r in RESTAURANTS}) == 120
    assert len({r["name"] for r in RESTAURANTS}) == 120
    assert len(DISHES) == len({d["id"] for d in DISHES}) == 3000


def test_saved_files_match_the_generator():
    assert json.loads((DATA / "restaurants.json").read_text(encoding="utf-8")) == RESTAURANTS
    assert json.loads((DATA / "dishes.json").read_text(encoding="utf-8")) == DISHES


def test_csv_and_json_import_the_same():
    for name, schema in [("restaurants", RestaurantRow), ("dishes", DishRow)]:
        from_json, json_errors = validate(read_rows(DATA / f"{name}.json"), schema)
        from_csv, csv_errors = validate(read_rows(DATA / f"{name}.csv"), schema)
        assert json_errors == csv_errors == []
        assert from_json == from_csv


def test_labels_do_not_contradict_each_other():
    for d in DISHES:
        assert not (d["jain_ok"] and d["food_type"] != "veg"), d
        assert not ("egg" in d["allergens"] and d["food_type"] == "veg"), d
        assert not ({"fish", "shellfish"} & set(d["allergens"]) and d["food_type"] != "nonveg"), d


def test_every_city_has_every_trap():
    for city in {r["city"] for r in RESTAURANTS}:
        local = [r for r in RESTAURANTS if r["city"] == city]
        ids = {r["id"] for r in local}
        menu = [d for d in DISHES if d["restaurant_id"] in ids]
        assert any(not r["accepting_orders"] for r in local)
        assert any(r["accepting_orders"] and r["opens_at"] == r["closes_at"] for r in local)
        assert any(len(r["description"]) > 60 for r in local)
        assert any(not d["allergens_known"] for d in menu)
        assert any("peanut" in d["allergens"] and "Peanut" not in d["name"] for d in menu)
        assert any(d["food_type"] == "veg" and not d["jain_ok"] for d in menu)


def test_bad_rows_are_rejected():
    missing_flag = {k: v for k, v in DISHES[0].items() if k != "allergens_known"}
    rows = [DISHES[0], DISHES[0], missing_flag, DISHES[1] | {"allergens": ["kryptonite"]}, DISHES[2] | {"price": -5}]
    good, errors = validate(rows, DishRow)
    assert len(good) == 1 and len(errors) == 4
    assert good[0]["price"] == DISHES[0]["price"] * 100


@pytest.mark.parametrize("said,expected", [
    ("Peanuts", ["peanut"]), ("groundnut", ["peanut"]), ("peanut allergy", ["peanut"]), ("no peanuts", ["peanut"]),
    ("I'm allergic to peanuts!", ["peanut"]), ("peanut-free", ["peanut"]), ("moongphali nahi", ["peanut"]),
    ("lactose intolerance", ["dairy"]), ("Lactose intolerant", ["dairy"]), ("can't have milk products", ["dairy"]),
    ("coeliac disease", ["gluten"]), ("gluten free", ["gluten"]), (" Tree-Nuts ", ["tree_nut"]), ("tree_nut", ["tree_nut"]),
    ("nuts", ["peanut", "tree_nut"]), ("seafood", ["fish", "shellfish"]), ("peanut butter", ["peanut"]),
    ("no eggs, soy or fish", ["egg", "fish", "soy"]), ("peanuts and dairy", ["dairy", "peanut"]),
    ("none", []), ("", []), ("no known allergies", []), ("N/A", []),
])
def test_allergy_phrases(said, expected):
    assert normalise_allergens([said]) == expected


@pytest.mark.parametrize("said,unknown", [
    ("kiwi", "kiwi"), ("kiwi allergy", "kiwi"), ("no dragon fruit", "dragon fruit"), ("peanut and kiwi", "kiwi"),
    ("peanutt", "peanutt"), ("eggplant", "eggplant"), ("nutmeg", "nutmeg"), ("coconut", "coconut"),
    ("not allergic to peanuts", "not"), ("peanuts are ok", "ok"), ("allergies", "allergies"), ("?", "?"),
])
def test_words_not_understood_are_kept_so_they_block(said, unknown):
    result = normalise_allergens([said])
    assert unknown in result and unknown not in ALLERGENS
    assert normalise_allergens(result) == result  # safe to run twice
