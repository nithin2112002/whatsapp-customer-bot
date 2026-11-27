"""Sensible lead-capture defaults per business category (applied when an owner creates a business)."""
from __future__ import annotations

CATEGORIES = ("gym", "real_estate", "study_abroad", "retail", "other")

CATEGORY_DEFAULTS: dict[str, dict] = {
    "gym": {
        "required_lead_fields": ["name", "interest", "timeline"],
        "lead_hints": {
            "interest": "fitness goal and plan type (e.g. weight loss, muscle gain)",
            "timeline": "when they would like to start or visit for a trial",
        },
    },
    "real_estate": {
        "required_lead_fields": ["name", "interest", "budget", "location"],
        "lead_hints": {
            "interest": "buy or rent, and property type (e.g. 2BHK apartment, villa)",
            "location": "preferred area",
            "budget": "budget range",
        },
    },
    "study_abroad": {
        "required_lead_fields": ["name", "interest", "timeline", "email"],
        "lead_hints": {
            "interest": "target country and course",
            "timeline": "target intake (e.g. Fall 2027)",
            "notes": "latest qualification, grades, IELTS/GRE status",
        },
    },
    "retail": {
        "required_lead_fields": ["name", "interest"],
        "lead_hints": {
            "interest": "what they want to buy (item, size, colour)",
            "notes": "size, colour and occasion",
        },
    },
    "other": {
        "required_lead_fields": ["name", "interest"],
        "lead_hints": {"interest": "what they are looking for"},
    },
}
