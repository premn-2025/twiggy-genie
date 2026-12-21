"""Safe Table: friends fill one order together, and every dish is checked against the person who eats it.

It uses the same rules (safety.check_dish), confirmations and orders as a solo order, and no model.
- A guest proves who they are with a token for one table. They can change only their own limits and dishes.
- Other people see whether a person's dishes are fine, never their diet, allergies or budget.
- Every change raises the table's version, so a preview made before it can no longer be ordered.
- Only the host can preview and place.
"""
import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update

from api import clock, commerce, safety
from api.auth import hash_token
from api.errors import ServiceError
from api.models import Address, Approval, Confirmation, Dish, GroupItem, GroupMember, GroupTable, Order, OrderItem, Restaurant
from api.safety import check_dish, clean
from api.schemas import CartLine, CartOut
from api.vocab import normalise_allergens

HOURS_OPEN = 2
MAX_MEMBERS = 6
MAX_ITEMS = 30


# --- helpers ---

def find_table(db, table_id: str, change: bool = False) -> GroupTable:
    """change=True locks the table, so two people's changes run one after the other."""
    query = select(GroupTable).where(GroupTable.id == table_id).execution_options(populate_existing=True)
    table = db.scalar(query.with_for_update() if change else query)
    if table is None:
        raise ServiceError("NOT_FOUND", "There is no table at this link.", 404)
    if table.expires_at <= clock.now():
        raise ServiceError("TABLE_EXPIRED", f"This table has closed. Tables stay open for {HOURS_OPEN} hours.", 410)
    if change and table.order_id:
        raise ServiceError("TABLE_ORDERED", "This order is already placed.")
    return table


def members_of(db, table: GroupTable) -> list[GroupMember]:
    """In join order. The host is always first."""
    return list(db.scalars(select(GroupMember).where(GroupMember.table_id == table.id).order_by(GroupMember.id)
                           .execution_options(populate_existing=True)))


def items_of(db, table: GroupTable) -> list[tuple[GroupItem, Dish]]:
    rows = db.execute(select(GroupItem, Dish).join(Dish, Dish.id == GroupItem.dish_id).where(GroupItem.table_id == table.id)
                      .order_by(GroupItem.id).execution_options(populate_existing=True))
    return [(item, dish) for item, dish in rows]


def is_host(member: GroupMember) -> bool:
    return member.token_hash is None


def member_from(db, table_id: str, user_id: int | None, guest_token: str) -> GroupMember | None:
    """Who is asking: the host by their login, or a guest by the token for this table."""
    here = select(GroupMember).where(GroupMember.table_id == table_id)
    if user_id is not None and db.scalar(select(GroupTable.host_id).where(GroupTable.id == table_id)) == user_id:
        return db.scalar(here.where(GroupMember.token_hash.is_(None)))
    return db.scalar(here.where(GroupMember.token_hash == hash_token(guest_token))) if guest_token else None


def limits_of(member: GroupMember, table: GroupTable) -> safety.Limits:
    return safety.Limits(diets=[member.diet], allergens=set(member.allergens), max_total=member.budget, max_eta_min=table.max_eta_min)


def read_person(diet: str, allergens: list[str], budget: float) -> dict:
    """Check a person's limits. Nobody at a table can wave away an allergy we cannot check, so it is refused here."""
    person = {"diet": diet, "allergens": normalise_allergens(allergens), "budget": round(budget * 100)}
    unknown = safety.blocking_allergens(safety.Limits(diets=[diet], allergens=set(person["allergens"])))
    if unknown:
        raise ServiceError("UNTRACKED_ALLERGEN", f"Restaurants don't declare {', '.join(unknown)}, so we can't tell which dishes are safe for you. "
                           "Please don't order at a shared table with that allergy.", 422)
    return person


def changed(db, table: GroupTable):
    table.version += 1
    db.commit()


# --- the bill ---

def split(amount: int, people: list[int]) -> dict[int, int]:
    """Divide paise equally. The first people in join order pay the paise left over, so the parts always add up."""
    each, left = divmod(amount, len(people))
    return {person: each + (i < left) for i, person in enumerate(sorted(people))}


def shares(items: list[tuple[GroupItem, Dish]], delivery_fee: int) -> dict[int, int]:
    """What each member with a dish pays, in paise. The delivery fee is divided between them."""
    result = {}
    for item, dish in items:
        for person, part in split(dish.price * item.quantity, item.eaters).items():
            result[person] = result.get(person, 0) + part
    if result:
        for person, part in split(delivery_fee, list(result)).items():
            result[person] += part
    return result


