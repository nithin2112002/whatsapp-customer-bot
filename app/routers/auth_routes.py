"""Signup / login."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import auth
from ..config import get_settings
from ..database import get_db
from ..models import Account
from ..ratelimit import RateLimiter
from ..schemas import SignupIn, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
auth_limiter = RateLimiter(limit=10, window_seconds=60)  # per client IP


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _throttle(request: Request) -> None:
    if not auth_limiter.allow(client_ip(request)):
        raise HTTPException(429, "Too many attempts. Try again in a minute.")


@router.post("/signup", response_model=TokenOut)
def signup(body: SignupIn, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.signup_enabled:
        raise HTTPException(403, "Signups are disabled")
    _throttle(request)
    email = body.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    if db.scalar(select(Account.id).where(Account.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    account = Account(email=email, password_hash=auth.hash_password(body.password))
    db.add(account)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    return TokenOut(token=auth.make_token(settings.secret, account.id), email=email)


@router.post("/login", response_model=TokenOut)
def login(body: SignupIn, request: Request, db: Session = Depends(get_db)):
    _throttle(request)
    email = body.email.strip().lower()
    account = db.scalar(select(Account).where(Account.email == email))
    # Always run one scrypt verification so response time doesn't reveal whether the email exists.
    ok = auth.verify_password(body.password, account.password_hash if account else auth.DUMMY_HASH)
    if account is None or not ok:
        raise HTTPException(401, "Incorrect email or password")
    return TokenOut(token=auth.make_token(get_settings().secret, account.id), email=email)
