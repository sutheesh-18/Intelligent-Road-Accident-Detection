# Intelligent Road Accident Detection and Severity Prediction

Full-stack system that watches traffic video (uploaded files, a webcam, or CCTV/IP-camera streams), detects and tracks vehicles, flags **possible** accidents, estimates a **visual** severity class, stores evidence (screenshot + H.264 clip + tracks), raises alerts and lets an administrator verify or reject each one.

| Layer | Technology |
|---|---|
| Detection / tracking | YOLO26n (Ultralytics, COCO-pretrained) + ByteTrack, OpenCV, PyTorch (CPU-first) |
| Accident decision | kinematic collision rules, optional trained 1D-CNN+LSTM temporal model |
| Severity | XGBoost classifier when trained, otherwise a transparent heuristic |
| Backend | FastAPI, SQLAlchemy 2, Pydantic v2, Alembic, JWT + bcrypt, background threads |
| Database | PostgreSQL (primary) - SQLite fallback for local development |
| Frontend | React 19 + TypeScript + Tailwind CSS + Recharts (dark/light, responsive) |

![Dashboard](docs/screenshots/dashboard_dark.png)
*(Screenshots show test-fixture data created for UI testing - the application ships with no accident records.)*

## Read this first - what is and is not included
* **Included and verified:** the complete web application, API, database layer, vehicle detection + ByteTrack tracking, rule-based accident engine, evidence/alert/report pipeline, training + evaluation scripts for all three models, tests, docs. See [docs/TESTING.md](docs/TESTING.md) for exactly what was run and what it showed.
* **Not included: trained accident-detection and severity models.** They require labelled accident video that is not bundled (licences, size) and could not be obtained in the build environment. Training them on invented data would produce meaningless numbers, so I did not. Until you train them (docs/DATASETS.md), the app **clearly labels** that it is using the **rule-based engine** and the **heuristic severity** (which reports **no confidence value**). The training scripts were run end-to-end on synthetic data to prove they work, and refuse datasets that are too small.
* **No accuracy claims.** Detection/accident/severity accuracy on real data has **not** been measured. Reports show "no evaluation exists" until you run the evaluation scripts on your data.
* **Severity is visual**: Minor/Moderate/Severe describe how the collision *looks* (speeds, stops, direction change). Real injury severity cannot be determined from ordinary traffic video.
* **No automatic emergency calls.** Every detection is an AI suggestion that waits for an administrator.
* Rule thresholds are **uncalibrated defaults** - tune them on your camera ([docs/TUNING.md](docs/TUNING.md)).

### Known limitations (found while testing)
* The pretrained YOLO26n at the default 416 px missed some vehicles in a top-down parking-lot clip (more were found at 640 px / lower confidence). Unusual angles, night scenes and small/distant vehicles need a larger image size or fine-tuning (`training/train_vehicle.py`).
* The only real footage available for testing was normal traffic (no crashes). The collision engine was validated on hand-built trajectories (crash detected; overlap, queueing, parked and free-flowing traffic ignored) and produced no false alarm on the real clip - that is **not** evidence of real-world recall.
* Not tested in the build environment: Windows installation itself, Docker/compose, physical webcam, RTSP cameras, GPU. (Everything else was run - see docs/TESTING.md. Python 3.13.18 on Linux was used; you have 3.13.14 on Windows.)

## Quick start (Windows 10/11, Python 3.13, Node.js 20/22)
```powershell
# 1) one-time setup (creates venv, installs CPU PyTorch + dependencies, downloads YOLO weights, npm install)
powershell -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
# 2) edit .env  ->  set SECRET_KEY and change the default passwords
# 3) start (two terminals)
.\scripts\run_backend.ps1        # http://127.0.0.1:8000  (Swagger: /docs)
.\scripts\run_frontend.ps1       # http://localhost:5173
```
Linux/macOS: `bash scripts/setup_unix.sh`, then `scripts/run_backend.sh` and `scripts/run_frontend.sh`.

Default accounts (from `.env`, created on first start): `admin / Admin@12345` and `operator / Operator@12345`. **Change them.**
Out of the box SQLite is used (`storage/app.db`) - nothing to install.

### Manual installation
```bash
python -m venv venv && venv\Scripts\activate            # Linux: source venv/bin/activate
pip install torch torchvision                           # Linux CPU: add --index-url https://download.pytorch.org/whl/cpu
pip install -r backend/requirements.txt
copy .env.example .env                                  # cp on Linux
python scripts/download_models.py                       # YOLO26n weights (~5.5 MB; also auto-downloaded on first job)
cd backend && python -m uvicorn app.main:app --reload   # API
cd frontend && npm install && npm run dev               # UI
```

