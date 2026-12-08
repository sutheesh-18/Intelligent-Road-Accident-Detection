# Testing

## Automated
```bash
python scripts/download_sample_video.py        # real traffic sample used by integration tests (tests skip without it)
cd backend
pip install -r requirements-dev.txt
pytest -q                                       # 37 tests, ~1 min on CPU
# against PostgreSQL instead of SQLite:
RAD_TEST_DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/road_test pytest -q --ignore=tests/test_training_smoke.py
```
| File | Covers |
|---|---|
| `test_security.py` | bcrypt hashing + salting, JWT round-trip, tamper rejection, logout revocation |
| `test_api.py` | health/DB, Swagger paths, login (user/e-mail, bad password, validation), 401 on all protected routes, logout, RBAC (admin-only verify/settings/users), upload validation (type, empty, corrupt, > size limit, path-traversal name), upload -> job -> completed lifecycle, `?token=` media auth, webcam source validation (file://, paths rejected), accident persistence with 3 evidence files, **duplicate suppression**, evidence download, verify -> alert status, filters/search/sort, dashboard, CSV (+formula-injection guard), PDF reports, honest "no model" status |
| `test_ml_engine.py` | head-on crash detected exactly once; **overlapping boxes, parked neighbours, gentle queueing, free-flowing traffic do NOT trigger**; cool-down/de-dup; feature shapes/ranges; windowing causality; severity feature set; fallbacks without trained models |
| `test_pipeline.py` | **real YOLO26 + ByteTrack on a real video** through the API (frames, FPS, latency, vehicles, tracks, previews, annotated video), no false alarm on that normal-traffic video, job cancel, missing-weights failure handled cleanly, live-session service (frames produced, slot protection), H.264 clip validity |
| `test_training_smoke.py` | accident training script, severity training script (+ refuses tiny datasets), dataset window builder on a real video, trained models load into the engine/predictor |

Other checks (not part of `pytest`):
* `python tests/smoke_vehicle_training.py video1.mp4 video2.mp4` - frames -> YOLO split -> 1-epoch fine-tune -> evaluate, with pseudo-labels (proves the chain runs; the mAP it prints is meaningless).
* `python scripts/api_smoke_test.py --video tests/data/car-detection.mp4` - HTTP smoke test against a running backend.
* `BASE_URL=http://127.0.0.1:8000 python tests/e2e_browser.py` - Playwright/Chromium UI test (needs `pip install playwright && playwright install chromium`, a running backend serving `frontend/dist`, and a one-off `tests/e2e_fixture.py` run against a *throw-away* database).
* `cd backend && alembic upgrade head && alembic check` - migrations match the models.
* `cd frontend && npm run build` - type-check + production build.

### Important about test data
Synthetic data is used **only** to unit-test logic/plumbing (hand-built trajectories, random feature windows for the training scripts, test-only accident rows). None of it can be mistaken for results: synthetic training runs use `--no-save-metrics`, and the app never contains seeded accidents.

## Manual test checklist
1. **Auth** - log in as admin and operator; wrong password shows an error; Logout returns to the login page; operator sees no Verify/Reject buttons.
2. **Upload** - upload an MP4; try a `.txt` renamed `.mp4` (rejected), a > 500 MB file (rejected), then preview it.
3. **Analysis** - press Analyze; watch progress/FPS; cancel a job; open *Vehicle Detection* for boxes/tracks.
4. **Webcam** - Live Monitoring -> Start; you should see boxes on the annotated MJPEG view; Stop. (Needs a camera on the machine running the backend; the sandbox used for development had none, so this path was verified with a video file as capture source only.)
5. **CCTV** - add a camera in Settings with an `rtsp://` URL; start it in Live Monitoring.
6. **Accident review** - when an event is flagged: Alerts -> open -> play the clip -> Verify / Reject; check the PDF report and CSV.
7. **Failure handling** - stop the backend: the UI shows "Cannot reach the server"; start a job with the weights file removed: the job shows a clear error.
8. **Accuracy** - follow docs/TUNING.md to count false alarms on your own footage.

## Measured results (development sandbox)
Environment: Python 3.13.18, Linux, Intel Xeon @ 2.10 GHz **1 vCPU**, 4 GB RAM, PyTorch CPU, YOLO26n pretrained, test video 768x432 @ 12.5 fps (377 frames, parking-lot scene). Your laptop will differ - re-run `python training/evaluate.py benchmark --video <file>`.

| Detector image size | Frame step | Processed FPS | Detector latency mean / p95 |
|---|---|---|---|
| 320 | 1 | 30.7 | 28.5 / 32.2 ms |
| 320 | 2 | 36.8 | 22.5 / 27.2 ms |
| 416 (default) | 1 | 23.7 | 38.4 / 47.4 ms |
| 416 (default) | 2 | 23.0 | 38.4 / 47.1 ms |
| 640 | 1 | 12.2 | 78.3 / 95.1 ms |
| 640 | 2 | 12.4 | 75.5 / 93.4 ms |

(Detector + tracker + feature extraction only; full jobs through the API, which also draw frames, write previews and update the database, ran at 12-27 processed FPS at imgsz 416 across repeated runs on the same machine - throughput varies with system load, so treat all figures as indicative.) Raw numbers: `docs/benchmark_results.json`.

**Not measured, because no suitable data was available:** vehicle-detection mAP/precision/recall on a labelled traffic dataset, accident-detection precision/recall/F1, severity accuracy/confusion matrix. The model-evaluation report therefore says "no evaluation exists" for each until you train and evaluate on your data.