def cart_of(items, restaurant: Restaurant | None, address: Address) -> CartOut:
    """The whole table's order, with equal dishes added together."""
    if not items:
        return CartOut(budget=0)
    lines = {}
    for item, dish in items:
        line = lines.setdefault(dish.id, CartLine(dish_id=dish.id, name=clean(dish.name), price=dish.price / 100, quantity=0))
        line.quantity += item.quantity
    subtotal = sum(dish.price * item.quantity for item, dish in items)
    return CartOut(restaurant_id=restaurant.id, restaurant=clean(restaurant.name), items=list(lines.values()), subtotal=subtotal / 100,
                   delivery_fee=restaurant.delivery_fee / 100, total=(subtotal + restaurant.delivery_fee) / 100, budget=0,
                   eta_min=safety.eta_minutes(max(dish.prep_min for _, dish in items), restaurant, address))


def person_is_fine(member: GroupMember, table: GroupTable, items, share: int) -> bool:
    limits = limits_of(member, table)
    return share <= member.budget and all(check_dish(dish, limits) is None for item, dish in items if member.id in item.eaters)


# --- start, join, leave ---

def start(db, user_id: int, table_name: str, host_name: str, max_eta_min: int | None) -> str:
    user = commerce.lock_user(db, user_id)
    person = read_person(user.diet, user.allergens, user.budget / 100)  # the host brings their saved profile
    db.execute(delete(GroupTable).where(GroupTable.expires_at < clock.now() - timedelta(days=1)))  # guests' limits are not kept
    table = GroupTable(id=secrets.token_urlsafe(16), host_id=user_id, name=clean(table_name), max_eta_min=max_eta_min,
                       expires_at=clock.now() + timedelta(hours=HOURS_OPEN))
    db.add(table)
    db.flush()
    db.add(GroupMember(table_id=table.id, name=clean(host_name), **person))
    db.commit()
    return table.id


def open_tables(db, user_id: int) -> list[dict]:
    """The host's tables that are still taking changes."""
    tables = db.scalars(select(GroupTable).where(GroupTable.host_id == user_id, GroupTable.order_id.is_(None), GroupTable.expires_at > clock.now()))
    return [{"id": t.id, "name": t.name} for t in tables]


def join(db, table_id: str, name: str, diet: str, allergens: list[str], budget: float) -> str:
    table = find_table(db, table_id, change=True)
    person = read_person(diet, allergens, budget)
    if len(members_of(db, table)) >= MAX_MEMBERS:
        raise ServiceError("TABLE_FULL", f"This table is full. It seats {MAX_MEMBERS}.")
    token = secrets.token_urlsafe(32)
    db.add(GroupMember(table_id=table.id, token_hash=hash_token(token), name=clean(name), **person))
    changed(db, table)
    return token


def change_limits(db, member: GroupMember, diet: str, allergens: list[str], budget: float):
    """A person's own limits. Dishes that no longer fit stay, marked as a problem, until the person takes them off."""
    table = find_table(db, member.table_id, change=True)
    for field, value in read_person(diet, allergens, budget).items():
        setattr(member, field, value)
    changed(db, table)


def leave(db, member: GroupMember, who: int):
    """A guest leaves, or the host removes a guest."""
    table = find_table(db, member.table_id, change=True)
    leaving = db.get(GroupMember, who)
    if leaving is None or leaving.table_id != table.id or not (is_host(member) or who == member.id):
        raise ServiceError("NOT_FOUND", "There is no such guest at this table.", 404)
    if is_host(leaving):
        raise ServiceError("HOST_STAYS", "The host can't leave the table.")
    for item, _ in items_of(db, table):
        stop_eating(db, item, who)
    db.delete(leaving)
    changed(db, table)


# --- the restaurant ---

def require_host(member: GroupMember):
    if not is_host(member):
        raise ServiceError("HOST_ONLY", "Only the host can do this.", 403)


def options(member: GroupMember, table: GroupTable, dishes: list[Dish], restaurant: Restaurant, address: Address) -> tuple[int, str]:
    """How many of these dishes the person can have. If none, also which kind of limit rules them out."""
    limits = limits_of(member, table)
    safe = [d for d in dishes if check_dish(d, limits) is None]
    affordable = [d for d in safe if d.price <= member.budget]
    in_time = [d for d in affordable if table.max_eta_min is None or safety.eta_minutes(d.prep_min, restaurant, address) <= table.max_eta_min]
    return len(in_time), "" if in_time else "diet or allergies" if not safe else "spending limit" if not affordable else "delivery time"


