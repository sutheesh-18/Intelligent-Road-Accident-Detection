import shutil

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...database.session import get_db
from ...models import Camera, User
from ...schemas.api import CameraCreate, CameraOut
from ...services.models import ml_status, read_metrics, reload_models
from ...services.runtime import RuntimeParams, RuntimeParamsUpdate, get_runtime_params, save_runtime_params
from ..deps import get_current_user, require_admin

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    s = get_settings()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    try:
        free_gb = round(shutil.disk_usage(s.storage_root).free / 1e9, 1)
    except OSError:
        free_gb = None
    body = {"status": "ok" if db_ok else "degraded", "database": "up" if db_ok else "down", "app": s.APP_NAME,
            "environment": s.APP_ENV, "storage_free_gb": free_gb,
            "database_backend": s.DATABASE_URL.split(":", 1)[0].split("+")[0]}
    if not db_ok:
        from fastapi.responses import JSONResponse
        return JSONResponse(body, status_code=503)
    return body


@router.get("/ml/status")
def ml(_: User = Depends(get_current_user)):
    return ml_status()


@router.post("/ml/reload")
def ml_reload(_: User = Depends(require_admin)):
    reload_models()
    return ml_status()


@router.get("/settings/runtime", response_model=RuntimeParams)
def get_settings_runtime(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return get_runtime_params(db)


@router.put("/settings/runtime", response_model=RuntimeParams)
def put_settings_runtime(body: RuntimeParamsUpdate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return save_runtime_params(db, body)


@router.get("/cameras", response_model=list[CameraOut])
def cameras(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.scalars(select(Camera).order_by(Camera.id)).all()


@router.post("/cameras", response_model=CameraOut, status_code=201)
def create_camera(body: CameraCreate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    if db.scalar(select(Camera).where(Camera.name == body.name)):
        raise HTTPException(409, "A camera with this name already exists")
    c = Camera(**body.model_dump())
    db.add(c)
    db.commit()
    return c


@router.delete("/cameras/{camera_id}", status_code=204)
def deactivate_camera(camera_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    c = db.get(Camera, camera_id)
    if not c:
        raise HTTPException(404, "Camera not found")
    c.is_active = False  # soft delete keeps accident history intact
    db.commit()
