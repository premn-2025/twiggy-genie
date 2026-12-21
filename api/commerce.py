"""The commerce core: every search, cart and order goes through these functions.

REST and MCP are thin wrappers around this file. user_id always comes from the token.
Each function first locks the user's row, so two requests for the same user run one after the other.
"""
import os
import re
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select, update

from api import clock, safety
from api.auth import find_place
from api.errors import ServiceError
from api.models import (Address, Approval, Cart, CartItem, Confirmation, Dish, GroupTable, Order, OrderingContext, OrderItem,
                        Restaurant, User)
from api.safety import check_dish, clean
from api.schemas import (Alternative, AppliedLimit, CartLine, CartOut, ChatLimits, DishOut, MenuOut, OrderOut, PreviewOut, Profile, Receipt, ReceiptCheck,
                         RestaurantOut, SearchOut)
from api.vocab import ALLERGENS, SEARCH_WORDS, normalise_allergens

WEB_URL = os.environ.get("WEB_URL", "http://localhost:3000")
CONFIRMATION_MINUTES = 10
MAX_QUANTITY = 20
# Simulator: seconds after placing the order when each status starts (a fast demo clock).
LIFECYCLE = [("PLACED", 0), ("ACCEPTED", 30), ("PREPARING", 60), ("OUT_FOR_DELIVERY", 180), ("DELIVERED", 300)]
FILLER = {"kuch", "a", "an", "and", "the", "some", "something", "food", "dish", "dishes", "me", "for", "with", "order", "want", "restaurant",
          "i", "get", "please", "light", "breakfast", "lunch", "dinner", "meal", "snack"}


# --- helpers ---

def lock_user(db, user_id: int) -> User:
    return db.scalar(select(User).where(User.id == user_id).with_for_update(key_share=True)
                     .execution_options(populate_existing=True))


def get_address(db, user_id: int) -> Address:
    return db.scalar(select(Address).where(Address.user_id == user_id).order_by(Address.id))


def get_cart(db, user_id: int) -> Cart:
    return db.scalar(select(Cart).where(Cart.user_id == user_id).execution_options(populate_existing=True))


def clear_preferences(context: OrderingContext):
    """Forget the chat's budget and time limit. Diet and allergies stay."""
    if context.max_total is not None or context.max_eta_min is not None:
        context.max_total = context.max_eta_min = None
        context.version += 1


def clear_all_limits(user: User, context: OrderingContext):
    """Forget every chat limit. Only for a placed order, or a reset by the logged-in user."""
    context.diet, context.excluded_allergens = None, []
    context.max_total = context.max_eta_min = None
    context.version += 1
    # A warning accepted for a chat allergy ends with the chat limits. Ones in the profile stay.
    user.accepted_untracked = [a for a in user.accepted_untracked if a in user.allergens]


def get_context(db, user_id: int, cart: Cart) -> OrderingContext:
    """The chat limits. Budget and time are dropped after 30 idle minutes, but only if the cart is empty."""
    context = db.get(OrderingContext, user_id, populate_existing=True)
    if cart.restaurant_id is None and clock.now() - context.updated_at > timedelta(minutes=30):
        clear_preferences(context)
    context.updated_at = clock.now()
    return context


def get_limits(user: User, context: OrderingContext) -> safety.Limits:
    return safety.Limits(
        diets=[user.diet] + ([context.diet] if context.diet else []),
        allergens=set(user.allergens) | set(context.excluded_allergens),
        accepted_untracked=set(user.accepted_untracked),
        max_total=user.budget if context.max_total is None else min(user.budget, context.max_total),
        max_eta_min=context.max_eta_min,
    )


def load(db, user_id: int):
    """Lock the user and load everything the rules need."""
    user = lock_user(db, user_id)
    cart = get_cart(db, user_id)
    context = get_context(db, user_id, cart)
    return user, get_address(db, user_id), cart, context


def find_restaurant(db, restaurant_id: str, address: Address) -> Restaurant:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise ServiceError("NOT_FOUND", "No restaurant with that id.", 404)
    if restaurant.city != address.city:
        raise ServiceError("OUT_OF_AREA", f"That restaurant does not deliver to {address.city}.")
    return restaurant


def require_open(restaurant: Restaurant):
    if not safety.is_open(restaurant, clock.now()):
        raise ServiceError("RESTAURANT_CLOSED", f"{clean(restaurant.name)} is closed right now.")


def untracked_warning(words: list[str]) -> str:
    return (f"We have no allergen data on {', '.join(words)}, so we cannot tell which dishes are safe. Ordering is blocked. "
            "Only the user can override this, by logging in to the Twiggy website.")


