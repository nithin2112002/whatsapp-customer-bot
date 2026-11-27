"""Database helpers."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Business, Customer, Faq, Lead, Message, Product
from ..timeutil import utcnow
from .text import normalize_whatsapp, strip_whatsapp_prefix

OPEN_LEAD_STATUSES = ("collecting", "qualified")
# Website demo / dashboard test chats use these phone prefixes; they never reach the CRM or lead lists.
SYNTHETIC_PREFIXES = ("test:", "demo:")


def is_synthetic(phone: str | None) -> bool:
    return bool(phone) and phone.startswith(SYNTHETIC_PREFIXES)  # type: ignore[union-attr]


def real_leads_only(stmt):
    for prefix in SYNTHETIC_PREFIXES:
        stmt = stmt.where(~Lead.phone.like(f"{prefix}%"))
    return stmt


def get_business_by_number(db: Session, number: str) -> Business | None:
    return db.scalar(
        select(Business).where(
            Business.whatsapp_number == normalize_whatsapp(number), Business.active.is_(True)
        )
    )


def get_business_by_slug(db: Session, slug: str) -> Business | None:
    if not slug:
        return None
    return db.scalar(select(Business).where(Business.slug == slug, Business.active.is_(True)))


def get_or_create_customer(db: Session, business: Business, phone: str, profile_name: str | None) -> Customer:
    stmt = select(Customer).where(Customer.business_id == business.id, Customer.phone == phone)
    customer = db.scalar(stmt)
    if customer is None:
        customer = Customer(business_id=business.id, phone=phone, profile_name=profile_name)
        db.add(customer)
        try:
            db.flush()
        except IntegrityError:  # two first messages raced; use the winner's row
            db.rollback()
            customer = db.scalar(stmt)
            assert customer is not None
    else:
        customer.last_seen_at = utcnow()
        if profile_name and customer.profile_name != profile_name:
            customer.profile_name = profile_name
    return customer


def recent_history(db: Session, customer_id: int, limit: int) -> list[dict]:
    rows = db.scalars(
        select(Message).where(Message.customer_id == customer_id).order_by(Message.id.desc()).limit(limit)
    ).all()
    return [{"role": m.role, "content": m.content} for m in reversed(rows)]


def save_message(db: Session, customer: Customer, role: str, content: str, sid: str | None = None) -> Message | None:
    """Persist a message. Returns None if `sid` was already stored (Twilio retried the webhook)."""
    msg = Message(customer_id=customer.id, role=role, content=content, twilio_sid=sid)
    db.add(msg)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return msg


def list_faqs(db: Session, business_id: int) -> list[Faq]:
    return list(db.scalars(select(Faq).where(Faq.business_id == business_id).order_by(Faq.id)))


def list_products(db: Session, business_id: int) -> list[Product]:
    return list(
        db.scalars(
            select(Product).where(Product.business_id == business_id, Product.available.is_(True)).order_by(Product.id)
        )
    )


def get_open_lead(db: Session, customer_id: int) -> Lead | None:
    return db.scalar(
        select(Lead)
        .where(Lead.customer_id == customer_id, Lead.status.in_(OPEN_LEAD_STATUSES))
        .order_by(Lead.id.desc())
        .limit(1)
    )


def get_or_create_open_lead(db: Session, business: Business, customer: Customer) -> Lead:
    lead = get_open_lead(db, customer.id)
    if lead is None:
        lead = Lead(
            business_id=business.id,
            customer_id=customer.id,
            phone=strip_whatsapp_prefix(customer.phone),
            status="collecting",
        )
        db.add(lead)
        db.flush()
    return lead


def find_customer(db: Session, business_id: int, phone: str) -> Customer | None:
    return db.scalar(select(Customer).where(Customer.business_id == business_id, Customer.phone == phone))


def list_conversations(db: Session, business_id: int, limit: int = 50) -> list[dict]:
    stmt = select(Customer).where(Customer.business_id == business_id)
    for prefix in SYNTHETIC_PREFIXES:
        stmt = stmt.where(~Customer.phone.like(f"{prefix}%"))
    customers = db.scalars(stmt.order_by(Customer.last_seen_at.desc()).limit(limit)).all()
    out = []
    for c in customers:
        last = db.scalar(select(Message).where(Message.customer_id == c.id).order_by(Message.id.desc()).limit(1))
        out.append(
            {
                "id": c.id,
                "phone": c.phone,
                "profile_name": c.profile_name,
                "handoff": c.handoff,
                "last_seen_at": c.last_seen_at,
                "last_message": (last.content[:140] if last else ""),
                "last_role": last.role if last else None,
            }
        )
    return out
