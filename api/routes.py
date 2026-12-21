"""REST routes. Each one reads the token, calls one service function, and returns its result."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from api import auth, clock, commerce, weather
from api.auth import current_token, get_db, web_token
from api.schemas import Allergens, CartOut, ChatLimits, Diet, Login, MenuOut, OrderOut, PasswordChange, PreviewOut, Profile, SearchOut, Signup, TokenOut

router = APIRouter(prefix="/api")
signup_limit = auth.RateLimit(30)  # for the whole server
eval_limit = auth.RateLimit(120)  # for the whole server
login_limit = auth.RateLimit(100)  # for the whole server
email_limit = auth.RateLimit(10)  # for each email, to stop password guessing


class SearchIn(BaseModel):
    query: str = Field(default="", max_length=200)
    cuisine: str | None = None
    veg: bool = False
    max_price: float | None = Field(default=None, ge=0)
    min_rating: float | None = None
    max_eta_min: int | None = Field(default=None, ge=1)
    exclude_allergens: Allergens = []
    diet: Diet | None = None
    min_spice: int = 0
    max_spice: int = 5


class CartChange(BaseModel):
    dish_id: str
    quantity: int | None = None
    replace_cart: bool = False
    replace_dish_id: str | None = None


class PreviewIn(BaseModel):
    max_total: float | None = Field(default=None, ge=0)


class AcceptUntracked(BaseModel):
    allergens: Allergens
    understood: Literal[True] = Field(description="The user read the warning that these allergens are not checked")


class PlaceIn(BaseModel):
    confirmation_id: str


@router.post("/signup")
def signup(data: Signup, db=Depends(get_db)) -> TokenOut:
    signup_limit.hit()
    return TokenOut(token=auth.signup(db, data))


@router.post("/login")
def login(data: Login, db=Depends(get_db)) -> TokenOut:
    email_limit.hit(data.email.lower())
    login_limit.hit()
    return TokenOut(token=auth.login(db, data.email, data.password))


@router.post("/password", status_code=204)
def change_password(data: PasswordChange, token=Depends(web_token), db=Depends(get_db)):
    email_limit.hit(f"user {token.user_id}")  # so a borrowed screen cannot be used to guess the current one
    auth.change_password(db, token, data.current_password, data.new_password)


@router.post("/logout", status_code=204)
def logout(token=Depends(current_token), db=Depends(get_db)):
    token.revoked_at = clock.now()
    db.commit()


@router.post("/eval/token")
def eval_token(profile: Profile, db=Depends(get_db)) -> TokenOut:
    eval_limit.hit()
    return TokenOut(token=auth.create_eval_user(db, profile))


@router.post("/mcp-token")
def mcp_token(token=Depends(web_token), db=Depends(get_db)) -> TokenOut:
    """A token to paste into Claude Desktop, Cursor or another assistant."""
    value = auth.new_token(db, token.user_id, "mcp", days=30)
    db.commit()
    return TokenOut(token=value)


@router.get("/profile")
def get_profile(token=Depends(current_token), db=Depends(get_db)) -> Profile:
    return commerce.get_profile(db, token.user_id)


@router.put("/profile")
def put_profile(data: Profile, token=Depends(web_token), db=Depends(get_db)) -> Profile:
    return commerce.update_profile(db, token.user_id, data)


@router.post("/profile/accept-untracked-allergens", status_code=204)
def accept_untracked(data: AcceptUntracked, token=Depends(web_token), db=Depends(get_db)):
    commerce.accept_untracked(db, token.user_id, data.allergens)


@router.get("/limits")
def limits(token=Depends(current_token), db=Depends(get_db)) -> ChatLimits:
    return commerce.view_limits(db, token.user_id)


@router.post("/limits/reset", status_code=204)
def reset_limits(token=Depends(web_token), db=Depends(get_db)):
    commerce.reset_limits(db, token.user_id)


@router.get("/weather")
def city_weather(token=Depends(current_token), db=Depends(get_db)) -> dict | None:
    address = commerce.get_address(db, token.user_id)
    return weather.for_city(address.city, address.lat, address.lng)


@router.get("/restaurants")
def search(params: Annotated[SearchIn, Query()], token=Depends(current_token), db=Depends(get_db)) -> SearchOut:
    return commerce.search_restaurants(db, token.user_id, **params.model_dump())


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, token=Depends(current_token), db=Depends(get_db)) -> MenuOut:
    return commerce.get_menu(db, token.user_id, restaurant_id)


@router.get("/cart")
def view_cart(token=Depends(current_token), db=Depends(get_db)) -> CartOut:
    return commerce.view_cart(db, token.user_id)


@router.post("/cart")
def change_cart(data: CartChange, token=Depends(current_token), db=Depends(get_db)) -> CartOut:
    return commerce.add_to_cart(db, token.user_id, **data.model_dump())


@router.post("/orders/preview")
def preview(data: PreviewIn, token=Depends(current_token), db=Depends(get_db)) -> PreviewOut:
    return commerce.preview_order(db, token.user_id, data.max_total)


@router.get("/approvals/{confirmation_id}")
def view_approval(confirmation_id: str, token=Depends(web_token), db=Depends(get_db)) -> dict:
    return commerce.view_confirmation(db, token.user_id, confirmation_id)


@router.post("/approvals/{confirmation_id}", status_code=204)
def approve(confirmation_id: str, token=Depends(web_token), db=Depends(get_db)):
    commerce.approve(db, token.user_id, confirmation_id)


@router.post("/orders")
def place(data: PlaceIn, token=Depends(current_token), db=Depends(get_db)) -> OrderOut:
    return commerce.place_order(db, token.user_id, data.confirmation_id)


@router.get("/orders")
def orders(token=Depends(current_token), db=Depends(get_db)) -> list[OrderOut]:
    return commerce.list_orders(db, token.user_id)


@router.get("/orders/{order_id}")
def track(order_id: int, token=Depends(current_token), db=Depends(get_db)) -> OrderOut:
    return commerce.track_order(db, token.user_id, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: int, token=Depends(current_token), db=Depends(get_db)) -> OrderOut:
    return commerce.cancel_order(db, token.user_id, order_id)