def require_tracked_allergens(limits: safety.Limits):
    words = safety.blocking_allergens(limits)
    if words:
        raise ServiceError("UNTRACKED_ALLERGEN", untracked_warning(words), 403)


def dish_out(dish: Dish, restaurant: Restaurant, address: Address) -> DishOut:
    return DishOut(dish_id=dish.id, name=clean(dish.name), price=dish.price / 100, food_type=dish.food_type,
                   jain_ok=dish.jain_ok, allergens=dish.allergens, allergens_known=dish.allergens_known, spice=dish.spice,
                   rating=dish.rating, eta_min=safety.eta_minutes(dish.prep_min, restaurant, address))


def cart_rows(db, cart: Cart):
    """[(CartItem, Dish), ...] in the order they were added."""
    return db.execute(select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id).where(CartItem.cart_id == cart.id)
                      .order_by(CartItem.id).execution_options(populate_existing=True)).all()


def cart_out(db, cart: Cart, address: Address, limits: safety.Limits) -> CartOut:
    rows = cart_rows(db, cart)
    if not rows:
        return CartOut(budget=limits.max_total / 100)
    restaurant = db.get(Restaurant, cart.restaurant_id)
    subtotal = sum(dish.price * item.quantity for item, dish in rows)
    total = subtotal + restaurant.delivery_fee
    return CartOut(
        restaurant_id=restaurant.id, restaurant=clean(restaurant.name),
        items=[CartLine(dish_id=d.id, name=clean(d.name), price=d.price / 100, quantity=i.quantity) for i, d in rows],
        subtotal=subtotal / 100, delivery_fee=restaurant.delivery_fee / 100, total=total / 100,
        eta_min=safety.eta_minutes(max(d.prep_min for _, d in rows), restaurant, address),
        budget=limits.max_total / 100, over_budget=total > limits.max_total,
    )


# --- profile and chat limits ---

def get_profile(db, user_id: int) -> Profile:
    user, address = db.get(User, user_id), get_address(db, user_id)
    return Profile(diet=user.diet, allergens=user.allergens, city=address.city, area=address.area, address=address.line or "", budget=user.budget / 100)


def update_profile(db, user_id: int, data: Profile) -> Profile:
    user, address = lock_user(db, user_id), get_address(db, user_id)
    user.diet, user.allergens, user.budget = data.diet, normalise_allergens(data.allergens), round(data.budget * 100)
    user.accepted_untracked = [a for a in user.accepted_untracked if a in user.allergens]
    for column, value in find_place(db, data).items():
        setattr(address, column, value)
    user.profile_version += 1  # makes any open preview invalid
    db.commit()
    return get_profile(db, user_id)


def accept_untracked(db, user_id: int, words: list[str]):
    """The user read the warning and wants to order anyway. Needs a web login; no tool can reach it."""
    user, _, _, context = load(db, user_id)
    blocked = safety.undecided_allergens(get_limits(user, context))
    words = normalise_allergens(words)
    if not words or not set(words) <= set(blocked):
        raise ServiceError("NOTHING_TO_ACCEPT", f"Allergens waiting for a decision: {', '.join(blocked) or 'none'}.", 422)
    user.accepted_untracked = sorted({*user.accepted_untracked, *words})
    user.profile_version += 1
    db.commit()


def reset_limits(db, user_id: int):
    """The logged-in user clears everything said in chat, allergies included. The profile is untouched."""
    user, _, _, context = load(db, user_id)
    clear_all_limits(user, context)
    db.commit()


def set_preferences(db, user_id: int, max_total: float | None, max_eta_min: int | None):
    """For Genie's own code, never a tool: a limit the user typed, which may be higher than before. None leaves one as it is."""
    _, _, _, context = load(db, user_id)
    if max_total is not None:
        context.max_total = round(max_total * 100)
    if max_eta_min is not None:
        context.max_eta_min = max_eta_min
    context.version += 1
    db.commit()


def tighten(context: OrderingContext, diet: str | None, allergens: list[str]):
    """Save a diet or allergies said in chat. They can only get stricter."""
    diet = safety.stricter_diet(context.diet, diet)
    allergens = sorted(set(context.excluded_allergens) | set(normalise_allergens(allergens)))
    if (diet, allergens) != (context.diet, context.excluded_allergens):
        context.diet, context.excluded_allergens = diet, allergens
        context.version += 1


def note_limits(db, user_id: int, diet: str | None, allergens: list[str], max_total: float | None, max_eta_min: int | None):
    """Save the limits Genie's code read in a message, before the model sees it."""
    _, _, _, context = load(db, user_id)
    tighten(context, diet, allergens)
    db.commit()
    if max_total is not None or max_eta_min is not None:
        set_preferences(db, user_id, max_total, max_eta_min)