### PostgreSQL (primary database)
```sql
CREATE USER road_user WITH PASSWORD 'road_pass';
CREATE DATABASE road_accidents OWNER road_user;
```
`.env`: `DATABASE_URL=postgresql+psycopg2://road_user:road_pass@localhost:5432/road_accidents`, then `cd backend && alembic upgrade head` (or leave `AUTO_CREATE_TABLES=true`). The same test suite passes on PostgreSQL ([docs/TESTING.md](docs/TESTING.md)). `docker-compose.yml` brings up Postgres + backend + nginx frontend on :8080 (written but **not run** in the build environment).

### Production-style single process
`cd frontend && npm run build` - the backend automatically serves `frontend/dist` at `/` (with SPA fallback), so only `uvicorn app.main:app --host 0.0.0.0 --port 8000` is needed.

## Using it
1. **Video Upload** - drag an MP4/AVI/MOV, preview it, tune options, **Analyze**.
2. **Video Analysis** - live progress, FPS, latency, sampled annotated frames, flagged accidents, optional annotated video.
3. **Vehicle Detection** - classes, confidences, track IDs, timestamps.
4. **Live Monitoring** - webcam of the machine running the backend, or a CCTV/IP stream URL (`rtsp://`, `http://`); annotated MJPEG view.
5. **Alerts / Accident History / Accident Details** - review evidence, trajectories, severity features; admins Verify or Reject; PDF per accident.
6. **Reports** - CSV, statistics PDF, model-evaluation PDF. **Settings** - detection parameters, cameras, users.

### Performance on 8 GB RAM / integrated graphics
Everything runs on CPU. Defaults: image size 416, every 2nd frame, frames resized to 640 px wide, one job at a time. Measured throughput on the 1-vCPU development sandbox is in [docs/TESTING.md](docs/TESTING.md) (e.g. ~24 FPS detector+tracker at 416 px, ~12 FPS at 640 px). For faster training use Google Colab: `training/colab_training.ipynb`.

## Training your own models
```bash
python training/prepare_dataset.py accident --manifest datasets/raw/accident_manifest.csv
python training/train_accident.py        # 1D-CNN+LSTM, reports P/R/F1 + confusion matrix vs. the rule-only baseline
python training/prepare_dataset.py severity --manifest datasets/raw/severity_manifest.csv
python training/train_severity.py        # XGBoost, confusion matrix + classification report
python training/train_vehicle.py         # optional YOLO fine-tune, reports mAP/P/R
python training/evaluate.py benchmark --video my.mp4   # FPS / latency on YOUR machine
```
Full instructions, manifest formats, annotation guidelines and dataset notes: [docs/DATASETS.md](docs/DATASETS.md).

## Project layout
```
backend/app/{api,core,database,models,schemas,services,ml}  FastAPI app    backend/alembic  migrations   backend/tests  pytest
frontend/src/{components,pages,services,hooks,layouts}      React app
ai_models/{vehicle_detection,accident_detection,severity_classification}   weights + metrics.json (written by training)
training/   prepare_dataset.py train_vehicle.py train_accident.py train_severity.py evaluate.py colab_training.ipynb
datasets/   raw processed train validation test (empty - see docs/DATASETS.md)
storage/    uploaded_videos accident_clips screenshots previews annotated tracking logs
docs/       ARCHITECTURE (diagrams) API DATASETS TUNING TESTING TROUBLESHOOTING postman_collection.json benchmark_results.json
scripts/    setup, run, download, api_smoke_test        tests/  e2e browser test + fixtures
```
Documentation: [Architecture + workflow + ER diagrams](docs/ARCHITECTURE.md) - [API](docs/API.md) - [Datasets](docs/DATASETS.md) - [Tuning](docs/TUNING.md) - [Testing](docs/TESTING.md) - [Troubleshooting](docs/TROUBLESHOOTING.md)

## Security notes
bcrypt password hashes; JWT bearer tokens with logout revocation (in-memory: cleared on restart); role-based access (admin-only verify/settings/users/delete); login throttling; upload extension/size/decodability checks, random stored file names; webcam/stream sources limited to a webcam index or rtsp/rtmp/http(s) URL; CSV export is formula-injection safe; `APP_ENV=production` refuses the default `SECRET_KEY`. Use HTTPS (reverse proxy) when exposing the app, and note that `?token=` media URLs put the token in the URL.

Model licences: Ultralytics YOLO is AGPL-3.0 - check that it suits your use.
