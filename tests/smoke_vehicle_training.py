"""Smoke test for the YOLO fine-tuning chain (frames -> yolo-split -> train_vehicle -> evaluate).

LABELS ARE PSEUDO-LABELS produced by the pretrained model itself, and training runs 1 epoch: this only proves the scripts
run end-to-end and write loadable weights. The resulting mAP is MEANINGLESS and is NOT saved to ai_models/*/metrics.json.
Usage: python tests/smoke_vehicle_training.py <video.mp4> [<video2.mp4>]
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from ultralytics import YOLO  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="vsmoke_"))
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], cwd=ROOT, check=True)
vids = tmp / "videos"; vids.mkdir()
for v in sys.argv[1:]:
    shutil.copy(v, vids)
run("training/prepare_dataset.py", "frames", "--videos", vids, "--out", tmp / "raw", "--every-s", 0.5, "--max-width", 640)
model = YOLO(str(ROOT / "ai_models/vehicle_detection/yolo26n.pt"))
names = {"car": 0, "motorcycle": 1, "bus": 2, "truck": 3}
(tmp / "raw" / "labels").mkdir()
imgs = sorted((tmp / "raw" / "images").glob("*.jpg"))
for i, p in enumerate(imgs):               # re-group frames in chunks so the group-wise split has >= 3 groups
    g = p.with_name(f"{p.stem.rsplit('_', 1)[0]}c{i // 6}_{i:06d}.jpg"); p.rename(g)
    r = model.predict(str(g), imgsz=640, conf=0.25, verbose=False, device="cpu")[0]
    lines = [f"{names[model.names[int(c)]]} {x:.5f} {y:.5f} {w:.5f} {h:.5f}" for c, (x, y, w, h) in zip(r.boxes.cls, r.boxes.xywhn.tolist()) if model.names[int(c)] in names]
    (tmp / "raw" / "labels" / f"{g.stem}.txt").write_text("\n".join(lines))
run("training/prepare_dataset.py", "yolo-split", "--src", tmp / "raw", "--out", tmp / "ds")
run("training/train_vehicle.py", "--data", tmp / "ds" / "vehicle_data.yaml", "--epochs", 1, "--imgsz", 320, "--batch", 4, "--out", tmp / "ft.pt", "--no-save-metrics", "--name", "smoke")
assert (tmp / "ft.pt").exists()
m = YOLO(str(tmp / "ft.pt")); assert set(m.names.values()) == set(names), m.names
from app.ml.detector import VehicleTracker  # fine-tuned class ids (0-3) must map to vehicle names at runtime
t = VehicleTracker(320, 0.1, 0.5, "cpu", weights=tmp / "ft.pt"); assert set(t.class_map.values()) == set(names), t.class_map
t.track(cv2.imread(str(next((tmp / "ds").rglob("*.jpg")))))
run("training/evaluate.py", "vehicle", "--weights", tmp / "ft.pt", "--data", tmp / "ds" / "vehicle_data.yaml", "--imgsz", 320)
print("VEHICLE TRAINING SMOKE TEST PASSED (metrics above are meaningless: pseudo-labels, 1 epoch)")
shutil.rmtree(tmp, ignore_errors=True); shutil.rmtree(ROOT / "training" / "runs", ignore_errors=True)
