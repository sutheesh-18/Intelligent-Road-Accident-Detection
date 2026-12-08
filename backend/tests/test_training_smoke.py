"""Smoke tests: prove the training/evaluation CODE runs end-to-end and produces loadable models.

DATA HERE IS SYNTHETIC (random numbers with an injected pattern) - the metrics these runs print are
meaningless and are never written to ai_models/*/metrics.json (--no-save-metrics).
"""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable


def run(args, env_extra=None, timeout=600):
    env = {**os.environ, **(env_extra or {})}
    r = subprocess.run([PY, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0, f"{args}\nSTDOUT:\n{r.stdout[-1500:]}\nSTDERR:\n{r.stderr[-1500:]}"
    return r.stdout


def test_accident_training_pipeline_synthetic(tmp_path):
    rng = np.random.default_rng(0)
    for split, n in (("train", 240), ("validation", 60), ("test", 60)):
        y = (rng.random(n) < 0.4).astype(np.int64)
        X = rng.random((n, 16, 16)).astype(np.float32) * 0.2
        X[y == 1, -4:, 3] += 0.6     # injected "deceleration" pattern
        X[y == 1, -4:, 15] += 0.5
        np.savez_compressed(tmp_path / f"accident_windows_{split}.npz", X=X, y=y, video=np.array([f"v{i%7}.mp4" for i in range(n)]))
    out = tmp_path / "acc.pt"
    stdout = run(["training/train_accident.py", "--epochs", "6", "--out", str(out), "--no-save-metrics"], {"RAD_PROCESSED_DIR": str(tmp_path)})
    assert out.exists() and "TEST @thr" in stdout
    from app.ml.temporal_model import TemporalAccidentModel
    m = TemporalAccidentModel(out)
    assert m.available and 0.0 <= m.predict_proba(np.zeros((16, 16), np.float32)) <= 1.0
    # the engine uses a loaded model in hybrid mode
    from app.ml.accident_engine import AccidentEngine, EngineConfig
    assert AccidentEngine(640, 360, EngineConfig(mode="auto"), m).mode == "hybrid"


def test_severity_training_and_predictor_synthetic(tmp_path):
    from app.ml.features import SEVERITY_CLASSES, SEVERITY_FEATURE_NAMES
    rng = np.random.default_rng(1)
    rows = []
    for i in range(150):
        k = i % 3
        f = {n: float(rng.random() * 0.3) for n in SEVERITY_FEATURE_NAMES}
        f["rel_speed_at_impact"] += 0.12 * k
        f["max_drop_ratio"] += 0.3 * k
        split = "train" if i < 105 else "validation" if i < 128 else "test"
        rows.append({"video": f"v{i}.mp4", "event_time_s": 1.0, "split": split, "severity": SEVERITY_CLASSES[k], **f})
    p = tmp_path / "sev.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    out = tmp_path / "severity_xgb.json"
    stdout = run(["training/train_severity.py", "--csv", str(p), "--out", str(out), "--no-save-metrics"])
    assert out.exists() and "accuracy" in stdout
    from app.ml.severity import SeverityPredictor
    sp = SeverityPredictor(out)
    assert sp.available
    res = sp.predict(rows[2] and {k: rows[2][k] for k in SEVERITY_FEATURE_NAMES})
    assert res["method"] == "xgboost" and abs(sum(res["probabilities"].values()) - 1) < 1e-4 and 0 < res["confidence"] <= 1


def test_severity_training_refuses_tiny_dataset(tmp_path):
    p = tmp_path / "tiny.csv"
    from app.ml.features import SEVERITY_FEATURE_NAMES
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["video", "event_time_s", "split", "severity", *SEVERITY_FEATURE_NAMES])
        w.writeheader()
        w.writerow({"video": "a", "event_time_s": 1, "split": "train", "severity": "minor", **{k: 0 for k in SEVERITY_FEATURE_NAMES}})
    r = subprocess.run([PY, "training/train_severity.py", "--csv", str(p), "--out", str(tmp_path / "m.json")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "meaningless" in (r.stdout + r.stderr)


def test_prepare_accident_windows_from_real_video(tmp_path, real_video):
    """Uses a real traffic video as a NORMAL example, to test feature extraction + windowing."""
    man = tmp_path / "m.csv"
    man.write_text(f"video,label,accident_start_s\n{real_video},normal,\n")
    run(["training/prepare_dataset.py", "accident", "--manifest", str(man)], {"RAD_PROCESSED_DIR": str(tmp_path)})
    d = np.load(tmp_path / "accident_windows_train.npz")
    assert d["X"].shape[1:] == (16, 16) and d["y"].sum() == 0 and len(d["y"]) > 10
    assert np.isfinite(d["X"]).all()
