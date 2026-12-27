"""Current staff identity: feeds the page watermark
(姓名 · 工号 · 日期). Demo values come from env STAFF_NAME / STAFF_NO;
the real values come from task 5's permission service in full delivery."""
from __future__ import annotations

import os
from datetime import date

from fastapi import APIRouter, Depends

from ..auth import require_staff
from ..schemas import WatermarkResponse

router = APIRouter(prefix="/api/v1/me", dependencies=[Depends(require_staff)])


@router.get("/watermark", response_model=WatermarkResponse)
def watermark():
    return WatermarkResponse(
        name=os.environ.get("STAFF_NAME", "张伟"),
        employee_no=os.environ.get("STAFF_NO", "GH-10086"),
        date=date.today().isoformat(),
    )
