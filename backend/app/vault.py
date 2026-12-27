"""Vault mock (task 5 owns the real vault + permissions + audit).

In-memory token -> clear-value store, persisted best-effort to a JSON
file (``VAULT_MOCK_FILE``, default ``data/vault-mock.json``) so a
separately-seeded process (the data generator, or the API after a
restart) can still detokenize the synthetic tokens it created. The file
holds only synthetic demo values, is git-ignored, and is NOT the real
vault: task 5 replaces this module behind the same two functions, and
the file must never hold real personal data.

Masked values (``138****8000`` / ``王**``) are stored next to the tokens
in the business tables and do not go through this store at all.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .masking import name_token, phone_token

_STORE: dict[str, str] = {}
_LOADED: bool = False


def _file() -> Path | None:
    path = os.environ.get("VAULT_MOCK_FILE", "data/vault-mock.json")
    return Path(path)


def _load() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    try:
        f = _file()
        if f.exists():
            _STORE.update(json.loads(f.read_text(encoding="utf-8")))
    except Exception:
        pass


def _save() -> None:
    try:
        f = _file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(_STORE, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def tokenize_phone(phone: str) -> str:
    _load()
    token = phone_token(phone)
    _STORE[token] = phone
    _save()
    return token


def tokenize_name(name: str) -> str:
    _load()
    token = name_token(name)
    _STORE[token] = name
    _save()
    return token


def detokenize(token: str) -> str | None:
    _load()
    return _STORE.get(token)


def register(token: str, value: str) -> None:
    _load()
    _STORE[token] = value
    _save()


def clear() -> None:
    _STORE.clear()
    global _LOADED
    _LOADED = True
