"""Shared helpers for the training / evaluation scripts."""
from __future__ import annotations

import json
import os
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

PROCESSED = Path(os.environ.get("RAD_PROCESSED_DIR", ROOT / "datasets" / "processed"))
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv"}
MODEL_DIRS = {"vehicle": "vehicle_detection", "accident": "accident_detection", "severity": "severity_classification"}


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch
        torch.manual_seed(seed)
    except ImportError:
        pass


def assign_splits(keys: list[str], seed: int = 42, ratios=(0.70, 0.15, 0.15)) -> dict[str, str]:
    """Deterministic split BY GROUP (video) so frames/windows of one video never leak across splits."""
    keys = sorted(set(keys))
    rng = random.Random(seed)
    rng.shuffle(keys)
    n = len(keys)
    if n < 3:
        print(f"WARNING: only {n} group(s) - everything goes to 'train'; add more data for a meaningful evaluation")
        return {k: "train" for k in keys}
    n_val = max(1, round(n * ratios[1]))
    n_test = max(1, round(n * ratios[2]))
    out = {}
    for i, k in enumerate(keys):
        out[k] = "test" if i < n_test else "validation" if i < n_test + n_val else "train"
    return out


def stratified_splits(keys: list[str], labels: list[str], seed: int = 42) -> dict[str, str]:
    out: dict[str, str] = {}
    for lab in sorted(set(labels)):
        out.update(assign_splits([k for k, l in zip(keys, labels) if l == lab], seed))
    return out


def metrics_path(kind: str) -> Path:
    return ROOT / "ai_models" / MODEL_DIRS[kind] / "metrics.json"


def write_metrics(kind: str, metrics: dict) -> Path:
    metrics = {**metrics, "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    p = metrics_path(kind)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(metrics, indent=2))
    print(f"metrics written to {p}")
    return p


def binary_metrics(y_true, y_prob, thr: float) -> dict:
    from sklearn.metrics import (average_precision_score, classification_report, confusion_matrix, precision_recall_fscore_support, roc_auc_score)
    y_true, y_prob = np.asarray(y_true).astype(int), np.asarray(y_prob)
    y_pred = (y_prob >= thr).astype(int)
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
    both = len(set(y_true.tolist())) == 2
    return {
        "threshold": float(thr), "precision": float(p), "recall": float(r), "f1": float(f),
        "pr_auc": float(average_precision_score(y_true, y_prob)) if both else None,
        "roc_auc": float(roc_auc_score(y_true, y_prob)) if both else None,
        "confusion_matrix": {"labels": ["normal", "accident"], "matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()},
        "classification_report": classification_report(y_true, y_pred, labels=[0, 1], target_names=["normal", "accident"], output_dict=True, zero_division=0),
        "n_samples": int(len(y_true)), "n_positive": int(y_true.sum()),
    }


def load_windows(split: str):
    p = PROCESSED / f"accident_windows_{split}.npz"
    if not p.exists():
        sys.exit(f"{p} not found. Run: python training/prepare_dataset.py accident --manifest <csv>")
    d = np.load(p, allow_pickle=False)
    return d["X"], d["y"], d["video"]
