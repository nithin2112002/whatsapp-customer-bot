"""Shared fixtures. Heavy imports happen inside fixtures so pure-logic tests run without the web stack."""
import pytest

BIZ = "whatsapp:+14155550001"


class FakeSender:
    def __init__(self):
        self.sent = []

    def send(self, to, sender, body):
        self.sent.append((to, sender, body))


class OneShotLLM:
    """Always answers with the same text; records how often it was called."""

    def __init__(self, text="Hi Asha, how can I help?"):
        self.text = text
        self.calls = 0

    def complete(self, messages, tools):
        from app.services.llm import LLMResult

        self.calls += 1
        return LLMResult(content=self.text, raw_message={"role": "assistant", "content": self.text})


@pytest.fixture
def make_client(monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    pytest.importorskip("sqlalchemy")
    pytest.importorskip("multipart")
    from decimal import Decimal

    from fastapi.testclient import TestClient

    from app import database, models
    from app.config import get_settings
    from app.main import app
    from app.ratelimit import RateLimiter
    from app.routers import auth_routes, public

    clients = []

    def factory(**env):
        base = {
            "DATABASE_URL": "sqlite://", "VALIDATE_TWILIO_SIGNATURE": "false", "ADMIN_API_KEY": "k",
            "SECRET_KEY": "test-secret", "DRY_RUN": "true",
        }
        for k, v in {**base, **env}.items():
            monkeypatch.setenv(k, v)
        get_settings.cache_clear()
        database.configure_engine("sqlite://")
        database.init_db()
        auth_routes.auth_limiter = RateLimiter(1000, 60)
        public._demo_limiter = None
        with database.get_session_factory()() as s:
            gym = models.Business(
                slug="gym", name="IronCore", category="gym", whatsapp_number=BIZ, persona="Open daily.",
                greeting="Hi!", currency="INR", required_lead_fields=["name"], lead_hints={}, public_demo=True,
            )
            gym.faqs = [models.Faq(question="Do you offer a free trial?", answer="Yes, 1-day trial.", keywords="trial")]
            gym.products = [models.Product(name="Annual Membership", description="Best value", category="membership",
                                           tags="annual", price=Decimal("18000"))]
            s.add(gym)
            s.commit()
        client = TestClient(app)
        client.__enter__()  # run lifespan
        clients.append(client)
        client.app.state.llm = OneShotLLM()
        client.app.state.sender = FakeSender()
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)
    get_settings.cache_clear()
