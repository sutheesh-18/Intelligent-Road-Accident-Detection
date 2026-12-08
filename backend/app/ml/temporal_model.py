"""1D-CNN + LSTM temporal model over windows of scene-level kinematic features.

Why this architecture: the input is a short multivariate time series (16 features x 16 steps = 2 s)
extracted from detections/tracks, not raw pixels. A 1D-CNN learns local motion patterns (sudden
deceleration, heading kinks), the LSTM models how they evolve, and the whole network is tiny
(~30k parameters) so it trains and runs on a CPU-only 8 GB machine.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import numpy as np
import torch
from torch import nn

from .features import N_SCENE_FEATURES, SCENE_FEATURE_NAMES, WINDOW_T

log = logging.getLogger(__name__)


class AccidentCNNLSTM(nn.Module):
    def __init__(self, n_features: int = N_SCENE_FEATURES, conv_channels: int = 32, hidden: int = 48,
                 dropout: float = 0.3):
        super().__init__()
        self.cfg = dict(n_features=n_features, conv_channels=conv_channels, hidden=hidden, dropout=dropout)
        self.conv = nn.Sequential(
            nn.Conv1d(n_features, conv_channels, 3, padding=1), nn.BatchNorm1d(conv_channels), nn.ReLU(),
            nn.Conv1d(conv_channels, conv_channels, 3, padding=1), nn.BatchNorm1d(conv_channels), nn.ReLU(),
        )
        self.lstm = nn.LSTM(conv_channels, hidden, batch_first=True)
        self.drop = nn.Dropout(dropout)
        self.head = nn.Linear(hidden, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:  # x: [B, T, F] -> logits [B]
        z = self.conv(x.transpose(1, 2)).transpose(1, 2)
        out, _ = self.lstm(z)
        return self.head(self.drop(out[:, -1])).squeeze(-1)


def save_checkpoint(path: Path, model: AccidentCNNLSTM, mean: np.ndarray, std: np.ndarray, meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": model.state_dict(), "config": model.cfg, "feat_mean": mean.tolist(),
        "feat_std": std.tolist(), "feature_names": SCENE_FEATURE_NAMES, "window_t": WINDOW_T, "meta": meta,
    }, path)


class TemporalAccidentModel:
    """Loaded, inference-only wrapper. `available` is False when no trained weights exist."""

    def __init__(self, path: Path):
        self.path, self.model, self.meta = Path(path), None, {}
        self.mean = self.std = None
        if self.path.exists():
            try:
                ck = torch.load(self.path, map_location="cpu", weights_only=True)
                if ck.get("feature_names") != SCENE_FEATURE_NAMES:
                    raise ValueError("checkpoint feature set does not match this code version")
                self.model = AccidentCNNLSTM(**ck["config"])
                self.model.load_state_dict(ck["state_dict"])
                self.model.eval()
                self.mean = np.asarray(ck["feat_mean"], dtype=np.float32)
                self.std = np.asarray(ck["feat_std"], dtype=np.float32)
                self.meta = ck.get("meta", {})
                log.info("Loaded accident temporal model from %s", self.path)
            except Exception as e:  # corrupt / incompatible checkpoint -> rule-based fallback
                log.error("Could not load accident model %s: %s", self.path, e)
                self.model = None

    @property
    def available(self) -> bool:
        return self.model is not None

    @torch.inference_mode()
    def predict_proba(self, window: np.ndarray) -> float:
        x = torch.from_numpy(((window - self.mean) / self.std).astype(np.float32)).unsqueeze(0)
        return float(torch.sigmoid(self.model(x))[0])
