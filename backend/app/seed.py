"""Load the dataset. Safe to run again: rows are updated by id."""
import json
from pathlib import Path

from .db import Base, SessionLocal, engine
from .models import Dish, Restaurant

DATA = Path(__file__).resolve().parents[2] / "data"


def seed() -> tuple[int, int]:
    Base.metadata.create_all(engine)
    restaurants = json.loads((DATA / "restaurants.json").read_text())
    dishes = json.loads((DATA / "dishes.json").read_text())
    with SessionLocal.begin() as db:
        for row in restaurants:
            db.merge(Restaurant(**row))
        db.flush()
        for row in dishes:
            db.merge(Dish(**row))
    return len(restaurants), len(dishes)


if __name__ == "__main__":
    print("Seeded %d restaurants, %d dishes" % seed())
