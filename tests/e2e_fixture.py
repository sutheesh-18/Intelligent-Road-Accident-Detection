"""Creates ONE test-only accident record (real video frames as evidence) so the review UI can be exercised.
Run with DATABASE_URL / STORAGE_DIR pointing at a throw-away location - never at your real data."""
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.database.seed import seed  # noqa: E402
from app.database.session import SessionLocal, init_db  # noqa: E402
from app.ml.accident_engine import Candidate  # noqa: E402
from app.models import ProcessingJob  # noqa: E402
from app.services.accidents import save_accident  # noqa: E402

init_db()
cap = cv2.VideoCapture(str(ROOT / "tests/data/car-detection.mp4"))
cap.set(cv2.CAP_PROP_POS_FRAMES, 200)
frames = []
for _ in range(40):
    ok, f = cap.read()
    if ok:
        frames.append(cv2.resize(f, (640, 360)))
with SessionLocal() as db:
    seed(db)
    job = ProcessingJob(source_type="video", camera_id=1, status="completed")
    db.add(job); db.flush()
    c = Candidate(t=17.0, frame_index=210, ids=[1, 2], classes=["car", "car"], contact_start=16.6, rule_score=0.72, rel_speed=0.09,
                  n_active=2, confidence=0.72, confidence_source="rule_score", detector="rules")
    trk = {"1": {"class": "car", "points": [{"t": 15 + i * .25, "cx": 100 + i * 20, "cy": 200 - i * 3, "w": 60, "h": 35} for i in range(10)]},
           "2": {"class": "car", "points": [{"t": 15 + i * .25, "cx": 400 - i * 22, "cy": 190 + i * 2, "w": 60, "h": 35} for i in range(10)]}}
    sev = {"severity": "moderate", "method": "heuristic", "confidence": None, "probabilities": None, "score": 0.47, "model_version": "heuristic-v1"}
    feats = {"rel_speed_at_impact": 0.09, "max_pre_speed": 0.11, "max_drop_ratio": 0.8, "max_heading_change_deg": 22.0, "n_involved": 2.0, "n_active_vehicles": 2.0,
             "has_motorcycle": 0.0, "has_heavy_vehicle": 0.0, "stationary_after_s": 1.5, "post_displacement": 0.02, "max_aspect_change": 0.1, "max_area_change": 0.2, "rule_score": 0.72}
    acc = save_accident(db, job, c, sev, feats, frames[0], frames, 8.0, trk, "Uploaded Videos")
    print("fixture accident", acc.accident_uid)