def view_limits(db, user_id: int) -> ChatLimits:
    user, _, _, context = load(db, user_id)
    db.commit()
    return ChatLimits(blocking=safety.blocking_allergens(get_limits(user, context)), diet=context.diet, allergens=context.excluded_allergens, max_eta_min=context.max_eta_min,
                      max_total=None if context.max_total is None else context.max_total / 100)


def applied_limits(db, user_id: int) -> list[AppliedLimit]:
    """Every limit the safety rules use for this user right now, and whether it came from the profile or from the chat."""
    user, _, _, context = load(db, user_id)
    limits = get_limits(user, context)
    diet = max(limits.diets, key=safety.STRICTNESS.index)
    result = [] if diet == "nonveg" else [AppliedLimit(label=f"{diet.capitalize()} only", from_chat=diet != user.diet)]
    result += [AppliedLimit(label=f"No declared {a.replace('_', ' ')}", from_chat=a not in user.allergens) for a in sorted(limits.allergens)]
    result.append(AppliedLimit(label=f"Up to ₹{limits.max_total / 100:,.10g}", from_chat=limits.max_total < user.budget))
    if limits.max_eta_min is not None:
        result.append(AppliedLimit(label=f"Within {limits.max_eta_min} min", from_chat=True))
    db.commit()
    return result


# --- search and menu ---

def split_words(text: str) -> list[str]:
    """Lower-case words with a plural "s" removed, so "biryanis" finds "Biryani"."""
    return [w[:-1] if w.endswith("s") and len(w) > 3 else w for w in re.findall(r"\w+", text.lower())]


def match_score(words: list[str], dish: Dish, restaurant: Restaurant) -> int:
    """How well a dish fits the search words. 2 points for each word in the dish name or cuisine.

    Restaurant names say little about the food ("Biryani Express 31" sells desserts), so they count only when
    the whole search is a restaurant's name, and then for less than a full dish match.
    """
    dish_words = split_words(f"{dish.name} {dish.cuisine}")
    score = 2 * sum(w in dish_words for w in words)
    if len(words) > 1 and set(words) <= set(split_words(restaurant.name)):
        score = max(score, 2 * len(words) - 1)
    return score


def why_it_fits(dish: DishOut, limits: safety.Limits, price_limit: float, eta_limit: int | None, spicy: bool) -> list[str]:
    """The checks a found dish passed, in words. Built from the same numbers the filters used."""
    reasons = [f"Fits a {diet} diet" for diet in dict.fromkeys(limits.diets) if diet != "nonveg"]
    checked = sorted(limits.allergens & ALLERGENS)
    if checked:
        reasons.append(f"No declared {', '.join(checked).replace('_', ' ')}")
    if dish.price <= price_limit:
        reasons.append(f"Within ₹{price_limit:,.0f}")
    if eta_limit is not None:
        reasons.append(f"Arrives within {eta_limit} min")
    if spicy:
        reasons.append(f"Spice {dish.spice} of {safety.MAX_SPICE}")
    return reasons


