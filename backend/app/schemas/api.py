from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .common import ORM, UTCDateTime
from ..services.runtime import RuntimeParamsUpdate


# --- auth -------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=255, description="Username or e-mail")
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: int
    email: str
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: UTCDateTime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str = Field("", max_length=128)
    password: str = Field(min_length=8, max_length=72)
    role: Literal["admin", "user"] = "user"


# --- cameras / videos -------------------------------------------------------
class CameraOut(ORM):
    id: int
    name: str
    location: str
    source_type: str
    source_url: Optional[str]
    is_active: bool


class CameraCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    location: str = Field("", max_length=255)
    source_type: Literal["webcam", "cctv"] = "cctv"
    source_url: Optional[str] = Field(None, max_length=512)

    @field_validator("source_url")
    @classmethod
    def _check_url(cls, v):
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if not (v.isdigit() or v.lower().startswith(("rtsp://", "rtmp://", "http://", "https://"))):
            raise ValueError("source must be a webcam index (e.g. 0) or an rtsp/rtmp/http(s) URL")
        return v


class VideoOut(ORM):
    id: int
    original_name: str
    size_bytes: int
    duration_s: float
    fps: float
    width: int
    height: int
    frame_count: int
    status: str
    camera_id: Optional[int]
    created_at: UTCDateTime


class JobOut(ORM):
    id: int
    video_id: Optional[int]
    camera_id: Optional[int]
    source_type: str
    status: str
    progress: float
    processed_frames: int
    total_frames: int
    fps: float
    avg_latency_ms: float
    accidents_found: int
    error: Optional[str]
    params: dict[str, Any]
    summary: dict[str, Any]
    created_at: UTCDateTime
    started_at: Optional[UTCDateTime]
    finished_at: Optional[UTCDateTime]
    video_name: Optional[str] = None
    camera_name: Optional[str] = None


class StartDetection(BaseModel):
    video_id: int
    params: Optional[RuntimeParamsUpdate] = None


class StartLive(BaseModel):
    camera_id: Optional[int] = None
    source: Optional[str] = Field(None, max_length=512, description="Webcam index (0) or rtsp/rtmp/http(s) URL")
    params: Optional[RuntimeParamsUpdate] = None


class StopLive(BaseModel):
    job_id: Optional[int] = None


# --- accidents --------------------------------------------------------------
class EvidenceOut(ORM):
    id: int
    kind: str
    file_name: str
    mime_type: str
    size_bytes: int


class SeverityOut(ORM):
    severity: str
    method: str
    confidence: Optional[float]
    probabilities: Optional[dict[str, float]]
    score: float
    features: dict[str, Any]
    model_version: str
    note: str = "Visual severity estimate from motion cues - not a measure of real injury severity."


class AccidentOut(ORM):
    id: int
    accident_uid: str
    job_id: Optional[int]
    video_id: Optional[int]
    camera_id: Optional[int]
    camera_name: Optional[str] = None
    video_name: Optional[str] = None
    detected_at: UTCDateTime
    event_time_s: float
    frame_index: int
    detector: str
    confidence: float
    confidence_source: str
    rule_score: float
    model_probability: Optional[float]
    involved_track_ids: list[int]
    involved_classes: list[str]
    status: str
    verified_by: Optional[int]
    verified_at: Optional[UTCDateTime]
    verification_note: Optional[str]
    severity: Optional[SeverityOut]
    evidence: list[EvidenceOut]


class VerifyRequest(BaseModel):
    status: Literal["verified", "rejected"]
    note: Optional[str] = Field(None, max_length=1000)


class AlertOut(BaseModel):
    id: int
    alert_uid: str
    accident_id: int
    accident_uid: str
    camera_id: Optional[int]
    camera_name: Optional[str]
    severity: str
    confidence: float
    confidence_source: str
    status: str
    message: str
    created_at: UTCDateTime
    event_time_s: float
    screenshot_evidence_id: Optional[int]
    clip_evidence_id: Optional[int]
