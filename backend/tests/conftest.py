import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="rad_test_")
os.environ["DATABASE_URL"] = os.environ.get("RAD_TEST_DATABASE_URL", f"sqlite:///{_TMP}/test.db")   # set RAD_TEST_DATABASE_URL to run the suite on PostgreSQL
os.environ["STORAGE_DIR"] = f"{_TMP}/storage"
os.environ["APP_ENV"] = "development"
os.environ["MAX_UPLOAD_MB"] = "5"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = ROOT / "tests" / "data"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return _login(client, "admin", "Admin@12345")


@pytest.fixture(scope="session")
def operator(client):
    return _login(client, "operator", "Operator@12345")


@pytest.fixture(scope="session")
def tiny_video(tmp_path_factory):
    """A small synthetic MP4 (moving rectangle) - only used to test upload/job plumbing, not detection."""
    import cv2
    import numpy as np
    p = tmp_path_factory.mktemp("vid") / "tiny.mp4"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for i in range(30):
        f = np.full((240, 320, 3), 90, np.uint8)
        cv2.rectangle(f, (10 + i * 5, 100), (60 + i * 5, 140), (200, 200, 50), -1)
        w.write(f)
    w.release()
    return p


@pytest.fixture(scope="session")
def real_video():
    p = SAMPLE_DIR / "car-detection.mp4"
    if not p.exists():
        pytest.skip("sample video missing - run: python scripts/download_sample_video.py")
    return p
