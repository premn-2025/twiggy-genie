"""Turns what people say about allergies into standard names: "no peanuts" and "groundnut allergy" mean "peanut".

Anything not understood is kept as it is. Unknown words block ordering, so guessing wrong here is safe.
"""
import re

ALLERGEN_WORDS = {
    "peanut": ["peanut", "pea nut", "peanut butter", "groundnut", "ground nut", "moongphali", "moongfali", "mungfali", "mungphali", "mumfali",
               "singdana"],
    "tree_nut": ["tree nut", "treenut", "pine nut", "cashew", "almond", "almond milk", "pistachio", "walnut", "hazelnut",
                 "pecan", "kaju", "badam", "akhrot", "pista"],
    "dairy": ["dairy", "milk", "lactose", "cheese", "butter", "ghee", "paneer", "curd", "doodh", "dahi", "makhan", "malai"],
    "gluten": ["gluten", "wheat", "maida", "atta", "celiac", "coeliac"],
    "egg": ["egg", "anda", "ande"],
    "soy": ["soy", "soya", "soybean", "soy milk", "soya milk"],
    "fish": ["fish", "machli"],
    "shellfish": ["shellfish", "shell fish", "prawn", "shrimp", "crab", "jhinga", "jheenga"],
    "sesame": ["sesame", "til"],
    "mustard": ["mustard", "sarson", "rai"],
}
# The dataset only declares these. We understand "fish", "sesame" and "mustard", but have no data on them,
# so they count as untracked: "Fish Fry" declares no allergens at all. See blocking_allergens in safety.py.
ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "egg", "soy", "shellfish"}
LOOKUP = {word: {name} for name, words in ALLERGEN_WORDS.items() for word in words}
LOOKUP["nut"] = {"peanut", "tree_nut"}  # could mean either, so take both
LOOKUP["seafood"] = {"fish", "shellfish"}

# Words that add nothing to the meaning. "not", "can" and "ok" are left out on purpose:
# "not allergic to peanuts" must never be read as a simple statement.
FILLER = set("""a an any the i im am me my is are has have having to of from with in it please strictly severe severely mild
    allergy allergies allergic allergen allergens intolerance intolerant intolerances sensitivity sensitive disease
    no without avoid free cant cannot dont eat contain contains containing product products food foods trace traces
    nahi nahin mat se ke hai mujhe mujhko bina koi kuch wala wali wale cheez cheezein""".split())
# Hindi words that may reach the dish search. The prompt asks the model for English, but in a live test it searched for "teekha".
SEARCH_WORDS = {"teekha": "spicy", "teekhi": "spicy", "teekhe": "spicy", "tikha": "spicy",
                "meetha": "dessert", "meethi": "dessert", "mithai": "dessert"}
NO_ALLERGIES = re.compile(r"none|nil|na|n/a|no( known| food| any)* allerg(y|ies|ens?)")


def match(words: list[str]) -> tuple[set, list[str]]:
    """Split words into the allergens found and the words left over. Longer phrases win."""
    found, left, i = set(), [], 0
    while i < len(words):
        for size in (2, 1):
            phrase = " ".join(words[i:i + size])
            names = LOOKUP.get(phrase) or LOOKUP.get(phrase.removesuffix("s"))
            if names:
                found |= names
                i += size
                break
        else:
            if words[i] not in FILLER:
                left.append(words[i])
            i += 1
    return found, left


def normalise_allergens(values: list[str]) -> list[str]:
    result = set()
    for value in values:
        text = re.sub(r"\s+", " ", value.lower().replace("'", "").replace("’", "")).strip(" .!")
        if not text or NO_ALLERGIES.fullmatch(text):
            continue
        understood = set()
        for part in re.split(r"[,;/&+]|\band\b|\bor\b|\baur\b", text):
            found, left = match(re.findall(r"[^\s_.!?()\"*:-]+", part))
            understood |= found
            if left:
                understood.add(" ".join(left))
        result |= understood or {text}  # nothing recognised at all: keep the original words
    return sorted(result)
