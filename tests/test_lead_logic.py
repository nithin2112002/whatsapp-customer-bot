from types import SimpleNamespace as NS

from app.services.lead_logic import merge_lead, missing_fields


def blank():
    return NS(name=None, email=None, interest=None, budget=None, timeline=None, location=None, notes=None)


def test_merge_reports_changes_and_ignores_empty_values():
    lead = blank()
    changed, errors = merge_lead(lead, {"name": "  Asha   Rao ", "interest": "", "budget": "null", "bogus": "x"})
    assert changed == ["name"] and errors == {}
    assert lead.name == "Asha Rao" and lead.interest is None


def test_merge_is_idempotent():
    lead = blank()
    merge_lead(lead, {"name": "Asha"})
    changed, _ = merge_lead(lead, {"name": "Asha"})
    assert changed == []


def test_invalid_email_rejected_valid_accepted():
    lead = blank()
    changed, errors = merge_lead(lead, {"email": "not-an-email"})
    assert changed == [] and "email" in errors and lead.email is None
    changed, errors = merge_lead(lead, {"email": "asha@example.com"})
    assert changed == ["email"] and errors == {}


def test_notes_append_without_duplicates_and_cap():
    lead = blank()
    merge_lead(lead, {"notes": "prefers mornings"})
    merge_lead(lead, {"notes": "has a knee injury"})
    merge_lead(lead, {"notes": "prefers mornings"})
    assert lead.notes == "prefers mornings\nhas a knee injury"
    merge_lead(lead, {"notes": "x" * 5000})
    assert len(lead.notes) <= 1000


def test_missing_fields():
    lead = blank()
    assert missing_fields(lead, ["name", "interest"]) == ["name", "interest"]
    merge_lead(lead, {"name": "Asha"})
    assert missing_fields(lead, ["name", "interest", "phone-not-a-field"]) == ["interest"]
