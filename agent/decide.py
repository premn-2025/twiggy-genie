"""Decisions made by plain code before any model is called. No database, no network: easy to test and explain.

Ask or act:
- "make it two" acts if the cart has one dish, and asks if it has none or several.
- "order me something nice" says nothing about the food, so ask one question. Anything more specific acts.
- "show me some biryani" only looks: the model does not get the cart tool.
- A pending order is placed only by a clear yes.
"""
import re
from dataclasses import dataclass, field

from api.vocab import FILLER, match

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5}
YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "confirmed", "haan", "han", "place", "order", "ahead"}
YES_FILLER = {"please", "it", "the", "go", "do", "my", "this", "that", "thanks", "thank", "you", "ji", "now"}
VAGUE = set("""a an the i im am me my some something anything whatever nice good great tasty yummy delicious food dish eat hungry
    order get give want find need bring please hey hi hello can could you to for us now today just surprise""".split())


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower().replace("'", "").replace("’", ""))


def is_yes(text: str) -> bool:
    """True only if the whole message agrees. "Yes but make it two" is not a yes, and neither is "place" alone with other words."""
    said = words(text)
    return bool(said) and any(w in YES for w in said) and all(w in YES | YES_FILLER for w in said)


def quantity_only(text: str) -> int | None:
    """The number in "make it two" or "3 of them", if the message says nothing else."""
    number = r"(\d{1,2}|" + "|".join(NUMBERS) + ")"
    text = " ".join(words(text))
    found = (re.fullmatch(rf"(?:please )?(?:make|change) (?:it|that|them)(?: to)? {number}(?: please)?", text)
             or re.fullmatch(rf"(?:i want |give me |get me )?{number} of (?:it|that|them|those)(?: please)?", text))
    if not found:
        return None
    return NUMBERS.get(found[1]) or int(found[1])


def is_vague(text: str) -> bool:
    said = words(text)
    return bool(said) and all(w in VAGUE for w in said) and not set(said) <= {"hi", "hello", "hey"}


def only_looking(text: str) -> bool:
    """True for "show me some biryani": the user wants to choose, so Genie must not add anything."""
    text = " ".join(words(text))
    return bool(re.search(r"\b(?:show|options|dikhao)\b", text)) and not re.search(r"\b(?:add|order|buy|get me|mangao)\b", text)


def claims_free_of(text: str) -> list[str]:
    """The allergens a reply says a dish is free of, such as "gluten-free" or "free of nuts". Our data can only say "none declared"."""
    text = text.lower()
    before = re.findall(r"(\w+(?: nut)?)[\s\-‐-―]free\b", text)
    after = re.findall(r"\bfree (?:of|from) (\w+(?: nuts?)?)", text)
    return sorted({a for phrase in before + after for a in match(words(phrase))[0]})


def claims_cart_change(text: str) -> bool:
    """True if a reply says the cart was changed: "Added the biryani", "I've swapped it", "add kar diya"."""
    did = r"(?:added|removed|swapped|replaced|updated|changed)"
    return bool(re.search(rf"(?:^|[.!?:]\s+|\bi(?:['’]ve| have)?\s+(?:just |also )?){did}\b|\b(?:add kar|daal|jod) diya\b", text.strip().lower()))


@dataclass
class Limits:
    """Limits read from one message. The model reads them too, but safety must not depend on it noticing."""
    diet: str | None = None
    allergens: list[str] = field(default_factory=list)
    max_total: int | None = None
    max_eta_min: int | None = None

    def __bool__(self):
        return bool(self.diet or self.allergens or self.max_total or self.max_eta_min)


def read_limits(text: str) -> Limits:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("’", "'"))
    limits = Limits()

    before = r"(?:under|below|within|less than|max|maximum|up ?to|in|budget(?: is| of)?)"
    minutes = r"\s*-?\s*(?:min|mins|minute|minutes)\b"
    found = re.search(rf"{before}\s+(\d{{1,3}}){minutes}", text) or re.search(rf"(\d{{1,3}}){minutes} ke andar", text)
    if found:
        limits.max_eta_min = int(found[1])
    money = r"(?:₹|rs\.?|inr)?\s*(\d{2,6})\b"
    not_money = rf"(?!{minutes})(?!\s*(?:each|per|km|stars?))"
    found = (re.search(rf"(?:under|below|within|less than|max|maximum|up ?to|budget(?: is| of)?)\s*{money}{not_money}", text)
             or re.search(rf"{money}(?:\s*(?:rs|rupees))? ke andar", text))
    if found:
        limits.max_total = int(found[1])

    found = re.search(r"\b(?:i am|i'm|im|main|we are|we're)\s+(?:a |an |strictly |pure |strict )*(vegetarian|veg|jain|eggetarian)\b", text)
    if found:
        limits.diet = {"vegetarian": "veg"}.get(found[1], found[1])

    # "no peanuts", "without dairy", "allergic to soy", "nut allergy", "moongphali nahi".
    allergens = []
    for phrase in re.findall(r"(?:\bno|\bwithout|\bavoid|(?<!not )\ballergic to)\s+([^.!?;]+)", text):
        for part in re.split(r",|\band\b|\bor\b", phrase):
            found, left = match(words(part)[:3])
            if not found:
                break  # "no peanuts and quickly": stop at the first part that is not an allergen
            allergens += found
            if left:
                break
    for phrase in re.findall(r"((?:\w+ )?\w+)[ -](?:allergy|free|intolerant|intolerance|nahi|nahin)\b", text):
        allergens += match(words(phrase))[0]
    if not allergens:  # an allergy to something we have no data on, such as kiwi, must still be noticed
        for phrase in re.findall(r"(?<!not )\ballergic to (\w+)|(\w+) allergy\b", text):
            word = phrase[0] or phrase[1]
            if word not in FILLER:
                allergens.append(word)
    limits.allergens = sorted(set(allergens))
    return limits
