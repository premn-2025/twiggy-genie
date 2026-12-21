"""Safe Table routes. The host uses their web login. A guest sends the token they got when they joined."""
from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field

from api import auth, table
from api.auth import get_db, web_token
from api.errors import ServiceError
from api.models import GroupMember
from api.schemas import Allergens, Diet, OrderOut, TokenOut

router = APIRouter(prefix="/api/tables")
start_limit = auth.RateLimit(6)  # for each host
join_limit = auth.RateLimit(20)  # for each table
change_limit = auth.RateLimit(60)  # for each person


class TableIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    host_name: str = Field(min_length=1, max_length=24)
    max_eta_min: int | None = Field(default=None, ge=10, le=180)


class PersonLimits(BaseModel):
    diet: Diet
    allergens: Allergens = []
    budget: float = Field(ge=50, le=100000, description="The most this person will pay, in rupees")


class Guest(PersonLimits):
    name: str = Field(min_length=1, max_length=24)


class RestaurantIn(BaseModel):
    restaurant_id: str
    replace: bool = Field(default=False, description="The host accepts that everyone's dishes are removed")


class ItemIn(BaseModel):
    dish_id: str
    shared: bool = False


class EatingIn(BaseModel):
    eating: bool


class QuantityIn(BaseModel):
    quantity: int = Field(ge=1, le=10)


class PlaceIn(BaseModel):
    confirmation_id: str


def visitor(table_id: str, authorization: str = Header(default=""), x_table_token: str = Header(default=""), db=Depends(get_db)) -> GroupMember | None:
    """The member asking, or None for someone who only has the link."""
    login = auth.find_token(db, authorization.partition(" ")[2]) if authorization else None
    return table.member_from(db, table_id, login.user_id if login and login.kind == "web" else None, x_table_token)


def member(found: GroupMember | None = Depends(visitor)) -> GroupMember:
    if found is None:
        raise ServiceError("NOT_JOINED", "Join this table first.", 401)
    return found


def changer(found: GroupMember = Depends(member)) -> GroupMember:
    change_limit.hit(str(found.id))
    return found


@router.post("")
def start(data: TableIn, token=Depends(web_token), db=Depends(get_db)) -> dict:
    start_limit.hit(str(token.user_id))
    return {"id": table.start(db, token.user_id, data.name, data.host_name, data.max_eta_min)}


@router.get("")
def mine(token=Depends(web_token), db=Depends(get_db)) -> list[dict]:
    return table.open_tables(db, token.user_id)


@router.get("/{table_id}")
def view(table_id: str, me=Depends(visitor), db=Depends(get_db)) -> dict:
    return table.view(db, table_id, me)


@router.post("/{table_id}/join")
def join(table_id: str, data: Guest, db=Depends(get_db)) -> TokenOut:
    join_limit.hit(table_id)
    return TokenOut(token=table.join(db, table_id, **data.model_dump()))


@router.put("/{table_id}/me", status_code=204)
def change_limits(data: PersonLimits, me=Depends(changer), db=Depends(get_db)):
    table.change_limits(db, me, **data.model_dump())


@router.delete("/{table_id}/members/{member_id}", status_code=204)
def leave(member_id: int, me=Depends(changer), db=Depends(get_db)):
    table.leave(db, me, member_id)


@router.get("/{table_id}/restaurants")
def restaurants(me=Depends(member), db=Depends(get_db)) -> dict:
    return table.find_restaurants(db, me)


@router.post("/{table_id}/restaurant", status_code=204)
def choose(data: RestaurantIn, me=Depends(changer), db=Depends(get_db)):
    table.choose_restaurant(db, me, data.restaurant_id, data.replace)


@router.get("/{table_id}/menu")
def menu(me=Depends(member), db=Depends(get_db)) -> list[dict]:
    return table.menu(db, me)


@router.post("/{table_id}/items", status_code=204)
def add_item(data: ItemIn, me=Depends(changer), db=Depends(get_db)):
    table.add_item(db, me, data.dish_id, data.shared)


@router.post("/{table_id}/items/{item_id}/eating", status_code=204)
def set_eating(item_id: int, data: EatingIn, me=Depends(changer), db=Depends(get_db)):
    table.set_eating(db, me, item_id, data.eating)


@router.post("/{table_id}/items/{item_id}/quantity", status_code=204)
def set_quantity(item_id: int, data: QuantityIn, me=Depends(changer), db=Depends(get_db)):
    table.set_quantity(db, me, item_id, data.quantity)


@router.post("/{table_id}/preview")
def preview(me=Depends(changer), db=Depends(get_db)) -> dict:
    return table.preview(db, me)


@router.post("/{table_id}/order")
def place(data: PlaceIn, me=Depends(changer), db=Depends(get_db)) -> OrderOut:
    return table.place(db, me, data.confirmation_id)
