from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ...core.config import get_settings
from ...database.session import get_db
from ...models import Accident, AccidentEvidence, Alert, Camera, SeverityPrediction, User, Video, utcnow
from ...schemas.api import AccidentOut, VerifyRequest
from ...schemas.common import Page
from ...services.serializers import accident_out
from ..deps import get_current_user, get_media_user, require_admin

router = APIRouter(prefix="/api", tags=["accidents"])
SORTS = {"detected_at": Accident.detected_at, "confidence": Accident.confidence, "event_time_s": Accident.event_time_s,
         "status": Accident.status, "id": Accident.id}


def accident_query(q=None, severity=None, status=None, camera_id=None, date_from=None, date_to=None, job_id=None):
    stmt = select(Accident).outerjoin(SeverityPrediction).outerjoin(Camera, Accident.camera_id == Camera.id) \
        .outerjoin(Video, Accident.video_id == Video.id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Accident.accident_uid.ilike(like), Camera.name.ilike(like), Video.original_name.ilike(like)))
    if severity:
        stmt = stmt.where(SeverityPrediction.severity == severity)
    if status:
        stmt = stmt.where(Accident.status == status)
    if camera_id:
        stmt = stmt.where(Accident.camera_id == camera_id)
    if job_id:
        stmt = stmt.where(Accident.job_id == job_id)
    if date_from:
        stmt = stmt.where(Accident.detected_at >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        stmt = stmt.where(Accident.detected_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time()))
    return stmt


@router.get("/accidents", response_model=Page[AccidentOut])
def list_accidents(q: Optional[str] = None, severity: Optional[Literal["minor", "moderate", "severe"]] = None,
                   status: Optional[Literal["pending", "verified", "rejected"]] = None, camera_id: Optional[int] = None, job_id: Optional[int] = None,
                   date_from: Optional[date] = None, date_to: Optional[date] = None,
                   sort_by: Literal["detected_at", "confidence", "event_time_s", "status", "id"] = "detected_at",
                   order: Literal["asc", "desc"] = "desc", page: int = Query(1, ge=1),
                   page_size: int = Query(20, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    stmt = accident_query(q, severity, status, camera_id, date_from, date_to, job_id)
    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(Accident.id).subquery())) or 0
    col = SORTS[sort_by]
    stmt = stmt.order_by(col.asc() if order == "asc" else col.desc(), Accident.id.desc())
    rows = db.scalars(stmt.options(selectinload(Accident.evidence), selectinload(Accident.severity))
                      .offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[accident_out(a) for a in rows], total=total, page=page, page_size=page_size)


@router.get("/accidents/{accident_id}", response_model=AccidentOut)
def get_accident(accident_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    a = db.get(Accident, accident_id)
    if not a:
        raise HTTPException(404, "Accident not found")
    return accident_out(a)


@router.put("/accidents/{accident_id}/verify", response_model=AccidentOut)
def verify_accident(accident_id: int, body: VerifyRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Human verification. Only administrators can verify/reject; nothing is sent to emergency services."""
    a = db.get(Accident, accident_id)
    if not a:
        raise HTTPException(404, "Accident not found")
    a.status, a.verified_by, a.verified_at, a.verification_note = body.status, admin.id, utcnow(), body.note
    for al in a.alerts:
        al.status = body.status
    db.commit()
    return accident_out(a)


@router.get("/accidents/{accident_id}/tracking")
def accident_tracking(accident_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    import json
    a = db.get(Accident, accident_id)
    if not a:
        raise HTTPException(404, "Accident not found")
    ev = next((e for e in a.evidence if e.kind == "tracking"), None)
    p = get_settings().tracking_dir / ev.file_name if ev else None
    if not p or not p.exists():
        raise HTTPException(404, "Tracking data not found")
    return json.loads(p.read_text())


@router.get("/evidence/{evidence_id}/file")
def evidence_file(evidence_id: int, download: bool = False, db: Session = Depends(get_db), _: User = Depends(get_media_user)):
    e = db.get(AccidentEvidence, evidence_id)
    if not e:
        raise HTTPException(404, "Evidence not found")
    folder = {"screenshot": get_settings().screenshots_dir, "clip": get_settings().clips_dir,
              "tracking": get_settings().tracking_dir}[e.kind]
    p = folder / e.file_name
    if not p.exists():
        raise HTTPException(404, "Evidence file is missing on disk")
    return FileResponse(p, media_type=e.mime_type, filename=e.file_name if download else None)
