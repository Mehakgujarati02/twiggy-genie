import hashlib
import json
import os
import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .models import Avoidance, CartItem, Confirmation, Dish, Order, Restaurant, User
from .rules import ALLERGENS, CommerceError, check_orderable, eta_minutes, is_open, now, unsafe_reason

HIGH_VALUE = 2000
CONFIRM_TTL = timedelta(minutes=10)
MAX_QUANTITY = 50
STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def avoided(db: Session, user: User, more: list[str] | None = None) -> set[str]:
    """Save newly mentioned allergies and return all of the saved ones."""
    saved = set(db.scalars(select(Avoidance.allergen).where(Avoidance.user_id == user.id)))
    new = set(more or []) - saved
    if unknown := new - ALLERGENS:
        raise CommerceError("UNKNOWN_ALLERGEN", f"Use one of {sorted(ALLERGENS)}, not {sorted(unknown)}")
    if new:
        db.add_all(Avoidance(user_id=user.id, allergen=a) for a in new)
        db.commit()
    return saved | new


def _dish_out(user: User, d: Dish, r: Restaurant) -> dict:
    # Restaurant descriptions are deliberately left out: they are untrusted text.
    return {
        "dish_id": d.id, "name": d.name, "price": d.price, "veg_type": d.veg_type,
        "jain_friendly": d.jain_friendly, "spice_level": d.spice_level,
        "allergens": d.allergens, "rating": d.rating,
        "restaurant_id": r.id, "restaurant": r.name, "cuisine": r.cuisine,
        "eta_minutes": eta_minutes(user, r, d.prep_minutes),
    }


def search(db: Session, user: User, query: str | None = None, cuisine: str | None = None,
           veg_only: bool = False, max_price: int | None = None, min_rating: float | None = None,
           max_eta: int | None = None, min_spice: int | None = None, max_spice: int | None = None,
           exclude_allergens: list[str] | None = None, limit: int = 10) -> list[dict]:
    """Open restaurants in the user's city, and only dishes safe for this user."""
    q = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id).where(
        Restaurant.city == user.city, Restaurant.is_open)
    if query:
        q = q.where(Dish.name.icontains(query, autoescape=True) | Restaurant.name.icontains(query, autoescape=True))
    if cuisine:
        q = q.where(Restaurant.cuisine.icontains(cuisine, autoescape=True))
    if veg_only:
        q = q.where(Dish.veg_type == "veg")
    if max_price is not None:
        q = q.where(Dish.price <= max_price)
    if min_rating is not None:
        q = q.where(Dish.rating >= min_rating)
    if min_spice is not None:
        q = q.where(Dish.spice_level >= min_spice)
    if max_spice is not None:
        q = q.where(Dish.spice_level <= max_spice)
    avoid = avoided(db, user, exclude_allergens)
    out = []
    for d, r in db.execute(q.order_by(Dish.rating.desc(), Dish.price, Dish.id)):
        if is_open(r) and not unsafe_reason(user, d, avoid):
            row = _dish_out(user, d, r)
            if max_eta is None or row["eta_minutes"] <= max_eta:
                out.append(row)
    return out[: max(1, min(limit, 30))]


def menu(db: Session, user: User, restaurant_id: str) -> dict:
    r = db.get(Restaurant, restaurant_id)
    if r is None or r.city != user.city:
        raise CommerceError("NOT_FOUND", "No such restaurant in your city")
    avoid = avoided(db, user)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id))
    return {"restaurant_id": r.id, "name": r.name, "open": is_open(r),
            "dishes": [_dish_out(user, d, r) for d in dishes if not unsafe_reason(user, d, avoid)]}


def _lock_user(db: Session, user: User) -> None:
    """Serialise one user's cart and order changes until the transaction ends."""
    db.execute(select(User.id).where(User.id == user.id).with_for_update())


def _cart_rows(db: Session, user: User):
    return db.execute(
        select(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(CartItem.user_id == user.id).order_by(Dish.id)).all()


def view_cart(db: Session, user: User) -> dict:
    rows = _cart_rows(db, user)
    items = [{"dish_id": d.id, "name": d.name, "quantity": c.quantity, "price": d.price,
              "line_total": d.price * c.quantity} for c, d, _ in rows]
    total = sum(i["line_total"] for i in items)
    r = rows[0][2] if rows else None
    return {"restaurant_id": r and r.id, "restaurant": r and r.name, "items": items, "total": total,
            "eta_minutes": eta_minutes(user, r, max(d.prep_minutes for _, d, _ in rows)) if rows else None,
            "over_budget": total > user.budget}


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1, replace_cart: bool = False,
                exclude_allergens: list[str] | None = None) -> dict:
    """Adds `quantity` of a dish. A negative quantity removes some."""
    avoid = avoided(db, user, exclude_allergens)  # commits, so it must run before the lock
    _lock_user(db, user)
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise CommerceError("NOT_FOUND", "No such dish")
    item = db.get(CartItem, (user.id, dish_id))
    new_quantity = (item.quantity if item else 0) + quantity
    if quantity == 0 or new_quantity > MAX_QUANTITY:
        raise CommerceError("BAD_QUANTITY", f"Quantity must be non-zero and at most {MAX_QUANTITY} per dish")
    if quantity > 0:
        restaurant = db.get(Restaurant, dish.restaurant_id)
        check_orderable(user, dish, restaurant, avoid)
        rows = _cart_rows(db, user)
        if rows and rows[0][2].id != restaurant.id:
            if not replace_cart:
                raise CommerceError("DIFFERENT_RESTAURANT",
                                    f"The cart has items from {rows[0][2].name}. Replace it?")
            db.execute(delete(CartItem).where(CartItem.user_id == user.id))
            item, new_quantity = None, quantity
    if new_quantity <= 0:
        if item:
            db.delete(item)
    elif item:
        item.quantity = new_quantity
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=new_quantity))
    db.commit()
    return view_cart(db, user)


