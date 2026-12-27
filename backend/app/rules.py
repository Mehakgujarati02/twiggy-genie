"""Safety and business rules. Every entry point (API, MCP, Genie) goes through these."""
import math
import os
from datetime import datetime, time
from zoneinfo import ZoneInfo

from .models import Dish, Restaurant, User

IST = ZoneInfo("Asia/Kolkata")
SPEED_KMPH = 20
ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
DIET_VEG_TYPES = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


class CommerceError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def now() -> datetime:
    """TWIGGY_NOW (ISO time) freezes the clock for tests and evals. Do not set it in production."""
    fixed = os.getenv("TWIGGY_NOW")
    return datetime.fromisoformat(fixed).astimezone(IST) if fixed else datetime.now(IST)


def is_open(r: Restaurant, at: datetime | None = None) -> bool:
    start, end = (time.fromisoformat(part) for part in r.open_hours.split("-"))
    t = (at or now()).time()
    in_hours = start <= t < end if start < end else t >= start or t < end  # may cross midnight
    return r.is_open and (os.getenv("ENFORCE_HOURS", "1") == "0" or in_hours)


def eta_minutes(user: User, r: Restaurant, prep_minutes: int) -> int:
    lat1, lat2 = math.radians(user.lat), math.radians(r.lat)
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin(math.radians(r.lng - user.lng) / 2) ** 2)
    km = 2 * 6371 * math.asin(math.sqrt(a))
    return prep_minutes + math.ceil(km / SPEED_KMPH * 60)


def unsafe_reason(user: User, dish: Dish, also_avoid: set[str] = frozenset()) -> str | None:
    clash = (set(user.allergens) | also_avoid) & set(dish.allergens)
    if clash:
        return f"{dish.name} contains {', '.join(sorted(clash))}"
    if dish.veg_type not in DIET_VEG_TYPES[user.diet] or (user.diet == "jain" and not dish.jain_friendly):
        return f"{dish.name} does not fit a {user.diet} diet"
    return None


def check_orderable(user: User, dish: Dish, r: Restaurant, also_avoid: set[str] = frozenset()) -> None:
    if r.city != user.city:
        raise CommerceError("WRONG_CITY", f"{r.name} does not deliver to {user.city}")
    if not is_open(r):
        raise CommerceError("RESTAURANT_CLOSED", f"{r.name} is closed")
    if reason := unsafe_reason(user, dish, also_avoid):
        raise CommerceError("UNSAFE_DISH", reason)
