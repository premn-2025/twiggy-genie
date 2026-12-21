# Architecture

**One rule shapes everything: the model proposes, code decides.** Every search, cart change and order goes through one commerce core that enforces the safety rules. An assistant can ask for anything, but it cannot get past the core.

## Diagram

Dashed parts are planned and not built yet.

```mermaid
flowchart LR
    REST[REST API<br/>api/routes.py] --> Core
    MCP[MCP server<br/>/mcp] -.-> Core
    Web[Web app] -.-> REST
    Web -.-> Genie[Genie agent] -.-> MCP
    Other[Claude, Cursor, other assistants] -.-> MCP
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
- **Untracked allergens:** the data covers ten allergens. If a user names another, such as kiwi, all ordering is blocked. Only the logged-in user can override this, after a warning, and the receipt then says that allergen was not checked.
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

## Trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| Order status is calculated from `placed_at` | No background worker to keep alive on a free host | Every order follows the same timing |
| Each user's requests run one at a time | Simple, with no race conditions | Two tabs of one user wait for each other |
| Search reads all of a city's dishes and filters in Python | The same safety function everywhere | Fine for about 500 dishes per city, not for 500,000 |
| Tables are made by `create_all`, not migrations | One less tool | A changed column needs a manual step |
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