def _checked_cart(db: Session, user: User) -> tuple[dict, str]:
    """Re-run every rule, then fingerprint what the user is agreeing to."""
    rows = _cart_rows(db, user)
    if not rows:
        raise CommerceError("EMPTY_CART", "The cart is empty")
    avoid = avoided(db, user)
    for _, d, r in rows:
        check_orderable(user, d, r, avoid)
    cart = view_cart(db, user)
    agreed = [user.address, user.lat, user.lng, [(i["dish_id"], i["quantity"], i["price"]) for i in cart["items"]]]
    return cart, hashlib.sha256(json.dumps(agreed).encode()).hexdigest()


def _new_confirmation(db: Session, user: User, fingerprint: str, level: int) -> str:
    cid = secrets.token_urlsafe(16)
    db.add(Confirmation(id=cid, user_id=user.id, fingerprint=fingerprint, level=level,
                        expires_at=now() + CONFIRM_TTL))
    db.commit()
    return cid


def preview_order(db: Session, user: User) -> dict:
    cart, fingerprint = _checked_cart(db, user)
    return cart | {"address": user.address or f"{user.city} (city centre)",
                   "confirmation_id": _new_confirmation(db, user, fingerprint, 1),
                   "needs_second_confirmation": cart["total"] > HIGH_VALUE}


def place_order(db: Session, user: User, confirmation_id: str) -> dict:
    _lock_user(db, user)
    conf = db.get(Confirmation, confirmation_id)
    if conf is None or conf.user_id != user.id or conf.used or conf.expires_at < now():
        raise CommerceError("BAD_CONFIRMATION", "Confirmation id is invalid or expired. Preview again.")
    cart, fingerprint = _checked_cart(db, user)
    if fingerprint != conf.fingerprint:
        raise CommerceError("CART_CHANGED", "The cart changed after the preview. Preview again.")
    # Claim the id in one statement, so two simultaneous calls cannot both use it.
    claimed = db.execute(update(Confirmation).where(Confirmation.id == conf.id, Confirmation.used.is_(False))
                         .values(used=True).returning(Confirmation.id)).first()
    if not claimed:
        raise CommerceError("BAD_CONFIRMATION", "Confirmation id was already used")
    if cart["total"] > HIGH_VALUE and conf.level < 2:
        raise CommerceError(
            "SECOND_CONFIRMATION_NEEDED",
            f"The total is Rs {cart['total']}, above Rs {HIGH_VALUE}. Ask the user again.",
            confirmation_id=_new_confirmation(db, user, fingerprint, 2))
    order = Order(user_id=user.id, restaurant_id=cart["restaurant_id"], items=cart["items"],
                  total=cart["total"], eta_minutes=cart["eta_minutes"], created_at=now())
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    return _order_out(order)


def _order_out(o: Order) -> dict:
    """The simulator: status follows from time elapsed, so no background worker is needed."""
    step = int(os.getenv("SIM_STEP_SECONDS", "60"))
    index = min(int((now() - o.created_at).total_seconds() // step), len(STATUSES) - 1)
    return {"order_id": o.id, "status": "CANCELLED" if o.cancelled else STATUSES[max(index, 0)],
            "items": o.items, "total": o.total, "eta_minutes": o.eta_minutes}


def _own_order(db: Session, user: User, order_id: int) -> Order:
    order = db.get(Order, order_id, with_for_update=True)
    if order is None or order.user_id != user.id:
        raise CommerceError("NOT_FOUND", "No such order")
    return order


def track_order(db: Session, user: User, order_id: int) -> dict:
    return _order_out(_own_order(db, user, order_id))


def cancel_order(db: Session, user: User, order_id: int) -> dict:
    order = _own_order(db, user, order_id)
    status = _order_out(order)["status"]
    if status not in ("PLACED", "ACCEPTED"):
        raise CommerceError("CANNOT_CANCEL", f"An order that is {status} cannot be cancelled")
    order.cancelled = True
    db.commit()
    return _order_out(order)