def search_restaurants(db, user_id: int, query: str = "", cuisine: str | None = None, veg: bool = False,
                       max_price: float | None = None, min_rating: float | None = None, max_eta_min: int | None = None,
                       exclude_allergens: list[str] | None = None, min_spice: int = 0,
                       max_spice: int = safety.MAX_SPICE,
                       diet: str | None = None) -> SearchOut:
    """veg=True filters this search only. diet is what the user eats: it is saved, and can only get stricter."""
    user, address, cart, context = load(db, user_id)

    # Save the diet, allergies and time limit, so later add, preview and place calls enforce them too.
    tighten(context, diet, exclude_allergens or [])
    eta_limit = context.max_eta_min
    if max_eta_min is not None:
        # With an empty cart a new search may restate the time limit. After that it can only get stricter.
        eta_limit = max_eta_min if cart.restaurant_id is None or eta_limit is None else min(eta_limit, max_eta_min)
    if eta_limit != context.max_eta_min:
        context.max_eta_min = eta_limit
        context.version += 1
    limits = get_limits(user, context)
    db.commit()

    words = [SEARCH_WORDS.get(w, w) for w in split_words(query) if w not in FILLER]
    # Some words are filters, not names. Like veg=True, they apply to this search only.
    if "spicy" in words:
        min_spice = max(min_spice, safety.SPICY)
    veg = veg or "veg" in words or "vegetarian" in words
    jain = "jain" in words
    words = [w for w in words if w not in ("spicy", "veg", "vegetarian", "jain")]

    matches = {}  # restaurant id -> (restaurant, [(words matched, DishOut)])
    rows = db.execute(select(Dish, Restaurant).join(Restaurant, Restaurant.id == Dish.restaurant_id)
                      .where(Restaurant.city == address.city))
    hidden = []  # dishes that fit the words but not the user's diet or allergies, each with the reason
    dearer, slower = [], []  # dishes that fail only the price limit, or only the time limit
    cuisines = set()  # every cuisine in this city
    for dish, restaurant in rows:
        cuisines.add(dish.cuisine)
        score = match_score(words, dish, restaurant)
        if words and score == 0:
            continue
        blocked = check_dish(dish, limits)
        if blocked:
            hidden.append(f"{clean(dish.name)} {blocked}")
            continue
        if veg and dish.food_type != "veg" or jain and not dish.jain_ok:
            continue
        if not min_spice <= dish.spice <= max_spice:
            continue
        if cuisine and cuisine.lower() not in [c.lower() for c in restaurant.cuisines + [dish.cuisine]]:
            continue
        if min_rating is not None and restaurant.rating < min_rating:
            continue
        out = dish_out(dish, restaurant, address)
        price_limit = limits.max_total / 100 if max_price is None else min(max_price, limits.max_total / 100)
        too_dear = max_price is not None and out.price > max_price
        too_slow = eta_limit is not None and out.eta_min > eta_limit
        if too_dear or too_slow:
            # An alternative breaks one limit only, so a slower dish must still be within the budget.
            if too_dear != too_slow and (too_dear or out.price <= price_limit) and safety.is_open(restaurant, clock.now()):
                (dearer if too_dear else slower).append((-score, out.price if too_dear else out.eta_min, out.dish_id, out, restaurant))
            continue
        out.why = why_it_fits(out, limits, price_limit, eta_limit, min_spice >= safety.SPICY)
        matches.setdefault(restaurant.id, (restaurant, []))[1].append((score, out))

    found = []
    for restaurant, dishes in matches.values():
        dishes.sort(key=lambda pair: (-pair[0], -pair[1].rating, pair[1].dish_id))
        found.append((dishes[0][0], RestaurantOut(
            restaurant_id=restaurant.id, name=clean(restaurant.name), cuisines=restaurant.cuisines, rating=restaurant.rating,
            open_now=safety.is_open(restaurant, clock.now()), delivery_fee=restaurant.delivery_fee / 100,
            dishes=[d for _, d in dishes[:3]])))
    # Open first, then best word match, then rating.
    found.sort(key=lambda pair: (not pair[1].open_now, -pair[0], -pair[1].rating, pair[1].restaurant_id))
    message, alternatives = "", []
    if words and found and max(score for score, _ in found) < 2 * len(words) - 1:
        message = "No dish matches every word. These are the closest: ask the user before choosing one."
    if not found:
        message = "Nothing matches all of these limits. Diet and allergy limits cannot be relaxed."
        # The smallest change that would find something, so the user can choose.
        if dearer:
            _, price, _, dish, place = min(dearer, key=lambda row: row[:3])
            dish.why = why_it_fits(dish, limits, max_price, eta_limit, min_spice >= safety.SPICY)
            message += f" At Rs {price:g} there is {dish.name} from {clean(place.name)}."
            alternatives.append(Alternative(kind="budget", current=max_price, needed=price, extra=price - max_price, dish=dish, restaurant_id=place.id, restaurant=clean(place.name)))
        if slower:
            _, minutes, _, dish, place = min(slower, key=lambda row: row[:3])
            dish.why = why_it_fits(dish, limits, max_price or limits.max_total / 100, None, min_spice >= safety.SPICY)
            message += f" In {minutes} minutes there is {dish.name} from {clean(place.name)}."
            alternatives.append(Alternative(kind="time", current=eta_limit, needed=minutes, extra=minutes - eta_limit, dish=dish, restaurant_id=place.id, restaurant=clean(place.name)))
    if not found and cuisine and cuisine.lower() not in {c.lower() for c in cuisines}:
        # Small models invent cuisines such as "Indian", and then say the dish does not exist.
        message = f"No restaurant here has the cuisine '{clean(cuisine)}'. Search again without a cuisine, or use one of: {', '.join(sorted(cuisines))}."
    if hidden and words:
        for_diet = [reason.endswith(" diet") for reason in hidden]
        cause = "diet" if all(for_diet) else "diet and allergies" if any(for_diet) else "allergies"
        message = f"{len(hidden)} matching dishes were hidden because of the user's {cause}. For example, {hidden[0]}. {message}".strip()
    untracked = safety.blocking_allergens(limits)
    if untracked:
        message = untracked_warning(untracked)
        alternatives = []
    return SearchOut(restaurants=[r for _, r in found[:5]], message=message, alternatives=alternatives,
                     hidden_count=len(hidden) if words else 0, hidden_example=hidden[0] if hidden and words else "")


