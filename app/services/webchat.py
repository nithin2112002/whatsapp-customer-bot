"""Chat without WhatsApp: used by the website's live demo and the dashboard's "test your bot" panel.

Runs the exact same pipeline as a real WhatsApp message (FAQ fast path, tools, lead capture), but
nothing is sent through Twilio and nothing is pushed to a CRM.
"""
from __future__ import annotations

import re

from . import crud
from .conversation import Inbound, handle_incoming
from .lead_logic import LEAD_FIELDS

_SESSION_RE = re.compile(r"[^A-Za-z0-9]")


def clean_session(raw: str | None) -> str:
    return _SESSION_RE.sub("", raw or "")[:16] or "default"


def run_chat(db, llm, settings, business, prefix: str, session: str | None, message: str) -> dict:
    """`prefix` is 'test' or 'demo' (see crud.SYNTHETIC_PREFIXES)."""
    sess = clean_session(session)
    phone = f"{prefix}:{business.id}:{sess}"  # <= 40 chars
    inbound = Inbound(
        from_number=phone,
        to_number=business.whatsapp_number or "web",
        body=message,
        message_sid=None,
        profile_name=None,
    )
    outcome = handle_incoming(db, llm, inbound, settings, business=business)
    customer = crud.find_customer(db, business.id, phone)
    lead = crud.get_open_lead(db, customer.id) if customer else None
    return {
        "session": sess,
        "replies": outcome.replies if outcome else [],
        "handoff": bool(customer and customer.handoff),
        "lead": (
            {"status": lead.status, **{f: getattr(lead, f) for f in LEAD_FIELDS if getattr(lead, f)}}
            if lead
            else None
        ),
    }
