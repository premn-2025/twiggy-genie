# Architecture

**One rule shapes everything: the model proposes, code decides.** Every search, cart change and order goes through one commerce core that enforces the safety rules. An assistant can ask for anything, but it cannot get past the core.

## Diagram

```mermaid
flowchart LR
    REST[REST API<br/>api/routes.py] --> Core
    MCP[MCP server<br/>api/mcp_server.py] --> Core
    Web[Web app<br/>web/] --> REST
    Web --> Genie[Genie agent<br/>agent/] --> MCP
    Genie -- limits and the second yes --> Core
    Genie --> Models[Groq large, Groq small, Gemini]
    Other[Claude, Cursor, other assistants] --> MCP
    Core[Commerce core<br/>api/commerce.py] --> Safety[Safety rules<br/>api/safety.py]
    Core --> DB[(Postgres)]
```

## Data model

Money is stored in whole paise. Every query for user data filters on the user id taken from the token, never from an argument.

| Table | Purpose |
|---|---|
| `users`, `addresses` | Profile: diet, allergens, budget, and the delivery address with its coordinates |
| `api_tokens` | SHA-256 hash of each token, and its kind: `web` or `mcp` |
| `restaurants`, `dishes` | The catalogue |
| `carts`, `cart_items` | One cart per user, from one restaurant. `version` goes up on every change |
| `ordering_contexts` | Limits given in chat, on top of the profile |
| `confirmations` | One row per preview: what was shown, and the versions it was based on |
| `approvals` | The user's extra yes for one exact preview |
| `orders`, `order_items` | Placed orders, with names and prices copied |
| `chat_sessions` | One Genie chat per user, and what it is waiting for: a yes, a second yes or an answer |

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

## Genie

| File | Job |
|---|---|
| `agent/decide.py` | Decisions made without a model: is this a clear yes, "make it two", too vague, and which limits are in the message |
| `agent/llm.py` | Streams one answer. Tries `gpt-oss-120b` on Groq, then `gpt-oss-20b` on Groq, then Gemini, moving on when one fails or is out of quota |
| `agent/genie.py` | Runs one chat turn |
| `agent/routes.py` | `/api/chat`: sends each step to the browser as it happens |
| `agent/voice.py` | `/api/voice`: turns a recording into text with Whisper, and returns only the words |

One turn, in order:

1. If a preview is waiting and the message is a clear yes, code places the order. No model is involved. "Yes, but make it two" is not a clear yes.
2. Any other message cancels the waiting preview.
3. Code reads the diet, allergies, budget and time in the message and saves them, before the model runs. A model that forgets "no peanuts" changes nothing.
4. "Make it two" is done by code. A message with nothing to go on, such as "I'm hungry", gets one question.
5. "Show me some biryani" means the user wants to choose, so for that message the model does not get `add_to_cart`.
6. Otherwise the model searches and fills the cart through `/mcp`, like any other assistant, with at most six tool calls.
7. If the cart changed, code runs `preview_order` and shows the card.
8. If the model says it changed the cart but no tool did, code replaces its words.

The Add button on a dish card and the Review order button also go through `/api/chat`, but need no model. They run the same tools, checks and confirmation.

**The model is never given `preview_order` or `place_order`, and never sees a confirmation id.** An order above the budget or ₹2,000 needs a second yes to the amount, which code asks for.

**When does it ask, and when does it act?** It acts when a search finds a dish that fits, because the card is shown before anything is bought. It asks when the answer changes the order: nothing to go on, or no dish matching every word. It never asks twice in a row.

## Web app

- `web/app/api/[...path]/route.ts` passes every call to the Python API. It keeps the login token in an `httpOnly` cookie, so page scripts cannot read it, and `SameSite=Lax` stops other sites from using it to post.
- `web/lib/store.tsx` holds the shared state (chat, cart, limits, orders) and applies events as they stream in. `lib/api.ts` has the types and the stream reader.
- `web/app/(app)/` has the pages behind login: Discover, chat, orders, preferences and settings. `components/AppShell.tsx` is the frame around them.
- `web/components/` has one file for each part of the screen, such as `DishCard`, `SafetyReceipt`, `OrderReview`, `CartPanel` and `OrderTracker`. The styles are plain CSS in `web/app/styles/`.
- Dish cards are drawn from the search tool's own result (the `results` event), never from the model's words.
- The green labels under a reply are the limits its tools really applied. `applied_limits` in `api/commerce.py` builds them from the same `get_limits` the safety rules use, and marks the ones said in this chat.
- When nothing fits the budget or time, the search returns the smallest change that would work. The limit is raised only if the user presses that option. Diet and allergies are never relaxed.
- Every line of the safety receipt, with its tick or warning, is worked out by `receipt_checks` in `api/commerce.py`. The page only displays it.
- A cart is replaced by a dish from another restaurant only after the user says so: in a dialog for the Add button, or with a yes in chat. The model cannot do it, because code drops `replace_cart` from its calls.
- Order status is pushed. While an order is on its way, `lib/store.tsx` holds one `EventSource` open to `/api/orders/events`, and every tracker on the page updates from it. The server ends each stream after 50 seconds, because the web app's host cuts any request at 60. The browser then reconnects by itself, and the first message of a stream repeats every status, so none is missed.
- `/approve/[id]` is where an outside assistant sends the user for the extra approval.
- The API sends times in IST with their offset, and the pages always show IST, wherever the browser is.

