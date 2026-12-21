"""The weather in the user's city, as words to search for. It never picks a dish itself.

The page passes the words to the normal search, so diet, allergies, budget and time apply as always.
Only the city's centre point is sent to Open-Meteo, never anything about the user. If it fails, there is simply no suggestion.
"""
import time

import httpx

RAIN_CODES = {*range(51, 68), *range(80, 83), *range(95, 100)}  # WMO codes: drizzle, rain, showers, thunderstorms
KEEP, KEEP_FAILURE = 30 * 60, 5 * 60  # seconds
last_call = "not used yet"  # shown on /ready, because a host's log is not always at hand
cache: dict[str, tuple[float, dict | None]] = {}  # city -> (use until, answer)


def suggest(temperature: float, code: int) -> dict | None:
    """The rule: rain first, then heat, then cold. Ordinary weather suggests nothing."""
    if code in RAIN_CODES:
        return {"mood": "Rainy", "title": "Hot and crisp for a rainy day", "searches": ["vada", "bhaji", "manchurian", "khichdi"]}
    if temperature >= 32:
        return {"mood": "Hot", "title": "Light and cool for a hot day", "searches": ["salad", "custard", "rasmalai", "lemon rice"]}
    if temperature < 18:
        return {"mood": "Cool", "title": "Warm and filling for a cool day", "searches": ["khichdi", "dal makhani", "sambar", "biryani"]}
    return None


def fetch(lat: float, lng: float) -> tuple[float, int]:
    answer = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=3,
                       params={"latitude": round(lat, 2), "longitude": round(lng, 2), "current": "temperature_2m,weather_code"})
    answer.raise_for_status()
    now = answer.json()["current"]
    return now["temperature_2m"], now["weather_code"]


def for_city(city: str, lat: float, lng: float) -> dict | None:
    global last_call
    until, answer = cache.get(city, (0, None))
    if time.time() < until:
        return answer
    try:
        temperature, code = fetch(lat, lng)
        answer, keep = suggest(temperature, code), KEEP
        last_call = "ok"
        if answer:
            answer["temperature"] = round(temperature)
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
        last_call = type(error).__name__
        if isinstance(error, httpx.HTTPStatusError):
            last_call = f"status {error.response.status_code}: {error.response.text[:120]}"  # Open-Meteo says why, such as a used-up limit
        print("weather unavailable:", last_call, flush=True)
        answer, keep = None, KEEP_FAILURE
    cache[city] = (time.time() + keep, answer)
    return answer
