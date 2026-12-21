"""Input and output shapes, shared by REST and MCP. All money here is in rupees."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Allergens = Annotated[list[Annotated[str, Field(max_length=100)]], Field(max_length=30)]


class Profile(BaseModel):
    diet: Diet
    allergens: Allergens = []
    city: str = Field(min_length=1, max_length=60)
    area: str | None = Field(default=None, max_length=60, description="A name from areas.py. Without one, delivery times use the city centre")
    address: str = Field(default="", max_length=200, description="Flat, street and landmark, for the rider. Never sent to a model")
    # The sample intents leave budget out. Orders above 2,000 always need approval, so that is the natural default.
    budget: float = Field(default=2000, ge=0, le=100000, description="Usual limit for one order, in rupees")


class Signup(Profile):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(max_length=200, description="8 or more characters with a letter and a number. See check_password in auth.py")


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class TokenOut(BaseModel):
    token: str


class DishOut(BaseModel):
    dish_id: str
    name: str
    price: float
    food_type: str
    jain_ok: bool
    allergens: list[str]
    allergens_known: bool
    spice: int = Field(description="0 mild to 5 very hot")
    rating: float
    eta_min: int
    why: list[str] = Field(default=[], description="Limits this dish was checked against and fits. Filled in by search")


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    cuisines: list[str]
    rating: float
    open_now: bool
    delivery_fee: float
    dishes: list[DishOut]


class Alternative(BaseModel):
    """The smallest change of one limit that would find a dish. Never a diet or allergy change."""
    kind: Literal["budget", "time"]
    current: float = Field(description="The limit now, in rupees or minutes")
    needed: float
    extra: float = Field(default=0, description="needed minus current")
    dish: DishOut
    restaurant_id: str
    restaurant: str


class SearchOut(BaseModel):
    restaurants: list[RestaurantOut]
    message: str
    alternatives: list[Alternative] = []
    hidden_count: int = Field(default=0, description="Matching dishes left out because of the user's diet or allergies")
    hidden_example: str = ""


class MenuOut(BaseModel):
    restaurant_id: str
    name: str
    open_now: bool
    dishes: list[DishOut]
    hidden_count: int = Field(description="Dishes left out because they break the user's diet or allergy limits")


class CartLine(BaseModel):
    dish_id: str
    name: str
    price: float
    quantity: int


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant: str | None = None
    items: list[CartLine] = []
    subtotal: float = 0
    delivery_fee: float = 0
    total: float = 0
    eta_min: int | None = None
    budget: float
    over_budget: bool = False


class ReceiptCheck(BaseModel):
    """One line of the safety receipt. state is what the check found: info means there was no limit to check."""
    state: Literal["pass", "warn", "fail", "info"]
    label: str
    result: str


class Receipt(BaseModel):
    """Built by code from the checks that ran, never by the model."""
    diet: list[str]
    allergens_checked: list[str]
    allergens_unchecked: list[str] = Field(default=[], description="The user's allergens that our data never declares")
    allergen_note: str
    checks: list[ReceiptCheck] = Field(default=[], description="Each check that ran on this cart, with its result")
    restaurant_open: bool
    eta_min: int
    eta_limit_min: int | None
    total: float
    budget: float


class PreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    cart: CartOut
    receipt: Receipt
    approval_required: bool
    approval_reasons: list[str]
    approval_url: str | None = Field(description="Page where the user must log in and approve this order themselves")


class ChatLimits(BaseModel):
    """What the user said in chat, on top of the profile."""
    diet: str | None
    allergens: list[str]
    max_total: float | None
    max_eta_min: int | None
    blocking: list[str] = Field(description="Allergens we have no data on. Ordering stops until the logged-in user accepts the risk.")


class AppliedLimit(BaseModel):
    """One limit Genie's tools applied, for people to read."""
    label: str
    from_chat: bool = Field(description="True if the user said it in chat, false if it is their saved profile")


class OrderOut(BaseModel):
    order_id: int
    status: str
    restaurant: str
    items: list[CartLine]
    total: float
    eta_min: int
    placed_at: datetime
    timeline: list[dict]
