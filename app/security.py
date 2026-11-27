"""Webhook signature verification and admin API auth."""
from __future__ import annotations

import secrets
from typing import Mapping


def verify_twilio_signature(auth_token: str, url: str, params: Mapping[str, str], signature: str | None) -> bool:
    if not (auth_token and signature):
        return False
    from twilio.request_validator import RequestValidator

    return RequestValidator(auth_token).validate(url, dict(params), signature)


def api_key_ok(expected: str, provided: str | None) -> bool:
    if not expected or not provided:
        return False
    return secrets.compare_digest(expected.encode(), provided.encode())
