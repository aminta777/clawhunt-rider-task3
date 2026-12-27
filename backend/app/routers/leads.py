"""Lead endpoints: CSV / Excel / JSON batch import + list."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from ..auth import require_staff
from ..database import get_db
from ..models import Lead
from ..schemas import LeadImportResult, LeadIn, LeadOut
from ..services import leads as svc

router = APIRouter(prefix="/api/v1/leads", dependencies=[Depends(require_staff)])


def _rows_from_csv_bytes(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for r in reader:
        rows.append({
            "phone": (r.get("phone") or "").strip(),
            "name": (r.get("name") or "").strip() or None,
            "source_channel": (r.get("source_channel") or "线下").strip(),
            "area_text": (r.get("area_text") or "").strip() or None,
            "station_preference": (r.get("station_preference") or "").strip() or None,
        })
    return rows


def _rows_from_xlsx_bytes(data: bytes) -> list[dict]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.active
    rows = []
    header = None
    for row in ws.iter_rows(values_only=True):
        if header is None:
            header = [str(c).strip() if c is not None else "" for c in row]
            continue
        d = dict(zip(header, row))
        rows.append({
            "phone": str(d.get("phone") or "").strip(),
            "name": (str(d.get("name")) if d.get("name") is not None else None),
            "source_channel": str(d.get("source_channel") or "线下").strip(),
            "area_text": str(d.get("area_text")) if d.get("area_text") is not None else None,
            "station_preference": str(d.get("station_preference")) if d.get("station_preference") is not None else None,
        })
    return rows


@router.post("/import", response_model=LeadImportResult)
def import_leads_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    data = file.file.read()
    name = (file.filename or "").lower()
    if name.endswith(".xlsx"):
        rows = _rows_from_xlsx_bytes(data)
    elif name.endswith(".csv") or name.endswith(".txt"):
        rows = _rows_from_csv_bytes(data)
    else:
        raise HTTPException(status_code=400, detail="only .csv or .xlsx files are accepted")
    return LeadImportResult(**svc.import_leads(db, rows))


@router.post("/import-json", response_model=LeadImportResult)
def import_leads_json(body: list[LeadIn], db: Session = Depends(get_db)):
    rows = [b.model_dump() for b in body]
    return LeadImportResult(**svc.import_leads(db, rows))


@router.get("", response_model=list[LeadOut])
def list_leads(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0),
    db: Session = Depends(get_db),
):
    leads = (
        db.query(Lead).order_by(Lead.created_at.desc()).offset(offset).limit(limit).all()
    )
    out = []
    for lead in leads:
        out.append(LeadOut(
            id=lead.id,
            phone_masked=lead.phone_masked,
            name_masked=lead.name_masked,
            source_channel=lead.source_channel,
            area_text=lead.area_text,
            station_id=lead.station_id,
            assignee_id=lead.assignee_id,
            status=lead.status,
            created_at=lead.created_at,
        ))
    return out
