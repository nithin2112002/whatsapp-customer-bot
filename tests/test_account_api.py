"""Self-service accounts: signup/login, tenant isolation, CRUD, Twilio connection, demo and test chat.
Skipped automatically unless the full web stack is installed."""
import pytest

from tests.conftest import BIZ, OneShotLLM

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")


def signup(client, email="owner@example.com", password="password123"):
    r = client.post("/api/auth/signup", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def new_business(client, headers, name="Peak Gym", category="gym"):
    r = client.post("/api/me/businesses", json={"name": name, "category": category}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------ auth

def test_signup_login_and_validation(make_client):
    c = make_client()
    signup(c)
    assert c.post("/api/auth/signup", json={"email": "OWNER@example.com", "password": "password123"}).status_code == 409
    assert c.post("/api/auth/signup", json={"email": "nope", "password": "password123"}).status_code == 422
    assert c.post("/api/auth/signup", json={"email": "x@y.co", "password": "short"}).status_code == 422
    assert c.post("/api/auth/login", json={"email": "owner@example.com", "password": "wrongpass1"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "ghost@example.com", "password": "password123"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "Owner@Example.com", "password": "password123"}).status_code == 200


def test_signup_can_be_disabled_and_api_needs_token(make_client):
    c = make_client(SIGNUP_ENABLED="false")
    assert c.post("/api/auth/signup", json={"email": "a@b.co", "password": "password123"}).status_code == 403
    assert c.get("/api/me/businesses").status_code == 401
    assert c.get("/api/me/businesses", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert c.get("/api/public/config").json()["signup_enabled"] is False


# ------------------------------------------------------------------ businesses & tenant isolation

def test_category_defaults_and_listing(make_client):
    c = make_client()
    h = signup(c)
    b = new_business(c, h, category="real_estate")
    assert b["required_lead_fields"] == ["name", "interest", "budget", "location"]
    assert b["whatsapp_number"] is None and b["has_twilio"] is False
    assert [x["id"] for x in c.get("/api/me/businesses", headers=h).json()] == [b["id"]]
    r = c.put(f"/api/me/businesses/{b['id']}", headers=h, json={"name": "Peak Realty", "category": "real_estate", "persona": "We sell homes.", "required_lead_fields": ["name"]})
    assert r.json()["name"] == "Peak Realty" and r.json()["required_lead_fields"] == ["name"]
    assert c.put(f"/api/me/businesses/{b['id']}", headers=h, json={"name": "x", "category": "bogus"}).status_code == 422
    assert c.put(f"/api/me/businesses/{b['id']}", headers=h, json={"name": "x", "required_lead_fields": ["password"]}).status_code == 422
    assert c.put(f"/api/me/businesses/{b['id']}", headers=h, json={"name": "x", "crm_webhook_url": "http://insecure"}).status_code == 422


def test_other_accounts_cannot_touch_my_business(make_client):
    c = make_client()
    mine, theirs = signup(c, "a@x.co"), signup(c, "b@x.co")
    b = new_business(c, mine)
    base = f"/api/me/businesses/{b['id']}"
    for method, path, body in [
        ("get", base, None), ("put", base, {"name": "hijack"}), ("delete", base, None),
        ("get", base + "/faqs", None), ("post", base + "/faqs", {"question": "q?", "answer": "a"}),
        ("get", base + "/products", None), ("get", base + "/leads", None), ("get", base + "/leads.csv", None),
        ("get", base + "/conversations", None), ("post", base + "/test-chat", {"message": "hi"}),
        ("put", base + "/twilio", {"account_sid": "AC" + "0" * 32, "auth_token": "t", "whatsapp_number": "+14155550123"}),
    ]:
        r = getattr(c, method)(path, headers=theirs, **({"json": body} if body is not None else {}))
        assert r.status_code == 404, (method, path, r.status_code)
    # operator-managed businesses (no account) are invisible too
    assert c.get("/api/me/businesses/1", headers=mine).status_code == 404


def test_business_limit_and_delete(make_client):
    c = make_client(MAX_BUSINESSES_PER_ACCOUNT="1")
    h = signup(c)
    b = new_business(c, h)
    assert c.post("/api/me/businesses", json={"name": "Second"}, headers=h).status_code == 403
    assert c.delete(f"/api/me/businesses/{b['id']}", headers=h).status_code == 204
    assert c.get("/api/me/businesses", headers=h).json() == []


# ------------------------------------------------------------------ FAQs & catalog

def test_faq_and_product_crud(make_client):
    c = make_client()
    h = signup(c)
    base = f"/api/me/businesses/{new_business(c, h)['id']}"
    faq = c.post(base + "/faqs", headers=h, json={"question": "Opening hours?", "answer": "9 to 9"}).json()
    assert c.put(f"{base}/faqs/{faq['id']}", headers=h, json={"question": "Opening hours?", "answer": "10 to 8"}).json()["answer"] == "10 to 8"
    assert len(c.get(base + "/faqs", headers=h).json()) == 1
    assert c.delete(f"{base}/faqs/{faq['id']}", headers=h).status_code == 204
    assert c.get(base + "/faqs", headers=h).json() == []

    p = c.post(base + "/products", headers=h, json={"name": "Gold Plan", "price": 1999.5, "category": "plan"}).json()
    assert p["available"] is True and float(p["price"]) == 1999.5
    assert c.post(base + "/products", headers=h, json={"name": "Bad", "price": -5}).status_code == 422
    assert c.delete(f"{base}/products/{p['id']}", headers=h).status_code == 204
    assert c.delete(f"{base}/products/99999", headers=h).status_code == 404


# ------------------------------------------------------------------ Twilio connection & webhook routing

def connect(c, h, bid, number="+14155550123", token="owner-token"):
    return c.put(f"/api/me/businesses/{bid}/twilio", headers=h,
                 json={"account_sid": "AC" + "a" * 32, "auth_token": token, "whatsapp_number": number})


def test_connect_twilio_validates_and_never_leaks_token(make_client, monkeypatch):
    from app.routers import account

    c = make_client()
    h = signup(c)
    b1, b2 = new_business(c, h, "One"), new_business(c, h, "Two")

    monkeypatch.setattr(account, "verify_twilio_credentials", lambda sid, token: False)
    assert connect(c, h, b1["id"]).status_code == 400

    monkeypatch.setattr(account, "verify_twilio_credentials", lambda sid, token: True)
    assert c.put(f"/api/me/businesses/{b1['id']}/twilio", headers=h, json={"account_sid": "bad", "auth_token": "t", "whatsapp_number": "+14155550123"}).status_code == 422
    assert connect(c, h, b1["id"], number="12345").status_code == 422
    r = connect(c, h, b1["id"])
    assert r.status_code == 200 and r.json()["has_twilio"] and r.json()["whatsapp_number"] == "whatsapp:+14155550123"
    assert "owner-token" not in r.text and "auth_token" not in r.text and "twilio_auth_token_enc" not in r.text
    assert connect(c, h, b2["id"]).status_code == 409  # number already taken
    assert c.delete(f"/api/me/businesses/{b1['id']}/twilio", headers=h).json()["whatsapp_number"] is None


def test_tenant_receives_whatsapp_only_with_its_own_credentials(make_client, monkeypatch):
    pytest.importorskip("twilio")
    from twilio.request_validator import RequestValidator

    from app.routers import account

    c = make_client(VALIDATE_TWILIO_SIGNATURE="true", TWILIO_AUTH_TOKEN="operator-token", PUBLIC_BASE_URL="https://bot.example.com")
    h = signup(c)
    b = new_business(c, h)
    c.put(f"/api/me/businesses/{b['id']}", headers=h, json={"name": "Peak Gym", "category": "gym", "persona": "Open 6-10.", "required_lead_fields": ["name"]})
    monkeypatch.setattr(account, "verify_twilio_credentials", lambda sid, token: True)
    assert connect(c, h, b["id"], token="owner-token").status_code == 200

    url = "https://bot.example.com/webhook/whatsapp"
    form = {"From": "whatsapp:+919876543210", "To": "whatsapp:+14155550123", "Body": "hello", "MessageSid": "SM1"}

    # signed with the operator's token -> rejected, because this number belongs to the tenant's own account
    bad = RequestValidator("operator-token").compute_signature(url, form)
    assert c.post("/webhook/whatsapp", data=form, headers={"X-Twilio-Signature": bad}).status_code == 403

    assert c.get(f"/api/me/businesses/{b['id']}/conversations", headers=h).json() == []  # rejected message left no trace

    good = RequestValidator("owner-token").compute_signature(url, form)
    assert c.post("/webhook/whatsapp", data=form, headers={"X-Twilio-Signature": good}).status_code == 200
    convos = c.get(f"/api/me/businesses/{b['id']}/conversations", headers=h).json()
    assert len(convos) == 1 and convos[0]["last_message"] == "Hi Asha, how can I help?"
    # the reply went out through the tenant's own (dry-run) Twilio sender, not the operator's default
    assert c.app.state.sender.sent == []


def test_account_business_without_credentials_never_answers_webhook(make_client):
    c = make_client()
    h = signup(c)
    b = new_business(c, h)
    # a squatter pointing their business at the operator's number must not capture its traffic
    from app import database, models

    with database.get_session_factory()() as s:
        s.get(models.Business, b["id"]).whatsapp_number = "whatsapp:+14155550999"
        s.commit()
    form = {"From": "whatsapp:+919876543210", "To": "whatsapp:+14155550999", "Body": "hello", "MessageSid": "SM2"}
    assert c.post("/webhook/whatsapp", data=form).status_code == 200
    assert c.app.state.sender.sent == []


# ------------------------------------------------------------------ test chat, demo, leads

def test_test_chat_uses_pipeline_and_stays_out_of_leads(make_client):
    c = make_client()
    h = signup(c)
    b = new_business(c, h)
    base = f"/api/me/businesses/{b['id']}"
    c.post(base + "/faqs", headers=h, json={"question": "Do you offer a free trial?", "answer": "Yes, 1-day trial."})
    r = c.post(base + "/test-chat", headers=h, json={"message": "Do you offer a free trial?", "session": "abc"})
    assert r.status_code == 200 and r.json()["replies"] == ["Yes, 1-day trial."]  # fast path, no LLM
    assert c.app.state.llm.calls == 0

    r = c.post(base + "/test-chat", headers=h, json={"message": "I would like to join, whatever", "session": "abc"})
    assert r.json()["replies"] == ["Hi Asha, how can I help?"] and c.app.state.llm.calls == 1
    assert c.get(base + "/leads", headers=h).json() == []
    assert c.get(base + "/conversations", headers=h).json() == []  # synthetic chats are hidden
    assert c.post(base + "/test-chat", headers=h, json={"message": ""}).status_code == 422
    assert c.app.state.sender.sent == []  # nothing goes out through Twilio


def test_public_demo_lists_chats_and_rate_limits(make_client):
    c = make_client(DEMO_MESSAGES_PER_HOUR="2")
    demos = c.get("/api/public/demos").json()
    assert [d["slug"] for d in demos] == ["gym"]
    ok = c.post("/api/public/demos/gym/chat", json={"message": "Do you offer a free trial?", "session": "s1"})
    assert ok.status_code == 200 and ok.json()["replies"] == ["Yes, 1-day trial."]
    assert c.post("/api/public/demos/gym/chat", json={"message": "hello", "session": "s1"}).status_code == 200
    assert c.post("/api/public/demos/gym/chat", json={"message": "again", "session": "s1"}).status_code == 429
    assert c.post("/api/public/demos/nope/chat", json={"message": "hi"}).status_code == 404


def test_demo_hides_non_demo_businesses(make_client):
    c = make_client()
    h = signup(c)
    b = new_business(c, h)
    assert b["slug"] not in [d["slug"] for d in c.get("/api/public/demos").json()]
    assert c.post(f"/api/public/demos/{b['slug']}/chat", json={"message": "hi"}).status_code == 404


def test_leads_csv_neutralises_formulas_and_status_updates(make_client):
    from app import database, models

    c = make_client()
    h = signup(c)
    b = new_business(c, h)
    with database.get_session_factory()() as s:
        cust = models.Customer(business_id=b["id"], phone="whatsapp:+919800000001")
        s.add(cust)
        s.flush()
        s.add(models.Lead(business_id=b["id"], customer_id=cust.id, phone="+919800000001", name="=HYPERLINK(\"http://evil\")", interest="annual", status="qualified"))
        s.commit()
    base = f"/api/me/businesses/{b['id']}"
    r = c.get(base + "/leads.csv", headers=h)
    assert r.headers["content-type"].startswith("text/csv") and "'=HYPERLINK" in r.text
    lead = c.get(base + "/leads", headers=h).json()[0]
    assert c.patch(f"{base}/leads/{lead['id']}", headers=h, json={"status": "won"}).json()["status"] == "won"
    assert c.patch(f"{base}/leads/{lead['id']}", headers=h, json={"status": "nonsense"}).status_code == 422
    assert c.get(base + "/leads?status=lost", headers=h).json() == []
