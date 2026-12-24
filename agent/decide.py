"""Decisions made by plain code before any model is called. No database, no network: easy to test and explain.

Ask or act:
- "make it two" acts if the cart has one dish, and asks if it has none or several.
- "order me something nice" says nothing about the food, so ask one question. Anything more specific acts.
- "show me some biryani" only looks: the model does not get the cart tool.
- A pending order is placed only by a clear yes.

Hinglish is read here too, because limits and a yes must not depend on a model understanding it.
"""
import re
from dataclasses import dataclass, field

from api.vocab import FILLER, match

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10}
HUNDREDS = NUMBERS | {"dedh": 1.5, "dhai": 2.5}  # "dhai sau" is 250
TENS = {"bees": 20, "tees": 30, "chalis": 40, "chalees": 40, "pachas": 50, "saath": 60}
# Hindi script, for the words that carry a limit or a yes. The rest is left to the model.
HINDI = {"मूंगफली": "moongphali", "मूँगफली": "moongphali", "काजू": "kaju", "बादाम": "badam", "अखरोट": "akhrot", "पिस्ता": "pista", "दूध": "doodh", "दही": "dahi",
         "पनीर": "paneer", "घी": "ghee", "मक्खन": "makhan", "अंडे": "ande", "अंडा": "anda", "गेहूं": "wheat", "मैदा": "maida", "आटा": "atta", "झींगा": "jhinga",
         "मछली": "machli", "सोया": "soya", "तिल": "til", "सरसों": "sarson", "एलर्जी": "allergy", "आलर्जी": "allergy", "अलर्जी": "allergy", "एलर्जि": "allergy", "मुंखफली": "moongphali", "नहीं": "nahi", "मत": "mat", "बिना": "bina", "हाँ": "haan", "हां": "haan",
         "जी": "ji", "ठीक": "theek", "है": "hai", "हूँ": "hoon", "हूं": "hoon", "मैं": "main", "मुझे": "mujhe", "शाकाहारी": "shakahari", "वेज": "veg", "जैन": "jain",
         "के": "ke", "से": "se", "कम": "kam", "तक": "tak", "अंदर": "andar", "में": "mein", "और": "aur", "या": "ya", "रुपये": "rupaye", "रुपए": "rupaye", "रुपे": "rupaye", "रूपे": "rupaye", "रुपया": "rupaye", "मिनट": "minute",
         "कर": "kar", "दो": "do", "ऑर्डर": "order", "कुछ": "kuch", "दिखाओ": "dikhao",
         "सिर्फ": "sirf", "सिर्फ़": "sirf", "शुद्ध": "shuddh", "प्योर": "pure", "हम": "hum", "हैं": "hain", "खाता": "khata", "खाती": "khati", "खाते": "khate",
         "मांस": "maans", "माँस": "maans", "गोश्त": "gosht", "मीट": "meat", "वीगन": "vegan", "वेजिटेरियन": "vegetarian",
         # Speech recognition also writes English words in Hindi script.
         "पीनट": "peanut", "पीनट्स": "peanuts", "नट": "nut", "नट्स": "nuts", "मिल्क": "milk", "डेयरी": "dairy", "चीज़": "cheese", "एग": "egg", "ग्लूटेन": "gluten",
         "सोय": "soy", "फिश": "fish", "नो": "no", "यस": "yes", "ओके": "ok", "प्लीज": "please", "अंडर": "under", "नॉनवेज": "nonveg"}
YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "confirmed", "haan", "han", "haa", "ha", "haanji", "theek", "thik", "bilkul", "chalega",
       "mangwa", "mangao", "place", "order", "ahead"}
YES_FILLER = {"please", "it", "the", "go", "do", "my", "this", "that", "thanks", "thank", "you", "ji", "now", "hai", "kar", "karo", "kardo", "de", "dijiye"}
VAGUE = set("""a an the i im am me my some something anything whatever nice good great tasty yummy delicious food dish eat hungry
    order get give want find need bring please hey hi hello can could you to for us now today just surprise
    kuch bhi accha acha achha achchha badhiya mast khana khane khilao mangao mangwao mangwa chahiye bhook bhookh lagi hai mujhe ko de do dedo kar"""
            .split())
