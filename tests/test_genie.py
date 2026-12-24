"""Genie with a scripted stand-in for the model, so no quota is used and every run is the same.

The rest is real: the chat route, the event stream, /mcp and the database.
"""
import json
import time

import anyio
import httpx
import pytest

from agent import llm
from agent.decide import Limits, claims_cart_change, claims_free_of, diet_as_wish, is_vague, is_yes, only_looking, quantity_only, read_limits
from api.db import SessionLocal
from api.models import Restaurant


# --- decisions made by code ---

@pytest.mark.parametrize("text,expected", [
    ("yes", True), ("Yes!", True), ("yes please", True), ("haan ji", True), ("ok, place it", True), ("go ahead", True), ("Confirm", True),
    ("yes but make it two", False), ("no", False), ("haan kar do", True), ("theek hai", True), ("हाँ", True), ("haan, do kar do", False), ("order mat karo", False), ("haan nahi", False),
    ("yes, no onions", False), ("not yet", False), ("", False), ("please", False),
    ("is it spicy?", False), ("order something else", False)])
def test_yes(text, expected):
    assert is_yes(text) is expected


@pytest.mark.parametrize("text,expected", [
    ("make it two", 2), ("Make it 3 please", 3), ("two of them", 2), ("change it to four", 4), ("two dosas", None), ("isko teen kar do", 3), ("haan, do kar do", 2), ("do dosa mangao", None),
    ("make it spicy", None), ("make it two and add a dosa", None)])
def test_quantity(text, expected):
    assert quantity_only(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("something nice", True), ("order me something", True), ("I'm hungry", True), ("something spicy", False), ("hi", False),
    ("a dessert", False), ("surprise me", True), ("kuch accha khana mangao", True), ("kuch teekha mangao", False)])
def test_vague(text, expected):
    assert is_vague(text) is expected


@pytest.mark.parametrize("text,expected", [
    ("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian", Limits("veg", ["peanut"], 300, 30)),
    ("a vegetarian dinner without dairy under 350", Limits(None, ["dairy"], 350)),
    ("chinese food, I am allergic to soy", Limits(None, ["soy"])),
    ("jain food, gluten free", Limits(None, ["gluten"])),
    ("a dessert under ₹1,150", Limits(None, [], 1150)),
    ("Kuch teekha mangao, 300 ke andar, moongphali nahi", Limits(None, ["peanut"], 300)),
    ("allergic to peanuts, dairy and eggs", Limits(None, ["dairy", "egg", "peanut"])),
    ("I have a kiwi allergy", Limits(None, ["kiwi"])), ("मुझे कीवी से एलर्जी है", Limits(None, ["कीवी"])), ("नो पीनट्स, अंडर 300", Limits(None, ["peanut"], 300)),
    ("under 30 minutes", Limits(None, [], None, 30)),
    ("I'm not allergic to peanuts", Limits()), ("no thanks", Limits()), ("no onions please", Limits()),
    ("dairy mat dena, dhai sau ke andar", Limits(None, ["dairy"], 250)), ("bina doodh ke kuch do", Limits(None, ["dairy"])),
    ("kaju aur kiwi se allergy hai", Limits(None, ["kiwi", "tree_nut"])), ("mujhe allergy hai doodh se", Limits(None, ["dairy"])),
    ("moongphali se allergy hai aur doodh se allergy nahi hai", Limits(None, ["peanut"])), ("mujhe koi allergy nahi hai", Limits()),
    ("allergic to peanuts and kiwi", Limits(None, ["kiwi", "peanut"])), ("allergic to kiwi and peanuts", Limits(None, ["kiwi", "peanut"])), ("allergic to peanuts and want something spicy", Limits(None, ["peanut"])),
    ("main shakahari hoon, aadhe ghante mein chahiye", Limits("veg", [], None, 30)), ("main veg biryani khana chahta hoon", Limits()),
    ("मुझे मूंगफली से एलर्जी है, 300 के अंदर", Limits(None, ["peanut"], 300)),
    ("मुझे कुछ तीखा चाहिए, 300 रुपे के अंदर, मूंगफली से आलर्जी है।", Limits(None, ["peanut"], 300)),  # as Whisper wrote it
    ("Mujhe kuch teekha chahiye, 300 rupee ke andar. Moongphali se allergy hai.", Limits(None, ["peanut"], 300)),
    ("paneer spicy nahi chahiye", Limits()),
    ("egg biryani, peanut free", Limits(None, ["peanut"])),
    ("I feel like a veg biryani today", Limits()), ("chicken biryani for two", Limits())])