def find_restaurants(db, member: GroupMember) -> dict:
    """Open restaurants where everybody at the table has something to eat. The one with most choice for the pickiest person comes first."""
    require_host(member)
    table = find_table(db, member.table_id)
    members, address = members_of(db, table), commerce.get_address(db, table.host_id)
    menus = {}
    for dish, restaurant in db.execute(select(Dish, Restaurant).join(Restaurant, Restaurant.id == Dish.restaurant_id)
                                       .where(Restaurant.city == address.city).order_by(Dish.id)):
        if safety.is_open(restaurant, clock.now()):
            menus.setdefault(restaurant, []).append(dish)

    fits, fed_most, closest = [], -1, ""
    for restaurant, dishes in menus.items():
        found = [options(m, table, dishes, restaurant, address) for m in members]
        causes = [cause for _, cause in found if cause]
        if not causes:
            fits.append({"restaurant_id": restaurant.id, "name": clean(restaurant.name), "cuisines": restaurant.cuisines, "rating": restaurant.rating,
                         "fewest_options": min(count for count, _ in found)})
        elif len(members) - len(causes) > fed_most:
            # Only the number of people and the kind of limit: who it is stays private.
            fed_most = len(members) - len(causes)
            closest = f"{clean(restaurant.name)} comes closest. " + " ".join(
                f"{causes.count(c)} {'person has' if causes.count(c) == 1 else 'people have'} nothing there because of {c}." for c in dict.fromkeys(causes))
    fits.sort(key=lambda r: (-r["fewest_options"], -r["rating"], r["name"]))
    return {"restaurants": fits[:8], "total": len(fits), "message": "" if fits else f"No open restaurant has a dish for everyone. {closest}".strip()}


def choose_restaurant(db, member: GroupMember, restaurant_id: str, replace: bool):
    require_host(member)
    table = find_table(db, member.table_id, change=True)
    restaurant = commerce.find_restaurant(db, restaurant_id, commerce.get_address(db, table.host_id))
    commerce.require_open(restaurant)
    if restaurant.id != table.restaurant_id:
        if items_of(db, table) and not replace:
            raise ServiceError("WOULD_CLEAR", "Changing the restaurant removes everyone's dishes.")
        db.execute(delete(GroupItem).where(GroupItem.table_id == table.id))
        table.restaurant_id = restaurant.id
    changed(db, table)


def menu(db, member: GroupMember) -> list[dict]:
    """The chosen restaurant's dishes. blocked says why this person cannot have one, and only they see it."""
    table = find_table(db, member.table_id)
    if table.restaurant_id is None:
        return []
    restaurant, address = db.get(Restaurant, table.restaurant_id), commerce.get_address(db, table.host_id)
    limits, result = limits_of(member, table), []
    for dish in db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.rating.desc(), Dish.id)):
        out = commerce.dish_out(dish, restaurant, address)
        blocked = check_dish(dish, limits) or ""
        if not blocked and table.max_eta_min is not None and out.eta_min > table.max_eta_min:
            blocked = f"takes {out.eta_min} minutes, over the table's {table.max_eta_min}"
        if not blocked and dish.price > member.budget:
            blocked = "costs more than your limit"
        result.append(out.model_dump() | {"blocked": blocked})
    return sorted(result, key=lambda d: bool(d["blocked"]))  # the ones they can have come first


# --- dishes ---

def stop_eating(db, item: GroupItem, member_id: int):
    item.eaters = [e for e in item.eaters if e != member_id]
    if not item.eaters:
        db.delete(item)


def require_edible(db, table: GroupTable, member: GroupMember, dish: Dish):
    reason = check_dish(dish, limits_of(member, table))
    if reason:
        raise ServiceError("DISH_NOT_ALLOWED", f"{clean(dish.name)} {reason}.")
    restaurant = db.get(Restaurant, table.restaurant_id)
    commerce.require_open(restaurant)
    eta = safety.eta_minutes(dish.prep_min, restaurant, commerce.get_address(db, table.host_id))
    if table.max_eta_min is not None and eta > table.max_eta_min:
        raise ServiceError("TOO_SLOW", f"{clean(dish.name)} takes {eta} minutes. This table wants food within {table.max_eta_min}.")


