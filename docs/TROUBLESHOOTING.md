# Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `pip install` fails for a package on Python 3.13 | Upgrade pip (`python -m pip install -U pip`); all requirements have cp313 wheels as of verification. If one doesn't, use `backend/requirements.lock.txt` versions, or install Python 3.12 (everything works there too; only the `venv` changes). |
| `lap` fails to build | Use a prebuilt wheel: `pip install lap>=0.5.12`; Ultralytics also falls back to installing `lapx`. |
| PyTorch is huge / CUDA libraries download (Linux) | Install the CPU wheel first: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`. |
| "Vehicle model weights not found ... download failed" | No internet: run `python scripts/download_models.py` on a connected machine and copy `ai_models/vehicle_detection/yolo26n.pt`. |
| Job shows `failed` | Open Video Analysis -> the red error message (also in `storage/logs/app.log`). Typical: weights missing, corrupt video, out of memory (lower `imgsz` / `max_width`). |
| Frontend shows "Cannot reach the server" | Backend not running on :8000, or you changed the port - set `VITE_PROXY_TARGET` (dev) or `VITE_API_URL` (build). |
| Login works but pages 401 after a while | Token expired (`ACCESS_TOKEN_EXPIRE_MINUTES`) or you logged out elsewhere. |
| Live monitoring: "Could not open the video source" | Webcam index wrong (try 1), webcam in use by another app, or OS camera privacy setting blocks Python. For RTSP: check URL/credentials with VLC; set `OPENCV_FFMPEG_CAPTURE_OPTIONS=rtsp_transport;tcp` for flaky UDP. |
| Live view empty but job `running` | First frames take a few seconds (model load). If it stays empty, the source produced no frames. |
| `409 Another detection job is already running` | By design (CPU protection). Cancel it in Video Analysis, or raise `MAX_CONCURRENT_JOBS` if you have the RAM/CPU. |
| Evidence clip downloads but won't play | ffmpeg unavailable -> mp4v fallback. `pip install imageio-ffmpeg` (bundles ffmpeg). |
| Slow processing | `imgsz` 320-416, process every 2nd-3rd frame, `max_width` 640, close other apps. See measured FPS in README. |
| Many false alarms / missed accidents | See docs/TUNING.md. |
| PostgreSQL `connection refused` / auth error | Check `DATABASE_URL`; create the DB: `createdb road_accidents`; then `cd backend && alembic upgrade head`. |
| SQLite "database is locked" | Rare under heavy parallel writes; use PostgreSQL. |
| Windows: `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| Uploads over 500 MB rejected (413) | Raise `MAX_UPLOAD_MB` (and nginx `client_max_body_size` behind a proxy). |