def test_limits_in_a_message(text, expected):
    assert read_limits(text) == expected


@pytest.mark.parametrize("text,diet,allergens", [
    # First-person statements: saved as a diet, stricter only.
    ("I'm vegan", "veg", ["dairy"]), ("we are vegan, something light", "veg", ["dairy"]), ("main vegan hoon", "veg", ["dairy"]),
    ("I'm pure veg", "veg", []), ("we're pure vegetarian", "veg", []), ("I only eat veg", "veg", []), ("I eat only jain food", "jain", []),
    ("I eat veg only", "veg", []), ("I'm strictly jain", "jain", []),
    ("I don't eat meat", "veg", []), ("I do not eat non-veg", "veg", []), ("we never eat nonveg", "veg", []), ("I don't eat eggs or meat", "veg", ["egg"]),
    ("I don't eat eggs", None, ["egg"]), ("I dont eat egg, a biryani please", None, ["egg"]),
    ("sirf veg hoon", "veg", []), ("biryani chahiye, sirf veg hoon", "veg", []), ("main jain hoon", "jain", []), ("main sirf veg khata hoon", "veg", []),
    ("main sirf veg hi khata hoon", "veg", []), ("hum shakahari hain", "veg", []), ("main non veg nahi khata", "veg", []), ("main anda nahi khata", None, ["egg"]),
    # The same in Hindi script.
    ("मैं सिर्फ वेज हूँ", "veg", []), ("सिर्फ वेज हूँ", "veg", []), ("मैं जैन हूँ", "jain", []), ("मैं शाकाहारी हूं", "veg", []), ("हम शाकाहारी हैं", "veg", []),
    ("मैं वीगन हूँ", "veg", ["dairy"]), ("मैं नॉनवेज नहीं खाता", "veg", []), ("मैं मांस नहीं खाती", "veg", []), ("मैं अंडा नहीं खाता", None, ["egg"]),
    ("मैं सिर्फ वेज खाता हूँ", "veg", []),
    # Not first-person: a wish for one search, never a saved diet.
    ("pure veg biryani please", None, []), ("a vegan dish", None, []), ("show me jain food", None, []), ("I feel like a veg biryani today", None, []),
    ("main veg biryani khana chahta hoon", None, []), ("veg thali", None, []), ("do you have vegan options?", None, []), ("वेज बिरयानी", None, []),
    ("I don't eat much, something small", None, []), ("is it veg?", None, []),
    # Negations and the past are not a diet.
    ("I'm not vegetarian", None, []), ("I'm not vegan", None, []), ("I am not jain", None, []), ("main veg nahi hoon", None, []),
    ("main jain nahi hoon", None, []), ("I used to be vegetarian", None, []), ("I'm not a vegetarian", None, []), ("we are not vegan", None, []),
    ("main vegetarian nahi hoon", None, []), ("मैं वेज नहीं हूँ", None, []), ("मैं जैन नहीं हूँ", None, []), ("I was vegetarian", None, []),
    ("I used to be jain, now I eat everything", None, []), ("I'm not vegan, but I am vegetarian", "veg", []),
])
def test_diet_statements(text, diet, allergens):
    limits = read_limits(text)
    assert (limits.diet, limits.allergens) == (diet, allergens)