HINGLISH = set("""hai hain hoon mujhe kuch chahiye nahi nahin kya aur mein mangao mangwao mangwa dikhao dikha teekha meetha haan karo kar kardo bhook khana
    accha acha achha bina wala wali rupaye theek andar""".split())


def in_roman(text: str) -> str:
    """Rewrite the known Hindi-script words in Roman letters, so one set of rules reads both."""
    return re.sub(r"[\u0900-\u097f]+", lambda found: HINDI.get(found[0], found[0]), text)


def is_hinglish(text: str) -> bool:
    return bool(set(words(text)) & HINGLISH) or bool(re.search(r"[\u0900-\u097f]", text))


def words(text: str) -> list[str]:
    return re.findall(r"(?:[^\W_]|[\u0900-\u097f])+", in_roman(text).lower().replace("'", "").replace("’", ""))


def is_yes(text: str) -> bool:
    """True only if the whole message agrees. "Yes but make it two" is not a yes, and neither is "place" alone with other words.

    "do" means "two" as well as "please do": "haan, do kar do" asks for two, so it is not a yes.
    """
    said = words(text)
    if "do kar" in " ".join(said):
        return False
    return bool(said) and any(w in YES for w in said) and all(w in YES | YES_FILLER for w in said)


def quantity_only(text: str) -> int | None:
    """The number in "make it two" or "3 of them", if the message says nothing else."""
    number = r"(\d{1,2}|" + "|".join(NUMBERS) + ")"
    text = " ".join(words(text))
    found = (re.fullmatch(rf"(?:please )?(?:make|change) (?:it|that|them)(?: to)? {number}(?: please)?", text)
             or re.fullmatch(rf"(?:i want |give me |get me )?{number} of (?:it|that|them|those)(?: please)?", text))
    found = found or re.fullmatch(rf"(?:haan |yes )?(?:(?:isko|ise|usko|use|inko|ye|yeh) )?{number} (?:plate )?(?:kar|karo|kardo)(?: do| dijiye| dena)?", text)
    if not found:
        return None
    return NUMBERS.get(found[1]) or int(found[1])


def is_vague(text: str) -> bool:
    said = words(text)
    return bool(said) and all(w in VAGUE for w in said) and not set(said) <= {"hi", "hello", "hey"}


def wants_usual(text: str) -> bool:
    """"My usual, please", "order the same as last time", "wahi purana wala". Not "as usual"."""
    return bool(re.search(r"\b(?:(?:my|the|mera|meri|our) usual|same as (?:last time|before)|(?:order|get) (?:it )?again|reorder|repeat my (?:last )?order|pichhl[ai] (?:wala |baar )|wahi purana)", " ".join(words(text))))


def only_looking(text: str) -> bool:
    """True for "show me some biryani": the user wants to choose, so Genie must not add anything."""
    text = " ".join(words(text))
    return bool(re.search(r"\b(?:show|options|dikhao|dikha|dikhana|batao)\b", text)) and not re.search(r"\b(?:add|order|buy|get me|mangao|mangwao|mangwa)\b", text)


def claims_free_of(text: str) -> list[str]:
    """The allergens a reply says a dish is free of, such as "gluten-free", "contains no nuts" or "moongphali nahi hai". Our data can only say "none declared"."""
    text = in_roman(text).lower()
    before = re.findall(r"(\w+(?: nut)?)(?:[\s\-‐-―]free\b| (?:nahi|nahin) hain?\b)", text)
    after = re.findall(r"\b(?:free of|free from|contains? no|has no|not contain|n[’']t contain)(?: any)? (\w+(?: nuts?)?)", text)
    return sorted({a for phrase in before + after for a in match(words(phrase))[0]})


def claims_cart_change(text: str) -> bool:
    """True if a reply says the cart was changed: "Added the biryani", "I've swapped it", "add kar diya"."""
    did = r"(?:added|removed|swapped|replaced|updated|changed)"
    return bool(re.search(rf"(?:^|[.!?:]\s+|\bi(?:['’]ve| have)?\s+(?:just |also )?){did}\b|\b(?:add kar|daal|jod|hata|badal) (?:diya|di|diye)\b", text.strip().lower()))


