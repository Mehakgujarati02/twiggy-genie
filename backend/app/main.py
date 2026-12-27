import secrets
from contextlib import asynccontextmanager
from typing import Literal

from argon2.exceptions import VerificationError
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import city_centre, current_user, hasher, issue_token
from .db import get_db
from .mcp_server import RequireToken, mcp, mcp_app
from .models import User
from .routes import router
from .rules import CommerceError

@asynccontextmanager
async def lifespan(_):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(CommerceError)
def commerce_error(_, error: CommerceError):
    status = 404 if error.code == "NOT_FOUND" else 409
    return JSONResponse({"code": error.code, "message": error.message, **error.extra}, status)

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]


class Profile(BaseModel):
    diet: Diet
    allergens: list[Allergen] = []
    city: str
    budget: int = Field(500, gt=0)


class Signup(Profile):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    address: str = ""


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileOut(Profile):
    address: str


def create_user(db: Session, profile: Profile, email: str, password: str, address: str = "") -> User:
    lat, lng = city_centre(db, profile.city)
    user = User(
        email=email.lower(), password_hash=hasher.hash(password), address=address,
        lat=lat, lng=lng, **profile.model_dump(include=set(Profile.model_fields)),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "Email already registered")
    return user


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/auth/signup", status_code=201)
def signup(body: Signup, db: Session = Depends(get_db)):
    user = create_user(db, body, body.email, body.password, body.address)
    token = issue_token(db, user)
    db.commit()
    return {"token": token}


@app.post("/api/auth/login")
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    try:
        if user is None:
            raise VerificationError
        hasher.verify(user.password_hash, body.password)
    except VerificationError:
        raise HTTPException(401, "Wrong email or password")
    token = issue_token(db, user)
    db.commit()
    return {"token": token}


@app.post("/api/eval/token")
def eval_token(body: Profile, db: Session = Depends(get_db)):
    """Required by the competition: a fresh user for each call."""
    email = f"eval-{secrets.token_hex(8)}@twiggy.test"
    user = create_user(db, body, email, secrets.token_urlsafe(24))
    token = issue_token(db, user)
    db.commit()
    return {"token": token}


@app.get("/api/me", response_model=ProfileOut)
def me(user: User = Depends(current_user)):
    return ProfileOut.model_validate(user, from_attributes=True)


app.mount("/", RequireToken(mcp_app))
