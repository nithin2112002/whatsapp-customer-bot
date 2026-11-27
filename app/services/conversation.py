"""One inbound WhatsApp message in, one Outcome (replies + follow-up work) out."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from . import crud
from .agent import FALLBACK_REPLY, TurnContext, run_turn
from .retrieval import best_faq_match
from .text import to_whatsapp_format

log = logging.getLogger(__name__)

MEDIA_REPLY = "Thanks for sharing! I can only read text messages for now. Could you type your question?"
RESUME_COMMANDS = {"/bot", "bot", "restart bot"}
RESUME_REPLY = "I'm back! How can I help you?"


@dataclass
class Inbound:
    from_number: str  # customer, e.g. "whatsapp:+9198..."
    to_number: str  # the business number they messaged
    body: str = ""
    message_sid: str | None = None
    profile_name: str | None = None
    num_media: int = 0


@dataclass
class Outcome:
    to: str
    sender: str
    business_id: int | None = None
    replies: list[str] = field(default_factory=list)
    lead_id: int | None = None  # lead that needs a CRM push
    staff_number: str | None = None
    staff_alert: str | None = None


def handle_incoming(db, llm, inbound: Inbound, settings, business=None) -> Outcome | None:
    """`business` is passed by the website demo / dashboard test chat. The WhatsApp webhook leaves it
    unset and the business is resolved from the number the customer messaged."""
    if business is None:
        business = crud.get_business_by_number(db, inbound.to_number) or crud.get_business_by_slug(
            db, settings.default_business_slug
        )
        if business is None:
            log.warning("No business configured for number %s", inbound.to_number)
            return None
        # A self-service tenant only receives traffic signed with its *own* Twilio credentials.
        if business.account_id is not None and not business.has_twilio:
            log.warning("Business %s has no Twilio credentials; ignoring webhook message", business.slug)
            return None

    out = Outcome(to=inbound.from_number, sender=inbound.to_number, business_id=business.id)
    body = (inbound.body or "").strip()
    if not body:
        if inbound.num_media > 0:
            out.replies = [MEDIA_REPLY]
            return out
        return None

    customer = crud.get_or_create_customer(db, business, inbound.from_number, inbound.profile_name)
    db.commit()
    history = crud.recent_history(db, customer.id, settings.history_window)
    if crud.save_message(db, customer, "user", body, inbound.message_sid) is None:
        log.info("Duplicate delivery of %s ignored", inbound.message_sid)
        return None

    # A human has taken over: store the message but stay quiet (unless the customer asks the bot back).
    if customer.handoff:
        if body.lower() in RESUME_COMMANDS:
            customer.handoff = False
            db.commit()
            crud.save_message(db, customer, "assistant", RESUME_REPLY)
            out.replies = [RESUME_REPLY]
            return out
        return None

    faqs = crud.list_faqs(db, business.id)

    # Fast path: near-exact FAQ question -> answer straight from the database, no LLM call.
    hit = best_faq_match(body, faqs, settings.faq_fast_path_threshold)
    if hit is not None:
        reply = to_whatsapp_format(hit.answer)
        crud.save_message(db, customer, "assistant", reply)
        out.replies = [reply]
        return out

    ctx = TurnContext(
        db=db,
        business=business,
        customer=customer,
        faqs=faqs,
        products=crud.list_products(db, business.id),
        lead=crud.get_open_lead(db, customer.id),
    )
    try:
        reply = run_turn(llm, ctx, history, body, is_first_contact=not history)
    except Exception:
        log.exception("Agent turn failed for %s", inbound.from_number)
        db.rollback()
        reply = FALLBACK_REPLY

    crud.save_message(db, customer, "assistant", reply)
    out.replies = [reply]
    out.lead_id = ctx.lead_to_sync
    if ctx.handoff_reason and business.staff_whatsapp:
        out.staff_number = business.staff_whatsapp
        out.staff_alert = (
            f"Customer {inbound.from_number} ({customer.profile_name or 'unknown'}) needs a human: "
            f"{ctx.handoff_reason}"
        )
    return out
