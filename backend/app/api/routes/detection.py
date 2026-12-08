import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...database.session import get_db
from ...models import Camera, ProcessingJob, User, Video
from ...schemas.api import JobOut, StartDetection, StartLive, StopLive
from ...schemas.common import Page
from ...services.jobs import get_job_manager
from ...services.runtime import RuntimeParams, get_runtime_params
from ...services.serializers import job_out
from ..deps import get_current_user, get_media_user

router = APIRouter(prefix="/api/detection", tags=["detection"])
log = logging.getLogger(__name__)


def _params(db: Session, override) -> RuntimeParams:
    base = get_runtime_params(db).model_dump()
    if override:
        base.update(override.model_dump(exclude_none=True))
    return RuntimeParams(**base)


@router.post("/start", response_model=JobOut, status_code=202)
def start_detection(body: StartDetection, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v = db.get(Video, body.video_id)
    if not v:
        raise HTTPException(404, "Video not found")
    path = get_settings().uploads_dir / v.stored_name
    if not path.exists():
        raise HTTPException(404, "Video file is missing on disk")
    mgr = get_job_manager()
    if any(mgr.is_active(j.id) for j in v.jobs):
        raise HTTPException(409, "This video is already being processed")
    params = _params(db, body.params)
    job = ProcessingJob(video_id=v.id, camera_id=v.camera_id, source_type="video", status="queued",
                        total_frames=v.frame_count, params=params.model_dump(), created_by=user.id)
    db.add(job)
    v.status = "processing"
    db.commit()
    mgr.start_file_job(job.id, str(path), params)
    return job_out(job)


def _resolve_source(db: Session, body: StartLive) -> tuple[str | int, str, Optional[Camera]]:
    cam = db.get(Camera, body.camera_id) if body.camera_id else None
    if body.camera_id and not cam:
        raise HTTPException(404, "Camera not found")
    src = (body.source or (cam.source_url if cam else None) or "").strip()
    if not src:
        src = "0"
    if src.isdigit():
        return int(src), "webcam", cam
    if src.lower().startswith(("rtsp://", "rtmp://", "http://", "https://")):
        return src, "cctv", cam
    raise HTTPException(422, "Source must be a webcam index (e.g. 0) or an rtsp/rtmp/http(s) stream URL")


@router.post("/webcam/start", response_model=JobOut, status_code=202)
def start_live(body: StartLive, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Start live detection on the backend machine's webcam, or on a CCTV/IP-camera stream URL."""
    src, kind, cam = _resolve_source(db, body)
    params = _params(db, body.params)
    job = ProcessingJob(camera_id=cam.id if cam else None, source_type=kind, source=None if isinstance(src, int) else
                        src.split("@")[-1][:200], status="queued", params=params.model_dump(), created_by=user.id)
    db.add(job)
    db.commit()
    if not get_job_manager().start_live_job(job.id, src, params):
        job.status, job.error = "failed", "Another detection job is already running"
        db.commit()
        raise HTTPException(409, "Another detection job is already running. Stop it or wait for it to finish.")
    return job_out(job)


@router.post("/webcam/stop", response_model=Optional[JobOut])
def stop_live(body: StopLive | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    mgr = get_job_manager()
    q = select(ProcessingJob).where(ProcessingJob.source_type.in_(["webcam", "cctv"]),
                                    ProcessingJob.status.in_(["queued", "running"]))
    if body and body.job_id:
        q = q.where(ProcessingJob.id == body.job_id)
    jobs = db.scalars(q).all()
    if not jobs:
        raise HTTPException(404, "No live detection session is running")
    for j in jobs:
        mgr.cancel(j.id)
    return job_out(jobs[0])


@router.get("/jobs", response_model=Page[JobOut])
def list_jobs(status_: Optional[str] = Query(None, alias="status"), video_id: Optional[int] = None,
              source_type: Optional[str] = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = select(ProcessingJob)
    if status_:
        q = q.where(ProcessingJob.status == status_)
    if video_id:
        q = q.where(ProcessingJob.video_id == video_id)
    if source_type:
        q = q.where(ProcessingJob.source_type == source_type)
    from sqlalchemy import func
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(ProcessingJob.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=[job_out(j) for j in rows], total=total, page=page, page_size=page_size)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    j = db.get(ProcessingJob, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    return job_out(j)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    j = db.get(ProcessingJob, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    if j.status not in ("queued", "running"):
        raise HTTPException(409, f"Job is already {j.status}")
    get_job_manager().cancel(job_id)
    return job_out(j)


@router.get("/jobs/{job_id}/preview/{name}")
def job_preview(job_id: int, name: str, _: User = Depends(get_media_user)):
    if "/" in name or "\\" in name or not name.endswith(".jpg"):
        raise HTTPException(400, "Invalid preview name")
    p = get_settings().previews_dir / f"job_{job_id}" / name
    if not p.exists():
        raise HTTPException(404, "Preview not found")
    return FileResponse(p, media_type="image/jpeg")


@router.get("/jobs/{job_id}/annotated")
def job_annotated(job_id: int, _: User = Depends(get_media_user)):
    p = get_settings().annotated_dir / f"job_{job_id}.mp4"
    if not p.exists():
        raise HTTPException(404, "No annotated video for this job")
    return FileResponse(p, media_type="video/mp4")


@router.get("/live", response_model=Optional[JobOut])
def active_live(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    j = db.scalar(select(ProcessingJob).where(ProcessingJob.source_type.in_(["webcam", "cctv"]),
                                              ProcessingJob.status.in_(["queued", "running"])).order_by(ProcessingJob.id.desc()))
    return job_out(j) if j else None


@router.get("/stream/{job_id}")
async def stream(job_id: int, _: User = Depends(get_media_user)):
    """MJPEG stream of annotated frames of a running live session."""
    mgr = get_job_manager()

    async def gen():
        last = None
        idle = 0
        while mgr.is_active(job_id) and idle < 300:
            frame = mgr.latest_frame(job_id)
            if frame is not None and frame is not last:
                last, idle = frame, 0
                yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"
            else:
                idle += 1
            await asyncio.sleep(0.08)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame")
