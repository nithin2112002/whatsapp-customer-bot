"""Lead field validation / merging. Pure functions over any lead-like object."""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

LEAD_FIELDS = ("name", "email", "interest", "budget", "timeline", "location", "notes")
DEFAULT_REQUIRED = ("name", "interest")

MAX_LEN = {
    "name": 120,
    "email": 254,
    "interest": 255,
    "budget": 120,
    "timeline": 120,
    "location": 160,
    "notes": 1000,
}

DEFAULT_HINTS = {
    "name": "the customer's name",
    "email": "email address",
    "interest": "what they are looking for",
    "budget": "budget",
    "timeline": "when they want to start / buy / move",
    "location": "preferred location or city",
    "notes": "anything else useful for the team",
}

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_value(field: str, value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())  # collapse whitespace/newlines
    if not text or text.lower() in {"null", "none", "n/a", "unknown"}:
        return None
    return text[: MAX_LEN[field]]


def merge_lead(lead: Any, updates: Mapping[str, Any]) -> tuple[list[str], dict[str, str]]:
    """Apply `updates` to `lead`. Returns (changed_fields, errors)."""
    changed: list[str] = []
    errors: dict[str, str] = {}
    for field in LEAD_FIELDS:
        if field not in updates:
            continue
        value = clean_value(field, updates[field])
        if value is None:
            continue
        if field == "email" and not _EMAIL_RE.match(value):
            errors[field] = "that does not look like a valid email; ask the customer to re-type it"
            continue
        if field == "notes":
            existing = getattr(lead, "notes", None)
            if existing and value in existing:
                continue
            if existing:
                value = f"{existing}\n{value}"[-MAX_LEN["notes"]:]
        if getattr(lead, field, None) != value:
            setattr(lead, field, value)
            changed.append(field)
    return changed, errors


def missing_fields(lead: Any, required: Iterable[str]) -> list[str]:
    return [f for f in required if f in LEAD_FIELDS and not getattr(lead, f, None)]