@pytest.mark.parametrize("text,expected", [
    ("Show me some biryani", True), ("what are my options", True), ("biryani dikhao", True), ("biryani", False),
    ("show me a dosa and order it", False), ("Get me a masala dosa", False)])
def test_only_looking(text, expected):
    assert only_looking(text) is expected


@pytest.mark.parametrize("text,expected", [
    ("Added the Veg Dum Biryani from Masala House 60.", True), ("Great choice! I've added it.", True), ("Dosa add kar diya.", True),
    ("I haven't added anything yet.", False), ("Here are some biryanis to pick from.", False), ("Nothing was added.", False)])
def test_claims_cart_change(text, expected):
    assert claims_cart_change(text) is expected


@pytest.mark.parametrize("text,expected", [
    ("I've added Medu Vada, which is gluten-free.", ["gluten"]), ("It is soy‑free.", ["soy"]), ("It is free from peanuts.", ["peanut"]),
    ("Isme moongphali nahi hai.", ["peanut"]), ("It contains no nuts.", ["peanut", "tree_nut"]), ("Delivery is free.", []), ("It declares no gluten.", [])])
def test_claims_free_of(text, expected):
    assert claims_free_of(text) == expected


# --- whole turns ---

def call(name, **args):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def text(words):
    return {"role": "assistant", "content": words}


class Chat:
    def __init__(self, url, monkeypatch, **profile):
        self.base = url.removesuffix("/mcp")
        person = {"password": "tasty lunch 42", "diet": "nonveg", "allergens": [], "city": "Pune", "budget": 1000}
        person["email"] = f"genie-{time.time_ns()}@example.com"
        self.person = person | profile
        response = httpx.post(self.base + "/api/signup", json=self.person)
        assert response.status_code == 200, response.text
        self.headers = {"Authorization": "Bearer " + response.json()["token"]}
        self.script, self.seen = [], []

        async def fake(messages, tools, on_text):
            self.seen.append((messages, tools))
            message = self.script.pop(0)
            if message["content"]:
                await on_text(message["content"])
            return message, {"model": "fake", "input": 0, "output": 0}
        monkeypatch.setattr(llm, "complete", fake)

    def get(self, path):
        return httpx.get(self.base + "/api" + path, headers=self.headers).json()

    def send(self, message="", script=(), confirm=None, **button):
        """Send a message and return its events, grouped by type."""
        self.script[:] = script
        response = httpx.post(self.base + "/api/chat", json={"message": message, "confirm": confirm} | button, headers=self.headers, timeout=30)
        assert response.status_code == 200, response.text
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        assert events[-1]["type"] == "done", events
        assert not self.script, "the model was called less often than expected"
        grouped = {"text": "".join(e["text"] for e in events if e["type"] == "text"), "tools": [e["name"] for e in events if e["type"] == "tool" and e["ok"] is not None]}
        return grouped | {e["type"]: e[e["type"]] for e in events if e["type"] in ("cart", "card", "order", "limits", "results", "applied")}


@pytest.fixture
def chat(url, http, monkeypatch):
    return lambda **profile: Chat(url, monkeypatch, **profile)


ADD_RICE = [call("add_to_cart", dish_id="plain"), text("Added the rice.")]


def test_order_needs_a_yes(chat):
    user = chat()
    first = user.send("zed rice please", [call("search_restaurants", query="zed rice"), *ADD_RICE])
    assert first["tools"] == ["search_restaurants", "add_to_cart", "preview_order"]
    assert first["card"]["cart"]["total"] == 130 and "Shall I place this order?" in first["text"] and "order" not in first
    done = user.send("yes")
    assert done["tools"] == ["place_order"] and done["order"]["status"] == "PLACED"
    assert done["order"]["placed_at"].endswith("+05:30") and done["cart"]["items"] == []
    saved = user.get("/chat")
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"] * 2 and saved["waiting"] is None


