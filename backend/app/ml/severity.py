"""Visual severity prediction (minor / moderate / severe).

IMPORTANT: this is a *visual* severity estimate derived from motion cues in ordinary traffic video.
It cannot establish real injury severity. Two methods are supported:
  * xgboost  - a model trained by the user on labelled data (training/train_severity.py);
               probabilities are the model's own class probabilities.
  * heuristic - a transparent, UNCALIBRATED weighted score used only when no trained model exists.
               No confidence value is reported for it (it would be invented).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

from .features import SEVERITY_CLASSES, SEVERITY_FEATURE_NAMES
from .kinematics import clip01

log = logging.getLogger(__name__)


def heuristic_score(f: dict) -> float:
    return float(
        0.25 * clip01(f["rel_speed_at_impact"] / 0.15) + 0.20 * clip01(f["max_drop_ratio"] / 0.9)
        + 0.10 * clip01(f["max_heading_change_deg"] / 60) + 0.15 * f["has_motorcycle"]
        + 0.10 * f["has_heavy_vehicle"] + 0.10 * clip01(f["stationary_after_s"] / 3.0)
        + 0.10 * clip01(f["max_aspect_change"] / 0.6)
    )


def heuristic_class(score: float) -> str:
    return "minor" if score < 0.35 else "moderate" if score < 0.60 else "severe"


class SeverityPredictor:
    def __init__(self, model_path: Path):
        self.path = Path(model_path)
        self.meta_path = self.path.with_name(self.path.stem + "_meta.json")
        self.model, self.meta = None, {}
        if self.path.exists() and self.meta_path.exists():
            try:
                import xgboost as xgb
                self.meta = json.loads(self.meta_path.read_text())
                if self.meta.get("feature_names") != SEVERITY_FEATURE_NAMES:
                    raise ValueError("feature set mismatch")
                self.model = xgb.XGBClassifier()
                self.model.load_model(str(self.path))
                log.info("Loaded severity XGBoost model %s", self.path)
            except Exception as e:
                log.error("Could not load severity model: %s", e)
                self.model = None

    @property
    def available(self) -> bool:
        return self.model is not None

    def predict(self, features: dict) -> dict:
        h = heuristic_score(features)
        if self.model is None:
            return {"severity": heuristic_class(h), "method": "heuristic", "confidence": None,
                    "probabilities": None, "score": h, "model_version": "heuristic-v1"}
        x = np.array([[features[k] for k in SEVERITY_FEATURE_NAMES]], dtype=np.float32)
        p = self.model.predict_proba(x)[0]
        classes = self.meta.get("classes", SEVERITY_CLASSES)
        idx = int(np.argmax(p))
        probs = {c: float(v) for c, v in zip(classes, p)}
        return {"severity": classes[idx], "method": "xgboost", "confidence": float(p[idx]),
                "probabilities": probs, "score": float(probs.get("moderate", 0) * 0.5 + probs.get("severe", 0)),
                "model_version": self.meta.get("version", "xgboost")}