def require_within_budget(db, table: GroupTable, me: GroupMember):
    """Called after a change and before saving it. It only checks the person who made the change:
    a dish of their own, or joining a shared one, never makes another person pay more, because the fee is divided too."""
    db.flush()
    share = shares(items_of(db, table), db.get(Restaurant, table.restaurant_id).delivery_fee).get(me.id, 0)
    if share > me.budget:
        raise ServiceError("OVER_SHARE", f"That makes your share ₹{share / 100:,.2f}, over your ₹{me.budget / 100:,.0f} limit.")


def add_item(db, member: GroupMember, dish_id: str, shared: bool):
    table = find_table(db, member.table_id, change=True)
    dish = db.get(Dish, dish_id)
    if dish is None or dish.restaurant_id != table.restaurant_id:
        raise ServiceError("NOT_FOUND", "That dish is not on this table's menu.", 404)
    if len(items_of(db, table)) >= MAX_ITEMS:
        raise ServiceError("TOO_MANY", "This table can't take more dishes.")
    require_edible(db, table, member, dish)
    db.add(GroupItem(table_id=table.id, dish_id=dish.id, shared=shared, eaters=[member.id]))
    require_within_budget(db, table, member)
    changed(db, table)


def find_item(db, table: GroupTable, item_id: int) -> tuple[GroupItem, Dish]:
    for item, dish in items_of(db, table):
        if item.id == item_id:
            return item, dish
    raise ServiceError("NOT_FOUND", "That dish is no longer on the table.", 404)


def set_eating(db, member: GroupMember, item_id: int, eating: bool):
    """Join a shared dish, or take yourself off any dish. Nobody can add someone else. The last person to leave a dish removes it."""
    table = find_table(db, member.table_id, change=True)
    item, dish = find_item(db, table, item_id)
    if not eating:
        stop_eating(db, item, member.id)  # the others may now pay too much: the table then shows a problem and cannot be ordered
    elif member.id not in item.eaters:
        if not item.shared:
            raise ServiceError("NOT_SHARED", "That dish is not for sharing.", 403)
        require_edible(db, table, member, dish)
        item.eaters = [*item.eaters, member.id]
        require_within_budget(db, table, member)
    changed(db, table)


def set_quantity(db, member: GroupMember, item_id: int, quantity: int):
    """Only for a dish the person has alone. More of a shared dish would raise other people's shares without asking them."""
    table = find_table(db, member.table_id, change=True)
    item, _ = find_item(db, table, item_id)
    if item.eaters != [member.id]:
        raise ServiceError("NOT_YOURS", "You can only change the number of a dish that is yours alone.", 403)
    item.quantity = quantity
    require_within_budget(db, table, member)
    changed(db, table)


# --- what people see ---

def view(db, table_id: str, me: GroupMember | None) -> dict:
    table = find_table(db, table_id)
    members, address = members_of(db, table), commerce.get_address(db, table.host_id)
    door = {"id": table.id, "name": table.name, "host": members[0].name, "city": address.city, "seats_left": MAX_MEMBERS - len(members),
            "ordered": table.order_id is not None, "joined": me is not None}
    if me is None:  # someone with the link who has not joined
        return door

    items = items_of(db, table)
    restaurant = db.get(Restaurant, table.restaurant_id) if table.restaurant_id else None
    dishes = list(db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id))) if restaurant else []
    due = shares(items, restaurant.delivery_fee if restaurant else 0)
    cart = cart_of(items, restaurant, address)
    people = [{"id": m.id, "name": m.name, "is_host": is_host(m), "share": due.get(m.id, 0) / 100, "has_dish": m.id in due,
               "ok": person_is_fine(m, table, items, due.get(m.id, 0)),
               "can_eat_here": restaurant is None or options(m, table, dishes, restaurant, address)[0] > 0} for m in members]
    mine = [dish for item, dish in items if me.id in item.eaters]
    checks = []
    if mine:
        my_part = CartOut(total=due[me.id] / 100, budget=me.budget / 100, eta_min=cart.eta_min)
        checks = commerce.receipt_checks(limits_of(me, table), mine, restaurant, my_part)
    return door | {
        "version": table.version, "expires_at": clock.ist(table.expires_at).isoformat(), "max_eta_min": table.max_eta_min,
        "restaurant": {"restaurant_id": restaurant.id, "name": clean(restaurant.name)} if restaurant else None,
        "members": people, "cart": cart.model_dump(mode="json"),
        "items": [{"id": item.id, "dish_id": dish.id, "name": clean(dish.name), "price": dish.price / 100, "quantity": item.quantity,
                   "shared": item.shared, "eaters": sorted(item.eaters)} for item, dish in items],
        "me": {"id": me.id, "is_host": is_host(me), "diet": me.diet, "allergens": me.allergens, "budget": me.budget / 100,
               "checks": [c.model_dump() for c in checks]},
        "order": commerce.order_out(db, db.get(Order, table.order_id)).model_dump(mode="json") if table.order_id else None,
    }