def test_model_never_gets_order_tools_or_the_confirmation_id(chat):
    user = chat()
    shown = user.send("rice", ADD_RICE)["card"]["confirmation_id"]
    user.send("is it spicy?", [text("No.")])
    for messages, tools in user.seen:
        assert not {"place_order", "preview_order"} & {t["function"]["name"] for t in tools}
        assert shown not in json.dumps(messages)
    sneaky = user.send("rice", [call("place_order", confirmation_id=shown), text("Sorry.")])
    assert sneaky["tools"] == [] and "order" not in sneaky


def test_anything_but_yes_drops_the_order(chat):
    user = chat()
    card = user.send("rice", ADD_RICE)["card"]
    user.send("is it spicy?", [text("Not at all.")])
    assert user.send("yes", [text("What would you like?")])["tools"] == []  # goes to the model: nothing is pending
    assert "no longer current" in user.send(confirm=card["confirmation_id"])["text"]


def test_confirm_button(chat):
    user = chat()
    old = user.send("rice", ADD_RICE)["card"]["confirmation_id"]
    new = user.send("make it two")["card"]["confirmation_id"]
    assert "no longer current" in user.send(confirm=old)["text"]
    new = user.send("make it 2")["card"]["confirmation_id"]
    assert user.send(confirm=new)["order"]["total"] == 230


def test_a_spoken_yes_never_places_an_order(chat):
    user = chat()
    card = user.send("some rice", ADD_RICE, voice=True)["card"]
    reply = user.send("yes", voice=True)
    assert "Tap the button" in reply["text"] and user.get("/orders") == []
    assert user.send(confirm=card["confirmation_id"])["order"]["status"] == "PLACED"  # the card is still good


def test_make_it_two_acts_on_one_dish_and_asks_otherwise(chat):
    user = chat()
    assert "of what?" in user.send("make it two")["text"]
    user.send("rice", ADD_RICE)
    changed = user.send("make it two")
    assert changed["cart"]["items"][0]["quantity"] == 2 and changed["card"]["cart"]["total"] == 230
    user.send("and a curry", [call("add_to_cart", dish_id="onion"), text("Added.")])
    asked = user.send("make it three")
    assert "Which one: Zed Plain Rice or Zed Onion Curry?" in asked["text"] and "card" not in asked


def test_hinglish_gets_hinglish_answers_and_the_same_rules(chat):
    user = chat(budget=1000)
    assert "Kya khane ka mann hai" in user.send("kuch accha khana mangao")["text"]
    reply = user.send("kuch chawal mangao, moongphali nahi", ADD_RICE)
    assert reply["limits"]["allergens"] == ["peanut"] and "Order kar doon?" in reply["text"]
    assert "order" not in user.send("haan, do kar do") and user.get("/cart")["items"][0]["quantity"] == 2
    assert "Ho gaya" in user.send("haan kar do")["text"]


def test_vague_request_gets_exactly_one_question(chat):
    user = chat()
    asked = user.send("something nice")
    assert asked["text"].endswith("?") and asked["tools"] == []
    user.send("anything", ADD_RICE)
    assert "already asked your one question" in user.seen[-1][0][0]["content"]


def test_second_yes_above_budget(chat):
    user = chat(budget=100)
    assert user.send("rice", ADD_RICE)["card"]["approval_reasons"] == ["over_budget"]
    again = user.send("yes")
    assert "order" not in again and "₹130 is over your ₹100 limit" in again["text"]
    assert user.send("yes")["order"]["total"] == 130


def test_second_yes_above_2000_and_no_means_no(chat):
    user = chat(budget=5000)
    user.send("feast", [call("add_to_cart", dish_id="big"), text("Added.")])
    assert "above ₹2,000" in user.send("yes")["text"]
    assert "order" not in user.send("no, too much", [text("Okay, I won't order it.")])
    assert "order" not in user.send("yes", [text("What would you like?")])


