"""Tenant API: everything a signed-in business owner can do, scoped to their own businesses."""
from __future__ import annotations

import csv
import io
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .. import secrets_box
from ..config import get_settings
from ..database import get_db
from ..deps import current_account, owned_business
from ..models import Account, Business, Customer, Faq, Lead, Message, Product
from ..schemas import (
    BusinessIn,
    BusinessOut,
    ChatIn,
    ChatOut,
    ConversationOut,
    FaqIn,
    FaqOut,
    HandoffOut,
    LeadOut,
    LeadStatusUpdate,
    MessageOut,
    ProductIn,
    ProductOut,
    TwilioIn,
)
from ..services import crud
from ..services.crm import build_crm, sync_lead
from ..services.templates import CATEGORY_DEFAULTS
from ..services.text import normalize_whatsapp
from ..services.twilio_sender import verify_twilio_credentials
from ..services.webchat import run_chat

router = APIRouter(prefix="/api/me", tags=["account"])

MAX_FAQS = 200
MAX_PRODUCTS = 500
LEAD_STATUSES = {"collecting", "qualified", "contacted", "won", "lost"}
_NUMBER_RE = re.compile(r"^whatsapp:\+\d{8,15}$")
_SID_RE = re.compile(r"^AC[0-9a-fA-F]{32}$")


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "business"
    return f"{base}-{secrets.token_hex(3)}"


def _apply_profile(b: Business, data: BusinessIn) -> None:
    defaults = CATEGORY_DEFAULTS[data.category]
    b.name = data.name.strip()
    b.category = data.category
    b.persona = data.persona
    b.greeting = data.greeting
    b.currency = data.currency.strip().upper() or "INR"
    b.required_lead_fields = data.required_lead_fields or defaults["required_lead_fields"]
    b.lead_hints = data.lead_hints if data.lead_hints is not None else defaults["lead_hints"]
    b.staff_whatsapp = normalize_whatsapp(data.staff_whatsapp) if data.staff_whatsapp else None
    b.crm_webhook_url = data.crm_webhook_url


@router.get("")
def me(request: Request, account: Account = Depends(current_account)) -> dict:
    s = get_settings()
    base = (s.public_base_url or str(request.base_url)).rstrip("/")
    return {"email": account.email, "webhook_url": f"{base}/webhook/whatsapp"}


# ------------------------------------------------------------------ businesses

@router.get("/businesses", response_model=list[BusinessOut])
def list_businesses(account: Account = Depends(current_account), db: Session = Depends(get_db)):
    return db.scalars(select(Business).where(Business.account_id == account.id).order_by(Business.id)).all()


@router.post("/businesses", response_model=BusinessOut, status_code=201)
def create_business(body: BusinessIn, account: Account = Depends(current_account), db: Session = Depends(get_db)):
    count = len(db.scalars(select(Business.id).where(Business.account_id == account.id)).all())
    if count >= get_settings().max_businesses_per_account:
        raise HTTPException(403, "Business limit reached for this account")
    b = Business(account_id=account.id, slug=_slugify(body.name), active=True)
    _apply_profile(b, body)
    db.add(b)
    db.commit()
    return b


@router.get("/businesses/{business_id}", response_model=BusinessOut)
def get_business(b: Business = Depends(owned_business)):
    return b


