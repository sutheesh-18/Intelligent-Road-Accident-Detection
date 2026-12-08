from __future__ import annotations

from ..models import Accident, Alert, ProcessingJob
from ..schemas.api import AccidentOut, AlertOut, JobOut


def accident_out(a: Accident) -> AccidentOut:
    out = AccidentOut.model_validate(a)
    out.camera_name = a.camera.name if a.camera else None
    out.video_name = a.video.original_name if a.video else None
    return out


def alert_out(al: Alert) -> AlertOut:
    a = al.accident
    ev = {e.kind: e.id for e in a.evidence}
    return AlertOut(
        id=al.id, alert_uid=al.alert_uid, accident_id=a.id, accident_uid=a.accident_uid, camera_id=al.camera_id,
        camera_name=al.camera.name if al.camera else None, severity=al.severity, confidence=al.confidence,
        confidence_source=a.confidence_source, status=al.status, message=al.message, created_at=al.created_at,
        event_time_s=a.event_time_s, screenshot_evidence_id=ev.get("screenshot"), clip_evidence_id=ev.get("clip"),
    )


def job_out(j: ProcessingJob) -> JobOut:
    out = JobOut.model_validate(j)
    out.video_name = j.video.original_name if j.video else None
    out.camera_name = j.camera.name if j.camera else None
    return out