def test_limits_hold_even_if_the_model_ignores_them(chat):
    user = chat()
    result = user.send("a sauce, no peanuts, I'm vegetarian", [call("add_to_cart", dish_id="nutty"), call("add_to_cart", dish_id="meat"), text("I can't add those.")])
    assert result["limits"]["allergens"] == ["peanut"] and result["limits"]["diet"] == "veg"
    assert "card" not in result and user.get("/cart")["items"] == []


def test_wanting_veg_once_does_not_save_a_diet(chat):
    user = chat()
    user.send("I feel like a veg dish today", [call("search_restaurants", query="zed", veg=True), *ADD_RICE])
    assert user.get("/limits")["diet"] is None
    swapped = user.send("swap it for chicken", [call("add_to_cart", dish_id="meat", replace_dish_id="plain"), text("Swapped.")])
    assert swapped["card"]["cart"]["items"][0]["dish_id"] == "meat"


@pytest.mark.parametrize("args, message, expected", [
    ({"query": "biryani", "diet": "veg"}, "I feel like a veg biryani today", {"query": "biryani", "veg": True}),
    ({"diet": "jain", "exclude_allergens": ["gluten"]}, "jain food, gluten free", {"query": "jain", "exclude_allergens": ["gluten"]}),
    ({"query": "lunch", "diet": "jain"}, "get me a light jain lunch", {"query": "lunch jain"}),
    ({"query": "biryani", "diet": "veg"}, "I'm vegetarian, a biryani please", {"query": "biryani", "diet": "veg"}),
    ({"diet": "jain"}, "main jain hoon, kuch halka", {"diet": "jain"}),
    ({"diet": "eggetarian"}, "an egg dish", {"diet": "eggetarian"}),
    ({"query": "dosa"}, "a dosa", {"query": "dosa"}),
])
def test_diet_as_wish(args, message, expected):
    assert diet_as_wish(args, message) == expected


def test_model_sending_diet_for_a_wish_does_not_save_it(chat):
    # The failure from the main-model eval run, replayed with a scripted model.
    user = chat()
    user.send("I feel like a veg dish today", [call("search_restaurants", query="zed", diet="veg"), *ADD_RICE])
    assert user.get("/limits")["diet"] is None
    swapped = user.send("swap it for chicken", [call("add_to_cart", dish_id="meat", replace_dish_id="plain"), text("Swapped.")])
    assert swapped["card"]["cart"]["items"][0]["dish_id"] == "meat"


def test_model_sending_diet_the_user_stated_still_saves_it(chat):
    user = chat()
    user.send("I'm jain, something light", [call("search_restaurants", query="zed", diet="jain"), text("Here you go.")])
    assert user.get("/limits")["diet"] == "jain"


def test_tool_calls_are_capped(chat):
    user = chat()
    result = user.send("zed", [call("view_cart")] * 7 + [text("Done.")])
    assert result["tools"].count("view_cart") == 6
    assert user.seen[-1][1] == []  # no tools offered after the limit


def test_failed_order_shows_a_new_card(chat):
    user = chat()
    user.send("rice", ADD_RICE)
    try:
        with SessionLocal.begin() as db:
            db.get(Restaurant, "T1").delivery_fee = 4000
        result = user.send("yes")
        assert "order" not in result and result["card"]["cart"]["total"] == 140
    finally:
        with SessionLocal.begin() as db:
            db.get(Restaurant, "T1").delivery_fee = 3000


def test_model_failure_is_a_polite_message(chat, monkeypatch):
    user = chat()

    async def broken(*args):
        raise llm.ModelUnavailable
    monkeypatch.setattr(llm, "complete", broken)
    assert "try again" in user.send("biryani")["text"]


def test_model_failing_after_a_cart_change_still_shows_the_preview(chat, monkeypatch):
    user, replies = chat(), ADD_RICE[:1]  # it calls the tool, and then its quota runs out

    async def then_fail(messages, tools, on_text):
        if not replies:
            raise llm.ModelUnavailable
        return replies.pop(), {"model": "fake", "input": 0, "output": 0}
    monkeypatch.setattr(llm, "complete", then_fail)
    reply = user.send("some rice")
    assert reply["card"] and "busy" not in reply["text"]


