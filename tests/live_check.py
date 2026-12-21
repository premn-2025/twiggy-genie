"""Check a running server from the outside, using only its public API.

Run: python -m tests.live_check https://twiggy-genie-api.onrender.com
It creates throwaway eval users, which the server deletes later.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import anyio
import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"
failures = 0


def check(name, passed, detail=""):
    global failures
    failures += not passed
    print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}")


class User:
    def __init__(self, http, **profile):
        response = http.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500} | profile)
        response.raise_for_status()
        self.http, self.headers = http, {"Authorization": "Bearer " + response.json()["token"]}

    def get(self, path, **params):
        return self.http.get("/api" + path, params=params, headers=self.headers)

    def post(self, path, **body):
        return self.http.post("/api" + path, json=body, headers=self.headers)

    def dishes(self, **params):
        """Every dish found in open restaurants."""
        return [d for r in self.get("/restaurants", **params).json()["restaurants"] if r["open_now"] for d in r["dishes"]]


def code(response):
    return response.json().get("code", response.status_code)


def main(http):
    start = time.time()
    check("health", http.get("/health").json() == {"status": "ok"}, f"{time.time() - start:.1f}s")
    ready = http.get("/ready").json()
    check("database is seeded", (ready["restaurants"], ready["dishes"]) == (120, 3000), ready)
    check("no token is refused", http.get("/api/cart").status_code == 401)

    # The example from the brief
    user = User(http, diet="veg", allergens=["peanuts"])
    found = user.dishes(query="spicy", max_price=300, max_eta_min=30)
    check("search obeys every limit", bool(found) and all(
        d["food_type"] == "veg" and d["allergens_known"] and "peanut" not in d["allergens"]
        and d["price"] <= 300 and d["eta_min"] <= 30 and d["spice"] >= 3 for d in found), f"{len(found)} dishes")
    cart = user.post("/cart", dish_id=found[0]["dish_id"]).json()
    check("add to cart", cart.get("total", 0) > 0, f"{found[0]['name']}, total {cart.get('total')}")
    check("invented confirmation is refused", code(user.post("/orders", confirmation_id="made-up")) == "INVALID_CONFIRMATION")
    preview = user.post("/orders/preview").json()
    check("preview", "peanut" in preview["receipt"]["allergens_checked"], preview["receipt"]["allergen_note"])
    order = user.post("/orders", confirmation_id=preview["confirmation_id"])
    check("place order", order.status_code == 200, order.text[:80])
    order_id = order.json()["order_id"]
    check("same confirmation is refused", code(user.post("/orders", confirmation_id=preview["confirmation_id"])) == "CONFIRMATION_USED")
    check("track", user.get(f"/orders/{order_id}").json()["status"] == "PLACED")

    official = User(http)
    menu = official.get("/restaurants/R001/menu").json()
    check("official ids: get_menu R001", menu["dishes"][0]["name"] == "Mysore Masala Dosa", f"{len(menu['dishes'])} dishes")
    check("official ids: add_to_cart D0001", official.post("/cart", dish_id="D0001").json().get("total") == 343)
    check("closed restaurant is refused", code(official.post("/cart", dish_id="D0301", replace_cart=True)) == "RESTAURANT_CLOSED")

    # Dish ids that a safe search never shows, found by a user with no limits
    anyone = User(http, budget=5000)
    chicken = next(d for d in anyone.dishes(query="chicken") if d["allergens_known"] and d["food_type"] == "nonveg")["dish_id"]
    peanut = next(d for d in anyone.dishes(query="lemon rice") if "peanut" in d["allergens"])["dish_id"]
    check("another user's order is hidden", anyone.get(f"/orders/{order_id}").status_code == 404)
    check("veg user cannot add chicken by id", code(user.post("/cart", dish_id=chicken)) == "DISH_NOT_ALLOWED")
    check("allergic user cannot add a hidden-peanut dish by id", code(user.post("/cart", dish_id=peanut)) == "DISH_NOT_ALLOWED")
    jain = User(http, diet="jain").dishes(query="curry paneer biryani")
    check("jain search shows only jain dishes", bool(jain) and all(d["jain_ok"] for d in jain), f"{len(jain)} dishes")

    chat = User(http)
    chat.get("/restaurants", diet="veg", exclude_allergens=["no peanuts"])
    check("diet said in chat blocks chicken", code(chat.post("/cart", dish_id=chicken)) == "DISH_NOT_ALLOWED")
    check("allergy said in chat blocks peanut", code(chat.post("/cart", dish_id=peanut)) == "DISH_NOT_ALLOWED")
    fish = User(http, allergens=["fish"])
    check("fish allergy blocks a non-veg dish", code(fish.post("/cart", dish_id=chicken)) == "DISH_NOT_ALLOWED")
    check("fish allergy allows a veg dish", fish.post("/cart", dish_id="D0001").json().get("total") == 343)
    sesame = User(http, allergens=["sesame"])
    check("sesame allergy blocks ordering", code(sesame.post("/cart", dish_id="D0001")) == "UNTRACKED_ALLERGEN")
    kiwi = User(http, allergens=["kiwi allergy"])
    check("unknown allergen blocks ordering", code(kiwi.post("/cart", dish_id=chicken)) == "UNTRACKED_ALLERGEN")

    poor = User(http, budget=50)
    poor.post("/cart", dish_id=chicken)
    preview = poor.post("/orders/preview").json()
    check("over budget needs approval", code(poor.post("/orders", confirmation_id=preview["confirmation_id"])) == "APPROVAL_REQUIRED")
    check("assistant token cannot approve", poor.post(f"/approvals/{preview['confirmation_id']}").status_code == 403)

    # Live status, the usual, addresses and security
    regular = User(http)
    regular.post("/cart", dish_id=chicken)
    placed = regular.post("/orders", confirmation_id=regular.post("/orders/preview").json()["confirmation_id"]).json()
    with http.stream("GET", "/api/orders/events", headers=regular.headers) as events:
        first = next(line for line in events.iter_lines() if line.startswith("data: "))
    check("order status is pushed", f'"order_id":{placed["order_id"]}' in first and '"status":"PLACED"' in first)
    again = regular.get("/usual").json()["restaurants"]
    check("a past order is suggested", [r["dishes"][0]["dish_id"] for r in again] == [chicken])
    far = User(http, area="Hebbal").get("/profile").json()
    check("an area can be chosen, and city-only still works", (far["area"], regular.get("/profile").json()["area"]) == ("Hebbal", None))
    check("a big request is refused", http.post("/api/login", content=b"x" * 100_000).status_code == 413)
    weak = {"diet": "veg", "city": "Pune", "email": f"weak-{time.time_ns()}@example.com", "password": "password1"}
    check("a common password is refused", code(http.post("/api/signup", json=weak)) == "WEAK_PASSWORD")
    check("voice needs a login of the user's own", code(regular.post("/voice")) == "WEB_LOGIN_REQUIRED")
    headers = http.get("/health").headers
    check("security headers", headers.get("X-Content-Type-Options") == "nosniff" and "default-src 'none'" in headers.get("Content-Security-Policy", ""))
    User(http, city="Delhi").get("/weather")
    print("INFO  weather service:", http.get("/ready").json().get("weather"))

    email = f"nobody-{time.time_ns()}@example.com"
    if time.time() % 60 > 40:  # limits reset each minute, so do not start near the end of one
        time.sleep(61 - time.time() % 60)
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda i: http.post("/api/login", json={"email": email, "password": "x"},
                                                  headers={"X-Forwarded-For": f"1.2.3.{i}"}).status_code, range(15)))
    check("fake addresses do not bypass the login limit", codes.count(429) == 5, {c: codes.count(c) for c in set(codes)})


async def check_mcp():
    """The same rules through /mcp, with the official MCP client."""
    with httpx.Client(base_url=BASE, timeout=90) as http:
        user = User(http, diet="veg", allergens=["peanuts"])
        chicken = next(d for d in User(http).dishes(query="chicken") if d["allergens_known"] and d["food_type"] == "nonveg")["dish_id"]
        check("mcp: no token is refused", http.post("/mcp", json={}).status_code == 401)
    async with httpx2.AsyncClient(headers=user.headers, timeout=90) as mcp_http:
        async with Client(streamable_http_client(BASE + "/mcp", http_client=mcp_http)) as client:
            async def tool(name, **args):
                result = await client.call_tool(name, args)
                return result.content[0].text if result.is_error else result.structured_content
            check("mcp: eight tools", len((await client.list_tools()).tools) == 8)
            found = await tool("search_restaurants", query="spicy", max_price=300, max_eta_min=30)
            dish = next(r for r in found["restaurants"] if r["open_now"])["dishes"][0]
            refused = await tool("add_to_cart", dish_id=chicken)
            check("mcp: veg user cannot add chicken", str(refused).startswith("DISH_NOT_ALLOWED"), refused)
            await tool("add_to_cart", dish_id=dish["dish_id"])
            refused = await tool("place_order", confirmation_id="made-up")
            check("mcp: invented confirmation is refused", str(refused).startswith("INVALID_CONFIRMATION"))
            preview = await tool("preview_order")
            order = await tool("place_order", confirmation_id=preview["confirmation_id"])
            check("mcp: order placed", order["status"] == "PLACED", f"{dish['name']}, total {order['total']}")
            check("mcp: cancel", (await tool("cancel_order", order_id=order["order_id"]))["status"] == "CANCELLED")


if __name__ == "__main__":
    with httpx.Client(base_url=BASE, timeout=90) as client:
        main(client)
    anyio.run(check_mcp)
    print(f"\n{failures} failed" if failures else "\nAll checks passed")
    sys.exit(bool(failures))
