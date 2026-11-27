"""Shared FastAPI dependencies for the tenant (account) API."""
from __future__ import annotations

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from . import auth
from .config import get_settings
from .database import get_db
from .models import Account, Business


def current_account(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> Account:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    account_id = auth.read_token(get_settings().secret, authorization[7:].strip())
    account = db.get(Account, account_id) if account_id else None
    if account is None:
        raise HTTPException(401, "Invalid or expired token")
    return account


def owned_business(
    business_id: int, account: Account = Depends(current_account), db: Session = Depends(get_db)
) -> Business:
    """404 (not 403) for other tenants' businesses so ids can't be probed."""
    business = db.get(Business, business_id)
    if business is None or business.account_id != account.id:
        raise HTTPException(404, "Business not found")
    return business