@dataclass
class Limits:
    """Limits read from one message. The model reads them too, but safety must not depend on it noticing."""
    diet: str | None = None
    allergens: list[str] = field(default_factory=list)
    max_total: int | None = None
    max_eta_min: int | None = None

    def __bool__(self):
        return bool(self.diet or self.allergens or self.max_total or self.max_eta_min)


JOINED = r"(,|\band\b|\bor\b|\baur\b|\bya\b)"


def allergens_after(phrase: str, allergy: bool) -> list[str]:
    """"allergic to nuts, soy and kiwi": read forward, and stop at the first part that is not an allergen.

    After a stated allergy, a single unknown word is kept too. We have no data on it, so it blocks ordering.
    """
    result, joiner = [], ""
    for i, part in enumerate(re.split(JOINED, phrase)):
        if i % 2:
            joiner = part
            continue
        found, left = match(words(part)[:3])
        if not found:
            if allergy and joiner != "," and len(left) == 1:
                result += left
                continue
            break
        result += found
        if left:
            break
    return result


def allergens_before(phrase: str, allergy: bool) -> list[str]:
    """"kaju aur badam se allergy", "dairy free": the same, read backward from the end."""
    result, joiner = [], ""
    for i, part in enumerate(reversed(re.split(JOINED, phrase))):
        if i % 2:
            joiner = part
            continue
        said, found = words(part), []
        while said:
            size = 2 if match(said[-2:])[0] and not match(said[-2:])[1] else 1
            names, unknown = match(said[-size:])
            if unknown:
                break
            found += names
            said = said[:-size]
        if not found:
            left = match(said)[1]
            if allergy and joiner != "," and len(left) == 1:
                result += left
                continue
            break
        result += found
    return result


def diet_as_wish(args: dict, message: str) -> dict:
    """Search arguments from the model, with a veg or jain diet turned into a filter for this search only,
    unless read_limits found the user saying it about themselves ("I'm vegetarian").
    Seen in the eval: for "I feel like a veg biryani today" the model sent diet=veg. A diet is saved and can only get stricter,
    so the user could not have chicken afterwards. Eggetarian is left as it is: rare, and the stricter side."""
    diet = args.get("diet")
    if diet not in ("veg", "jain") or read_limits(message).diet:
        return args
    args = {k: v for k, v in args.items() if k != "diet"}
    if diet == "veg":
        args["veg"] = True
    else:  # the search reads "jain" in the query as a filter for this search only
        args["query"] = f"{args.get('query') or ''} jain".strip()
    return args


