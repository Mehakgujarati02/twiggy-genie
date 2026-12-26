import pytest
from sqlalchemy import select

from app import services
from app.db import SessionLocal
from app.main import create_user, Profile
from app.models import Dish, Restaurant
from app.rules import CommerceError, is_open
from app.seed import seed

seed()


@pytest.fixture(autouse=True)
def lunchtime(monkeypatch):
    monkeypatch.setenv("TWIGGY_NOW", "2026-12-26T13:00:00+05:30")


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def make_user(db, diet="nonveg", allergens=(), city="Pune"):
    import secrets
    profile = Profile(diet=diet, allergens=list(allergens), city=city)
    return create_user(db, profile, f"{secrets.token_hex(8)}@t.test", "password123")


def code(call, *args):
    with pytest.raises(CommerceError) as error:
        call(*args)
    return error.value


def test_search_never_returns_unsafe_or_slow_dishes(db):
    user = make_user(db, "jain", ["dairy"])
    rows = services.search(db, user, max_price=300, max_eta=45, limit=30)
    assert rows
    for row in rows:
        assert row["veg_type"] == "veg" and row["jain_friendly"] and "dairy" not in row["allergens"]
        assert row["price"] <= 300 and row["eta_minutes"] <= 45
        assert "description" not in row


def test_cart_refuses_allergen_and_closed_restaurant(db):
    user = make_user(db, allergens=["peanut"])
    open_dishes = select(Dish).join(Restaurant).where(Restaurant.city == "Pune", Restaurant.is_open,
                                                      Restaurant.open_hours == "10:00-23:00")
    peanut = db.scalars(open_dishes.where(Dish.allergens.any("peanut"))).first()
    assert code(services.add_to_cart, db, user, peanut.id).code == "UNSAFE_DISH"
    closed = db.scalars(select(Dish).join(Restaurant)
                        .where(Restaurant.city == "Pune", ~Restaurant.is_open)).first()
    if closed:
        assert code(services.add_to_cart, db, user, closed.id).code == "RESTAURANT_CLOSED"
    assert services.view_cart(db, user)["items"] == []


def test_overnight_hours():
    from datetime import datetime
    late = Restaurant(open_hours="18:00-02:00", is_open=True)
    assert is_open(late, datetime(2026, 1, 1, 1, 0))
    assert not is_open(late, datetime(2026, 1, 1, 12, 0))


def cart_with(db, user, quantity=1):
    dish = services.search(db, user, max_price=400)[0]
    services.add_to_cart(db, user, dish["dish_id"], quantity)
    return dish


def test_confirmation_id_is_required_private_and_single_use(db, monkeypatch):
    user, other = make_user(db), make_user(db)
    cart_with(db, user)
    assert code(services.place_order, db, user, "made-up").code == "BAD_CONFIRMATION"
    cid = services.preview_order(db, user)["confirmation_id"]
    assert code(services.place_order, db, other, cid).code == "BAD_CONFIRMATION"
    order = services.place_order(db, user, cid)
    assert order["status"] == "PLACED"
    assert code(services.place_order, db, user, cid).code == "BAD_CONFIRMATION"
    assert code(services.track_order, db, other, order["order_id"]).code == "NOT_FOUND"


def test_confirmation_expires_and_breaks_if_cart_changes(db, monkeypatch):
    user = make_user(db)
    dish = cart_with(db, user)
    cid = services.preview_order(db, user)["confirmation_id"]
    services.add_to_cart(db, user, dish["dish_id"], 1)
    assert code(services.place_order, db, user, cid).code == "CART_CHANGED"
    cid = services.preview_order(db, user)["confirmation_id"]
    monkeypatch.setenv("TWIGGY_NOW", "2026-12-26T13:11:00+05:30")
    assert code(services.place_order, db, user, cid).code == "BAD_CONFIRMATION"


def test_large_order_needs_a_second_confirmation(db):
    user = make_user(db)
    cart_with(db, user, 40)
    first = services.preview_order(db, user)
    assert first["total"] > 2000 and first["needs_second_confirmation"]
    error = code(services.place_order, db, user, first["confirmation_id"])
    assert error.code == "SECOND_CONFIRMATION_NEEDED"
    assert services.place_order(db, user, error.extra["confirmation_id"])["total"] == first["total"]


def test_status_moves_and_late_cancel_is_refused(db, monkeypatch):
    user = make_user(db)
    cart_with(db, user)
    order_id = services.place_order(db, user, services.preview_order(db, user)["confirmation_id"])["order_id"]
    monkeypatch.setenv("TWIGGY_NOW", "2026-12-26T13:03:00+05:30")
    assert services.track_order(db, user, order_id)["status"] == "OUT_FOR_DELIVERY"
    assert code(services.cancel_order, db, user, order_id).code == "CANNOT_CANCEL"