def usual(db, user_id: int) -> SearchOut:
    """Up to 3 dishes the user ordered before, most often first. Each must pass every check again today.

    Cancelled orders do not count, and neither do Safe Table orders, because other people chose those dishes.
    """
    user, address, _, context = load(db, user_id)
    limits = get_limits(user, context)
    db.commit()
    if words := safety.blocking_allergens(limits):
        return SearchOut(restaurants=[], message=untracked_warning(words))
    shared = select(GroupTable.order_id).where(GroupTable.order_id.is_not(None))
    times = func.count(OrderItem.order_id.distinct())
    rows = db.execute(select(Dish, Restaurant, times).join(OrderItem, OrderItem.dish_id == Dish.id).join(Order, Order.id == OrderItem.order_id)
                      .join(Restaurant, Restaurant.id == Dish.restaurant_id)
                      .where(Order.user_id == user_id, Order.cancelled_at.is_(None), Order.id.not_in(shared), Restaurant.city == address.city)
                      .group_by(Dish.id, Restaurant.id).order_by(times.desc(), func.max(Order.id).desc())).all()
    found, problems = [], []
    for dish, restaurant, count in rows:
        out = dish_out(dish, restaurant, address)
        problem = check_dish(dish, limits)
        if problem is None and not safety.is_open(restaurant, clock.now()):
            problem = f"is from {clean(restaurant.name)}, which is closed right now"
        if problem is None and dish.price + restaurant.delivery_fee > limits.max_total:
            problem = f"costs more than your ₹{limits.max_total / 100:,.10g} limit"
        if problem is None and limits.max_eta_min is not None and out.eta_min > limits.max_eta_min:
            problem = f"takes {out.eta_min} minutes, over your limit of {limits.max_eta_min}"
        if problem:
            problems.append(f"{out.name} {problem}.")
            continue
        out.why = [f"Ordered {count} times" if count > 1 else "Ordered once before",
                   *why_it_fits(out, limits, limits.max_total / 100, limits.max_eta_min, spicy=False)]
        found.append(RestaurantOut(restaurant_id=restaurant.id, name=clean(restaurant.name), cuisines=restaurant.cuisines, rating=restaurant.rating,
                                   open_now=True, delivery_fee=restaurant.delivery_fee / 100, dishes=[out]))
    message = ""
    if not found:
        message = f"Nothing you ordered before fits right now. {problems[0]}" if problems else "You haven't ordered anything here yet, so I don't know your usual."
    return SearchOut(restaurants=found[:3], message=message)


def get_menu(db, user_id: int, restaurant_id: str, max_price: float | None = None, max_spice: int = safety.MAX_SPICE) -> MenuOut:
    user, address, _, context = load(db, user_id)
    limits = get_limits(user, context)
    db.commit()
    restaurant = db.get(Restaurant, restaurant_id)  # any city: looking is harmless, only ordering is checked
    if restaurant is None:
        raise ServiceError("NOT_FOUND", "No restaurant with that id.", 404)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.id)).all()
    allowed = [d for d in dishes if check_dish(d, limits) is None]
    shown = [d for d in allowed if d.spice <= max_spice and (max_price is None or d.price <= max_price * 100)]
    return MenuOut(restaurant_id=restaurant.id, name=clean(restaurant.name), open_now=safety.is_open(restaurant, clock.now()),
                   dishes=[dish_out(d, restaurant, address) for d in shown], hidden_count=len(dishes) - len(allowed))


# --- cart ---

def view_cart(db, user_id: int) -> CartOut:
    user, address, cart, context = load(db, user_id)
    result = cart_out(db, cart, address, get_limits(user, context))
    db.commit()
    return result


