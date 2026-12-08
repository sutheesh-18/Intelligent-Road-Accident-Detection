"""Lazy singletons for the trained models (accident temporal model, severity classifier)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from ..core.config import get_settings, resolve_path
from ..ml.severity import SeverityPredictor
from ..ml.temporal_model import TemporalAccidentModel

_lock = threading.Lock()
_accident: TemporalAccidentModel | None = None
_severity: SeverityPredictor | None = None


def get_accident_model() -> TemporalAccidentModel:
    global _accident
    with _lock:
        if _accident is None:
            _accident = TemporalAccidentModel(resolve_path(get_settings().ACCIDENT_MODEL_PATH))
        return _accident


def get_severity_predictor() -> SeverityPredictor:
    global _severity
    with _lock:
        if _severity is None:
            _severity = SeverityPredictor(resolve_path(get_settings().SEVERITY_MODEL_PATH))
        return _severity


def reload_models() -> None:
    global _accident, _severity
    with _lock:
        _accident = _severity = None


def read_metrics(kind: str) -> dict | None:
    """Metrics written by the training/evaluation scripts (never fabricated)."""
    folder = {"vehicle": "vehicle_detection", "accident": "accident_detection", "severity": "severity_classification"}[kind]
    p = resolve_path("ai_models") / folder / "metrics.json"
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            return None
    return None


def ml_status() -> dict:
    s = get_settings()
    acc, sev = get_accident_model(), get_severity_predictor()
    import torch
    veh = resolve_path(s.VEHICLE_MODEL_PATH)
    return {
        "vehicle_detector": {"weights": veh.name, "present": veh.exists(), "pretrained_only": read_metrics("vehicle") is None,
                             "note": "Pretrained COCO weights unless you fine-tuned (training/train_vehicle.py)."},
        "accident_model": {"available": acc.available, "meta": acc.meta,
                           "note": "Trained 1D-CNN+LSTM loaded." if acc.available else
                                   "No trained accident model found - rule-based kinematic engine is used."},
        "severity_model": {"available": sev.available, "meta": sev.meta,
                           "note": "Trained XGBoost loaded." if sev.available else
                                   "No trained severity model found - uncalibrated heuristic is used (no confidence reported)."},
        "metrics_available": {k: read_metrics(k) is not None for k in ("vehicle", "accident", "severity")},
        "torch": torch.__version__, "cuda_available": torch.cuda.is_available(),
    }
