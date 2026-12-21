"""Accounts and tokens.

A token is a random string. Only its SHA-256 hash is stored, so a leaked database does not leak logins.
"web" tokens come from logging in. "mcp" tokens are for assistants: they can order, but they cannot
change the profile or approve an expensive order.
"""
import hashlib
import secrets
import threading
import time
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from api import clock
from api.db import SessionLocal
from api.errors import ServiceError
from api.models import Address, ApiToken, Cart, OrderingContext, Restaurant, User
from api.schemas import Profile, Signup
from api.vocab import normalise_allergens

# OWASP's minimum for argon2id. The library's default took seconds on Render's free CPU.
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
hashing = threading.Semaphore(2)  # each hash uses 19 MB, so a rush of logins must queue
DUMMY_HASH = hasher.hash("no such user")
CITY_NAMES = {"bangalore": "bengaluru", "bombay": "mumbai", "madras": "chennai", "new delhi": "delhi"}


def get_db():
    with SessionLocal() as db:
        yield db


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(db, user_id: int, kind: str, days: int) -> str:
    token = secrets.token_urlsafe(32)
    db.add(ApiToken(user_id=user_id, kind=kind, token_hash=hash_token(token), expires_at=clock.now() + timedelta(days=days)))
    return token


def find_token(db, token: str) -> ApiToken | None:
    row = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(token)))
    if row is None or row.revoked_at or row.expires_at <= clock.now():
        return None
    return row


def city_centre(db, city: str):
    """The middle of a city's restaurants. Works for any dataset, with no hard-coded map."""
    wanted = CITY_NAMES.get(city.strip().lower(), city.strip().lower())
    row = db.execute(
        select(Restaurant.city, func.avg(Restaurant.lat), func.avg(Restaurant.lng))
        .where(func.lower(Restaurant.city) == wanted).group_by(Restaurant.city)
    ).first()
    if row is None:
        cities = ", ".join(db.scalars(select(Restaurant.city).distinct().order_by(Restaurant.city)))
        raise ServiceError("UNKNOWN_CITY", f"We do not deliver there. Cities: {cities}", 422)
    return row


def create_user(db, profile: Profile, email: str, password_hash: str | None, is_eval: bool) -> User:
    city, lat, lng = city_centre(db, profile.city)
    user = User(email=email, password_hash=password_hash, is_eval=is_eval, diet=profile.diet,
                allergens=normalise_allergens(profile.allergens), budget=round(profile.budget * 100))
    db.add(user)
    db.flush()  # gives user.id
    db.add_all([Address(user_id=user.id, city=city, lat=lat, lng=lng), Cart(user_id=user.id), OrderingContext(user_id=user.id)])
    return user


def signup(db, data: Signup) -> str:
    with hashing:
        password_hash = hasher.hash(data.password)
    try:
        user = create_user(db, data, data.email.lower(), password_hash, is_eval=False)
        token = new_token(db, user.id, "web", days=7)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ServiceError("EMAIL_TAKEN", "An account with this email already exists.")
    return token


def login(db, email: str, password: str) -> str:
    user = db.scalar(select(User).where(User.email == email.lower()))
    try:
        # Check a dummy hash for unknown emails, so timing does not reveal who has an account.
        with hashing:
            hasher.verify(user.password_hash if user and user.password_hash else DUMMY_HASH, password)
    except VerifyMismatchError:
        user = None
    if user is None or user.password_hash is None:
        raise ServiceError("BAD_LOGIN", "Wrong email or password.", 401)
    token = new_token(db, user.id, "web", days=7)
    db.commit()
    return token


def create_eval_user(db, profile: Profile) -> str:
    # Clear out old test users first, since anyone can create them.
    db.execute(delete(User).where(User.is_eval, User.created_at < clock.now() - timedelta(days=2)))
    user = create_user(db, profile, f"{secrets.token_hex(12)}@eval.invalid", None, is_eval=True)
    token = new_token(db, user.id, "mcp", days=1)
    db.commit()
    return token


# --- FastAPI dependencies ---

def current_token(authorization: str = Header(default=""), db=Depends(get_db)) -> ApiToken:
    scheme, _, token = authorization.partition(" ")
    row = find_token(db, token) if scheme.lower() == "bearer" else None
    if row is None:
        raise ServiceError("UNAUTHENTICATED", "Log in first.", 401)
    return row


def web_token(token: ApiToken = Depends(current_token)) -> ApiToken:
    if token.kind != "web":
        raise ServiceError("WEB_LOGIN_REQUIRED", "Only the user can do this, by logging in to the website.", 403)
    return token


class RateLimit:
    """At most `limit` calls a minute (or another time) for each key. Kept in memory, which is enough for one server.

    Keys are never IP addresses. Behind a proxy the address comes from X-Forwarded-For, which a caller can fake.
    """

    def __init__(self, limit: int, seconds: int = 60, message: str = "Too many requests. Try again in a minute."):
        self.limit, self.seconds, self.message = limit, seconds, message
        self.window, self.counts, self.lock = 0, {}, threading.Lock()

    def hit(self, key: str = "everyone"):
        with self.lock:
            window = int(time.time() // self.seconds)
            if window != self.window:
                self.window, self.counts = window, {}
            self.counts[key] = self.counts.get(key, 0) + 1
            if self.counts[key] > self.limit:
                raise ServiceError("RATE_LIMITED", self.message, 429)
