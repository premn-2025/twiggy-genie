"""Accounts and tokens.

A token is a random string. Only its SHA-256 hash is stored, so a leaked database does not leak logins.
"web" tokens come from logging in. "mcp" tokens are for assistants: they can order, but they cannot
change the profile or approve an expensive order.
"""
import hashlib
import re
import secrets
import threading
import time
from datetime import timedelta
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from api import clock
from api.areas import AREAS
from api.db import SessionLocal
from api.errors import ServiceError
from api.models import Address, ApiToken, Cart, OrderingContext, Restaurant, User
from api.schemas import Profile, Signup
from api.vocab import normalise_allergens

# OWASP's minimum for argon2id. The library's default took seconds on Render's free CPU.
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
hashing = threading.Semaphore(2)  # each hash uses 19 MB, so a rush of logins must queue
DUMMY_HASH = hasher.hash("no such user")
# The most used passwords from the UK NCSC's list, keeping only those that have 8 characters, a letter and a number.
COMMON_PASSWORDS = set((Path(__file__).parent / "common_passwords.txt").read_text().split())
SHARED_LOGINS = {"veg@example.com", "nonveg@example.com"}  # the test logins in the README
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


def find_place(db, profile: Profile) -> dict:
    """The address columns for a profile: the chosen area, or the city centre if there is none."""
    city, lat, lng = city_centre(db, profile.city)
    area = None
    if profile.area:
        areas = AREAS.get(city, {})
        area = next((name for name in areas if name.lower() == profile.area.strip().lower()), None)
        if area is None:
            raise ServiceError("UNKNOWN_AREA", f"We don't know that area. Areas in {city}: {', '.join(areas) or 'none listed'}.", 422)
        lat, lng = areas[area]
    return {"city": city, "area": area, "line": " ".join(profile.address.split()), "lat": lat, "lng": lng}


def create_user(db, profile: Profile, email: str, password_hash: str | None, is_eval: bool) -> User:
    place = find_place(db, profile)
    user = User(email=email, password_hash=password_hash, is_eval=is_eval, diet=profile.diet,
                allergens=normalise_allergens(profile.allergens), budget=round(profile.budget * 100))
    db.add(user)
    db.flush()  # gives user.id
    db.add_all([Address(user_id=user.id, **place), Cart(user_id=user.id), OrderingContext(user_id=user.id)])
    return user


def check_password(password: str, email: str):
    """The rules for a new password. Old ones are not checked again at login."""
    plain = re.sub(r"[\W_]", "", password.lower())  # so "Password@1" is as common as "password1"
    email_name = re.sub(r"[\W_]", "", email.lower().partition("@")[0].partition("+")[0])
    problem = ""
    if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        problem = "Use a password with 8 or more characters, a letter and a number."
    elif plain in COMMON_PASSWORDS:
        problem = "That password is one of the most common ones, so it is easy to guess. Choose a different password."
    elif len(email_name) >= 3 and email_name in plain:  # a one or two letter name would rule out almost everything
        problem = "Choose a password that does not contain the name in your email."
    if problem:
        raise ServiceError("WEAK_PASSWORD", problem, 422)


def signup(db, data: Signup) -> str:
    check_password(data.password, data.email)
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


def change_password(db, token: ApiToken, current: str, new: str):
    """Set a new password, and log out everything else that uses this account, assistants included."""
    user = db.get(User, token.user_id)
    if user.email in SHARED_LOGINS:
        raise ServiceError("SHARED_LOGIN", "This is a shared test login, so its password can't be changed.", 403)
    try:
        with hashing:
            hasher.verify(user.password_hash, current)
    except VerifyMismatchError:
        raise ServiceError("BAD_LOGIN", "Your current password is not right.", 403)  # not 401: the login itself is still good
    if new == current:
        raise ServiceError("WEAK_PASSWORD", "The new password is the same as the old one.", 422)
    check_password(new, user.email)
    with hashing:
        user.password_hash = hasher.hash(new)
    db.execute(update(ApiToken).where(ApiToken.user_id == user.id, ApiToken.id != token.id, ApiToken.revoked_at.is_(None))
               .values(revoked_at=clock.now()))
    db.commit()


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
