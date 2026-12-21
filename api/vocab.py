"""Standard names for diets and allergens, so "Peanuts" and "groundnut" both mean "peanut"."""
import re

ALLERGEN_WORDS = {
    "peanut": ["peanut", "peanuts", "groundnut", "groundnuts", "moongphali", "mungfali", "singdana"],
    "tree_nut": ["tree nut", "tree nuts", "cashew", "cashews", "almond", "almonds", "pistachio", "walnut", "walnuts", "hazelnut", "pecan", "kaju", "badam"],
    "dairy": ["dairy", "milk", "lactose", "cheese", "butter", "ghee", "paneer", "curd", "doodh"],
    "gluten": ["gluten", "wheat", "maida", "atta"],
    "egg": ["egg", "eggs", "anda"],
    "soy": ["soy", "soya", "soybean", "soybeans"],
    "fish": ["fish", "machli"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab", "jhinga"],
    "sesame": ["sesame", "til"],
    "mustard": ["mustard", "sarson", "rai"],
}
ALLERGENS = set(ALLERGEN_WORDS)
_LOOKUP = {word: name for name, words in ALLERGEN_WORDS.items() for word in words}


def normalise_allergens(values: list[str]) -> list[str]:
    """Map words to standard names. Unknown words are kept, never silently dropped."""
    result = set()
    for value in values:
        word = re.sub(r"[\s_-]+", " ", value).strip().lower()
        if word in ("nut", "nuts"):  # ambiguous, so take the safe reading
            result |= {"peanut", "tree_nut"}
        elif word == "seafood":
            result |= {"fish", "shellfish"}
        elif word and word not in ("none", "nil", "no allergies"):
            result.add(_LOOKUP.get(word, word))
    return sorted(result)
