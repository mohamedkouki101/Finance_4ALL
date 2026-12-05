"""PIN and activation-code secrets. Standard library only (no new dependency).

- A PIN is stored as ``scrypt(pin, salt + pepper)``: a random per-phone salt in the row and a
  server-side pepper (``USSD_PIN_PEPPER``) in the environment. No clear PIN is ever stored or logged.
- Activation codes (shown once in the app) are stored as an HMAC, never in clear.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

from .config import get_settings

PIN_LENGTH = 4


def new_salt() -> str:
    return secrets.token_hex(16)


def hash_pin(pin: str, salt: str) -> str:
    pepper = get_settings().pin_pepper.encode()
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt) + pepper, n=2**14, r=8, p=1, dklen=32).hex()


def verify_pin(pin: str, salt: str | None, expected: str | None) -> bool:
    if not salt or not expected or not is_pin_shape(pin):
        return False
    return hmac.compare_digest(hash_pin(pin, salt), expected)


def is_pin_shape(pin: str) -> bool:
    return len(pin) == PIN_LENGTH and pin.isdigit()


def is_weak_pin(pin: str) -> bool:
    """Same digit repeated (1111) or a straight sequence (1234, 9876, 0123)."""
    if len(set(pin)) == 1:
        return True
    steps = {int(b) - int(a) for a, b in zip(pin, pin[1:])}
    return steps in ({1}, {-1})


def new_activation_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def activation_hash(phone: str, code: str) -> str:
    key = get_settings().pin_pepper.encode()
    return hmac.new(key, f"activation|{phone}|{code}".encode(), hashlib.sha256).hexdigest()


def verify_activation(phone: str, code: str, expected: str | None) -> bool:
    return bool(expected) and code.isdigit() and hmac.compare_digest(activation_hash(phone, code), expected)
