import hashlib
import logging
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...database.session import get_db
from ...models import Camera, ProcessingJob, User, Video
from ...schemas.common import Page
from ...schemas.api import VideoOut
from ...services.jobs import get_job_manager
from ...services.media import probe_video
from ..deps import get_current_user, get_media_user, require_admin

router = APIRouter(prefix="/api/videos", tags=["videos"])
log = logging.getLogger(__name__)
CHUNK = 1024 * 1024


@router.post("/upload", response_model=VideoOut, status_code=201)
async def upload_video(file: UploadFile = File(...), camera_id: Optional[int] = Form(None),
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = get_settings()
    original = Path(file.filename or "video").name[:200]
    ext = Path(original).suffix.lower()
    if ext not in s.allowed_extensions:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(s.allowed_extensions))}")
    if camera_id is not None and not db.get(Camera, camera_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Camera not found")
    if camera_id is None:
        cam = db.scalar(select(Camera).where(Camera.source_type == "upload"))
        camera_id = cam.id if cam else None
    stored = f"{uuid.uuid4().hex}{ext}"
    dest = s.uploads_dir / stored
    limit, size, sha = s.MAX_UPLOAD_MB * 1024 * 1024, 0, hashlib.sha256()
    try:
        with open(dest, "wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"File exceeds {s.MAX_UPLOAD_MB} MB limit")
                sha.update(chunk)
                out.write(chunk)
        if size == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Uploaded file is empty")
        try:
            info = probe_video(dest)
        except ValueError as e:
            raise HTTPException(422, str(e))
        v = Video(original_name=original, stored_name=stored, size_bytes=size, sha256=sha.hexdigest(),
                  camera_id=camera_id, uploaded_by=user.id, **info)
        db.add(v)
        db.commit()
        return v
    except Exception:
        dest.unlink(missing_ok=True)
        raise


@router.get("", response_model=Page[VideoOut])
def list_videos(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
                _: User = Depends(get_current_user)):
    total = db.scalar(select(func.count(Video.id))) or 0
    rows = db.scalars(select(Video).order_by(Video.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=rows, total=total, page=page, page_size=page_size)


@router.get("/{video_id}", response_model=VideoOut)
def get_video(video_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(404, "Video not found")
    return v


@router.get("/{video_id}/file")
def video_file(video_id: int, db: Session = Depends(get_db), _: User = Depends(get_media_user)):
    v = db.get(Video, video_id)
    path = get_settings().uploads_dir / v.stored_name if v else None
    if not v or not path.exists():
        raise HTTPException(404, "Video file not found")
    mt = {".mp4": "video/mp4", ".mov": "video/quicktime", ".avi": "video/x-msvideo"}.get(path.suffix, "video/mp4")
    return FileResponse(path, media_type=mt, filename=None)


@router.delete("/{video_id}", status_code=204)
def delete_video(video_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(404, "Video not found")
    mgr = get_job_manager()
    if any(mgr.is_active(j.id) for j in v.jobs):
        raise HTTPException(409, "Video is being processed; cancel the job first")
    (get_settings().uploads_dir / v.stored_name).unlink(missing_ok=True)
    db.delete(v)
    db.commit()
