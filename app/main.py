"""FastAPI app: Twilio webhook + a small admin API for leads and handoffs."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload

from . import secrets_box
from .config import Settings, get_settings
from .database import get_db, get_engine, get_session_factory, init_db
from .models import Business, Customer, Lead, Message
from .schemas import HandoffOut, LeadOut, LeadStatusUpdate, StatsOut
from .security import api_key_ok, verify_twilio_signature
from .routers import account as account_router
from .routers import auth_routes, public
from .services import crud
from .services.conversation import Inbound
from .services.crm import build_crm, sync_lead
from .services.llm import AzureOpenAIClient, UnconfiguredLLM
from .services.processor import process_incoming
from .services.twilio_sender import SenderRouter, WhatsAppSender

log = logging.getLogger("whatsapp_bot")

EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
LEAD_STATUSES = {"collecting", "qualified", "contacted", "won", "lost"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if settings.auto_create_tables:
        init_db()
    app.state.settings = settings
    app.state.llm = AzureOpenAIClient(settings) if settings.llm_configured else UnconfiguredLLM()
    app.state.sender = WhatsAppSender(settings)
    if not settings.llm_configured:
        log.warning("Azure OpenAI not configured: the bot will answer with its fallback message")
    if not settings.secret_key:
        log.warning("SECRET_KEY is not set: logins and stored Twilio tokens will not survive a restart")
    yield


app = FastAPI(title="WhatsApp Customer Support Bot", lifespan=lifespan)
app.include_router(auth_routes.router)
app.include_router(public.router)
app.include_router(account_router.router)

WEB_DIR = Path(__file__).parent / "web"


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
    return response


# ---------------------------------------------------------------- website

@app.get("/", include_in_schema=False)
def landing_page() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/app", include_in_schema=False)
def dashboard_page() -> FileResponse:
    return FileResponse(WEB_DIR / "dashboard.html")


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


# ---------------------------------------------------------------- webhook

def _public_url(request: Request, settings: Settings) -> str:
    """The exact URL Twilio signed. Behind ngrok/proxies set PUBLIC_BASE_URL."""
    if settings.public_base_url:
        url = settings.public_base_url.rstrip("/") + request.url.path
        return f"{url}?{request.url.query}" if request.url.query else url
    return str(request.url)


def _auth_token_for(settings: Settings, to_number: str) -> str:
    """Which Twilio auth token signed this request: the business's own, else the operator's."""
    with get_session_factory()() as db:
        business = crud.get_business_by_number(db, to_number)
        if business is not None and business.has_twilio:
            return secrets_box.decrypt(settings.secret, business.twilio_auth_token_enc) or ""
    return settings.twilio_auth_token


@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request, background_tasks: BackgroundTasks) -> Response:
    settings: Settings = request.app.state.settings
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}

    if not params.get("From") or not params.get("To"):
        raise HTTPException(status_code=400, detail="Missing From/To")

    if settings.validate_twilio_signature:
        token = await run_in_threadpool(_auth_token_for, settings, params["To"])
        if not verify_twilio_signature(
            token,
            _public_url(request, settings),
            params,
            request.headers.get("X-Twilio-Signature"),
        ):
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")
    try:
        num_media = int(params.get("NumMedia", "0") or 0)
    except ValueError:
        num_media = 0

    inbound = Inbound(
        from_number=params["From"],
        to_number=params["To"],
        body=params.get("Body", ""),
        message_sid=params.get("MessageSid") or params.get("SmsMessageSid"),
        profile_name=params.get("ProfileName"),
        num_media=num_media,
    )
    # Reply asynchronously through the REST API: Twilio only waits ~15s for a webhook response,
    # and an LLM call + CRM push can take longer than that.
    background_tasks.add_task(
        process_incoming,
        inbound,
        session_factory=get_session_factory(),
        llm=request.app.state.llm,
        sender=SenderRouter(settings, request.app.state.sender),
        settings=settings,
    )
    return Response(content=EMPTY_TWIML, media_type="application/xml")


@app.get("/health")
def health() -> dict:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


# ---------------------------------------------------------------- admin API

def require_admin(x_api_key: str | None = Header(default=None)) -> None:
    expected = get_settings().admin_api_key
    if not expected:
        raise HTTPException(status_code=503, detail="Admin API disabled: set ADMIN_API_KEY")
    if not api_key_ok(expected, x_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")


admin = Depends(require_admin)


def _load_lead(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id, options=[joinedload(Lead.business)])
    if lead is None:
        raise HTTPException(404, "Lead not found")
    return lead


@app.get("/api/leads", response_model=list[LeadOut], dependencies=[admin])
def list_leads(
    status: str | None = None,
    business: str | None = Query(None, description="business slug"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = crud.real_leads_only(select(Lead)).options(joinedload(Lead.business))
    stmt = stmt.order_by(Lead.id.desc()).limit(limit).offset(offset)
    if status:
        stmt = stmt.where(Lead.status == status)
    if business:
        stmt = stmt.join(Business, Business.id == Lead.business_id).where(Business.slug == business)
    return db.scalars(stmt).all()


@app.get("/api/leads/{lead_id}", response_model=LeadOut, dependencies=[admin])
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = _load_lead(db, lead_id)
    return lead


@app.patch("/api/leads/{lead_id}", response_model=LeadOut, dependencies=[admin])
def update_lead_status(lead_id: int, body: LeadStatusUpdate, db: Session = Depends(get_db)):
    if body.status not in LEAD_STATUSES:
        raise HTTPException(422, f"status must be one of {sorted(LEAD_STATUSES)}")
    lead = _load_lead(db, lead_id)
    lead.status = body.status
    db.commit()
    return lead


@app.post("/api/leads/{lead_id}/sync", response_model=LeadOut, dependencies=[admin])
def resync_lead(lead_id: int, request: Request, db: Session = Depends(get_db)):
    """Retry a failed CRM push."""
    lead = _load_lead(db, lead_id)
    sync_lead(db, lead, build_crm(request.app.state.settings, lead.business))
    return lead


@app.get("/api/handoffs", response_model=list[HandoffOut], dependencies=[admin])
def list_handoffs(db: Session = Depends(get_db)):
    """Customers currently waiting on a human."""
    return db.scalars(select(Customer).where(Customer.handoff.is_(True)).order_by(Customer.last_seen_at.desc())).all()


@app.post("/api/customers/{customer_id}/resume", dependencies=[admin])
def resume_bot(customer_id: int, db: Session = Depends(get_db)) -> dict:
    """Hand the conversation back to the bot after a human has dealt with it."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(404, "Customer not found")
    customer.handoff = False
    db.commit()
    return {"ok": True}


@app.get("/api/stats", response_model=StatsOut, dependencies=[admin])
def stats(db: Session = Depends(get_db)):
    by_status = dict(db.execute(select(Lead.status, func.count()).group_by(Lead.status)).all())
    return StatsOut(
        customers=db.scalar(select(func.count()).select_from(Customer)) or 0,
        messages=db.scalar(select(func.count()).select_from(Message)) or 0,
        leads_by_status=by_status,
    )
