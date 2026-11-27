"""CRM integration: generic signed webhook (Zoho/Zapier/n8n/your own API) and HubSpot contacts.

Nothing here imports the ORM, so `sync_lead` works with any lead-like object and session-like `db`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import time
from typing import Any, Protocol

from ..timeutil import utcnow

log = logging.getLogger(__name__)


class CRMError(Exception):
    pass


class CRMClient(Protocol):
    def push_lead(self, payload: dict) -> str | None:
        """Create/update the lead in the CRM. Returns the CRM's record id if known."""


def lead_to_payload(lead: Any, business: Any) -> dict:
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {
        "event": "lead.updated",
        "source": "whatsapp",
        "lead_id": lead.id,
        "status": lead.status,
        "business": {"slug": business.slug, "name": business.name, "category": business.category},
        "contact": {"name": lead.name, "phone": lead.phone, "email": lead.email},
        "details": {
            "interest": lead.interest,
            "budget": lead.budget,
            "timeline": lead.timeline,
            "location": lead.location,
            "notes": lead.notes,
        },
        "created_at": iso(lead.created_at),
        "qualified_at": iso(getattr(lead, "qualified_at", None)),
        "crm_external_id": getattr(lead, "crm_external_id", None),
    }


def _request(method: str, url: str, *, retries: int = 3, backoff: float = 0.5,
             timeout: float = 10.0, ok_statuses: tuple[int, ...] = (), **kwargs):
    """HTTP with retry on network errors / 429 / 5xx. Other 4xx fail fast."""
    import httpx

    last = "unknown error"
    for attempt in range(retries):
        try:
            resp = httpx.request(method, url, timeout=timeout, **kwargs)
        except httpx.TransportError as exc:
            last = f"transport error: {exc}"
        else:
            if resp.status_code < 400 or resp.status_code in ok_statuses:
                return resp
            last = f"HTTP {resp.status_code}: {resp.text[:200]}"
            if resp.status_code != 429 and resp.status_code < 500:
                raise CRMError(last)
        if attempt < retries - 1:
            time.sleep(backoff * (2 ** attempt))
    raise CRMError(last)


def sign_body(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class WebhookCRM:
    """POSTs the lead as JSON. Receivers can verify `X-Signature` (HMAC-SHA256 of the raw body)
    and de-duplicate on `Idempotency-Key`."""

    def __init__(self, url: str, secret: str = "") -> None:
        self.url = url
        self.secret = secret

    def push_lead(self, payload: dict) -> str | None:
        body = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str).encode()
        headers = {
            "Content-Type": "application/json",
            "Idempotency-Key": f"lead-{payload['lead_id']}-{payload.get('status')}",
        }
        if self.secret:
            headers["X-Signature"] = sign_body(self.secret, body)
        resp = _request("POST", self.url, content=body, headers=headers)
        try:
            data = resp.json()
        except ValueError:
            return None
        if isinstance(data, dict):
            ext = data.get("id") or data.get("external_id")
            return str(ext) if ext else None
        return None


class HubSpotCRM:
    """Creates / updates a HubSpot contact (private-app token with crm.objects.contacts.write)."""

    BASE = "https://api.hubapi.com/crm/v3/objects/contacts"

    def __init__(self, token: str) -> None:
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    @staticmethod
    def _properties(payload: dict) -> dict:
        contact, d = payload["contact"], payload["details"]
        first, _, last = (contact.get("name") or "").partition(" ")
        summary = "; ".join(
            f"{k}: {v}" for k, v in d.items() if v
        )
        props = {
            "firstname": first or None,
            "lastname": last or None,
            "email": contact.get("email"),
            "phone": contact.get("phone"),
            "lifecyclestage": "lead",
            "message": f"[WhatsApp lead - {payload['business']['name']}] {summary}"[:1000],
        }
        return {k: v for k, v in props.items() if v}

    def push_lead(self, payload: dict) -> str | None:
        props = self._properties(payload)
        existing = payload.get("crm_external_id")
        if existing:
            _request("PATCH", f"{self.BASE}/{existing}", headers=self.headers, json={"properties": props})
            return str(existing)

        resp = _request("POST", self.BASE, headers=self.headers, json={"properties": props},
                        ok_statuses=(409,))
        if resp.status_code == 409:  # contact with this email already exists -> update it
            m = re.search(r"Existing ID:\s*(\d+)", resp.text)
            if not m:
                raise CRMError(f"HubSpot conflict without id: {resp.text[:200]}")
            _request("PATCH", f"{self.BASE}/{m.group(1)}", headers=self.headers,
                     json={"properties": props})
            return m.group(1)
        return str(resp.json().get("id"))


def build_crm(settings: Any, business: Any) -> CRMClient | None:
    """Per-business webhook wins, then the globally configured provider."""
    if getattr(business, "crm_webhook_url", None):
        return WebhookCRM(business.crm_webhook_url, settings.crm_webhook_secret)
    if settings.crm_provider == "webhook" and settings.crm_webhook_url:
        return WebhookCRM(settings.crm_webhook_url, settings.crm_webhook_secret)
    if settings.crm_provider == "hubspot" and settings.hubspot_token:
        return HubSpotCRM(settings.hubspot_token)
    return None


def sync_lead(db: Any, lead: Any, crm: CRMClient | None) -> str:
    """Push a lead and record the outcome on it. Never raises; returns the new crm_status."""
    if crm is None:
        lead.crm_status = "skipped"
        db.commit()
        return lead.crm_status
    try:
        external_id = crm.push_lead(lead_to_payload(lead, lead.business))
        lead.crm_status = "synced"
        lead.crm_error = None
        lead.crm_synced_at = utcnow()
        if external_id:
            lead.crm_external_id = external_id
    except Exception as exc:  # CRMError or anything unexpected: the lead is safe in MySQL either way
        log.exception("CRM sync failed for lead %s", getattr(lead, "id", "?"))
        lead.crm_status = "failed"
        lead.crm_error = str(exc)[:500]
    db.commit()
    return lead.crm_status
