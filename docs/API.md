# REST API

Interactive Swagger UI: `http://127.0.0.1:8000/docs` - ReDoc: `/redoc` - OpenAPI JSON: `/openapi.json` - Postman: `docs/postman_collection.json`.
Auth: `POST /api/auth/login` -> `Authorization: Bearer <token>`. `<img>`/`<video>` media endpoints also accept `?token=`.
Errors are JSON `{"detail": "..."}` with proper status codes (400/401/403/404/409/413/415/422/429/500).

| Method & path | Role | Purpose |
|---|---|---|
| `POST /api/auth/login` | public | `{username or email, password}` -> token + user (5 failures / 5 min -> 429) |
| `GET /api/auth/me`, `POST /api/auth/logout` | any | current user; logout revokes the token (in-memory deny-list) |
| `GET/POST /api/users` | admin | list / create users |
| `POST /api/videos/upload` | any | multipart `file` (.mp4 .avi .mov, <= `MAX_UPLOAD_MB`); validated by extension, size, and by decoding a frame (415 / 413 / 400 / 422) |
| `GET /api/videos`, `GET /api/videos/{id}`, `GET /api/videos/{id}/file`, `DELETE /api/videos/{id}` (admin) | any | list / metadata / stream (HTTP range supported) |
| `POST /api/detection/start` | any | `{video_id, params?}` -> 202 + job; 409 if already processing |
| `POST /api/detection/webcam/start` | any | `{camera_id?, source?}` source = webcam index or rtsp/rtmp/http(s) URL -> live job; 409 if another job runs; other schemes (file://, paths) -> 422 |
| `POST /api/detection/webcam/stop` | any | `{job_id?}` stop live session(s) |
| `GET /api/detection/jobs`, `/jobs/{id}`, `POST /jobs/{id}/cancel`, `GET /jobs/{id}/preview/{n}.jpg`, `/jobs/{id}/annotated`, `GET /live`, `GET /stream/{job_id}` (MJPEG) | any | job status, progress, summary, media |
| `GET /api/accidents` | any | filters `q, severity, status, camera_id, job_id, date_from, date_to`; `sort_by` (detected_at, confidence, event_time_s, status, id), `order`, `page`, `page_size` |
| `GET /api/accidents/{id}`, `GET /api/accidents/{id}/tracking` | any | detail incl. severity + evidence; trajectories |
| `PUT /api/accidents/{id}/verify` | **admin** | `{status: verified|rejected, note?}`; updates linked alerts |
| `GET /api/evidence/{evidence_id}/file` | any | screenshot / clip / tracking file |
| `GET /api/alerts` | any | alerts with accident ID, camera, timestamp, severity, confidence, evidence IDs, verification status |
| `GET /api/dashboard/stats` | any | counts, trend (30 d), detection statistics, recent records |
| `GET /api/reports/accidents.csv`, `/accidents/{id}.pdf`, `/summary.pdf`, `/model-evaluation`, `/model-evaluation.pdf` | any | reports (CSV cells are formula-injection safe) |
| `GET/PUT /api/settings/runtime` | any / admin | detection parameters |
| `GET/POST/DELETE /api/cameras` | any / admin | camera sources (delete = deactivate) |
| `GET /api/health`, `GET /api/ml/status`, `POST /api/ml/reload` (admin) | public / any / admin | liveness + DB check; which models are active; reload weights |
