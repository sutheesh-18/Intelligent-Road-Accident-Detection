#!/usr/bin/env python
"""Download the pretrained YOLO26n vehicle-detector weights (~5.5 MB) into ai_models/vehicle_detection/.

The weights are Ultralytics' COCO-pretrained model (AGPL-3.0 licence - check it fits your use). The backend also
downloads them automatically on first use; this script is for offline preparation or to see download errors clearly.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.ml.detector import ensure_vehicle_weights  # noqa: E402

p = ensure_vehicle_weights()
print(f"OK: {p} ({p.stat().st_size / 1e6:.1f} MB)")