def add_to_cart(db, user_id: int, dish_id: str, quantity: int | None = None, replace_cart: bool = False,
                replace_dish_id: str | None = None) -> CartOut:
    """Set a dish's quantity (0 removes it). All checks run before any change, so a failed swap changes nothing."""
    user, address, cart, context = load(db, user_id)
    items = {item.dish_id: item.quantity for item, _ in cart_rows(db, cart)}

    if replace_dish_id is not None:
        if replace_dish_id not in items:
            raise ServiceError("NOT_IN_CART", "The dish to replace is not in the cart.", 404)
        old_quantity = items.pop(replace_dish_id)
        quantity = old_quantity if quantity is None else quantity
    quantity = 1 if quantity is None else quantity
    if not 0 <= quantity <= MAX_QUANTITY:
        raise ServiceError("BAD_QUANTITY", f"Quantity must be 0 to {MAX_QUANTITY}.", 422)

    if quantity == 0:
        if items.pop(dish_id, None) is None and replace_dish_id is None:
            raise ServiceError("NOT_IN_CART", "That dish is not in the cart.", 404)
    else:
        dish = db.get(Dish, dish_id)
        if dish is None:
            raise ServiceError("NOT_FOUND", "No dish with that id.", 404)
        limits = get_limits(user, context)
        reason = check_dish(dish, limits)
        if reason:
            raise ServiceError("DISH_NOT_ALLOWED", f"{clean(dish.name)} {reason}.")
        require_tracked_allergens(limits)
        require_open(find_restaurant(db, dish.restaurant_id, address))
        if replace_cart:
            items = {}
        elif items and cart.restaurant_id != dish.restaurant_id:
            raise ServiceError("DIFFERENT_RESTAURANT", "The cart has dishes from another restaurant. "
                               "Ask the user, then set replace_cart to start a new cart.")
        items[dish_id] = quantity
        cart.restaurant_id = dish.restaurant_id

    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    db.add_all([CartItem(cart_id=cart.id, dish_id=d, quantity=q) for d, q in items.items()])
    cart.version += 1
    if not items:
        cart.restaurant_id = None
        clear_preferences(context)
    db.flush()
    result = cart_out(db, cart, address, get_limits(user, context))
    db.commit()
    return result


# --- preview, approval, order ---

def checked_cart(db, limits: safety.Limits, address: Address, cart: Cart) -> CartOut:
    """Run every rule on the whole cart. Used by both preview_order and place_order."""
    rows = cart_rows(db, cart)
    if not rows:
        raise ServiceError("EMPTY_CART", "The cart is empty.")
    require_tracked_allergens(limits)
    require_open(find_restaurant(db, cart.restaurant_id, address))
    for _, dish in rows:
        reason = check_dish(dish, limits)
        if reason:
            raise ServiceError("DISH_NOT_ALLOWED", f"{clean(dish.name)} {reason}. Remove it first.")
    result = cart_out(db, cart, address, limits)
    if limits.max_eta_min is not None and result.eta_min > limits.max_eta_min:
        raise ServiceError("TOO_SLOW", f"Delivery takes {result.eta_min} minutes; the user's limit is {limits.max_eta_min}. "
                           "Offer a faster dish, or ask the user. A longer limit needs a new cart.")
    return result


def allergen_note(limits: safety.Limits) -> str:
    if not limits.allergens:
        return "No allergies were given, so none were checked."
    tracked, untracked = sorted(limits.allergens & ALLERGENS), sorted(limits.allergens & limits.accepted_untracked)
    notes = []
    if tracked:
        notes.append(f"No declared {', '.join(tracked)}. Kitchens may still have traces.")
    if "fish" in safety.undecided_allergens(limits):
        notes.append("Fish is never declared in our data, so only dishes marked veg are allowed.")
    if untracked:
        notes.append(f"NOT CHECKED: {', '.join(untracked)}. We have no data, and you chose to order anyway.")
    return " ".join(notes)


def receipt_checks(limits: safety.Limits, dishes: list[Dish], restaurant: Restaurant, cart: CartOut) -> list[ReceiptCheck]:
    """Each line of the safety receipt, worked out from the dishes in the cart. The page only displays these."""
    checks = []

    def add(state, label, result):
        checks.append(ReceiptCheck(state=state, label=label, result=result))

    for diet in dict.fromkeys(limits.diets):
        if diet != "nonveg":
            fits = all(safety.diet_allows(diet, d) for d in dishes)
            add("pass" if fits else "fail", f"{diet.capitalize()} diet", "Every dish fits" if fits else "A dish does not fit")
    if not checks:
        add("info", "Diet", "No diet limit set")

    for allergen in sorted(limits.allergens & ALLERGENS):
        clear = all(d.allergens_known and allergen not in d.allergens for d in dishes)
        add("pass" if clear else "fail", f"No {allergen.replace('_', ' ')}", "None declared" if clear else "Declared, or not known")
    for allergen in sorted(limits.allergens - ALLERGENS):  # our data never declares these, so none of them can pass
        accepted = allergen in limits.accepted_untracked
        add("warn", f"No {allergen}", "Not checked. You accepted this risk" if accepted else "Never declared, so only veg dishes are allowed")
    if not limits.allergens:
        add("info", "Allergies", "None given, so none checked")

    over = round(cart.total * 100) - limits.max_total
    add("warn" if over > 0 else "pass", "Budget",
        f"₹{over / 100:,.0f} over your ₹{limits.max_total / 100:,.0f} limit" if over > 0 else f"Within ₹{limits.max_total / 100:,.0f}")
    if limits.max_eta_min is None:
        add("info", "Delivery", f"About {cart.eta_min} min, no time limit set")
    else:
        add("pass" if cart.eta_min <= limits.max_eta_min else "fail", "Delivery", f"About {cart.eta_min} min, your limit is {limits.max_eta_min}")
    is_open = safety.is_open(restaurant, clock.now())
    add("pass" if is_open else "fail", "Restaurant", "Taking orders" if is_open else "Not taking orders")
    return checks


