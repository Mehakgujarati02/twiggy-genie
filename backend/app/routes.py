from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import services
from .auth import current_user
from .db import get_db
from .models import User

router = APIRouter(prefix="/api")


class CartAdd(BaseModel):
    dish_id: str
    quantity: int = Field(1, ge=-50, le=50)
    replace_cart: bool = False
    exclude_allergens: list[str] | None = None


class Place(BaseModel):
    confirmation_id: str


@router.get("/search")
def search(query: str | None = None, cuisine: str | None = None, veg_only: bool = False,
           max_price: int | None = None, min_rating: float | None = None, max_eta: int | None = None,
           min_spice: int | None = None, max_spice: int | None = None,
           exclude_allergens: list[str] | None = Query(None), limit: int = 10,
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.search(db, user, query, cuisine, veg_only, max_price, min_rating, max_eta,
                           min_spice, max_spice, exclude_allergens, limit)


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.menu(db, user, restaurant_id)


@router.get("/cart")
def view_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.view_cart(db, user)


@router.post("/cart")
def add_to_cart(body: CartAdd, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.add_to_cart(db, user, **body.model_dump())


@router.post("/orders/preview")
def preview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.preview_order(db, user)


@router.post("/orders", status_code=201)
def place(body: Place, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.place_order(db, user, body.confirmation_id)


@router.get("/orders/{order_id}")
def track(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.track_order(db, user, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.cancel_order(db, user, order_id)
