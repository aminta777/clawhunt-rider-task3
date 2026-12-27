"""Masking + vault-token helpers (contract v1 masking rules).

- Phone: ``138****8000`` (first 3 + ``****`` + last 4).
- Name: ``王**`` (first character + ``**``).

The vault itself is a mock (task 5 owns the real vault): tokenize is a
deterministic SHA-256 token so the same phone always maps to the same
token — that is what makes phone-token dedup work. The mock vault store
(token -> clear value) lives in ``vault.py`` and is in-memory only; it is
never persisted and never returned by list endpoints.
"""
from __future__ import annotations

import hashlib


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 7:
        return "****"
    return f"{digits[:3]}****{digits[-4:]}"


def mask_name(name: str | None) -> str | None:
    if not name:
        return None
    return name[0] + "**"


def phone_token(phone: str) -> str:
    """Deterministic token for a phone number (mock vault tokenize)."""
    digest = hashlib.sha256(f"phone:{phone.strip()}".encode()).hexdigest()
    return f"tok_{digest[:16]}"


def name_token(name: str) -> str:
    digest = hashlib.sha256(f"name:{name.strip()}".encode()).hexdigest()
    return f"tok_{digest[:16]}"
