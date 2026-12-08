#!/usr/bin/env python
"""Fine-tune the YOLO vehicle detector on your own annotated frames (car / motorcycle / bus / truck).

Prepare data first:  python training/prepare_dataset.py yolo-split --src <dir with images/ labels/>
Uses Ultralytics' built-in augmentation (mosaic, HSV jitter, flips, scale/translate).
"""
import argparse
import shutil
import sys

from common import ROOT, seed_everything, write_metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "datasets" / "vehicle_data.yaml"))
    ap.add_argument("--base", default=str(ROOT / "ai_models/vehicle_detection/yolo26n.pt"))
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--device", default="cpu", help="cpu | 0 (GPU, e.g. on Google Colab)")
    ap.add_argument("--name", default="vehicle_finetune")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(ROOT / "ai_models/vehicle_detection/yolo26n_finetuned.pt"))
    ap.add_argument("--no-save-metrics", action="store_true")
    ap.add_argument("--fraction", type=float, default=1.0, help="use a fraction of the training set (smoke tests)")
    a = ap.parse_args()
    from pathlib import Path
    if not Path(a.data).exists():
        sys.exit(f"{a.data} not found - run prepare_dataset.py yolo-split first")
    from ultralytics import YOLO
    seed_everything(a.seed)
    model = YOLO(a.base)
    runs = ROOT / "training" / "runs"
    model.train(data=a.data, epochs=a.epochs, imgsz=a.imgsz, batch=a.batch, device=a.device, seed=a.seed,
                project=str(runs), name=a.name, exist_ok=True, workers=0 if sys.platform == "win32" else 2,
                hsv_h=0.015, hsv_s=0.6, hsv_v=0.4, translate=0.1, scale=0.5, fliplr=0.5, mosaic=1.0, mixup=0.0,
                patience=15, fraction=a.fraction, plots=False)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    best = runs / a.name / "weights" / "best.pt"
    dest = Path(a.out)
    shutil.copy2(best, dest)
    print(f"fine-tuned weights saved to {dest}\nSet VEHICLE_MODEL_PATH to this file in .env to use it")
    r = YOLO(str(dest)).val(data=a.data, split="test", imgsz=a.imgsz, device=a.device, plots=False, verbose=False)
    if a.no_save_metrics:
        return
    write_metrics("vehicle", {
        "weights": dest.name, "split": "test", "imgsz": a.imgsz, "epochs": a.epochs,
        "precision": float(r.box.mp), "recall": float(r.box.mr), "mAP50": float(r.box.map50), "mAP50-95": float(r.box.map),
        "per_class_mAP50-95": {r.names[i]: float(v) for i, v in zip(r.box.ap_class_index, r.box.maps[r.box.ap_class_index])},
    })


if __name__ == "__main__":
    main()
