"""Integration tests that run the real detector/tracker on a REAL traffic video (normal traffic sample)."""
import threading
import time

import cv2

from app.database.session import SessionLocal
from app.models import ProcessingJob
from app.services.jobs import get_job_manager
from app.services.media import write_clip
from app.services.runtime import RuntimeParams
import numpy as np


def _wait(client, headers, jid, timeout=240):
    for _ in range(timeout * 2):
        s = client.get(f"/api/detection/jobs/{jid}", headers=headers).json()
        if s["status"] in ("completed", "failed", "cancelled"):
            return s
        time.sleep(0.5)
    raise AssertionError("job timeout")


def test_real_video_detection_tracking_via_api(client, operator, real_video):
    v = client.post("/api/videos/upload", files={"file": ("cars.mp4", real_video.read_bytes(), "video/mp4")}, headers=operator).json()
    j = client.post("/api/detection/start", json={"video_id": v["id"], "params": {"save_annotated_video": True}}, headers=operator).json()
    s = _wait(client, operator, j["id"])
    assert s["status"] == "completed", s
    sm = s["summary"]
    assert sm["processed_frames"] > 100 and sm["processing_fps"] > 0 and sm["latency_ms_mean"] > 0
    assert sm["unique_vehicles"] >= 1 and "car" in sm["vehicles_by_class"]       # real YOLO + ByteTrack output
    assert all(t["id"] >= 0 and t["last_t"] >= t["first_t"] for t in sm["tracks"])
    assert s["accidents_found"] == 0, "false alarm on normal traffic"
    assert len(sm["preview_frames"]) == 6
    pv = client.get(f"/api/detection/jobs/{j['id']}/preview/1.jpg", headers=operator)
    assert pv.status_code == 200 and pv.content[:2] == b"\xff\xd8"
    an = client.get(f"/api/detection/jobs/{j['id']}/annotated", headers=operator)
    assert an.status_code == 200 and len(an.content) > 1000
    assert client.get("/api/detection/jobs/%d/preview/..%%2Fx.jpg" % j["id"], headers=operator).status_code in (400, 404)
    assert client.get("/api/dashboard/stats", headers=operator).json()["detection"]["jobs_completed"] >= 1


def test_job_cancel(client, operator, real_video):
    v = client.post("/api/videos/upload", files={"file": ("c2.mp4", real_video.read_bytes(), "video/mp4")}, headers=operator).json()
    j = client.post("/api/detection/start", json={"video_id": v["id"]}, headers=operator).json()
    time.sleep(2.5)
    assert client.post(f"/api/detection/jobs/{j['id']}/cancel", headers=operator).status_code == 200
    s = _wait(client, operator, j["id"])
    assert s["status"] == "cancelled"
    assert client.post(f"/api/detection/jobs/{j['id']}/cancel", headers=operator).status_code == 409


def test_missing_weights_fails_job_cleanly(client, operator, tiny_video, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "VEHICLE_MODEL_PATH", "ai_models/vehicle_detection/does_not_exist.pt")
    monkeypatch.setattr(get_settings(), "VEHICLE_MODEL_URL", "http://127.0.0.1:9/none.pt")
    v = client.post("/api/videos/upload", files={"file": ("t.mp4", tiny_video.read_bytes(), "video/mp4")}, headers=operator).json()
    j = client.post("/api/detection/start", json={"video_id": v["id"]}, headers=operator).json()
    s = _wait(client, operator, j["id"], 60)
    assert s["status"] == "failed" and "weights" in s["error"].lower()
    assert client.get(f"/api/videos/{v['id']}", headers=operator).json()["status"] == "failed"


def test_live_session_with_stream_source_produces_frames(client, operator, real_video):
    """Service-level live test using a video FILE as the capture source (no camera hardware in CI)."""
    with SessionLocal() as db:
        job = ProcessingJob(source_type="webcam", camera_id=2, status="queued")
        db.add(job)
        db.commit()
        jid = job.id
    mgr = get_job_manager()
    assert mgr.start_live_job(jid, str(real_video), RuntimeParams(frame_stride=3))
    assert mgr.start_live_job(jid + 1000, str(real_video), RuntimeParams()) is False     # slot protection
    frame = None
    for _ in range(80):
        frame = mgr.latest_frame(jid)
        if frame:
            break
        time.sleep(0.25)
    assert frame and frame[:2] == b"\xff\xd8"
    mgr.cancel(jid)
    for _ in range(60):
        if not mgr.is_active(jid):
            break
        time.sleep(0.25)
    assert client.get(f"/api/detection/jobs/{jid}", headers=operator).json()["status"] in ("cancelled", "completed")


def test_clip_writer_makes_playable_h264(tmp_path):
    frames = [np.full((180, 320, 3), i * 10 % 255, np.uint8) for i in range(24)]
    p = tmp_path / "c.mp4"
    size = write_clip(p, frames, 8.0)
    assert size > 500
    cap = cv2.VideoCapture(str(p))
    n = 0
    while cap.read()[0]:
        n += 1
    assert n == 24
    head = p.read_bytes()[:64]
    assert b"ftyp" in head
    assert b"avc1" in p.read_bytes()[:4096] or b"avc1" in p.read_bytes()      # H.264 -> plays in browsers
