"""Runtime-tunable detection parameters (stored in the database, editable by admins)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..models import AppSetting, utcnow


class RuntimeParams(BaseModel):
    imgsz: int = Field(416, ge=160, le=1280, description="YOLO inference size (smaller = faster)")
    conf: float = Field(0.35, ge=0.05, le=0.95)
    iou: float = Field(0.5, ge=0.1, le=0.95)
    frame_stride: int = Field(2, ge=1, le=30, description="Process every Nth frame")
    max_width: int = Field(640, ge=320, le=1920, description="Frames are downscaled to this width")
    accident_threshold: float = Field(0.55, ge=0.1, le=0.99)
    confirm_s: float = Field(0.3, ge=0.0, le=3.0)
    cooldown_s: float = Field(10.0, ge=1.0, le=120.0)
    clip_pre_s: float = Field(3.0, ge=0.5, le=15.0)
    clip_post_s: float = Field(3.0, ge=0.5, le=15.0)
    decision_mode: Literal["auto", "rules", "hybrid", "model"] = "auto"
    device: Literal["cpu", "cuda", "auto"] = "cpu"
    save_annotated_video: bool = False


class RuntimeParamsUpdate(BaseModel):
    """Partial update - only provided fields change."""
    imgsz: int | None = Field(None, ge=160, le=1280)
    conf: float | None = Field(None, ge=0.05, le=0.95)
    iou: float | None = Field(None, ge=0.1, le=0.95)
    frame_stride: int | None = Field(None, ge=1, le=30)
    max_width: int | None = Field(None, ge=320, le=1920)
    accident_threshold: float | None = Field(None, ge=0.1, le=0.99)
    confirm_s: float | None = Field(None, ge=0.0, le=3.0)
    cooldown_s: float | None = Field(None, ge=1.0, le=120.0)
    clip_pre_s: float | None = Field(None, ge=0.5, le=15.0)
    clip_post_s: float | None = Field(None, ge=0.5, le=15.0)
    decision_mode: Literal["auto", "rules", "hybrid", "model"] | None = None
    device: Literal["cpu", "cuda", "auto"] | None = None
    save_annotated_video: bool | None = None


def get_runtime_params(db: Session) -> RuntimeParams:
    row = db.get(AppSetting, "runtime")
    return RuntimeParams(**(row.value if row else {}))


def save_runtime_params(db: Session, update: RuntimeParamsUpdate) -> RuntimeParams:
    current = get_runtime_params(db).model_dump()
    current.update(update.model_dump(exclude_none=True))
    params = RuntimeParams(**current)  # re-validate
    row = db.get(AppSetting, "runtime")
    if row is None:
        db.add(AppSetting(key="runtime", value=params.model_dump(), updated_at=utcnow()))
    else:
        row.value = params.model_dump()
        row.updated_at = utcnow()
    db.commit()
    return params
