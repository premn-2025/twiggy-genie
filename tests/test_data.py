"""Checks on the official dataset, the importer's validation and allergy words. No database needed."""
import json
from pathlib import Path

import pytest

from api.vocab import ALLERGENS, normalise_allergens
from data.importer import DishRow, RestaurantRow, read_rows, validate

DATA = Path(__file__).parent.parent / "data"
DISHES = json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))


def test_csv_and_json_import_the_same_with_no_errors():
    for name, schema, count in [("restaurants", RestaurantRow, 120), ("dishes", DishRow, 3000)]:
        from_json, json_errors = validate(read_rows(DATA / f"{name}.json"), schema)
        from_csv, csv_errors = validate(read_rows(DATA / f"{name}.csv"), schema)
        assert json_errors == csv_errors == []
        assert from_json == from_csv and len(from_json) == count


def test_we_track_exactly_the_allergens_in_the_dataset():
    assert {a for d in DISHES for a in d["allergens"]} == ALLERGENS


def test_official_values_are_kept():
    dishes, _ = validate(DISHES, DishRow)
    assert dishes[0] == {"id": "D0001", "restaurant_id": "R001", "name": "Mysore Masala Dosa", "price": 34300, "food_type": "veg",
                         "jain_ok": False, "allergens": [], "allergens_known": True, "spice": 4, "prep_min": 10, "rating": 4.1}


def test_bad_rows_are_rejected_and_missing_allergens_are_unknown():
    good, errors = validate([DISHES[0], DISHES[0], DISHES[1] | {"allergens": ["kryptonite"]}, DISHES[2] | {"price": -5},
                             DISHES[3] | {"allergens": None}], DishRow)
    assert len(errors) == 3
    assert [d["allergens_known"] for d in good] == [True, False]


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
