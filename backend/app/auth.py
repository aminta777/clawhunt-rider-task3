"""Staff auth: Bearer token == env STAFF_TOKEN (default "demo-staff-token")."""
from __future__ import annotations

import os

from fastapi import Header, HTTPException

STAFF_TOKEN = os.environ.get("STAFF_TOKEN") or "demo-staff-token"


def require_staff(authorization: str | None = Header(default=None)) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="unauthorized")
    if authorization.removeprefix("Bearer ").strip() != STAFF_TOKEN:
        raise HTTPException(status_code=401, detail="unauthorized")
