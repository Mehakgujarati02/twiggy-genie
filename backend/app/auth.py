import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Restaurant, Token, User

hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    db.add(Token(token_hash=_digest(token), user_id=user.id, expires_at=expires))
    return token


def user_for_token(db: Session, token: str) -> User | None:
    row = db.get(Token, _digest(token))
    if row is None or row.expires_at < datetime.now(timezone.utc):
        return None
    return db.get(User, row.user_id)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    user = user_for_token(db, creds.credentials) if creds else None
    if user is None:
        raise HTTPException(401, "Missing or invalid token")
    return user


def city_centre(db: Session, city: str) -> tuple[float, float]:
    """Default delivery point: the average location of the city's restaurants."""
    lat, lng = db.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(Restaurant.city == city)
    ).one()
    if lat is None:
        raise HTTPException(422, f"Twiggy does not deliver in {city!r}")
    return lat, lng
