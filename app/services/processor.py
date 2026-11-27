"""Background job for one webhook delivery: answer, send, then push the lead to the CRM."""
from __future__ import annotations

import logging

from ..models import Business, Lead
from .conversation import Inbound, handle_incoming
from .crm import build_crm, sync_lead

log = logging.getLogger(__name__)


def process_incoming(inbound: Inbound, *, session_factory, llm, sender, settings) -> None:
    """`sender` is a SenderRouter (picks the business's own Twilio account when it has one)."""
    try:
        with session_factory() as db:
            outcome = handle_incoming(db, llm, inbound, settings)
            if outcome is None:
                return

            business = db.get(Business, outcome.business_id) if outcome.business_id else None
            out_sender = sender.for_business(business)

            for reply in outcome.replies:
                try:
                    out_sender.send(outcome.to, outcome.sender, reply)
                except Exception:
                    log.exception("Failed to send WhatsApp reply to %s", outcome.to)

            if outcome.staff_alert and outcome.staff_number:
                try:  # note: WhatsApp only delivers this if staff messaged the number in the last 24h
                    out_sender.send(outcome.staff_number, outcome.sender, outcome.staff_alert)
                except Exception:
                    log.exception("Failed to alert staff %s", outcome.staff_number)

            if outcome.lead_id:
                lead = db.get(Lead, outcome.lead_id)
                if lead is not None:
                    sync_lead(db, lead, build_crm(settings, lead.business))
    except Exception:
        log.exception("Unhandled error processing message %s", inbound.message_sid)
