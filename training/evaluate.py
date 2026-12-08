#!/usr/bin/env python
"""Evaluation + benchmarking.

  evaluate.py vehicle   --weights W --data datasets/vehicle_data.yaml     (mAP, precision, recall)
  evaluate.py accident  [--split test]                                    (P/R/F1, confusion matrix, vs rule baseline)
  evaluate.py severity  [--split test]                                    (confusion matrix, classification report)
  evaluate.py benchmark --video V [--imgsz 320 416 640] [--stride 1 2 3]  (real processing FPS + latency)

Everything printed/saved is measured by running the code - nothing is hard-coded.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

from common import ROOT, binary_metrics, load_windows, write_metrics

sys.path.insert(0, str(ROOT / "backend"))


def vehicle(a):
    from ultralytics import YOLO
    r = YOLO(a.weights).val(data=a.data, split=a.split, imgsz=a.imgsz, device=a.device, plots=False, verbose=False)
    m = {"weights": Path(a.weights).name, "split": a.split, "imgsz": a.imgsz, "precision": float(r.box.mp),
         "recall": float(r.box.mr), "mAP50": float(r.box.map50), "mAP50-95": float(r.box.map),
         "per_class_mAP50-95": {r.names[i]: float(v) for i, v in zip(r.box.ap_class_index, r.box.maps[r.box.ap_class_index])}}
    print(json.dumps(m, indent=2))
    if a.save:
        write_metrics("vehicle", m)


def accident(a):
    from app.ml.temporal_model import TemporalAccidentModel
    m = TemporalAccidentModel(ROOT / "ai_models/accident_detection/accident_cnn_lstm.pt")
    if not m.available:
        sys.exit("no trained accident model found - run training/train_accident.py")
    X, y, _ = load_windows(a.split)
    probs = np.array([m.predict_proba(x) for x in X])
    thr = float(m.meta.get("threshold", 0.5))
    res = {"model": m.meta, "split": a.split, "model_metrics": binary_metrics(y, probs, thr),
           "rule_baseline": binary_metrics(y, X[:, -1, 15], 0.55)}
    print(json.dumps({k: v for k, v in res.items() if k != "model"}, indent=2))
    if a.save:
        write_metrics("accident", res)


def severity(a):
    import pandas as pd
    from sklearn.metrics import classification_report, confusion_matrix
    from app.ml.features import SEVERITY_CLASSES, SEVERITY_FEATURE_NAMES
    from app.ml.severity import SeverityPredictor
    sp = SeverityPredictor(ROOT / "ai_models/severity_classification/severity_xgb.json")
    if not sp.available:
        sys.exit("no trained severity model found - run training/train_severity.py")
    df = pd.read_csv(ROOT / "datasets/processed/severity_features.csv")
    df = df[df.split == a.split]
    pred = [sp.predict({k: r[k] for k in SEVERITY_FEATURE_NAMES})["severity"] for _, r in df.iterrows()]
    print(np.array(confusion_matrix(df.severity, pred, labels=SEVERITY_CLASSES)))
    print(classification_report(df.severity, pred, labels=SEVERITY_CLASSES, zero_division=0))


def benchmark(a):
    from app.ml.offline import analyze_video
    results = []
    for imgsz in a.imgsz:
        for stride in a.stride:
            _, _, _, info = analyze_video(a.video, imgsz=imgsz, stride=stride, device=a.device)
            row = {"imgsz": imgsz, "frame_stride": stride, "processed_frames": info["processed"],
                   "processing_fps": round(info["processing_fps"], 2), "latency_ms_mean": round(info["latency_ms_mean"], 1),
                   "latency_ms_p95": round(info["latency_ms_p95"], 1),
                   "source_frames_per_s": round(info["processing_fps"] * stride, 1)}
            print(row)
            results.append(row)
    out = ROOT / "docs" / "benchmark_results.json"
    out.write_text(json.dumps({"video": Path(a.video).name, "device": a.device, "results": results}, indent=2))
    print("saved", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("vehicle"); v.add_argument("--weights", default=str(ROOT / "ai_models/vehicle_detection/yolo26n.pt"))
    v.add_argument("--data", default=str(ROOT / "datasets/vehicle_data.yaml")); v.add_argument("--split", default="test")
    v.add_argument("--imgsz", type=int, default=640); v.add_argument("--device", default="cpu"); v.add_argument("--save", action="store_true")
    v.set_defaults(fn=vehicle)
    for n, f in (("accident", accident), ("severity", severity)):
        s = sub.add_parser(n); s.add_argument("--split", default="test"); s.add_argument("--save", action="store_true"); s.set_defaults(fn=f)
    b = sub.add_parser("benchmark"); b.add_argument("--video", required=True); b.add_argument("--imgsz", type=int, nargs="+", default=[320, 416, 640])
    b.add_argument("--stride", type=int, nargs="+", default=[1, 2, 3]); b.add_argument("--device", default="cpu"); b.set_defaults(fn=benchmark)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
