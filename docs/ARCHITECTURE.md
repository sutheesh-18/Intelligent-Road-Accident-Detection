# Architecture

## System architecture
```mermaid
flowchart LR
  subgraph Client["Browser - React + TypeScript + Tailwind"]
    UI[Dashboard / Live / Upload / Analysis / History / Alerts / Reports / Settings]
  end
  subgraph API["FastAPI backend (backend/app)"]
    R[REST routes + JWT auth + RBAC]
    JM[Job manager<br/>threads, 1 slot on CPU]
    PIPE[Video pipeline]
    subgraph ML["ml/"]
      DET[YOLO26 vehicle detector]
      TRK[ByteTrack tracker]
      KIN[Kinematics + collision rules]
      TM[1D-CNN+LSTM temporal model<br/>optional, needs training]
      SEV[Severity: XGBoost or heuristic]
    end
    EV[Evidence writer<br/>JPEG + H.264 clip + track JSON]
  end
  DB[(PostgreSQL / SQLite)]
  FS[(storage/ files)]
  CAM[Webcam / RTSP / HTTP stream]
  UI -- "REST + MJPEG, Bearer token" --> R
  R --> JM --> PIPE
  CAM --> PIPE
  FS -- uploaded videos --> PIPE
  PIPE --> DET --> TRK --> KIN --> TM
  KIN --> SEV
  PIPE --> EV --> FS
  R <--> DB
  PIPE -- accident, alert, job progress --> DB
```

## Detection workflow
```mermaid
flowchart TD
  A[Frame read] --> B{Every Nth frame?}
  B -- no --> A
  B -- yes --> C[Resize to max width]
  C --> D[YOLO26: car / motorcycle / bus / truck]
  D --> E[ByteTrack: persistent IDs]
  E --> F[Per-vehicle speed, deceleration, heading, shape change]
  F --> G{Pair in contact AND relative speed AND<br/>abrupt speed loss or direction change?}
  G -- no --> A
  G -- yes --> H{Trained temporal model loaded?}
  H -- yes --> I{Model probability >= threshold?}
  H -- no --> J
  I -- no --> A
  I -- yes --> J[Candidate persists >= confirm_s, cool-down + pair de-duplication]
  J --> K[Wait clip_post_s for post-impact motion]
  K --> L[Severity features -> XGBoost or heuristic]
  L --> M[Save screenshot, clip, tracks, severity, alert]
  M --> N[Human verifies or rejects - nothing is escalated automatically]
```

## Database ER diagram
```mermaid
erDiagram
  USERS ||--o{ VIDEOS : uploads
  USERS ||--o{ PROCESSING_JOBS : starts
  USERS ||--o{ ACCIDENTS : verifies
  CAMERAS ||--o{ VIDEOS : "source of"
  CAMERAS ||--o{ PROCESSING_JOBS : "source of"
  CAMERAS ||--o{ ACCIDENTS : "seen by"
  CAMERAS ||--o{ ALERTS : "raised for"
  VIDEOS ||--o{ PROCESSING_JOBS : "analysed by"
  PROCESSING_JOBS ||--o{ ACCIDENTS : produces
  ACCIDENTS ||--o{ ACCIDENT_EVIDENCE : has
  ACCIDENTS ||--o| SEVERITY_PREDICTIONS : has
  ACCIDENTS ||--o{ ALERTS : raises
  USERS { int id PK string username UK string email UK string hashed_password string role }
  CAMERAS { int id PK string name UK string source_type string source_url bool is_active }
  VIDEOS { int id PK string stored_name UK string sha256 float duration_s float fps string status }
  PROCESSING_JOBS { int id PK int video_id FK string source_type string status float progress float fps json summary }
  ACCIDENTS { int id PK string accident_uid UK int job_id FK float event_time_s float confidence string confidence_source string status string dedup_key "UNIQUE with job_id" }
  ACCIDENT_EVIDENCE { int id PK int accident_id FK string kind "screenshot|clip|tracking" string file_name }
  SEVERITY_PREDICTIONS { int id PK int accident_id FK,UK string severity string method float confidence json features }
  ALERTS { int id PK string alert_uid UK int accident_id FK string severity string status }
  APP_SETTINGS { string key PK json value }
```

## Key design decisions
* **Accident detection is evidence-based, not overlap-based.** Bounding-box overlap alone never raises an event (tested). See `ml/kinematics.py`.
* **Why 1D-CNN + LSTM on kinematic features instead of a pixel CNN-LSTM:** a pixel video model needs a large labelled accident video corpus and a GPU; this project targets an 8 GB / integrated-graphics PC. The temporal model (~30k parameters) learns from 16 per-frame scene features over a 2 s window and trains in minutes on a CPU.
* **Honest fallbacks.** No accident/severity weights are shipped (none can be trained without labelled data). Without them the app runs a rule engine and a heuristic severity score, labels them as such everywhere, and reports **no** confidence for the heuristic.
* **One job at a time** (`MAX_CONCURRENT_JOBS=1`) to protect CPU/RAM; extra file jobs queue, live sessions are refused with HTTP 409.
* **De-duplication:** DB unique constraint on `(job_id, dedup_key)` (the involved track IDs) + per-scene cool-down in the engine.
* **Evidence files** are written *before* the DB commit and removed again if the transaction fails.