def preview_order(db, user_id: int, max_total: float | None = None) -> PreviewOut:
    user, address, cart, context = load(db, user_id)
    limits = get_limits(user, context)
    if max_total is not None:
        limits.max_total = min(limits.max_total, round(max_total * 100))  # can only lower the limit
    current = checked_cart(db, limits, address, cart)

    total = round(current.total * 100)
    reasons = []
    if total > limits.max_total:
        reasons.append("over_budget")
    if total > safety.HIGH_VALUE:
        reasons.append("high_value")
    restaurant = db.get(Restaurant, cart.restaurant_id)
    receipt = Receipt(diet=limits.diets, checks=receipt_checks(limits, [dish for _, dish in cart_rows(db, cart)], restaurant, current), allergens_checked=sorted(limits.allergens & ALLERGENS), allergen_note=allergen_note(limits),
                      allergens_unchecked=sorted(limits.allergens - ALLERGENS),
                      restaurant_open=safety.is_open(restaurant, clock.now()), eta_min=current.eta_min, eta_limit_min=limits.max_eta_min,
                      total=current.total, budget=limits.max_total / 100)
    # Only the newest preview can be ordered.
    db.execute(update(Confirmation).where(Confirmation.user_id == user_id, Confirmation.state == "pending")
               .values(state="invalidated"))
    confirmation = Confirmation(
        id=secrets.token_urlsafe(24), user_id=user_id, cart_version=cart.version, profile_version=user.profile_version,
        context_version=context.version, address_id=address.id, total=total, approval_reasons=reasons,
        snapshot={"cart": current.model_dump(mode="json"), "receipt": receipt.model_dump(mode="json")},
        expires_at=clock.now() + timedelta(minutes=CONFIRMATION_MINUTES))
    db.add(confirmation)
    db.commit()
    return PreviewOut(confirmation_id=confirmation.id, expires_at=clock.ist(confirmation.expires_at), cart=current, receipt=receipt,
                      approval_required=bool(reasons), approval_reasons=reasons,
                      approval_url=f"{WEB_URL}/approve/{confirmation.id}" if reasons else None)


def open_confirmation(db, user_id: int, confirmation_id: str) -> Confirmation:
    """Find a confirmation that can still be used, or say why not. Call after locking the user."""
    confirmation = db.scalar(select(Confirmation).where(Confirmation.id == confirmation_id, Confirmation.user_id == user_id)
                             .execution_options(populate_existing=True))
    if confirmation is None:
        raise ServiceError("INVALID_CONFIRMATION", "No such confirmation. Call preview_order first.", 404)
    if confirmation.state == "used":
        order_id = db.scalar(select(Order.id).where(Order.confirmation_id == confirmation.id))
        raise ServiceError("CONFIRMATION_USED", f"This was already ordered, as order {order_id}.")
    if confirmation.state == "pending" and confirmation.expires_at <= clock.now():
        confirmation.state = "expired"
        db.commit()
    if confirmation.state == "expired":
        raise ServiceError("CONFIRMATION_EXPIRED", "The preview is too old. Call preview_order again.")
    if confirmation.state == "invalidated":
        raise ServiceError("CONFIRMATION_INVALIDATED", "Something changed after the preview. Call preview_order again.")
    return confirmation


def view_confirmation(db, user_id: int, confirmation_id: str) -> dict:
    """What the approval page shows: the snapshot the user is asked to approve."""
    lock_user(db, user_id)
    confirmation = open_confirmation(db, user_id, confirmation_id)
    return confirmation.snapshot | {"reasons": confirmation.approval_reasons, "approved": db.get(Approval, confirmation.id) is not None,
                                    "expires_at": clock.ist(confirmation.expires_at).isoformat()}


def approve(db, user_id: int, confirmation_id: str):
    """The approval page's button. It needs the user's web login; no tool can reach it."""
    lock_user(db, user_id)
    confirmation = open_confirmation(db, user_id, confirmation_id)
    if db.get(Approval, confirmation.id) is None:
        db.add(Approval(confirmation_id=confirmation.id, user_id=user_id, total=confirmation.total, source="web_page"))
    db.commit()


