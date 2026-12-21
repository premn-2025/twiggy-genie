# Architecture

**One rule shapes everything: the model proposes, code decides.** Every search, cart change and order goes through one commerce core that enforces the safety rules. An assistant can ask for anything, but it cannot get past the core.

## Diagram

Dashed parts are planned and not built yet.

```mermaid
flowchart LR
    REST[REST API<br/>api/routes.py] --> Core
    MCP[MCP server<br/>api/mcp_server.py] --> Core
    Web[Web app] -.-> REST
    Web -.-> Genie[Genie agent] -.-> MCP
    Other[Claude, Cursor, other assistants] --> MCP
    Core[Commerce core<br/>api/commerce.py] --> Safety[Safety rules<br/>api/safety.py]
    Core --> DB[(Postgres)]
```

## Data model

Money is stored in whole paise. Every query for user data filters on the user id taken from the token, never from an argument.

| Table | Purpose |
|---|---|
| `users`, `addresses` | Profile: diet, allergens, budget, city |
| `api_tokens` | SHA-256 hash of each token, and its kind: `web` or `mcp` |
| `restaurants`, `dishes` | The catalogue |
| `carts`, `cart_items` | One cart per user, from one restaurant. `version` goes up on every change |
| `ordering_contexts` | Limits given in chat, on top of the profile |
| `confirmations` | One row per preview: what was shown, and the versions it was based on |
| `approvals` | The user's extra yes for one exact preview |
| `orders`, `order_items` | Placed orders, with names and prices copied |
| `chat_sessions` | Chat history (for Genie, not used yet) |

## How an order is placed

1. `preview_order` runs every rule on the cart and saves a **confirmation**: a random id, a snapshot of the prices, and the current cart, profile, address and limit versions. It lasts 10 minutes and works once.
2. `place_order` locks the user's row, checks that nothing changed, runs every rule again on fresh data and compares prices with the snapshot.
3. The order, the used confirmation and the emptied cart are saved in one transaction. A unique key on `orders.confirmation_id` is a second guard against double orders.

**Why the confirmation id lives in code:** a prompt that says "ask before ordering" can be forgotten or overridden by injected text. An id that only a preview can create cannot be invented by a model.

**Extra approval.** A total over budget or above ₹2,000 also needs an `approvals` row. No tool can create one: it comes from the logged-in approval page, or from Genie's own code after a second, separate yes.

## Safety rules

- **Diet and allergens:** one function, `check_dish`, is used by search, menu, cart, preview and placement.
- **Missing dish data:** a dish with unknown allergens is blocked for anyone with an allergy.
- **Untracked allergens:** the dataset declares seven: peanut, tree nut, dairy, gluten, egg, soy and shellfish. If a user names another, such as kiwi, sesame or mustard, all ordering is blocked. Only the logged-in user can override this, after a warning, and the receipt then says that allergen was not checked.
- **Fish (an assumption):** the dataset never declares fish, and even "Fish Fry" lists no allergens. We assume a dish marked `veg` contains no fish, so a user with a fish allergy can order only those. Egg and non-veg dishes are blocked, because their fish content is unknown. This trusts the restaurant's veg label and cannot rule out shared kitchens.
- **Allergy phrases:** "peanut allergy", "no peanuts" and "lactose intolerance" become standard names. Any word left over is kept as unknown, so it blocks.
- **Chat limits:** a diet given in chat can only make the profile stricter. Diet and allergens given in chat last until an order is placed or the logged-in user resets them. Emptying the cart clears only budget and time.
- **Injected text:** restaurant descriptions are never returned. Names are cut to one line of 80 characters. Even if a model obeys injected text, the core still checks what it asks for.

### What each token can do

| Action | `web` (logged in) | `mcp` (assistant or eval) |
|---|---|---|
| Search, cart, preview, place, track, cancel | Yes | Yes |
| Change the profile | Yes | No |
| Approve an expensive order | Yes | No |
| Override an untracked allergen, or reset chat limits | Yes | No |

## MCP server

- Each of the eight tools calls one function in the commerce core. No rule lives in the MCP layer, so REST and MCP cannot disagree.
- The bearer token is checked on every request, and the user id comes only from it. No tool accepts a user id.
- Errors are a stable code and a short message, such as `DISH_NOT_ALLOWED: Butter Chicken does not fit a veg diet.`
- It is stateless: a restart of the free server does not break a connected assistant.
- `veg` filters one search. `diet` is what the user says they eat, so it is saved and enforced.

## Search

Words are matched against dish names and cuisines first. A restaurant's name counts only when the whole search is that name, because names say little about the food: "Biryani Express 31" sells desserts. When no dish matches every word, or matches were hidden for safety, the result says so.

## Trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| Order status is calculated from `placed_at` | No background worker to keep alive on a free host | Every order follows the same timing |
| Each user's requests run one at a time | Simple, with no race conditions | Two tabs of one user wait for each other |
| Search reads all of a city's dishes and filters in Python | The same safety function everywhere | Fine for about 500 dishes per city, not for 500,000 |
| Tables are made by `create_all`, not migrations | One less tool | A changed column needs a manual step |
| Password hashing uses OWASP's minimum argon2id settings, two at a time | Logins stay quick, and a rush cannot use up the free server's memory | Cheaper to crack than the library's default if the database leaked |
| Opening hours are not enforced by default, only `is_open` | Orders and tests work at any hour, as the dataset's rule asks | A 3 am order to a 10:00 to 23:00 restaurant is accepted |
| Rate limits are kept in memory | No extra service | They reset on restart and only suit one server |
| Rate limits use the email or a server-wide count, not IP addresses | Fake `X-Forwarded-For` headers do nothing | Someone can use up a shared limit, or block one email's logins, for a minute at a time |
| Untracked allergens block everything | Never guesses about safety | An assistant that passes a word we don't know, such as "onion", also blocks ordering until the user acts |

## Decision log

| Date | Decision |
|---|---|
| 21 Dec 2026 | Approvals are tied to one confirmation instead of a cart version |
| 21 Dec 2026 | Diet and allergens given in chat survive an emptied cart. Before, removing the only dish also removed "no peanuts" |
| 21 Dec 2026 | Untracked allergens block ordering, with an override for the logged-in user only. Before, they only added a note to the receipt |
| 21 Dec 2026 | A diet given in chat is saved and enforced, like allergies |
| 21 Dec 2026 | Rate limits stopped using IP addresses. A test with a new fake address on each request got 30 out of 30 logins past a limit of 20 |
| 21 Dec 2026 | The official dataset replaced the synthetic one, with its ids unchanged |
| 21 Dec 2026 | Fish, sesame and mustard moved from tracked to untracked, because the official data never declares them |
| 21 Dec 2026 | A fish allergy allows dishes marked veg instead of blocking every order. Sesame and mustard still block, because a veg dish can contain them |
