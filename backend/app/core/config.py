"""Application configuration, loaded from environment variables / .env file."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> the project root is three levels above this file's folder
ROOT_DIR = Path(__file__).resolve().parents[3]


def resolve_path(value: str | Path) -> Path:
    """Resolve a path from configuration; relative paths are relative to the project root."""
    p = Path(value)
    return p if p.is_absolute() else (ROOT_DIR / p).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- General -----------------------------------------------------------
    APP_NAME: str = "Intelligent Road Accident Detection"
    APP_ENV: str = "development"  # development | production
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Security ----------------------------------------------------------
    SECRET_KEY: str = "dev-insecure-secret-change-me-before-deploying"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    ADMIN_EMAIL: str = "admin@example.com"
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "Admin@12345"
    USER_EMAIL: str = "operator@example.com"
    USER_USERNAME: str = "operator"
    USER_PASSWORD: str = "Operator@12345"

    # --- Database ----------------------------------------------------------
    # PostgreSQL example: postgresql+psycopg2://user:pass@localhost:5432/road_accidents
    DATABASE_URL: str = f"sqlite:///{(ROOT_DIR / 'storage' / 'app.db').as_posix()}"
    AUTO_CREATE_TABLES: bool = True  # create tables on start-up (use Alembic for production)
    SEED_ON_STARTUP: bool = True

    # --- Storage -----------------------------------------------------------
    STORAGE_DIR: str = "storage"
    MAX_UPLOAD_MB: int = 500
    ALLOWED_VIDEO_EXTENSIONS: str = ".mp4,.avi,.mov"

    # --- ML models ---------------------------------------------------------
    VEHICLE_MODEL_PATH: str = "ai_models/vehicle_detection/yolo26n.pt"
    VEHICLE_MODEL_URL: str = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt"
    ACCIDENT_MODEL_PATH: str = "ai_models/accident_detection/accident_cnn_lstm.pt"
    SEVERITY_MODEL_PATH: str = "ai_models/severity_classification/severity_xgb.json"
    ACCIDENT_MODEL_THRESHOLD: float = 0.5
    MAX_CONCURRENT_JOBS: int = 1  # keep at 1 on an 8 GB / integrated-GPU machine

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def allowed_extensions(self) -> set[str]:
        return {e.strip().lower() for e in self.ALLOWED_VIDEO_EXTENSIONS.split(",") if e.strip()}

    @property
    def storage_root(self) -> Path:
        return resolve_path(self.STORAGE_DIR)

    def sub_dir(self, name: str) -> Path:
        p = self.storage_root / name
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def uploads_dir(self) -> Path:
        return self.sub_dir("uploaded_videos")

    @property
    def clips_dir(self) -> Path:
        return self.sub_dir("accident_clips")

    @property
    def screenshots_dir(self) -> Path:
        return self.sub_dir("screenshots")

    @property
    def previews_dir(self) -> Path:
        return self.sub_dir("previews")

    @property
    def annotated_dir(self) -> Path:
        return self.sub_dir("annotated")

    @property
    def tracking_dir(self) -> Path:
        return self.sub_dir("tracking")

    @property
    def logs_dir(self) -> Path:
        return self.sub_dir("logs")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.APP_ENV == "production" and s.SECRET_KEY.startswith("dev-insecure"):
        raise RuntimeError("SECRET_KEY must be changed when APP_ENV=production")
    return s
