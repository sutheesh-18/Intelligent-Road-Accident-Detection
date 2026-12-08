from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session, selectinload

from ...database.session import get_db
from ...models import Accident, User
from ...services import reports as rp
from ...services.models import read_metrics
from ..deps import get_media_user
from .accidents import accident_query
from .dashboard import compute_stats

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/accidents.csv")
def csv_report(severity: Optional[str] = None, status: Optional[str] = None, camera_id: Optional[int] = None,
               date_from: Optional[date] = None, date_to: Optional[date] = None, db: Session = Depends(get_db),
               _: User = Depends(get_media_user)):
    stmt = accident_query(None, severity, status, camera_id, date_from, date_to).order_by(Accident.id.desc()).limit(50000)
    rows = db.scalars(stmt.options(selectinload(Accident.severity))).unique().all()
    return Response(rp.accidents_csv(rows), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="accident_summary.csv"'})


@router.get("/accidents/{accident_id}.pdf")
def accident_pdf(accident_id: int, db: Session = Depends(get_db), _: User = Depends(get_media_user)):
    a = db.get(Accident, accident_id)
    if not a:
        raise HTTPException(404, "Accident not found")
    return Response(rp.accident_pdf(a), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{a.accident_uid}.pdf"'})


@router.get("/summary.pdf")
def summary_pdf(db: Session = Depends(get_db), _: User = Depends(get_media_user)):
    return Response(rp.summary_pdf(compute_stats(db)), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="statistics_summary.pdf"'})


@router.get("/model-evaluation")
def model_evaluation(_: User = Depends(get_media_user)):
    return {k: read_metrics(k) for k in ("vehicle", "accident", "severity")}


@router.get("/model-evaluation.pdf")
def model_eval_pdf(_: User = Depends(get_media_user)):
    m = {k: read_metrics(k) for k in ("vehicle", "accident", "severity")}
    return Response(rp.model_eval_pdf(m), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="model_evaluation.pdf"'})
