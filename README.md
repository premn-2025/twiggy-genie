# Twiggy Genie

Order food from any AI assistant over MCP. Work in progress.

## Run locally

Needs Python 3.11 and Docker. Commands are for Windows PowerShell.

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
docker compose up -d
python -m data.importer data/restaurants.json data/dishes.json
uvicorn api.main:app --reload
```

Open http://localhost:8000/ready. It should report 120 restaurants and 3000 dishes.

Run the tests with `pytest`.

## Data

The restaurants and dishes are **synthetic**, made by `data/generate.py` with a fixed seed. They are not the official dataset.

## Get a test token

```
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

This makes a new user with that profile. The token lasts one day. Send it as `Authorization: Bearer <token>`.

How it works and why: [ARCHITECTURE.md](ARCHITECTURE.md).

## Feature status

Nothing is deployed yet. "Done" means built and tested locally.

| Feature | Status |
|---|---|
| M1 Auth and profile | API done, no web pages yet |
| M2 Commerce API | Done |
| M3 MCP server | Not started |
| M4 Genie agent | Not started |
| M5 Guardrails | Done in the commerce core |
| M6 Evals | First case written in `evals/intents.json`. It cannot run until Genie and the eval script exist |

## Known limits

- A confirmation id proves that a preview happened, not that a person agreed. An outside assistant can call `preview_order` and `place_order` back to back, so keep its tool-approval prompt on.
- Allergy checks use the restaurant's declared allergens. They cannot rule out traces in the kitchen.

## AI usage log

| Date | Tool | Used for | How it was checked |
|---|---|---|---|
| 21 Dec 2026 | Claude Code | Plan review, schema, dataset generator, importer | Automated tests, import into Postgres |
| 21 Dec 2026 | Claude Code | Auth, commerce core, safety rules, REST API | Automated tests, plus breaking four rules on purpose to see tests fail. This exposed a missing concurrency test, which was added |
| 21 Dec 2026 | Claude Code | Allergy limits that survive an emptied cart, blocking of untracked allergens, ARCHITECTURE.md | Both rules were recommended by an AI reviewer and approved by me. Automated tests cover the block, the override and the reset |
| 21 Dec 2026 | Claude Code | Diet given in chat, allergy phrases, rate limits | I asked for these. A fake `X-Forwarded-For` header got past the old login limit in a real test, so limits no longer use IP addresses |
