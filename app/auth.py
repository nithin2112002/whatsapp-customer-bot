"""Password hashing (scrypt) and signed expiring tokens. Standard library only."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

_SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)
TOKEN_TTL = 7 * 24 * 3600


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, dk_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, TypeError):
        return False


# Used to burn the same CPU time when an email is unknown (avoids revealing which emails exist).
DUMMY_HASH = hash_password("not-a-real-password")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _sign(secret: str, payload_b64: str) -> str:
    return hmac.new(secret.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()


def make_token(secret: str, account_id: int, ttl: int = TOKEN_TTL, now: float | None = None) -> str:
    exp = int((now if now is not None else time.time()) + ttl)
    payload = _b64(json.dumps({"sub": account_id, "exp": exp}, separators=(",", ":")).encode())
    return f"{payload}.{_sign(secret, payload)}"


def read_token(secret: str, token: str, now: float | None = None) -> int | None:
    """Returns the account id, or None if the token is malformed, tampered with or expired."""
    try:
        payload, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(secret, payload)):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["exp"] < (now if now is not None else time.time()):
            return None
        return int(data["sub"])
    except (ValueError, KeyError, TypeError):
        return None
