"""YOLO vehicle detection + ByteTrack tracking (Ultralytics), CPU-first."""
from __future__ import annotations

import logging
import shutil
import urllib.request
from pathlib import Path

import cv2
import numpy as np

from ..core.config import get_settings, resolve_path
from .kinematics import Obs

log = logging.getLogger(__name__)
VEHICLE_NAMES = {"car", "motorcycle", "bus", "truck"}
VEHICLE_CLASSES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}   # COCO ids (pretrained weights)
COLORS = {"car": (255, 160, 40), "motorcycle": (60, 200, 255), "bus": (90, 220, 120), "truck": (220, 110, 230)}
TRACKER_CFG = str(Path(__file__).parent / "configs" / "bytetrack.yaml")


def ensure_vehicle_weights() -> Path:
    s = get_settings()
    path = resolve_path(s.VEHICLE_MODEL_PATH)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    log.info("Downloading vehicle model weights from %s", s.VEHICLE_MODEL_URL)
    tmp = path.with_suffix(".part")
    try:
        with urllib.request.urlopen(s.VEHICLE_MODEL_URL, timeout=60) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(path)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(
            f"Vehicle model weights not found at {path} and automatic download failed ({e}). "
            f"Run 'python scripts/download_models.py' or download {s.VEHICLE_MODEL_URL} manually."
        ) from e
    return path


def resolve_device(device: str) -> str:
    if device == "auto":
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    return device


class VehicleTracker:
    """One instance per video/stream: owns its own ByteTrack state."""

    def __init__(self, imgsz: int = 416, conf: float = 0.35, iou: float = 0.5, device: str = "cpu",
                 weights: Path | None = None):
        from ultralytics import YOLO
        self.imgsz, self.conf, self.iou, self.device = imgsz, conf, iou, resolve_device(device)
        self.model = YOLO(str(weights or ensure_vehicle_weights()))
        # works for COCO-pretrained weights AND for fine-tuned weights with their own class ids
        self.class_map = {int(i): n for i, n in self.model.names.items() if n in VEHICLE_NAMES}
        if not self.class_map:
            raise RuntimeError("Model has no car/motorcycle/bus/truck classes")

    def track(self, frame: np.ndarray) -> list[Obs]:
        res = self.model.track(
            frame, persist=True, tracker=TRACKER_CFG, classes=list(self.class_map), conf=self.conf,
            iou=self.iou, imgsz=self.imgsz, device=self.device, verbose=False,
        )[0]
        b = res.boxes
        if b is None or b.id is None or len(b) == 0:
            return []
        xyxy, ids = b.xyxy.cpu().numpy(), b.id.int().cpu().numpy()
        cls, conf = b.cls.int().cpu().numpy(), b.conf.cpu().numpy()
        return [Obs(int(i), self.class_map.get(int(c), str(c)), float(p), *map(float, bb))
                for bb, i, c, p in zip(xyxy, ids, cls, conf)]


def draw(frame: np.ndarray, obs: list[Obs], t: float, highlight: set[int] | None = None,
         banner: str | None = None) -> np.ndarray:
    """Return a new annotated frame (boxes, class, confidence, track id, timestamp)."""
    out = frame.copy()
    for o in obs:
        hot = bool(highlight and o.track_id in highlight)
        color = (40, 40, 235) if hot else COLORS.get(o.cls_name, (200, 200, 200))
        p1, p2 = (int(o.x1), int(o.y1)), (int(o.x2), int(o.y2))
        cv2.rectangle(out, p1, p2, color, 3 if hot else 2)
        label = f"#{o.track_id} {o.cls_name} {o.conf:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        y0 = max(0, p1[1] - th - 6)
        cv2.rectangle(out, (p1[0], y0), (p1[0] + tw + 6, y0 + th + 6), color, -1)
        cv2.putText(out, label, (p1[0] + 3, y0 + th + 1), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.putText(out, f"t={t:7.2f}s", (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(out, f"t={t:7.2f}s", (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
    if banner:
        cv2.rectangle(out, (0, out.shape[0] - 26), (out.shape[1], out.shape[0]), (30, 30, 200), -1)
        cv2.putText(out, banner, (8, out.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return out
