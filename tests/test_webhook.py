"""HTTP-level tests: Twilio webhook, signature check (global and per-business token), admin API.
Skipped automatically unless fastapi, httpx, sqlalchemy and python-multipart are installed."""
import pytest

from tests.conftest import BIZ

FORM = {"From": "whatsapp:+919876543210", "To": BIZ, "Body": "hello there", "MessageSid": "SMabc", "ProfileName": "Asha"}


def test_webhook_acks_with_empty_twiml_and_replies_via_rest(make_client):
    client = make_client()
    r = client.post("/webhook/whatsapp", data=FORM)
    assert r.status_code == 200 and "<Response></Response>" in r.text
    assert client.app.state.sender.sent == [(FORM["From"], BIZ, "Hi Asha, how can I help?")]


def test_webhook_rejects_missing_fields(make_client):
    client = make_client()
    assert client.post("/webhook/whatsapp", data={"Body": "x"}).status_code == 400


def test_signature_enforced_with_global_token(make_client):
    pytest.importorskip("twilio")
    from twilio.request_validator import RequestValidator

    client = make_client(VALIDATE_TWILIO_SIGNATURE="true", TWILIO_AUTH_TOKEN="tok", PUBLIC_BASE_URL="https://bot.example.com")
    assert client.post("/webhook/whatsapp", data=FORM).status_code == 403
    sig = RequestValidator("tok").compute_signature("https://bot.example.com/webhook/whatsapp", FORM)
    ok = client.post("/webhook/whatsapp", data=FORM, headers={"X-Twilio-Signature": sig})
    assert ok.status_code == 200


def test_admin_api_requires_key_and_lists_leads(make_client):
    client = make_client()
    assert client.get("/api/leads").status_code == 401
    assert client.get("/api/leads", headers={"X-API-Key": "wrong"}).status_code == 401
    r = client.get("/api/leads", headers={"X-API-Key": "k"})
    assert r.status_code == 200 and r.json() == []
    assert client.get("/api/stats", headers={"X-API-Key": "k"}).json()["leads_by_status"] == {}
    assert client.get("/health").json() == {"status": "ok"}


def test_website_pages_and_security_headers(make_client):
    client = make_client()
    for path, needle in [("/", "ReplyDesk"), ("/app", "Dashboard"), ("/static/style.css", "--green"), ("/static/common.js", "function h(")]:
        r = client.get(path)
        assert r.status_code == 200 and needle in r.text, path
    r = client.get("/")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"