@router.put("/businesses/{business_id}", response_model=BusinessOut)
def update_business(body: BusinessIn, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    _apply_profile(b, body)
    db.commit()
    return b


@router.delete("/businesses/{business_id}", status_code=204)
def delete_business(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    # Explicit cleanup so it also works on SQLite (which doesn't enforce ON DELETE CASCADE by default).
    customer_ids = select(Customer.id).where(Customer.business_id == b.id)
    db.execute(delete(Message).where(Message.customer_id.in_(customer_ids)))
    db.execute(delete(Lead).where(Lead.business_id == b.id))
    db.execute(delete(Customer).where(Customer.business_id == b.id))
    db.delete(b)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------------ WhatsApp (Twilio) connection

@router.put("/businesses/{business_id}/twilio", response_model=BusinessOut)
def connect_twilio(body: TwilioIn, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    sid, token = body.account_sid.strip(), body.auth_token.strip()
    number = normalize_whatsapp(body.whatsapp_number)
    if not _SID_RE.match(sid):
        raise HTTPException(422, "Account SID should look like ACxxxxxxxx… (34 characters)")
    if not _NUMBER_RE.match(number):
        raise HTTPException(422, "WhatsApp number must be in international format, e.g. +919876543210")
    other = db.scalar(select(Business.id).where(Business.whatsapp_number == number, Business.id != b.id))
    if other:
        raise HTTPException(409, "That WhatsApp number is already connected to another business")
    if not verify_twilio_credentials(sid, token):
        raise HTTPException(400, "Twilio rejected these credentials. Check the Account SID and Auth Token.")
    b.twilio_account_sid = sid
    b.twilio_auth_token_enc = secrets_box.encrypt(get_settings().secret, token)
    b.whatsapp_number = number
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That WhatsApp number is already connected to another business")
    return b


@router.delete("/businesses/{business_id}/twilio", response_model=BusinessOut)
def disconnect_twilio(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    b.twilio_account_sid = None
    b.twilio_auth_token_enc = None
    b.whatsapp_number = None
    db.commit()
    return b


# ------------------------------------------------------------------ FAQs

@router.get("/businesses/{business_id}/faqs", response_model=list[FaqOut])
def list_faqs(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    return crud.list_faqs(db, b.id)


@router.post("/businesses/{business_id}/faqs", response_model=FaqOut, status_code=201)
def create_faq(body: FaqIn, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    if len(crud.list_faqs(db, b.id)) >= MAX_FAQS:
        raise HTTPException(403, f"FAQ limit ({MAX_FAQS}) reached")
    faq = Faq(business_id=b.id, **body.model_dump())
    db.add(faq)
    db.commit()
    return faq


def _own_faq(db: Session, b: Business, faq_id: int) -> Faq:
    faq = db.get(Faq, faq_id)
    if faq is None or faq.business_id != b.id:
        raise HTTPException(404, "FAQ not found")
    return faq


@router.put("/businesses/{business_id}/faqs/{faq_id}", response_model=FaqOut)
def update_faq(faq_id: int, body: FaqIn, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    faq = _own_faq(db, b, faq_id)
    for k, v in body.model_dump().items():
        setattr(faq, k, v)
    db.commit()
    return faq


@router.delete("/businesses/{business_id}/faqs/{faq_id}", status_code=204)
def delete_faq(faq_id: int, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    db.delete(_own_faq(db, b, faq_id))
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------------ catalog

@router.get("/businesses/{business_id}/products", response_model=list[ProductOut])
def list_products(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    return db.scalars(select(Product).where(Product.business_id == b.id).order_by(Product.id)).all()


@router.post("/businesses/{business_id}/products", response_model=ProductOut, status_code=201)
def create_product(body: ProductIn, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    existing = db.scalars(select(Product.id).where(Product.business_id == b.id)).all()
    if len(existing) >= MAX_PRODUCTS:
        raise HTTPException(403, f"Catalog limit ({MAX_PRODUCTS}) reached")
    product = Product(business_id=b.id, **body.model_dump())
    db.add(product)
    db.commit()
    return product


def _own_product(db: Session, b: Business, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None or product.business_id != b.id:
        raise HTTPException(404, "Product not found")
    return product


@router.put("/businesses/{business_id}/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int, body: ProductIn, b: Business = Depends(owned_business), db: Session = Depends(get_db)
):
    product = _own_product(db, b, product_id)
    for k, v in body.model_dump().items():
        setattr(product, k, v)
    db.commit()
    return product


@router.delete("/businesses/{business_id}/products/{product_id}", status_code=204)
def delete_product(product_id: int, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    db.delete(_own_product(db, b, product_id))
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------------ leads

def _leads_stmt(b: Business, status: str | None):
    stmt = select(Lead).options(joinedload(Lead.business)).where(Lead.business_id == b.id)
    stmt = crud.real_leads_only(stmt)
    if status:
        stmt = stmt.where(Lead.status == status)
    return stmt.order_by(Lead.id.desc())


@router.get("/businesses/{business_id}/leads", response_model=list[LeadOut])
def list_leads(
    status: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    b: Business = Depends(owned_business),
    db: Session = Depends(get_db),
):
    return db.scalars(_leads_stmt(b, status).limit(limit).offset(offset)).all()


@router.get("/businesses/{business_id}/leads.csv")
def export_leads(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    cols = ["id", "created_at", "status", "name", "phone", "email", "interest", "budget", "timeline", "location", "notes"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for lead in db.scalars(_leads_stmt(b, None)).all():
        # Prefix cells that start with =,+,-,@ so spreadsheets don't execute customer-supplied text.
        row = [getattr(lead, c) for c in cols]
        w.writerow([("'" + v) if isinstance(v, str) and v[:1] in "=+-@" else v for v in row])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="leads-{b.slug}.csv"'},
    )


def _own_lead(db: Session, b: Business, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id, options=[joinedload(Lead.business)])
    if lead is None or lead.business_id != b.id:
        raise HTTPException(404, "Lead not found")
    return lead


@router.patch("/businesses/{business_id}/leads/{lead_id}", response_model=LeadOut)
def update_lead_status(
    lead_id: int, body: LeadStatusUpdate, b: Business = Depends(owned_business), db: Session = Depends(get_db)
):
    if body.status not in LEAD_STATUSES:
        raise HTTPException(422, f"status must be one of {sorted(LEAD_STATUSES)}")
    lead = _own_lead(db, b, lead_id)
    lead.status = body.status
    db.commit()
    return lead


@router.post("/businesses/{business_id}/leads/{lead_id}/sync", response_model=LeadOut)
def resync_lead(
    lead_id: int, request: Request, b: Business = Depends(owned_business), db: Session = Depends(get_db)
):
    lead = _own_lead(db, b, lead_id)
    sync_lead(db, lead, build_crm(request.app.state.settings, b))
    return lead


# ------------------------------------------------------------------ conversations & handoffs

@router.get("/businesses/{business_id}/conversations", response_model=list[ConversationOut])
def conversations(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    return crud.list_conversations(db, b.id)


@router.get("/businesses/{business_id}/conversations/{customer_id}", response_model=list[MessageOut])
def conversation_messages(
    customer_id: int, b: Business = Depends(owned_business), db: Session = Depends(get_db)
):
    customer = db.get(Customer, customer_id)
    if customer is None or customer.business_id != b.id or crud.is_synthetic(customer.phone):
        raise HTTPException(404, "Conversation not found")
    rows = db.scalars(
        select(Message).where(Message.customer_id == customer.id).order_by(Message.id.desc()).limit(200)
    ).all()
    return list(reversed(rows))


@router.get("/businesses/{business_id}/handoffs", response_model=list[HandoffOut])
def handoffs(b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    return db.scalars(
        select(Customer)
        .where(Customer.business_id == b.id, Customer.handoff.is_(True))
        .order_by(Customer.last_seen_at.desc())
    ).all()


@router.post("/businesses/{business_id}/customers/{customer_id}/resume")
def resume_bot(customer_id: int, b: Business = Depends(owned_business), db: Session = Depends(get_db)) -> dict:
    customer = db.get(Customer, customer_id)
    if customer is None or customer.business_id != b.id:
        raise HTTPException(404, "Customer not found")
    customer.handoff = False
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ test chat

@router.post("/businesses/{business_id}/test-chat", response_model=ChatOut)
def test_chat(body: ChatIn, request: Request, b: Business = Depends(owned_business), db: Session = Depends(get_db)):
    """Talk to your bot exactly as a customer would. Nothing is sent via Twilio or pushed to your CRM."""
    return run_chat(db, request.app.state.llm, get_settings(), b, "test", body.session, body.message)