def read_limits(text: str) -> Limits:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", in_roman(text).lower().replace("’", "'"))
    # Say every number in digits: "dhai sau" is 250, "aadhe ghante" is 30 minutes.
    text = re.sub(rf"\b({'|'.join(HUNDREDS)}) (?:sau|hundred)\b", lambda m: str(int(HUNDREDS[m[1]] * 100)), text)
    text = re.sub(rf"\b({'|'.join(TENS)})(?= min)", lambda m: str(TENS[m[1]]), text)
    text = re.sub(r"\b(?:aadh[ae] ghant[ae]|half an hour)\b", "30 minutes", text)
    text = re.sub(r"\b(?:(?:ek|1) ghant[ae]|(?:an|one|1) hour)\b", "60 minutes", text)
    limits = Limits()

    before = r"(?:under|below|within|less than|max|maximum|up ?to|in|budget(?: is| of)?)"
    within = r"(?:ke andar|tak|se kam|se zyada nahi|se jyada nahi)"
    minutes = r"\s*-?\s*(?:min|mins|minute|minutes)\b"
    found = re.search(rf"{before}\s+(\d{{1,3}}){minutes}", text) or re.search(rf"(\d{{1,3}}){minutes} (?:{within}|mein|me)\b", text)
    if found:
        limits.max_eta_min = int(found[1])
    money = r"(?:₹|rs\.?|inr)?\s*(\d{2,6})\b"
    not_money = rf"(?!{minutes})(?!\s*(?:each|per|km|stars?))"
    found = (re.search(rf"(?:under|below|within|less than|max|maximum|up ?to|budget(?: is| of)?)\s*{money}{not_money}", text)
             or re.search(rf"{money}(?:\s*(?:rs|rupees|rupaye|rupay|rupee))? {within}\b", text)
             or re.search(r"(?:₹|rs\.?)?\s*\b(\d{3,6})(?:\s*(?:rs|rupees|rupaye|rupay|rupee))? (?:mein|me)\b", text))
    if found:
        limits.max_total = int(found[1])

    # Only a first-person statement is a diet: it is saved and can only get stricter. "a veg biryani today" or "pure veg" alone
    # is a wish, and diet_as_wish turns it into a filter for one search.
    kinds = "(vegetarian|veg|jain|eggetarian|shakahari|vegan)"
    strictly = r"(?:a |an |strictly |pure |strict |ek |bilkul |sirf |only |shuddh |completely )*"
    statements = [rf"\b(?:i am|i'm|im|we are|we're)\s+{strictly}{kinds}\b",
                  rf"\bi (?:only|just) eat {strictly}{kinds}\b", rf"\bi eat (?:only|just) {kinds}\b", rf"\bi eat {kinds} only\b",
                  rf"\b(?:main|mai|hum|hum log)\s+{strictly}{kinds} (?:hoon|hun|hu|hain|hai)\b",  # "main veg biryani..." is only a wish
                  rf"(?:^|[,.!?;] *){strictly}{kinds} (?:hoon|hun|hu)\b",  # "sirf veg hoon": hoon is always "I am"
                  rf"\b(?:main|mai|hum)\s+{strictly}{kinds} (?:hi )?(?:khana )?(?:khata|khati|khate)\b"]
    found = next((m for pattern in statements if (m := re.search(pattern, text))), None)
    if found:
        limits.diet = {"vegetarian": "veg", "shakahari": "veg", "vegan": "veg"}.get(found[1], found[1])
        vegan = found[1] == "vegan"  # veg already rules out egg dishes; dairy is added below
    else:
        vegan = False
        if (re.search(r"\b(?:non[ -]?veg|meat|maans|gosht) (?:bilkul )?(?:nahi|nahin) kha", text)
                or re.search(r"\b(?:i|we) (?:don't|dont|do not|never) eat (?:any )?(?:\w+ (?:or|and) )?(?:meat|non[ -]?veg)\b", text)):
            limits.diet = "veg"

    # "doodh se allergy nahi hai" says there is no allergy. Only that part is dropped: "... allergy hai aur" before it stays.
    text = re.sub(r"(?:(?!\b(?:aur|hai|and|but|par|lekin)\b)[^.,!?;])*\ballergy (?:nahi|nahin)\b", " ", text)
    allergens = []
    for before, phrase in re.findall(r"(\bno|\bwithout|\bavoid|\bbina|(?<!not )\ballergic to|\ballergy hai)\s+([^.!?;]+)", text):
        allergens += allergens_after(phrase, allergy="allerg" in before)
    for phrase, after in re.findall(r"([^.!?;]+?)[ -](allergy|free|intolerant|intolerance|nahi|nahin|mat|ke bina)\b", text):
        allergens += allergens_before(phrase, allergy=after == "allergy")
    if vegan:
        allergens.append("dairy")
    if re.search(r"\b(?:i|we) (?:don't|dont|do not|never) eat (?:any )?(?:\w+ (?:or|and) )?eggs?\b", text):
        allergens.append("egg")  # not a diet, so a non-veg user can still have chicken
    if not allergens:  # an allergy to something we have no data on, such as kiwi, must still be noticed
        for phrase in re.findall(r"(?<!not )\ballergic to (\w+)|([\w\u0900-\u097f]+)(?: se)? allergy\b", text):
            word = phrase[0] or phrase[1]
            if word not in FILLER:
                allergens.append(word)
    limits.allergens = sorted(set(allergens))
    return limits