# --- preview and order ---

def checked_table(db, table: GroupTable) -> dict:
    """Run every rule for every person. Both preview and place use this."""
    members, items = members_of(db, table), items_of(db, table)
    if not items:
        raise ServiceError("EMPTY_CART", "Nobody has picked a dish yet.")
    address = commerce.get_address(db, table.host_id)
    restaurant = commerce.find_restaurant(db, table.restaurant_id, address)
    commerce.require_open(restaurant)
    due = shares(items, restaurant.delivery_fee)
    problems = [m.name for m in members if not person_is_fine(m, table, items, due.get(m.id, 0))]
    if problems:
        raise ServiceError("PERSON_NOT_OK", f"Something no longer fits for {', '.join(problems)}. They can see why on their own screen, and change it there.")
    cart = cart_of(items, restaurant, address)
    if table.max_eta_min is not None and cart.eta_min > table.max_eta_min:
        raise ServiceError("TOO_SLOW", f"Delivery takes {cart.eta_min} minutes. This table wants food within {table.max_eta_min}.")
    people = [{"name": m.name, "share": due[m.id] / 100, "dishes": [clean(d.name) for i, d in items if m.id in i.eaters]} for m in members if m.id in due]
    return {"table": table.id, "cart": cart.model_dump(mode="json"), "people": people, "without": [m.name for m in members if m.id not in due]}


def lock_for_host(db, member: GroupMember):
    """Always the user first and then the table, so two requests cannot block each other."""
    require_host(member)
    user = commerce.lock_user(db, db.scalar(select(GroupTable.host_id).where(GroupTable.id == member.table_id)))
    return user, commerce.get_address(db, user.id)


def preview(db, member: GroupMember) -> dict:
    user, address = lock_for_host(db, member)
    table = find_table(db, member.table_id, change=True)
    snapshot = checked_table(db, table)
    total = round(snapshot["cart"]["total"] * 100)
    db.execute(update(Confirmation).where(Confirmation.user_id == user.id, Confirmation.state == "pending").values(state="invalidated"))
    confirmation = Confirmation(
        id=secrets.token_urlsafe(24), user_id=user.id, cart_version=table.version, profile_version=user.profile_version, context_version=0,
        address_id=address.id, total=total, approval_reasons=["high_value"] if total > safety.HIGH_VALUE else [],
        snapshot=snapshot, expires_at=clock.now() + timedelta(minutes=commerce.CONFIRMATION_MINUTES))
    db.add(confirmation)
    db.commit()
    return snapshot | {"confirmation_id": confirmation.id, "version": table.version, "approval_reasons": confirmation.approval_reasons,
                       "expires_at": clock.ist(confirmation.expires_at).isoformat()}


def place(db, member: GroupMember, confirmation_id: str):
    user, address = lock_for_host(db, member)
    confirmation = commerce.open_confirmation(db, user.id, confirmation_id)
    table = find_table(db, member.table_id, change=True)
    bound = (confirmation.snapshot.get("table"), confirmation.cart_version, confirmation.profile_version, confirmation.address_id)
    if bound != (table.id, table.version, user.profile_version, address.id) or checked_table(db, table) != confirmation.snapshot:
        confirmation.state = "invalidated"
        db.commit()
        raise ServiceError("CONFIRMATION_INVALIDATED", "Someone changed the order after you checked it. Check it again.")
    if confirmation.approval_reasons and db.get(Approval, confirmation.id) is None:
        raise ServiceError("APPROVAL_REQUIRED", "An order above ₹2,000 needs a second yes.", 403)

    cart = confirmation.snapshot["cart"]
    order = Order(user_id=user.id, confirmation_id=confirmation.id, restaurant_id=table.restaurant_id, delivery_fee=round(cart["delivery_fee"] * 100),
                  total=confirmation.total, eta_min=cart["eta_min"], placed_at=clock.now())
    db.add(order)
    db.flush()
    db.add_all([OrderItem(order_id=order.id, dish_id=i["dish_id"], name=i["name"], price=round(i["price"] * 100), quantity=i["quantity"])
                for i in cart["items"]])
    confirmation.state = "used"
    table.order_id = order.id
    changed(db, table)  # the order, the used confirmation and the closed table are saved together or not at all
    return commerce.order_out(db, order)
