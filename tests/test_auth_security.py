from types import SimpleNamespace as NS

from app import auth, secrets_box
from app.config import Settings
from app.ratelimit import RateLimiter
from app.services.twilio_sender import SenderRouter, WhatsAppSender


# ----------------------------------------------------------------- passwords

def test_password_hash_roundtrip_and_salting():
    h1, h2 = auth.hash_password("correct horse"), auth.hash_password("correct horse")
    assert h1 != h2  # random salt
    assert auth.verify_password("correct horse", h1)
    assert not auth.verify_password("wrong", h1)
    assert "correct horse" not in h1


def test_verify_password_rejects_garbage_hashes():
    for bad in ["", "plain", "scrypt$zz$zz", "bcrypt$aa$bb", "a$b"]:
        assert auth.verify_password("x", bad) is False


# ----------------------------------------------------------------- tokens

def test_token_roundtrip():
    t = auth.make_token("s3cret", 42, now=1000)
    assert auth.read_token("s3cret", t, now=1001) == 42


def test_token_expiry_tamper_and_wrong_secret():
    t = auth.make_token("s3cret", 42, ttl=60, now=1000)
    assert auth.read_token("s3cret", t, now=1061) is None  # expired
    assert auth.read_token("other", t, now=1001) is None  # wrong secret
    payload, sig = t.split(".")
    forged = auth.make_token("s3cret", 99, now=1000).split(".")[0] + "." + sig  # swap payload, keep old sig
    assert auth.read_token("s3cret", forged, now=1001) is None
    for junk in ["", "abc", "a.b", "a.b.c", None.__class__.__name__]:
        assert auth.read_token("s3cret", junk) is None


# ----------------------------------------------------------------- encryption

def test_secrets_box_roundtrip_and_wrong_key():
    enc = secrets_box.encrypt("k1", "twilio-token-123")
    assert "twilio-token-123" not in enc
    assert secrets_box.decrypt("k1", enc) == "twilio-token-123"
    assert secrets_box.decrypt("k2", enc) is None
    assert secrets_box.decrypt("k1", None) is None
    assert secrets_box.decrypt("k1", "not-a-token") is None


# ----------------------------------------------------------------- rate limiter

def test_rate_limiter_sliding_window_and_keys():
    rl = RateLimiter(limit=2, window_seconds=10)
    assert rl.allow("a", now=0) and rl.allow("a", now=1)
    assert not rl.allow("a", now=2)
    assert rl.allow("b", now=2)  # independent key
    assert rl.allow("a", now=10.5)  # first hit aged out


# ----------------------------------------------------------------- settings & sender routing

def test_secret_falls_back_to_ephemeral_but_is_stable_within_process():
    assert Settings(secret_key="abc").secret == "abc"
    assert Settings().secret == Settings().secret and len(Settings().secret) >= 32


def test_sender_router_uses_business_credentials_when_present():
    settings = Settings(secret_key="k", twilio_account_sid="ACglobal", twilio_auth_token="gtok", dry_run=True)
    default = WhatsAppSender(settings)
    router = SenderRouter(settings, default)

    own = NS(slug="b", has_twilio=True, twilio_account_sid="ACmine", twilio_auth_token_enc=secrets_box.encrypt("k", "mytok"))
    plain = NS(slug="p", has_twilio=False, twilio_account_sid=None, twilio_auth_token_enc=None)

    s1 = router.for_business(own)
    assert s1 is not default and s1._sid == "ACmine" and s1._token == "mytok"
    assert router.for_business(own) is s1  # cached
    assert router.for_business(plain) is default
    assert router.for_business(None) is default

    broken = NS(slug="x", has_twilio=True, twilio_account_sid="AC1", twilio_auth_token_enc="garbage")
    assert router.for_business(broken) is default  # undecryptable -> safe fallback, never crash
