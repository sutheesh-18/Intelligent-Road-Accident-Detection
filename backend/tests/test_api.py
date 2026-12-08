import io
import time

from app.database.session import SessionLocal
from app.ml.accident_engine import Candidate
from app.models import Accident, ProcessingJob
from app.services.accidents import save_accident

import numpy as np


def test_health_and_db(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["database"] == "up"


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/api/auth/login", "/api/videos/upload", "/api/videos", "/api/detection/start", "/api/detection/webcam/start",
              "/api/detection/webcam/stop", "/api/accidents", "/api/accidents/{accident_id}", "/api/accidents/{accident_id}/verify",
              "/api/alerts", "/api/dashboard/stats", "/api/health"]:
        assert p in paths, p


def test_login_success_and_failure(client):
    assert client.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401
    r = client.post("/api/auth/login", json={"username": "admin@example.com", "password": "Admin@12345"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
    assert "hashed_password" not in r.text


def test_login_validation_error_is_422(client):
    assert client.post("/api/auth/login", json={"username": ""}).status_code == 422


def test_protected_endpoints_require_token(client):
    for path in ["/api/videos", "/api/accidents", "/api/alerts", "/api/dashboard/stats", "/api/cameras"]:
        assert client.get(path).status_code == 401, path
    assert client.get("/api/videos", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_logout_revokes_token(client):
    r = client.post("/api/auth/login", json={"username": "operator", "password": "Operator@12345"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_rbac_admin_only(client, admin, operator):
    assert client.get("/api/users", headers=operator).status_code == 403
    assert client.get("/api/users", headers=admin).status_code == 200
    assert client.put("/api/settings/runtime", json={"conf": 0.4}, headers=operator).status_code == 403
    assert client.put("/api/settings/runtime", json={"conf": 0.4}, headers=admin).json()["conf"] == 0.4
    assert client.put("/api/settings/runtime", json={"conf": 5}, headers=admin).status_code == 422


def test_upload_rejects_bad_type_empty_corrupt_and_big(client, operator):
    r = client.post("/api/videos/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")}, headers=operator)
    assert r.status_code == 415
    r = client.post("/api/videos/upload", files={"file": ("x.mp4", b"", "video/mp4")}, headers=operator)
    assert r.status_code == 400
    r = client.post("/api/videos/upload", files={"file": ("x.mp4", b"this is not a video" * 100, "video/mp4")}, headers=operator)
    assert r.status_code == 422
    big = io.BytesIO(b"\0" * (6 * 1024 * 1024))
    r = client.post("/api/videos/upload", files={"file": ("big.mp4", big, "video/mp4")}, headers=operator)
    assert r.status_code == 413


def test_path_traversal_filename_is_sanitised(client, operator, tiny_video):
    r = client.post("/api/videos/upload", files={"file": ("../../evil.mp4", tiny_video.read_bytes(), "video/mp4")}, headers=operator)
    assert r.status_code == 201
    assert r.json()["original_name"] == "evil.mp4"


def test_upload_list_stream_and_job_lifecycle(client, operator, tiny_video):
    r = client.post("/api/videos/upload", files={"file": ("tiny.mp4", tiny_video.read_bytes(), "video/mp4")}, headers=operator)
    assert r.status_code == 201
    v = r.json()
    assert v["width"] == 320 and v["frame_count"] == 30
    assert client.get("/api/videos", headers=operator).json()["total"] >= 1
    assert client.get(f"/api/videos/{v['id']}/file", headers=operator).status_code == 200
    # media endpoints accept ?token=
    tok = operator["Authorization"][7:]
    assert client.get(f"/api/videos/{v['id']}/file?token={tok}").status_code == 200
    j = client.post("/api/detection/start", json={"video_id": v["id"], "params": {"frame_stride": 3}}, headers=operator)
    assert j.status_code == 202, j.text
    jid = j.json()["id"]
    for _ in range(120):
        s = client.get(f"/api/detection/jobs/{jid}", headers=operator).json()
        if s["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.5)
    assert s["status"] == "completed", s
    assert s["summary"]["processed_frames"] == 10 and s["accidents_found"] == 0
    assert client.get(f"/api/videos/{v['id']}", headers=operator).json()["status"] == "processed"
    assert client.get("/api/detection/start", headers=operator).status_code in (404, 405)   # wrong method is never a success
    assert client.post("/api/detection/start", json={"video_id": 99999}, headers=operator).status_code == 404


def test_webcam_source_validation(client, operator):
    r = client.post("/api/detection/webcam/start", json={"source": "file:///etc/passwd"}, headers=operator)
    assert r.status_code == 422
    r = client.post("/api/detection/webcam/start", json={"source": "/etc/passwd"}, headers=operator)
    assert r.status_code == 422
    assert client.post("/api/detection/webcam/stop", headers=operator).status_code == 404


def _make_accident(job_id=None, ids=(1, 2), severity="moderate"):
    from app.core.config import get_settings
    cand = Candidate(t=4.2, frame_index=50, ids=list(ids), classes=["car", "car"], contact_start=3.9, rule_score=0.7,
                     rel_speed=0.1, n_active=3, confidence=0.7, confidence_source="rule_score", detector="rules")
    shot = np.full((90, 160, 3), 120, np.uint8)
    frames = [shot.copy() for _ in range(12)]
    sev = {"severity": severity, "method": "heuristic", "confidence": None, "probabilities": None, "score": 0.5, "model_version": "heuristic-v1"}
    with SessionLocal() as db:
        job = ProcessingJob(source_type="video", camera_id=1, status="completed")
        db.add(job)
        db.flush()
        acc = save_accident(db, job, cand, sev, {"rule_score": 0.7}, shot, frames, 6.0, {"1": {"points": []}}, "Uploaded Videos")
        return acc.id, job.id


def test_accident_flow_dedup_verify_alerts_reports(client, admin, operator):
    """Uses TEST-ONLY records written directly through the persistence service."""
    acc_id, job_id = _make_accident()
    r = client.get(f"/api/accidents/{acc_id}", headers=operator)
    assert r.status_code == 200
    a = r.json()
    assert a["status"] == "pending" and a["severity"]["severity"] == "moderate" and a["severity"]["confidence"] is None
    assert {e["kind"] for e in a["evidence"]} == {"screenshot", "clip", "tracking"}
    # duplicate for same job + same tracks is suppressed
    cand = Candidate(t=5, frame_index=60, ids=[2, 1], classes=["car", "car"], contact_start=4, rule_score=0.7, rel_speed=0.1,
                     n_active=2, confidence=0.7, confidence_source="rule_score", detector="rules")
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        dup = save_accident(db, job, cand, {"severity": "minor", "method": "heuristic", "confidence": None, "probabilities": None,
                                            "score": 0.1, "model_version": "x"}, {}, np.zeros((10, 10, 3), np.uint8), [], 6.0, {})
        assert dup is None
    # evidence file download
    clip = next(e for e in a["evidence"] if e["kind"] == "clip")
    rr = client.get(f"/api/evidence/{clip['id']}/file", headers=operator)
    assert rr.status_code == 200 and rr.headers["content-type"] == "video/mp4" and len(rr.content) > 100
    # operators cannot verify, admins can
    assert client.put(f"/api/accidents/{acc_id}/verify", json={"status": "verified"}, headers=operator).status_code == 403
    assert client.put(f"/api/accidents/{acc_id}/verify", json={"status": "bogus"}, headers=admin).status_code == 422
    v = client.put(f"/api/accidents/{acc_id}/verify", json={"status": "rejected", "note": "false alarm"}, headers=admin)
    assert v.status_code == 200 and v.json()["status"] == "rejected" and v.json()["verified_by"] is not None
    al = client.get("/api/alerts?status=rejected", headers=operator).json()
    assert any(x["accident_id"] == acc_id and x["alert_uid"].startswith("ALT-") for x in al["items"])
    # listing, filters, sort
    assert client.get("/api/accidents?severity=moderate&sort_by=confidence&order=asc", headers=operator).json()["total"] >= 1
    assert client.get("/api/accidents?severity=severe", headers=operator).json()["total"] == 0
    assert client.get(f"/api/accidents?q={a['accident_uid']}", headers=operator).json()["total"] == 1
    assert client.get("/api/accidents?severity=bogus", headers=operator).status_code == 422
    assert client.get("/api/accidents/999999", headers=operator).status_code == 404
    # dashboard + reports
    d = client.get("/api/dashboard/stats", headers=operator).json()
    assert d["total_accidents"] >= 1 and d["severity"]["moderate"] >= 1 and len(d["trend"]) == 30
    csv = client.get("/api/reports/accidents.csv", headers=operator)
    assert csv.status_code == 200 and a["accident_uid"] in csv.text
    pdf = client.get(f"/api/reports/accidents/{acc_id}.pdf", headers=operator)
    assert pdf.content[:4] == b"%PDF"
    assert client.get("/api/reports/summary.pdf", headers=operator).content[:4] == b"%PDF"
    assert client.get("/api/reports/model-evaluation.pdf", headers=operator).content[:4] == b"%PDF"
    assert client.get(f"/api/accidents/{acc_id}/tracking", headers=operator).status_code == 200


def test_csv_formula_injection_neutralised():
    from app.services.reports import _safe
    assert _safe("=cmd|' /C calc'!A0").startswith("'")
    assert _safe("normal") == "normal"


def test_ml_status_reports_missing_models_honestly(client, operator):
    s = client.get("/api/ml/status", headers=operator).json()
    assert s["accident_model"]["available"] is False and s["severity_model"]["available"] is False
    assert "heuristic" in s["severity_model"]["note"]
