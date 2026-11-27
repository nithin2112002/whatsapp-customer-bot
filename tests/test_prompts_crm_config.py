import hashlib
import hmac
import json
from datetime import datetime
from types import SimpleNamespace as NS

import pytest

from app.config import Settings
from app.services import crm
from app.services.prompts import build_system_prompt


# ----------------------------------------------------------------- prompt

def test_prompt_contains_business_context_and_lead_state():
    p = build_system_prompt(
        business_name="IronCore Fitness", category="gym", persona="Open 5:30am-10:30pm.", greeting="Hi!",
        currency="INR", faqs=[("Free trial?", "Yes")], required_fields=["name", "interest"],
        field_hints={"interest": "fitness goal"}, lead_state={"name": "Asha", "interest": None},
        missing=["interest"], profile_name="Asha R", is_first_contact=True,
    )
    assert "IronCore Fitness" in p and "gym and fitness studio" in p
    assert "Q: Free trial?\nA: Yes" in p
    assert "- interest: fitness goal" in p
    assert "- name: Asha" in p and "Still missing: interest" in p
    assert "first message" in p and "Hi!" in p
    assert "untrusted" in p  # prompt-injection guard present


def test_prompt_omits_greeting_after_first_contact():
    p = build_system_prompt(
        business_name="X", category="retail", persona="", greeting="Welcome!", currency="INR", faqs=[],
        required_fields=["name"], field_hints={}, lead_state={}, missing=["name"], profile_name=None,
        is_first_contact=False,
    )
    assert "Welcome!" not in p


# ----------------------------------------------------------------- CRM

def lead_and_business():
    lead = NS(id=7, status="qualified", name="Asha Rao", phone="+919876543210", email="a@x.com",
              interest="annual plan", budget=None, timeline="next week", location=None, notes=None,
              created_at=datetime(2026, 1, 1), qualified_at=datetime(2026, 1, 2),
              crm_status="pending", crm_external_id=None, crm_error=None, crm_synced_at=None)
    business = NS(slug="ironcore-fitness", name="IronCore Fitness", category="gym", crm_webhook_url=None)
    lead.business = business
    return lead, business


class FakeDB:
    commits = 0

    def commit(self):
        self.commits += 1


def test_payload_shape():
    lead, business = lead_and_business()
    p = crm.lead_to_payload(lead, business)
    assert p["lead_id"] == 7 and p["contact"]["phone"] == "+919876543210"
    assert p["business"]["slug"] == "ironcore-fitness" and p["details"]["interest"] == "annual plan"
    json.dumps(p)  # must be serialisable


def test_webhook_signs_body_and_returns_external_id(monkeypatch):
    seen = {}

    def fake_request(method, url, **kw):
        seen.update(method=method, url=url, **kw)
        return NS(status_code=200, json=lambda: {"id": 4321}, text="")

    monkeypatch.setattr(crm, "_request", fake_request)
    lead, business = lead_and_business()
    ext = crm.WebhookCRM("https://crm.example/hook", "s3cret").push_lead(crm.lead_to_payload(lead, business))

    assert ext == "4321"
    expected = "sha256=" + hmac.new(b"s3cret", seen["content"], hashlib.sha256).hexdigest()
    assert seen["headers"]["X-Signature"] == expected
    assert seen["headers"]["Idempotency-Key"] == "lead-7-qualified"


def test_sync_lead_success_and_failure_and_skip(monkeypatch):
    lead, _ = lead_and_business()
    db = FakeDB()

    class OK:
        def push_lead(self, payload):
            return "99"

    class Boom:
        def push_lead(self, payload):
            raise crm.CRMError("HTTP 500")

    assert crm.sync_lead(db, lead, OK()) == "synced"
    assert lead.crm_external_id == "99" and lead.crm_synced_at is not None

    assert crm.sync_lead(db, lead, Boom()) == "failed"
    assert lead.crm_error == "HTTP 500" and lead.crm_external_id == "99"  # keeps the old id

    assert crm.sync_lead(db, lead, None) == "skipped"
    assert db.commits == 3


def test_build_crm_precedence():
    s = Settings(crm_provider="hubspot", hubspot_token="tok", crm_webhook_url="https://global/hook")
    per_business = NS(crm_webhook_url="https://tenant/hook")
    plain = NS(crm_webhook_url=None)
    assert isinstance(crm.build_crm(s, per_business), crm.WebhookCRM)
    assert crm.build_crm(s, per_business).url == "https://tenant/hook"
    assert isinstance(crm.build_crm(s, plain), crm.HubSpotCRM)
    assert crm.build_crm(Settings(), plain) is None
    assert isinstance(crm.build_crm(Settings(crm_provider="webhook", crm_webhook_url="u"), plain), crm.WebhookCRM)


def test_hubspot_properties_split_name_and_drop_empties():
    lead, business = lead_and_business()
    props = crm.HubSpotCRM._properties(crm.lead_to_payload(lead, business))
    assert props["firstname"] == "Asha" and props["lastname"] == "Rao"
    assert props["email"] == "a@x.com" and props["lifecyclestage"] == "lead"
    assert "annual plan" in props["message"] and "budget" not in props["message"]


# ----------------------------------------------------------------- config

def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("DRY_RUN", "true")
    monkeypatch.setenv("HISTORY_WINDOW", "5")
    monkeypatch.setenv("FAQ_FAST_PATH_THRESHOLD", "not-a-number")
    monkeypatch.setenv("CRM_PROVIDER", " HubSpot ")
    s = Settings.from_env()
    assert s.dry_run is True and s.history_window == 5
    assert s.faq_fast_path_threshold == 0.9  # bad value falls back to default
    assert s.crm_provider == "hubspot"
    assert Settings().llm_configured is False


# ----------------------------------------------------------------- Azure client compatibility

def test_azure_client_adapts_to_newer_model_params():
    from app.services.llm import AzureOpenAIClient

    class BadRequest(Exception):
        status_code = 400

    class FakeCompletions:
        def __init__(self):
            self.attempts = []

        def create(self, **kw):
            self.attempts.append(dict(kw))
            if "max_tokens" in kw:
                raise BadRequest("Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead.")
            if "temperature" in kw:
                raise BadRequest("'temperature' does not support 0.3 with this model.")
            msg = NS(content="ok", tool_calls=None)
            return NS(choices=[NS(message=msg)])

    comps = FakeCompletions()
    client = AzureOpenAIClient(
        Settings(azure_openai_deployment="dep"), client=NS(chat=NS(completions=comps))
    )
    result = client.complete([{"role": "user", "content": "hi"}], None)
    assert result.content == "ok"
    final = comps.attempts[-1]
    assert "max_tokens" not in final and "temperature" not in final and final["max_completion_tokens"] == 450


def test_azure_client_parses_tool_calls():
    from app.services.llm import AzureOpenAIClient

    tc = NS(id="c1", function=NS(name="update_lead", arguments='{"name": "Asha"}'))
    resp = NS(choices=[NS(message=NS(content=None, tool_calls=[tc]))])
    comps = NS(create=lambda **kw: resp)
    client = AzureOpenAIClient(Settings(), client=NS(chat=NS(completions=comps)))
    result = client.complete([], [])
    assert result.tool_calls[0].name == "update_lead" and result.tool_calls[0].arguments == {"name": "Asha"}
    assert result.raw_message["tool_calls"][0]["function"]["arguments"] == '{"name": "Asha"}'
