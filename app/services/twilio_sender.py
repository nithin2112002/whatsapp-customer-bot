"""Outbound WhatsApp messages via the Twilio REST API."""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Protocol

from .. import secrets_box
from .text import chunk_message

log = logging.getLogger(__name__)


class Sender(Protocol):
    def send(self, to: str, sender: str, body: str) -> None: ...


class WhatsAppSender:
    """`to` and `sender` are Twilio addresses like 'whatsapp:+919876543210'.
    Falls back to logging only when DRY_RUN is set or Twilio credentials are missing."""

    def __init__(self, settings, sid: str | None = None, token: str | None = None) -> None:
        self._sid = sid or settings.twilio_account_sid
        self._token = token or settings.twilio_auth_token
        self._dry = settings.dry_run or not (self._sid and self._token)
        self._client = None
        if self._dry:
            log.warning("WhatsAppSender in dry-run mode: messages are logged, not sent")

    def _get_client(self):
        if self._client is None:
            from twilio.rest import Client  # lazy import

            self._client = Client(self._sid, self._token)
        return self._client

    def send(self, to: str, sender: str, body: str) -> None:
        for chunk in chunk_message(body):
            if self._dry:
                log.info("[dry-run] %s -> %s: %s", sender, to, chunk)
                continue
            self._get_client().messages.create(from_=sender, to=to, body=chunk)


class SenderRouter:
    """Picks the right Twilio account for a business: its own credentials if the owner connected
    them, otherwise the operator's default sender."""

    _cache: dict[str, Sender] = {}

    def __init__(self, settings, default: Sender) -> None:
        self.settings = settings
        self.default = default

    def for_business(self, business: Any) -> Sender:
        if business is not None and getattr(business, "has_twilio", False):
            token = secrets_box.decrypt(self.settings.secret, business.twilio_auth_token_enc)
            if token:
                key = f"{business.twilio_account_sid}:{hashlib.sha256(token.encode()).hexdigest()[:12]}"
                if key not in self._cache:
                    self._cache[key] = WhatsAppSender(self.settings, business.twilio_account_sid, token)
                return self._cache[key]
            log.error("Could not decrypt Twilio token for business %s (SECRET_KEY changed?)", business.slug)
        return self.default


def verify_twilio_credentials(sid: str, token: str) -> bool:
    """True if Twilio accepts these credentials."""
    try:
        from twilio.rest import Client

        Client(sid, token).api.accounts(sid).fetch()
        return True
    except Exception:
        log.info("Twilio rejected credentials for %s", sid)
        return False
