#!/usr/bin/env python
"""Train the XGBoost visual-severity classifier from datasets/processed/severity_features.csv."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.utils.class_weight import compute_sample_weight

from common import ROOT, seed_everything, write_metrics

sys.path.insert(0, str(ROOT / "backend"))
from app.ml.features import SEVERITY_CLASSES, SEVERITY_FEATURE_NAMES  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(ROOT / "datasets/processed/severity_features.csv"))
    ap.add_argument("--out", default=str(ROOT / "ai_models/severity_classification/severity_xgb.json"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--min-train", type=int, default=30)
    ap.add_argument("--no-save-metrics", action="store_true")
    a = ap.parse_args()
    seed_everything(a.seed)
    if not Path(a.csv).exists():
        sys.exit(f"{a.csv} not found - run prepare_dataset.py severity first")
    df = pd.read_csv(a.csv)
    cmap = {c: i for i, c in enumerate(SEVERITY_CLASSES)}
    df["y"] = df["severity"].map(cmap)
    tr, va, te = (df[df.split == s] for s in ("train", "validation", "test"))
    if len(tr) < a.min_train:
        sys.exit(f"only {len(tr)} training rows (< {a.min_train}). Collect/label more accident events - a model trained on so few examples would be meaningless.")
    if tr.y.nunique() < 3:
        sys.exit("training split must contain minor, moderate and severe examples")
    if len(va) == 0 or len(te) == 0:
        sys.exit("validation and test splits must not be empty")
    X = lambda d: d[SEVERITY_FEATURE_NAMES].to_numpy(np.float32)
    clf = xgb.XGBClassifier(n_estimators=400, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                            objective="multi:softprob", num_class=3, eval_metric="mlogloss", early_stopping_rounds=25,
                            random_state=a.seed, n_jobs=2)
    clf.fit(X(tr), tr.y, sample_weight=compute_sample_weight("balanced", tr.y), eval_set=[(X(va), va.y)], verbose=False)
    pred = clf.predict(X(te))
    metrics = {
        "model_version": datetime.now(timezone.utc).strftime("xgb-%Y%m%d-%H%M"), "split": "test",
        "n_train": int(len(tr)), "n_validation": int(len(va)), "n_test": int(len(te)),
        "accuracy": float(accuracy_score(te.y, pred)), "macro_f1": float(f1_score(te.y, pred, average="macro", zero_division=0)),
        "confusion_matrix": {"labels": SEVERITY_CLASSES, "matrix": confusion_matrix(te.y, pred, labels=[0, 1, 2]).tolist()},
        "classification_report": classification_report(te.y, pred, labels=[0, 1, 2], target_names=SEVERITY_CLASSES, output_dict=True, zero_division=0),
        "feature_importance": {k: float(v) for k, v in zip(SEVERITY_FEATURE_NAMES, clf.feature_importances_)},
        "note": "Predicts VISUAL severity labels assigned by annotators, not real injury severity.",
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    clf.save_model(str(out))
    (out.with_name(out.stem + "_meta.json")).write_text(json.dumps(
        {"classes": SEVERITY_CLASSES, "feature_names": SEVERITY_FEATURE_NAMES, "version": metrics["model_version"]}, indent=2))
    print(f"saved {out}\nTEST accuracy={metrics['accuracy']:.3f} macroF1={metrics['macro_f1']:.3f}")
    print(np.array(metrics["confusion_matrix"]["matrix"]))
    if not a.no_save_metrics:
        write_metrics("severity", metrics)


if __name__ == "__main__":
    main()
