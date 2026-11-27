"""Public endpoints for the marketing site: list demo businesses and chat with them."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Business
from ..ratelimit import RateLimiter
from ..schemas import ChatIn, ChatOut
from ..services.webchat import run_chat
from .auth_routes import client_ip

router = APIRouter(prefix="/api/public", tags=["public"])

_demo_limiter: RateLimiter | None = None


def _limiter() -> RateLimiter:
    global _demo_limiter
    if _demo_limiter is None:
        _demo_limiter = RateLimiter(get_settings().demo_messages_per_hour, 3600)
    return _demo_limiter


@router.get("/config")
def public_config() -> dict:
    s = get_settings()
    return {"signup_enabled": s.signup_enabled, "demo_enabled": s.demo_enabled}


@router.get("/demos")
def list_demos(db: Session = Depends(get_db)) -> list[dict]:
    if not get_settings().demo_enabled:
        return []
    rows = db.scalars(
        select(Business).where(Business.public_demo.is_(True), Business.active.is_(True)).order_by(Business.id)
    ).all()
    return [{"slug": b.slug, "name": b.name, "category": b.category, "greeting": b.greeting} for b in rows]


@router.post("/demos/{slug}/chat", response_model=ChatOut)
def demo_chat(slug: str, body: ChatIn, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.demo_enabled:
        raise HTTPException(404, "Demo disabled")
    business = db.scalar(
        select(Business).where(Business.slug == slug, Business.public_demo.is_(True), Business.active.is_(True))
    )
    if business is None:
        raise HTTPException(404, "Demo not found")
    if not _limiter().allow(client_ip(request)):
        raise HTTPException(429, "Demo limit reached. Create a free account to keep chatting.")
    return run_chat(db, request.app.state.llm, settings, business, "demo", body.session, body.message)