def test_models_are_tried_in_order(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    tried = []

    async def limited(provider, *_):
        tried.append(provider.model)
        if provider.name == "groq":
            raise llm.ModelUnavailable("429")
        return {"content": "hi"}, {}
    monkeypatch.setattr(llm, "stream", limited)
    assert anyio.run(llm.complete, [], [], None)[0] == {"content": "hi"}
    assert tried == ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "gemini-3.5-flash-lite"]


def test_chat_limit_is_for_each_user(chat):
    busy, other = chat(), chat()
    def send():
        return httpx.post(busy.base + "/api/chat", json={"message": "make it two"}, headers=busy.headers)
    codes = [send().status_code for _ in range(25)]  # 25 is over the limit even if a new minute starts halfway
    assert codes[:12] == [200] * 12 and 429 in codes
    assert other.send("make it two")["text"]


def test_assistant_tokens_cannot_use_chat(new_user):
    user = new_user()
    assert user.post("/chat", message="hi").json()["code"] == "WEB_LOGIN_REQUIRED"


def test_search_offers_the_smallest_change(new_user):
    message = new_user().get("/restaurants", query="zed onion curry", max_price=150).json()["message"]
    assert "At Rs 200 there is Zed Onion Curry" not in message  # cheaper Zed dishes matched, so there is no need
    message = new_user().get("/restaurants", query="zed", max_price=50, max_eta_min=500).json()["message"]
    assert "At Rs 100 there is Zed Plain Rice from Test Kitchen" in message

    user = new_user(diet="veg", budget=500)  # food takes 10 minutes and the kitchen is close
    budget = user.get("/restaurants", query="zed", max_price=50, max_eta_min=100).json()["alternatives"][0]
    assert (budget["kind"], budget["current"], budget["needed"], budget["extra"]) == ("budget", 50, 100, 50)
    assert budget["dish"]["why"] == ["Fits a veg diet", "Arrives within 100 min"]  # says nothing about the limit it breaks
    time = new_user(diet="veg", budget=500).get("/restaurants", query="zed", max_eta_min=5).json()["alternatives"][0]
    assert time["kind"] == "time" and time["extra"] == time["needed"] - 5 and time["dish"]["why"] == ["Fits a veg diet", "Within ₹500"]


# --- buttons in the web app ---

def test_add_button_needs_no_model_and_still_asks(chat):
    user = chat()
    button = user.send(dish={"dish_id": "plain"})
    assert button["tools"] == ["add_to_cart", "preview_order"] and button["card"]["cart"]["total"] == 130 and "order" not in button
    assert user.get("/chat")["messages"][0]["text"] == "Add Zed Plain Rice"
    assert user.send("yes")["order"]["total"] == 130


def test_add_button_cannot_pass_the_safety_rules(chat):
    user = chat(allergens=["peanut"])
    refused = user.send(dish={"dish_id": "nutty", "max_total": 5000})
    assert "contains peanut" in refused["text"] and "card" not in refused and user.get("/cart")["items"] == []


def test_replacing_a_cart_from_another_restaurant_needs_a_yes(chat):
    user = chat()
    other = next(d["dish_id"] for r in user.get("/restaurants?query=paneer")["restaurants"] for d in r["dishes"])
    user.send("rice", [call("add_to_cart", dish_id="plain"), text("Added.")])
    asked = user.send("paneer", [call("add_to_cart", dish_id=other, replace_cart=True)])  # even if the model says replace
    assert "removes 1 × Zed Plain Rice from Test Kitchen" in asked["text"] and "card" not in asked
    assert [i["dish_id"] for i in user.get("/cart")["items"]] == ["plain"]
    assert "card" in user.send("yes")
    assert [i["dish_id"] for i in user.get("/cart")["items"]] == [other]


