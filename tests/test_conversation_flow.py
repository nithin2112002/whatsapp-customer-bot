"""End-to-end conversation logic against in-memory SQLite with a scripted fake LLM.
Skipped automatically if SQLAlchemy is not installed."""
from decimal import Decimal

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import func, select  # noqa: E402

from app import database, models  # noqa: E402
from app.config import Settings  # noqa: E402
from app.services.agent import FALLBACK_REPLY  # noqa: E402
from app.services.conversation import Inbound, handle_incoming  # noqa: E402
from app.services.llm import LLMResult, ToolCall, UnconfiguredLLM  # noqa: E402

BIZ_NUMBER = "whatsapp:+14155550001"
CUSTOMER = "whatsapp:+919876543210"


class ScriptedLLM:
    """Returns pre-baked results in order and records what it was asked."""

    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append([dict(m) for m in messages])
        return self.results.pop(0)


def call(*tool_calls):
    calls = [ToolCall(id=f"call_{i}", name=n, arguments=a) for i, (n, a) in enumerate(tool_calls)]
    raw = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": "{}"}} for c in calls
        ],
    }
    return LLMResult(content=None, tool_calls=calls, raw_message=raw)


def say(text):
    return LLMResult(content=text, raw_message={"role": "assistant", "content": text})


def msg(body, sid):
    return Inbound(from_number=CUSTOMER, to_number=BIZ_NUMBER, body=body, message_sid=sid, profile_name="Asha")


@pytest.fixture
def db():
    database.configure_engine("sqlite://")
    database.init_db()
    with database.get_session_factory()() as session:
        b = models.Business(
            slug="gym", name="IronCore Fitness", category="gym", whatsapp_number=BIZ_NUMBER,
            persona="Open daily.", greeting="Hi!", currency="INR",
            required_lead_fields=["name", "interest"], lead_hints={}, staff_whatsapp="whatsapp:+919800000000",
        )
        b.faqs = [models.Faq(question="Do you offer a free trial?", answer="Yes, 1-day trial.", keywords="trial")]
        b.products = [
            models.Product(name="Annual Membership", description="Best value", category="membership",
                           tags="annual yearly", price=Decimal("18000")),
        ]
        session.add(b)
        session.commit()
        yield session


S = Settings()


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_faq_fast_path_skips_llm(db):
    llm = ScriptedLLM()  # any LLM call would raise IndexError
    out = handle_incoming(db, llm, msg("Do you offer a free trial?", "SM1"), S)
    assert out.replies == ["Yes, 1-day trial."]
    assert llm.calls == []
    assert count(db, models.Message) == 2  # user + assistant


def test_duplicate_twilio_delivery_is_ignored(db):
    handle_incoming(db, ScriptedLLM(), msg("Do you offer a free trial?", "SM1"), S)
    assert handle_incoming(db, ScriptedLLM(), msg("Do you offer a free trial?", "SM1"), S) is None
    assert count(db, models.Message) == 2


def test_recommendation_uses_catalog_tool(db):
    llm = ScriptedLLM(call(("recommend_products", {"query": "annual"})), say("Try *Annual Membership* for INR 18,000."))
    out = handle_incoming(db, llm, msg("which plan is best value for a year?", "SM2"), S)
    tool_msgs = [m for m in llm.calls[1] if m["role"] == "tool"]
    assert "Annual Membership" in tool_msgs[0]["content"] and "INR 18,000" in tool_msgs[0]["content"]
    assert out.replies == ["Try *Annual Membership* for INR 18,000."]


def test_lead_collected_across_turns_then_qualified(db):
    llm = ScriptedLLM(
        call(("update_lead", {"name": "Asha"})), say("Nice to meet you, Asha! What's your fitness goal?"),
        call(("update_lead", {"interest": "weight loss, annual plan"})), say("Great, our team will call you soon!"),
    )
    first = handle_incoming(db, llm, msg("I want to join, I'm Asha", "SM3"), S)
    lead = db.scalar(select(models.Lead))
    assert lead.status == "collecting" and lead.name == "Asha" and lead.phone == "+919876543210"
    assert first.lead_id is None

    second = handle_incoming(db, llm, msg("weight loss, annual plan", "SM4"), S)
    db.refresh(lead)
    assert lead.status == "qualified" and lead.qualified_at is not None
    assert second.lead_id == lead.id
    assert count(db, models.Lead) == 1  # one living lead per customer
    # turn 2's system prompt already knew the name from turn 1
    assert "- name: Asha" in llm.calls[2][0]["content"]


def test_handoff_silences_bot_until_resumed(db):
    llm = ScriptedLLM(call(("request_human_handoff", {"reason": "refund dispute"})), say("A teammate will reply soon."))
    out = handle_incoming(db, llm, msg("I want a refund NOW", "SM5"), S)
    assert out.staff_number == "whatsapp:+919800000000" and "refund dispute" in out.staff_alert

    assert handle_incoming(db, ScriptedLLM(), msg("hello??", "SM6"), S) is None  # bot stays quiet
    back = handle_incoming(db, ScriptedLLM(), msg("/bot", "SM7"), S)
    assert back.replies and "back" in back.replies[0].lower()


def test_llm_failure_sends_fallback_and_keeps_history(db):
    out = handle_incoming(db, UnconfiguredLLM(), msg("what's the price of PT?", "SM8"), S)
    assert out.replies == [FALLBACK_REPLY]
    assert count(db, models.Message) == 2


def test_unknown_number_and_media_only(db):
    stranger = Inbound(from_number=CUSTOMER, to_number="whatsapp:+10000000000", body="hi", message_sid="SM9")
    assert handle_incoming(db, ScriptedLLM(), stranger, S) is None
    photo = Inbound(from_number=CUSTOMER, to_number=BIZ_NUMBER, body="", message_sid="SM10", num_media=1)
    assert "text messages" in handle_incoming(db, ScriptedLLM(), photo, S).replies[0]
