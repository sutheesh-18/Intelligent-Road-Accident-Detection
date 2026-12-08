"""Persist an accident with its evidence, severity prediction and alert (atomically, de-duplicated)."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..ml.accident_engine import Candidate
from ..models import Accident, AccidentEvidence, Alert, ProcessingJob, SeverityPrediction, utcnow
from .media import write_clip

log = logging.getLogger(__name__)


def build_message(acc: Accident, severity: str, camera_name: str) -> str:
    return (f"Possible accident ({severity} visual severity) on camera '{camera_name}' at "
            f"{acc.event_time_s:.1f}s. Awaiting human verification - no emergency service has been contacted.")


def save_accident(db: Session, job: ProcessingJob, cand: Candidate, severity: dict, features: dict,
                  screenshot: np.ndarray, clip_frames: list[np.ndarray], clip_fps: float, tracking: dict,
                  camera_name: str = "") -> Optional[Accident]:
    """Returns the Accident, or None when a duplicate was suppressed."""
    s = get_settings()
    dedup = "-".join(str(i) for i in sorted(cand.ids))
    acc = Accident(
        job_id=job.id, video_id=job.video_id, camera_id=job.camera_id, detected_at=utcnow(),
        event_time_s=cand.t, frame_index=cand.frame_index, detector=cand.detector,
        confidence=cand.confidence, confidence_source=cand.confidence_source, rule_score=cand.rule_score,
        model_probability=cand.model_probability, involved_track_ids=[int(i) for i in cand.ids],
        involved_classes=list(cand.classes), dedup_key=dedup, status="pending",
    )
    db.add(acc)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        log.info("Duplicate accident suppressed (job %s, tracks %s)", job.id, dedup)
        return None
    acc.accident_uid = f"ACC-{acc.detected_at:%Y%m%d}-{acc.id:05d}"
    base = acc.accident_uid
    written: list[Path] = []
    try:
        shot = s.screenshots_dir / f"{base}.jpg"
        cv2.imwrite(str(shot), screenshot, [cv2.IMWRITE_JPEG_QUALITY, 90])
        written.append(shot)
        db.add(AccidentEvidence(accident_id=acc.id, kind="screenshot", file_name=shot.name,
                                mime_type="image/jpeg", size_bytes=shot.stat().st_size))
        if clip_frames:
            clip = s.clips_dir / f"{base}.mp4"
            size = write_clip(clip, clip_frames, clip_fps)
            written.append(clip)
            db.add(AccidentEvidence(accident_id=acc.id, kind="clip", file_name=clip.name,
                                    mime_type="video/mp4", size_bytes=size))
        trk = s.tracking_dir / f"{base}.json"
        trk.write_text(json.dumps({"accident": base, "event_time_s": cand.t, "involved": cand.ids,
                                   "trajectories": tracking}, indent=1))
        written.append(trk)
        db.add(AccidentEvidence(accident_id=acc.id, kind="tracking", file_name=trk.name,
                                mime_type="application/json", size_bytes=trk.stat().st_size))
        db.add(SeverityPrediction(accident_id=acc.id, severity=severity["severity"], method=severity["method"],
                                  confidence=severity["confidence"], probabilities=severity["probabilities"],
                                  score=severity["score"], features=features, model_version=severity["model_version"]))
        alert = Alert(accident_id=acc.id, camera_id=job.camera_id, severity=severity["severity"],
                      confidence=acc.confidence, status="pending", message=build_message(acc, severity["severity"], camera_name))
        db.add(alert)
        db.flush()
        alert.alert_uid = f"ALT-{alert.created_at:%Y%m%d}-{alert.id:05d}"
        job.accidents_found = (job.accidents_found or 0) + 1
        db.commit()
    except Exception:
        db.rollback()
        for p in written:  # do not leave orphan evidence files behind
            p.unlink(missing_ok=True)
        raise
    return acc
