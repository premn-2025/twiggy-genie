"""Database tables. Money is always whole paise (Rs 1 = 100 paise) to avoid rounding errors."""
from datetime import datetime, time

from sqlalchemy import ARRAY, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DIETS = "('veg', 'jain', 'eggetarian', 'nonveg')"


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), list[str]: ARRAY(String), dict: JSONB, list: JSONB}


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(f"diet IN {DIETS}"), CheckConstraint("budget >= 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]  # empty for eval users, who cannot log in
    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(default=list)
    budget: Mapped[int]
    # Allergens we have no data for, that the user chose to order with anyway after a warning.
    accepted_untracked: Mapped[list[str]] = mapped_column(default=list)
    profile_version: Mapped[int] = mapped_column(default=1)
    is_eval: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ApiToken(Base):
    __tablename__ = "api_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]  # web: the user's own login. mcp: given to an assistant, with fewer rights
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class Address(Base):
    __tablename__ = "addresses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(default="Home")
    city: Mapped[str]
    area: Mapped[str | None]
    line: Mapped[str | None]  # flat, street and landmark
    lat: Mapped[float]  # the middle of the area, or of the city if there is no area
    lng: Mapped[float]


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)  # id from the dataset
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisines: Mapped[list[str]]
    rating: Mapped[float]
    lat: Mapped[float]
    lng: Mapped[float]
    opens_at: Mapped[time]  # IST. Same open and close time means open 24 hours.
    closes_at: Mapped[time]
    accepting_orders: Mapped[bool] = mapped_column(default=True)
    delivery_fee: Mapped[int]
    description: Mapped[str]  # untrusted text: never sent to the model


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (CheckConstraint("food_type IN ('veg', 'egg', 'nonveg')"), CheckConstraint("price > 0"))
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    cuisine: Mapped[str]
    price: Mapped[int]
    food_type: Mapped[str]
    jain_ok: Mapped[bool]
    allergens: Mapped[list[str]]
    allergens_known: Mapped[bool]  # False means "we do not know", not "none"
    spice: Mapped[int]  # 0 (mild) to 5 (very hot)
    prep_min: Mapped[int]
    rating: Mapped[float]


class Cart(Base):
    __tablename__ = "carts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    version: Mapped[int] = mapped_column(default=1)  # goes up on every change


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("cart_id", "dish_id"), CheckConstraint("quantity > 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int]


class OrderingContext(Base):
    """Limits the user gave in conversation, on top of the profile.

    Diet and allergens clear only when an order is placed or the logged-in user resets them.
    Budget and time also clear when the cart is emptied.
    """
    __tablename__ = "ordering_contexts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    diet: Mapped[str | None]
    excluded_allergens: Mapped[list[str]] = mapped_column(default=list)
    max_total: Mapped[int | None]
    max_eta_min: Mapped[int | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    version: Mapped[int] = mapped_column(default=1)


class Confirmation(Base):
    """Proof that a specific cart was previewed. place_order needs one, and uses it up."""
    __tablename__ = "confirmations"
    __table_args__ = (CheckConstraint("state IN ('pending', 'used', 'expired', 'invalidated')"),)
    id: Mapped[str] = mapped_column(primary_key=True)  # random, unguessable
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    state: Mapped[str] = mapped_column(default="pending")
    cart_version: Mapped[int]
    profile_version: Mapped[int]
    context_version: Mapped[int]
    address_id: Mapped[int] = mapped_column(ForeignKey("addresses.id"))
    snapshot: Mapped[dict]  # items, prices and receipt as shown to the user
    total: Mapped[int]
    approval_reasons: Mapped[list[str]] = mapped_column(default=list)  # over_budget, high_value
    expires_at: Mapped[datetime]


class Approval(Base):
    """The extra yes for one exact preview that is over budget or above Rs 2,000."""
    __tablename__ = "approvals"
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    total: Mapped[int]
    source: Mapped[str]  # genie or web_page
    approved_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_user_placed", "user_id", "placed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("confirmations.id"), unique=True)  # blocks double orders
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    delivery_fee: Mapped[int]
    total: Mapped[int]
    eta_min: Mapped[int]
    placed_at: Mapped[datetime] = mapped_column(server_default=func.now())  # status is worked out from this
    cancelled_at: Mapped[datetime | None]


class OrderItem(Base):
    """Name and price are copied, so old orders stay correct if the menu changes."""
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    name: Mapped[str]
    price: Mapped[int]
    quantity: Mapped[int]


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    messages: Mapped[list] = mapped_column(default=list)
    pending: Mapped[dict | None]  # what Genie is waiting for: a yes to a preview, or an answer to its question


class GroupTable(Base):
    """A Safe Table: up to six people fill one order from one restaurant. The id is the random part of the invite link."""
    __tablename__ = "group_tables"
    id: Mapped[str] = mapped_column(primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]  # untrusted text
    max_eta_min: Mapped[int | None]
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    version: Mapped[int] = mapped_column(default=1)  # goes up on every change by anyone, which makes an open preview invalid
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"))
    expires_at: Mapped[datetime]


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (CheckConstraint(f"diet IN {DIETS}"), CheckConstraint("budget >= 0"))
    id: Mapped[int] = mapped_column(primary_key=True)  # also the join order
    table_id: Mapped[str] = mapped_column(ForeignKey("group_tables.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str | None] = mapped_column(unique=True)  # empty for the host, who uses their own login
    name: Mapped[str]  # untrusted text
    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(default=list)
    budget: Mapped[int]


class GroupItem(Base):
    __tablename__ = "group_items"
    __table_args__ = (CheckConstraint("quantity > 0"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    table_id: Mapped[str] = mapped_column(ForeignKey("group_tables.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int] = mapped_column(default=1)
    shared: Mapped[bool]  # others may join in
    eaters: Mapped[list] = mapped_column(default=list)  # member ids. Each person adds and removes only themselves