def place_order(db, user_id: int, confirmation_id: str, second_yes: bool = False) -> OrderOut:
    """second_yes is set only by Genie's code, after a separate yes to the amount. REST and MCP never pass it."""
    user, address, cart, context = load(db, user_id)
    confirmation = open_confirmation(db, user_id, confirmation_id)
    if "table" in confirmation.snapshot:
        raise ServiceError("INVALID_CONFIRMATION", "That preview belongs to a Safe Table. Its host can place it on the table's page.", 404)

    bound = (confirmation.cart_version, confirmation.profile_version, confirmation.context_version, confirmation.address_id)
    unchanged = bound == (cart.version, user.profile_version, context.version, address.id)
    if unchanged:
        # Run every rule again on fresh data, and compare the prices with exactly what the user saw.
        current = checked_cart(db, get_limits(user, context), address, cart)
        shown = confirmation.snapshot["cart"]
        now = current.model_dump(mode="json")
        unchanged = all(now[key] == shown[key] for key in ("items", "delivery_fee", "total"))
    if not unchanged:
        confirmation.state = "invalidated"
        db.commit()
        raise ServiceError("CONFIRMATION_INVALIDATED", "Something changed after the preview. Call preview_order again.")

    if confirmation.approval_reasons and db.get(Approval, confirmation.id) is None:
        if not second_yes:
            raise ServiceError("APPROVAL_REQUIRED", f"This order needs the user's own approval "
                               f"({', '.join(confirmation.approval_reasons)}): {WEB_URL}/approve/{confirmation.id}", 403)
        db.add(Approval(confirmation_id=confirmation.id, user_id=user_id, total=confirmation.total, source="genie"))

    order = Order(user_id=user_id, confirmation_id=confirmation.id, restaurant_id=cart.restaurant_id,
                  delivery_fee=round(current.delivery_fee * 100), total=confirmation.total, eta_min=current.eta_min,
                  placed_at=clock.now())
    db.add(order)
    db.flush()
    db.add_all([OrderItem(order_id=order.id, dish_id=i.dish_id, name=i.name, price=round(i.price * 100), quantity=i.quantity)
                for i in current.items])
    confirmation.state = "used"
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    cart.version += 1
    clear_all_limits(user, context)
    db.commit()  # approval, order, used confirmation and empty cart are saved together or not at all
    return order_out(db, order)


# --- after ordering ---

def order_status(order: Order) -> str:
    """The simulator: status depends only on how long ago the order was placed."""
    if order.cancelled_at:
        return "CANCELLED"
    seconds = (clock.now() - order.placed_at).total_seconds()
    return [status for status, start in LIFECYCLE if start == 0 or seconds >= start][-1]


def order_out(db, order: Order) -> OrderOut:
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id))
    end = order.cancelled_at or clock.now()
    timeline = [{"status": status, "at": clock.ist(order.placed_at + timedelta(seconds=start)).isoformat()}
                for status, start in LIFECYCLE if start == 0 or order.placed_at + timedelta(seconds=start) <= end]
    if order.cancelled_at:
        timeline.append({"status": "CANCELLED", "at": clock.ist(order.cancelled_at).isoformat()})
    return OrderOut(order_id=order.id, status=order_status(order), restaurant=clean(db.get(Restaurant, order.restaurant_id).name),
                    items=[CartLine(dish_id=i.dish_id, name=i.name, price=i.price / 100, quantity=i.quantity) for i in items],
                    total=order.total / 100, eta_min=order.eta_min, placed_at=clock.ist(order.placed_at), timeline=timeline)


def find_order(db, user_id: int, order_id: int) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user_id)
                      .execution_options(populate_existing=True))
    if order is None:
        raise ServiceError("NOT_FOUND", "No order with that id.", 404)
    return order


def track_order(db, user_id: int, order_id: int) -> OrderOut:
    return order_out(db, find_order(db, user_id, order_id))


def list_orders(db, user_id: int) -> list[OrderOut]:
    """The user's latest orders, newest first."""
    orders = db.scalars(select(Order).where(Order.user_id == user_id).order_by(Order.id.desc()).limit(20))
    return [order_out(db, order) for order in orders]


def changed_orders(db, user_id: int, seen: dict[int, str]) -> list[OrderOut]:
    """The latest orders whose status is not the one in `seen`, which is updated. For following orders live."""
    orders = db.scalars(select(Order).where(Order.user_id == user_id).order_by(Order.id.desc()).limit(20)).all()
    changed = [order for order in orders if seen.get(order.id) != order_status(order)]
    seen.update({order.id: order_status(order) for order in orders})
    return [order_out(db, order) for order in changed]


def cancel_order(db, user_id: int, order_id: int) -> OrderOut:
    lock_user(db, user_id)
    order = find_order(db, user_id, order_id)
    status = order_status(order)
    if status not in ("PLACED", "ACCEPTED"):
        raise ServiceError("CANNOT_CANCEL", f"The order is already {status}.")
    order.cancelled_at = clock.now()
    db.commit()
    return order_out(db, order)
