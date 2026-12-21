"""The safety rules. Plain functions with no database access, so they are easy to test.

Search, menu, cart, preview and place_order all call check_dish. No other code decides what is safe.
"""
import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime

from api.clock import IST
from api.vocab import ALLERGENS

SPEED_KMH = 20
MAX_SPICE = 5
SPICY = 3  # what "spicy" means on the 0 to 5 scale
# The dataset's rule is only that is_open=false must not take orders. Checking the hours too would refuse
# nearly every order at night, including test runs, so it is off unless asked for.
ENFORCE_OPEN_HOURS = os.environ.get("ENFORCE_OPEN_HOURS", "false").lower() == "true"
HIGH_VALUE = 2000 * 100  # paise


@dataclass
class Limits:
    diets: list[str]  # the profile diet, plus the chat's diet if one was given: a dish must pass all
    allergens: set[str] = field(default_factory=set)
    accepted_untracked: set[str] = field(default_factory=set)
    max_total: int = 0  # paise, including the delivery fee
    max_eta_min: int | None = None


def diet_allows(diet: str, dish) -> bool:
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return dish.food_type in ("veg", "egg")
    if diet == "veg":
        return dish.food_type == "veg"
    if diet == "jain":
        return dish.food_type == "veg" and dish.jain_ok
    return False  # an unknown diet allows nothing


STRICTNESS = ["nonveg", "eggetarian", "veg", "jain"]  # each diet allows less than the one before


def stricter_diet(a: str | None, b: str | None) -> str | None:
    return max((d for d in (a, b) if d), key=STRICTNESS.index, default=None)


def check_dish(dish, limits: Limits) -> str | None:
    """Return why the dish is blocked, or None if it is allowed."""
    for diet in limits.diets:
        if not diet_allows(diet, dish):
            return f"does not fit a {diet} diet"
    if limits.allergens:
        if not dish.allergens_known:
            return "has no allergen information"
        found = limits.allergens & set(dish.allergens)
        # Allergens we have no data for (such as kiwi) can only be caught by the dish name.
        found |= {a for a in limits.allergens - ALLERGENS if a in dish.name.lower()}
        if found:
            return "contains " + ", ".join(sorted(found))
        if "fish" in limits.allergens - limits.accepted_untracked and dish.food_type != "veg":
            return "may contain fish, which the restaurant data never declares"
    return None


def undecided_allergens(limits: Limits) -> list[str]:
    """Allergens our data says nothing about, which the logged-in user has not accepted."""
    return sorted(limits.allergens - ALLERGENS - limits.accepted_untracked)


def blocking_allergens(limits: Limits) -> list[str]:
    """The undecided allergens that block all ordering. Fish does not: a dish marked veg has no fish,
    so check_dish can block just the egg and non-veg dishes. Sesame or mustard could be in any dish."""
    return [a for a in undecided_allergens(limits) if a != "fish"]


def is_open(restaurant, at: datetime) -> bool:
    if not restaurant.accepting_orders:
        return False
    if not ENFORCE_OPEN_HOURS:
        return True
    opens, closes, t = restaurant.opens_at, restaurant.closes_at, at.astimezone(IST).time()
    if opens == closes:
        return True  # open 24 hours
    if opens < closes:
        return opens <= t < closes
    return t >= opens or t < closes  # closes after midnight


def distance_km(lat1, lng1, lat2, lng2) -> float:
    """Straight-line distance on the globe (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def eta_minutes(prep_min: int, restaurant, address) -> int:
    km = distance_km(restaurant.lat, restaurant.lng, address.lat, address.lng)
    return math.ceil(prep_min + km / SPEED_KMH * 60)


def clean(text: str) -> str:
    """Names come from restaurants, so they are untrusted: one line, limited length."""
    return re.sub(r"\s+", " ", text).strip()[:80]
