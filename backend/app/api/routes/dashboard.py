from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ...database.session import get_db
from ...models import Accident, ProcessingJob, SeverityPrediction, User, Video, utcnow
from ...services.serializers import accident_out
from ..deps import get_current_user

router = APIRouter(prefix="/api", tags=["dashboard"])


def compute_stats(db: Session) -> dict:
    total_videos = db.scalar(select(func.count(Video.id))) or 0
    processed = db.scalar(select(func.count(Video.id)).where(Video.status == "processed")) or 0
    total_acc = db.scalar(select(func.count(Accident.id))) or 0
    sev = {"minor": 0, "moderate": 0, "severe": 0}
    for name, n in db.execute(select(SeverityPrediction.severity, func.count()).group_by(SeverityPrediction.severity)):
        sev[name] = n
    st = dict(db.execute(select(Accident.status, func.count()).group_by(Accident.status)).all())
    since = utcnow() - timedelta(days=29)
    rows = db.execute(select(Accident.detected_at, SeverityPrediction.severity).outerjoin(SeverityPrediction)
                      .where(Accident.detected_at >= since)).all()
    per_day: dict[str, dict] = defaultdict(lambda: {"minor": 0, "moderate": 0, "severe": 0, "total": 0})
    for ts, sv in rows:
        d = per_day[ts.date().isoformat()]
        d["total"] += 1
        if sv:
            d[sv] += 1
    trend = []
    for i in range(30):
        day = (since + timedelta(days=i)).date().isoformat()
        trend.append({"date": day, **per_day.get(day, {"minor": 0, "moderate": 0, "severe": 0, "total": 0})})
    jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.status == "completed")).all()
    by_class: dict[str, int] = defaultdict(int)
    fps, lat, vehicles = [], [], 0
    for j in jobs:
        s = j.summary or {}
        for k, v in (s.get("vehicles_by_class") or {}).items():
            by_class[k] += v
        vehicles += s.get("unique_vehicles", 0)
        if s.get("processing_fps"):
            fps.append(s["processing_fps"])
        if s.get("latency_ms_mean"):
            lat.append(s["latency_ms_mean"])
    recent = db.scalars(select(Accident).options(selectinload(Accident.evidence), selectinload(Accident.severity))
                        .order_by(Accident.id.desc()).limit(6)).all()
    return {
        "total_videos": total_videos, "videos_processed": processed, "total_accidents": total_acc, "severity": sev,
        "pending_verification": st.get("pending", 0), "verified": st.get("verified", 0), "rejected": st.get("rejected", 0),
        "trend": trend, "recent_accidents": [accident_out(a).model_dump(mode="json") for a in recent],
        "detection": {"jobs_completed": len(jobs), "unique_vehicles": vehicles, "vehicles_by_class": dict(by_class),
                      "avg_fps": round(sum(fps) / len(fps), 2) if fps else 0.0,
                      "avg_latency_ms": round(sum(lat) / len(lat), 1) if lat else 0.0},
    }


@router.get("/dashboard/stats")
def dashboard_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return compute_stats(db)
