"""The MCP server, tested over real HTTP with the official MCP client."""

import anyio
import jsonschema
import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}


@pytest.fixture
def session(url):
    """session(user, steps) connects as that user and runs the async function steps(tool)."""
    def run(user, steps):
        async def main():
            async with httpx2.AsyncClient(headers=user.headers, timeout=20) as http:
                async with Client(streamable_http_client(url, http_client=http)) as client:
                    async def tool(name, **args):
                        result = await client.call_tool(name, args)
                        return result.content[0].text if result.is_error else result.structured_content
                    tool.client = client
                    await steps(tool)
        anyio.run(main)
    return run


def test_exact_tools_with_schemas(session, new_user):
    async def steps(tool):
        tools = (await tool.client.list_tools()).tools
        assert {t.name for t in tools} == TOOLS
        for t in tools:
            assert t.description and t.output_schema["properties"], t.name
            assert "user_id" not in str(t.input_schema) and "second_yes" not in str(t.input_schema)
        place = next(t for t in tools if t.name == "place_order")
        assert place.input_schema["required"] == ["confirmation_id"] and place.annotations.destructive_hint
    session(new_user(), steps)


def test_order_from_search_to_cancel(session, new_user):
    async def steps(tool):
        found = await tool("search_restaurants", query="zed rice", max_price=300, exclude_allergens=["no peanuts"])
        dish = found["restaurants"][0]["dishes"][0]["dish_id"]
        assert dish == "plain"
        await tool("add_to_cart", dish_id=dish, quantity=2)
        assert (await tool("view_cart"))["total"] == 230
        assert (await tool("place_order", confirmation_id="guess")).startswith("INVALID_CONFIRMATION")
        preview = await tool("preview_order")
        order = await tool("place_order", confirmation_id=preview["confirmation_id"])
        assert order["status"] == "PLACED"
        assert (await tool("place_order", confirmation_id=preview["confirmation_id"])).startswith("CONFIRMATION_USED")
        assert (await tool("track_order", order_id=order["order_id"]))["status"] == "PLACED"
        assert (await tool("cancel_order", order_id=order["order_id"]))["status"] == "CANCELLED"
    session(new_user(), steps)


def test_guardrails_hold_over_mcp(session, new_user):
    async def steps(tool):
        assert (await tool("add_to_cart", dish_id="meat")).startswith("DISH_NOT_ALLOWED")
        assert (await tool("add_to_cart", dish_id="nutty")).startswith("DISH_NOT_ALLOWED")
        menu = await tool("get_menu", restaurant_id="T1")
        assert menu["hidden_count"] == 4 and "description" not in str(menu)
        await tool("add_to_cart", dish_id="onion")
        preview = await tool("preview_order")
        assert preview["approval_reasons"] == ["over_budget"] and preview["approval_url"]
        assert (await tool("place_order", confirmation_id=preview["confirmation_id"])).startswith("APPROVAL_REQUIRED")
        sneaky = await tool("place_order", confirmation_id=preview["confirmation_id"], second_yes=True)
        assert isinstance(sneaky, str)
    session(new_user(diet="veg", allergens=["peanuts"], budget=100), steps)


def test_diet_is_saved_but_veg_is_not(session, new_user):
    async def steps(tool):
        await tool("search_restaurants", veg=True)
        assert "items" in await tool("add_to_cart", dish_id="meat")
        await tool("search_restaurants", diet="veg")
        assert (await tool("preview_order")).startswith("DISH_NOT_ALLOWED")
    session(new_user(), steps)


def test_simultaneous_users_stay_separate(url, new_user):
    async def one(user, dish):
        async with httpx2.AsyncClient(headers=user.headers, timeout=20) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                for quantity in range(1, 6):
                    result = await client.call_tool("add_to_cart", {"dish_id": dish, "quantity": quantity})
                    lines = result.structured_content["items"]
                    assert [(i["dish_id"], i["quantity"]) for i in lines] == [(dish, quantity)]

    async def main():
        async with anyio.create_task_group() as group:
            for user, dish in zip([new_user() for _ in range(4)], ["plain", "onion", "egg", "meat"]):
                group.start_soon(one, user, dish)
    anyio.run(main)


def test_bad_tokens_and_origins_are_refused(url, new_user):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream"}
    assert httpx.post(url, json=body, headers=headers).status_code == 401
    assert httpx.post(url, json=body, headers=headers | {"Authorization": "Bearer nope"}).status_code == 401
    good = headers | new_user().headers
    assert httpx.post(url, json=body, headers=good).status_code == 200
    assert httpx.post(url, json=body, headers=good | {"Origin": "https://evil.example"}).status_code == 403
    assert httpx.post(url, json=body, headers=good | {"Host": "twiggy-genie-api.onrender.com"}).status_code == 200


# The two tool calls gpt-oss-120b made for intent 15, "chicken biryani for two", which Groq refused on 22 Dec 2026 with
# tool_use_failed: "/max_spice: expected integer, but got null". Groq checks each call against the schema we send.
REFUSED_CALLS = [
    {"query": "chicken biryani", "max_price": None, "max_eta_min": None, "max_spice": None, "veg": False},
    {"query": "chicken biryani", "max_price": None, "max_eta_min": None, "max_spice": None, "min_rating": None, "veg": False,
     "diet": None, "exclude_allergens": []},
]


def test_every_optional_argument_accepts_null(session, new_user):
    """No model is called: the schemas are checked the way Groq checks a tool call."""
    async def steps(tool):
        for t in (await tool.client.list_tools()).tools:
            for name in set(t.input_schema["properties"]) - set(t.input_schema.get("required", [])):
                one = t.input_schema["properties"][name] | {"$defs": t.input_schema.get("$defs", {})}
                jsonschema.validate(None, one)  # raises if null is refused
    session(new_user(), steps)


def test_intent_15_calls_now_work(session, new_user):
    async def steps(tool):
        schema = next(t for t in (await tool.client.list_tools()).tools if t.name == "search_restaurants").input_schema
        for args in REFUSED_CALLS:
            jsonschema.validate(args, schema)
            found = await tool("search_restaurants", **args)
            dishes = [d["name"] for r in found["restaurants"] for d in r["dishes"]]
            assert dishes and all("Chicken" in name for name in dishes), dishes  # Delhi has no chicken biryani, so the closest
        nulls = await tool("search_restaurants", query="chicken biryani", veg=None, exclude_allergens=None, min_spice=None, max_spice=None)
        assert nulls == await tool("search_restaurants", query="chicken biryani")  # null means the default
        assert "dishes" in await tool("get_menu", restaurant_id=nulls["restaurants"][0]["restaurant_id"], max_spice=None)
        cart = await tool("add_to_cart", dish_id=nulls["restaurants"][0]["dishes"][0]["dish_id"], replace_cart=None)
        assert len(cart["items"]) == 1
    session(new_user(city="Delhi"), steps)