## Search

Words are matched against dish names and cuisines first. A restaurant's name counts only when the whole search is that name, because names say little about the food: "Biryani Express 31" sells desserts. When no dish matches every word, or matches were hidden for safety, the result says so.

## Security

| Risk | What stops it |
|---|---|
| Reading or changing someone else's data | Every query filters on the user id from the token. `tests/test_security.py` tries carts, orders, approvals, profiles, limits, chats and tables as another user |
| Injected scripts | `web/proxy.ts` sends a Content-Security-Policy with a new nonce for each page view. Only scripts with it run, and pages can only talk to our own site. The login token is in an `httpOnly` cookie |
| Our pages inside another site | `frame-ancestors 'none'` and `X-Frame-Options: DENY` |
| Device access | `Permissions-Policy` allows the microphone on our own pages, and nothing else |
| Oversized requests | `api/guard.py` counts the bytes and refuses anything over 64 KB. Recordings may be 2 MB, but only after the login is checked |
| Password guessing | 10 tries a minute for each email, argon2id hashes, and the same time for unknown emails |
| Secrets in answers or logs | Keys are only in environment variables. Errors never repeat what was sent, and the log has no query values or model text |

What it does not cover:

- Styles may be inline (`'unsafe-inline'`), because React sets style attributes. That could change how a page looks, but not run code.
- Sign-up says when an email already has an account. Hiding that needs email verification, which we do not have.
- Rate limits are per server and reset when it restarts.
- Anyone with a Safe Table link can join that table until it is full or closes.

## Delivery address and past orders

- `api/areas.py` lists 12 areas for each city, with coordinates. `find_place` in `api/auth.py` turns a profile into a point: the area's, or the city centre. The delivery time is the longest cooking time plus the distance at 20 km/h.
- A changed address makes an open preview invalid, because its delivery time may be wrong.
- The street address is never given to a model or to an outside assistant.
- `usual` in `api/commerce.py` counts the user's own past orders, without cancelled ones and Safe Table ones, and runs `check_dish`, the budget, the time limit and the opening status on each. In chat, code recognises "my usual" and answers without a model. It suggests, and a yes only adds the dish: the order still needs its own confirmation.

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
| Genie calls `/mcp` over HTTP on its own server | The same path and checks as every other assistant | A few milliseconds per tool call |
| Code reads limits from the message with patterns | Safety does not depend on a model | An unusual phrase can be missed. The profile's allergies still apply |
| Untracked allergens block everything | Never guesses about safety | An assistant that passes a word we don't know, such as "onion", also blocks ordering until the user acts |

## Safe Table

A group order lives in `api/table.py`, with its routes in `api/table_routes.py`. It has its own tables (`group_tables`, `group_members`, `group_items`), so the solo cart and the MCP tools did not change. No model is involved.

