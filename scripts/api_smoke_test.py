#!/usr/bin/env python
"""End-to-end API smoke test against a RUNNING backend (standard library only).

  python scripts/api_smoke_test.py [--base http://127.0.0.1:8000] [--video path.mp4] [--admin-password ...]
Exits non-zero on the first failure.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid


def call(base, method, path, token=None, body=None, raw=None, ctype=None):
    h = {}
    if token:
        h["Authorization"] = f"Bearer {token}"
    data = raw
    if body is not None:
        data, ctype = json.dumps(body).encode(), "application/json"
    if ctype:
        h["Content-Type"] = ctype
    req = urllib.request.Request(base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            b = r.read()
            return r.status, (json.loads(b) if b and "json" in r.headers.get("Content-Type", "") else b)
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b)
        except Exception:
            return e.code, b


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if not cond else ""))
    if not cond:
        sys.exit(1)


def multipart(field, filename, content):
    bnd = uuid.uuid4().hex
    body = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\nContent-Type: video/mp4\r\n\r\n").encode() + content + f"\r\n--{bnd}--\r\n".encode()
    return body, f"multipart/form-data; boundary={bnd}"


ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://127.0.0.1:8000")
ap.add_argument("--video")
ap.add_argument("--admin-user", default="admin")
ap.add_argument("--admin-password", default="Admin@12345")
a = ap.parse_args()
B = a.base.rstrip("/")

s, j = call(B, "GET", "/api/health"); check("health", s == 200 and j["database"] == "up")
s, _ = call(B, "GET", "/api/accidents"); check("protected endpoint requires login", s == 401)
s, j = call(B, "POST", "/api/auth/login", body={"username": a.admin_user, "password": "definitely-wrong"}); check("bad login rejected", s == 401)
s, j = call(B, "POST", "/api/auth/login", body={"username": a.admin_user, "password": a.admin_password}); check("admin login", s == 200, j)
T = j["access_token"]
s, j = call(B, "GET", "/api/dashboard/stats", T); check("dashboard stats", s == 200 and "severity" in j)
s, j = call(B, "GET", "/api/accidents", T); check("list accidents", s == 200 and "items" in j)
s, j = call(B, "GET", "/api/alerts", T); check("list alerts", s == 200)
s, j = call(B, "GET", "/api/ml/status", T); check("ml status", s == 200)
print("   engine:", "trained accident model" if j["accident_model"]["available"] else "rule-based", "| severity:", "xgboost" if j["severity_model"]["available"] else "heuristic")
if a.video:
    content = open(a.video, "rb").read()
    body, ct = multipart("file", "smoke.mp4", content)
    s, v = call(B, "POST", "/api/videos/upload", T, raw=body, ctype=ct); check("video upload", s == 201, v)
    s, job = call(B, "POST", "/api/detection/start", T, body={"video_id": v["id"]}); check("start detection", s == 202, job)
    t0 = time.time()
    while time.time() - t0 < 600:
        s, job = call(B, "GET", f"/api/detection/jobs/{job['id']}", T)
        if job["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(1)
    check("job completed", job["status"] == "completed", job.get("error"))
    sm = job["summary"]
    print(f"   {sm['processed_frames']} frames, {sm['processing_fps']} FPS, {sm['unique_vehicles']} vehicles, {job['accidents_found']} accident(s)")
print("ALL SMOKE CHECKS PASSED")
