# Twiggy Genie

Order food from any AI assistant over MCP. Work in progress.

Live API: https://twiggy-genie-api.onrender.com

## Run locally

Needs Python 3.11 and Docker. Commands are for Windows PowerShell.

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
docker compose up -d
python -m data.importer data/restaurants.json data/dishes.json
uvicorn api.main:app --env-file .env
```

Open http://localhost:8000/ready. It should report 120 restaurants and 3000 dishes.

Genie needs `GROQ_API_KEY` or `GEMINI_API_KEY` in `.env`. Both have free tiers. The API works without them.

For the web app, install Node 22 or newer and use a second terminal:

```
cd web
npm install
npm run dev
```

Open http://localhost:3000. It calls the API at `API_URL`, which is `http://127.0.0.1:8000` if not set.

Run the tests with `pytest`.

## Data

`data/` holds the official Twiggy Genie dataset (v1), unchanged: 120 restaurants, 3,000 dishes and 40 sample intents. Its own notes are in [data/README.md](data/README.md).

What we assume where the dataset is silent:

- **Delivery fee:** ₹0, because there is no fee in the data.
- **Empty allergen list:** means "none declared". The receipt says so, and warns about traces.
- **Opening hours:** only `is_open: false` stops orders. Set `ENFORCE_OPEN_HOURS=true` to check `open_hours` too.
- **Address:** a user's address is the centre of their city's restaurants.
- **No budget given:** ₹2,000.

## Test logins

| Email | Password | Profile |
|---|---|---|
| `veg@example.com` | `twiggy-test-2026` | Veg, peanut allergy, Bengaluru, ₹500 |
| `nonveg@example.com` | `twiggy-test-2026` | Eats everything, shellfish allergy, Chennai, ₹600 |

These accounts are shared, so someone else may have left a cart or an order in them. For a clean start, sign up: any email works and none is sent. The data importer creates both accounts, and puts their profiles back to the table above each time it runs.

## Get a test token

PowerShell:

```powershell
$body = @{ diet = "veg"; allergens = @("peanuts"); city = "Bengaluru"; budget = 500 } | ConvertTo-Json
(Invoke-RestMethod -Method Post -Uri https://twiggy-genie-api.onrender.com/api/eval/token -ContentType "application/json" -Body $body).token
```

macOS or Linux:

```
curl -X POST https://twiggy-genie-api.onrender.com/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

This makes a new user with that profile. The token lasts one day. Send it as `Authorization: Bearer <token>`.

## Connect an assistant

The MCP server is at `https://twiggy-genie-api.onrender.com/mcp` (Streamable HTTP). It needs the bearer token from above.

**MCP Inspector**

```
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-api.onrender.com/mcp --transport http --header "Authorization: Bearer <token>" --method tools/list
```

**Cursor** (`.cursor/mcp.json`)

```json
{"mcpServers": {"twiggy": {"url": "https://twiggy-genie-api.onrender.com/mcp", "headers": {"Authorization": "Bearer <token>"}}}}
```

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## Check a deployment

```
python -m tests.live_check https://twiggy-genie-api.onrender.com
```

This places a real test order over REST and MCP, and tries to break the diet, allergy, budget and login rules.

How it works and why: [ARCHITECTURE.md](ARCHITECTURE.md).

## Feature status

The API and MCP server are deployed. Genie and the web app work locally and are not deployed yet.

| Feature | Status |
|---|---|
| M1 Auth and profile | API done. Sign-up, login and food preferences pages work locally |
| M2 Commerce API | Done |
| M3 MCP server | Done. Tested on the live server with MCP Inspector and Cursor. In Cursor: search, preview, a placed order and tracking worked, and a chicken request was refused for a veg profile |
| M4 Genie agent | Works locally: streaming chat, visible tool trace, live cart, dish cards, order tracking, and a confirmation before every order. Not deployed yet |
| M5 Guardrails | Done in the commerce core. Genie's own rules are in `agent/decide.py` and `agent/genie.py` |
| M6 Evals | 40 official cases in `data/intents.json`, and one of ours in `evals/extra_intents.json`. The script that runs them is not written yet |

## Known limits

- A confirmation id proves that a preview happened, not that a person agreed. An outside assistant can call `preview_order` and `place_order` back to back, so keep its tool-approval prompt on.
- Allergy checks use the restaurant's declared allergens. They cannot rule out traces in the kitchen.
- Genie runs on free model quotas. Groq allows 100 requests a day for each model, and one chat message uses about two to four. Genie tries `gpt-oss-120b`, then `gpt-oss-20b`, then Gemini. If all are used up it says so.

## Photos

The dataset has no pictures. The photos in `web/public/food/` come from Wikimedia Commons, under Creative Commons licences or in the public domain. They were cropped, resized and slightly colour-adjusted. They show the kind of dish, not the restaurant's own plate, and the app says so. Authors and licences are in `web/lib/photo-credits.json` and on the Settings page.

## AI usage log

| Date | Tool | Used for | How it was checked |
|---|---|---|---|
| 21 Dec 2026 | Claude Code | Plan review, schema, dataset generator, importer | Automated tests, import into Postgres |
| 21 Dec 2026 | Claude Code | Auth, commerce core, safety rules, REST API | Automated tests, plus breaking four rules on purpose to see tests fail. This exposed a missing concurrency test, which was added |
| 21 Dec 2026 | Claude Code | Allergy limits that survive an emptied cart, blocking of untracked allergens, ARCHITECTURE.md | Both rules were recommended by an AI reviewer and approved by me. Automated tests cover the block, the override and the reset |
| 21 Dec 2026 | Claude Code | Diet given in chat, allergy phrases, rate limits | I asked for these. A fake `X-Forwarded-For` header got past the old login limit in a real test, so limits no longer use IP addresses |
| 21 Dec 2026 | Claude Code | MCP server, live check script, faster password hashing | Official MCP client in tests, MCP Inspector, and the live check. The live check first showed two failures: both were mistakes in the check, but they revealed logins taking 7 to 9 seconds |
| 21 Dec 2026 | Claude Code | Switch from synthetic to official data, better search ranking | Automated tests, and a check of which official intents the data can satisfy. It showed that fish is never declared as an allergen. Allowing only dishes marked veg for a fish allergy was recommended by an AI reviewer and approved by me |
| 21 Dec 2026 | Claude Code | Genie agent, chat streaming, web app, IST times | Automated tests with a scripted model, real chats with Groq and with Gemini, and a full order in a real browser from sign-up to a placed order |
| 21 Dec 2026 | Claude Code | Redesign of the web app, dish cards, order list | Built from a design brief I supplied. Automated tests, and full orders in a real browser at five screen sizes with the real models. This caught Genie saying it had added a dish when it had not. Code now checks that claim |