- **Who is asking:** the host uses their login. A guest gets a random token when they join, which opens only that table. The web app keeps it in an httpOnly cookie limited to that table's path.
- **Checks:** `check_dish` in `api/safety.py`, the same function as for solo orders, runs with the limits of the person who eats the dish. An allergy we have no data on is refused at the door, because nobody at a table can accept that risk for someone else.
- **Privacy:** other members see "fits" or "needs a change", and the share in rupees. They never see the reason. If no restaurant fits, the message gives only a number of people and the kind of limit.
- **Sharing:** people add and remove only themselves. So nobody can put a cost on someone else.
- **Bill:** `split` divides whole paise and gives any left over to the first people who joined, so the shares always add up to the total.
- **Ordering:** only the host can preview and place. It uses the same `confirmations`, `approvals` and `orders` as a solo order. Every change by anyone raises the table's `version`, and the order is refused if the version, a price or a check differs from the preview.
- **Updates:** each page asks for news every 4 seconds while it is visible. That is simpler than WebSockets, and enough for six people.
- **Clean-up:** a table closes after 2 hours, and its rows are deleted a day later, the next time someone starts a table.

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
| 21 Dec 2026 | Genie's model does not get `preview_order` either. Code previews after every cart change, so the card cannot be forgotten |
| 21 Dec 2026 | When search hides dishes, it names a dish and the reason. Before, a model told a user with a shellfish allergy that prawn dishes "aren't available" |
| 21 Dec 2026 | "Show me" requests do not get the cart tool, and a claimed cart change that did not happen is replaced. In browser tests the model did both things wrong, and prompt wording alone did not stop it |
| 21 Dec 2026 | `gpt-oss-20b` on Groq is tried before Gemini, because each Groq model has its own free limit |
| 21 Dec 2026 | A search for a cuisine that does not exist names the real ones. The small model searched for "Indian" cuisine, found nothing, and told the user there was no chicken biryani |
| 21 Dec 2026 | When a user asks for the closest match, Genie searches again without words. In the first eval run it kept refusing to pick a snack when no dessert fitted the budget |
| 21 Dec 2026 | The server sends each receipt line. Before, the page wrote them, and told users who had accepted the fish risk that only veg dishes were allowed |
| 21 Dec 2026 | Code reads limits in Hinglish, not only the model. A probe showed the old rules missed "dairy mat dena" and "kiwi se allergy", and read "koi allergy nahi hai" (no allergies) as an allergy |
| 21 Dec 2026 | "Haan, do kar do" means "yes, make it two", so it previews again and never places the order |
| 21 Dec 2026 | A message that came from the microphone cannot confirm an order. `voice: true` goes with it, and `decide_turn` in `agent/genie.py` answers a spoken yes with "tap the button" and keeps the preview |
| 21 Dec 2026 | If the model's quota runs out after it changed the cart, the preview is still shown. In a browser test the cart had changed but the user only saw "busy" |
| 21 Dec 2026 | Safe Table guests join a shared dish themselves. If one person could add others, they could also raise what the others pay |
| 21 Dec 2026 | Weather only chooses search words. The normal search still picks the dishes, so a suggestion can never include a blocked one |
| 21 Dec 2026 | Voice uses MediaRecorder and Whisper on our server instead of the browser's speech recognition, which stops at pauses and is missing or blocked in Firefox and Brave |
| 21 Dec 2026 | The browser does not upload a silent recording, and the server drops segments Whisper marks as not speech. In a test Whisper turned silence into a Hindi word |
| 21 Dec 2026 | For Hinglish, Whisper is told the language is English and given an example in Roman letters. With the language set to Hindi it wrote Hindi script every time |
| 21 Dec 2026 | Password rules are checked by `check_password` in `api/auth.py`, at sign-up and at a change, but not at login, so older accounts still work. Common passwords come from the UK NCSC's public list, in `api/common_passwords.txt` |
| 21 Dec 2026 | Changing the password logs out every other token of that account, assistants included. The shared test logins refuse the change, or one visitor could lock out the rest |
| 21 Dec 2026 | Pages are rendered for each view instead of in advance, because a page built in advance cannot carry a fresh CSP nonce |
| 21 Dec 2026 | People pick an area from a list instead of us looking up their address, so nobody's address goes to a map service. The cost is a less exact delivery time |
| 21 Dec 2026 | Order status is pushed over server-sent events instead of asked for every 5 seconds. It needs one connection for all orders, and the browser reconnects by itself |
| 21 Dec 2026 | Weather uses the centre of the user's city, not their area, so no address reaches the weather service. `/ready` gives the reason when the last weather call failed |
| 21 Dec 2026 | Replies are read aloud by the browser's own speech synthesis, only with voices stored on the device. Chrome's "Google" voices are skipped, because they send the text to Google. Reading starts after the whole reply has arrived, because the server can still correct it before then |
| 21 Dec 2026 | The "why this" line is written in the browser by `whyThis` in `web/lib/words.ts`, from values the search already returns, so the MCP results did not change |
| 24 Dec 2026 | Only a first-person diet statement, recognised by `read_limits` in English, Hinglish or Hindi script, saves a diet. When the model sends a veg or jain `diet` without one, `diet_as_wish` turns it into a filter for that search only. In the eval the model sent `diet=veg` for "a veg biryani today", which then blocked chicken. The MCP tools and the stricter-only rule did not change. "I'm vegan" saves veg plus no dairy, and "I don't eat eggs" saves no egg, not a diet |