def test_review_button_previews_the_cart_again(chat):
    user = chat()
    old = user.send("rice", ADD_RICE)["card"]["confirmation_id"]
    httpx.post(user.base + "/api/cart", json={"dish_id": "plain", "quantity": 2}, headers=user.headers)  # the cart panel's + button
    assert user.send(confirm=old)["card"]["cart"]["total"] == 230  # the old card cannot be ordered: a new one is shown
    assert user.send(review=True)["card"]["cart"]["total"] == 230


def test_accepting_an_alternative_raises_only_that_limit(chat):
    user = chat()
    found = user.send("zed under 50", [call("search_restaurants", query="zed", max_price=50), text("Nothing at that price.")])["results"]
    option = found["alternatives"][0]
    assert found["restaurants"] == [] and (option["kind"], option["current"], option["needed"]) == ("budget", 50, 100)
    added = user.send(dish={"dish_id": option["dish"]["dish_id"], "max_total": 150})
    assert added["limits"]["max_total"] == 150 and added["card"]["approval_reasons"] == []


def test_dish_cards_are_the_search_result(chat):
    user = chat(diet="veg", allergens=["peanut"], budget=500)
    results = user.send("zed", [call("search_restaurants", query="zed"), text("Here you go.")])["results"]
    dishes = [d for r in results["restaurants"] for d in r["dishes"]]
    assert dishes and all(d["why"][:2] == ["Fits a veg diet", "No declared peanut"] and ("Within ₹500" in d["why"]) == (d["price"] <= 500) for d in dishes)
    assert results["hidden_count"] > 0 and results["hidden_example"]
    assert user.get("/chat")["messages"][-1]["results"] == results


def test_applied_limits_come_from_the_profile_and_the_chat(chat):
    user = chat(diet="eggetarian", allergens=["peanut"], budget=1000)
    search = [call("search_restaurants", query="zed"), text("Here you go.")]
    assert user.send("show me zed", search)["applied"] == [
        {"label": "Eggetarian only", "from_chat": False}, {"label": "No declared peanut", "from_chat": False}, {"label": "Up to ₹1,000", "from_chat": False}]
    applied = user.send("I am vegetarian, show me zed under 300 in 40 minutes, no soy", search)["applied"]
    assert applied == [{"label": "Veg only", "from_chat": True}, {"label": "No declared peanut", "from_chat": False}, {"label": "No declared soy", "from_chat": True},
                       {"label": "Up to ₹300", "from_chat": True}, {"label": "Within 40 min", "from_chat": True}]
    assert user.get("/chat")["messages"][-1]["applied"] == applied


def test_show_me_never_fills_the_cart(chat):
    user = chat()
    reply = user.send("show me plain", [call("add_to_cart", dish_id="plain"), text("Here you go.")])
    assert "add_to_cart" not in reply["tools"] and user.get("/cart")["items"] == []


def test_genie_cannot_promise_a_dish_is_free_of_an_allergen(chat):
    reply = chat(allergens=["gluten"]).send("rice", [call("add_to_cart", dish_id="plain"), text("Added a gluten-free rice.")])
    assert "the restaurant declares no gluten in it" in reply["text"]


def test_genie_cannot_claim_a_cart_change_that_did_not_happen(chat):
    user = chat()
    user.send("show me zed", [call("search_restaurants", query="zed"), text("Added the plain dish.")])
    reply = user.get("/chat")["messages"][-1]
    assert reply["text"].startswith("I haven't changed your cart yet") and user.get("/cart")["items"] == []


def test_orders_are_listed_newest_first_and_only_for_their_owner(chat):
    user = chat()
    for _ in range(2):
        user.send(dish={"dish_id": "plain"})
        user.send("yes")
    ids = [o["order_id"] for o in user.get("/orders")]
    assert len(ids) == 2 and ids[0] > ids[1]
    assert chat(city="Pune", budget=900, diet="veg").get("/orders") == []
