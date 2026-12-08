#!/usr/bin/env python
"""Download a small public sample traffic video used by the automated tests (tests/data/car-detection.mp4).

Source: github.com/intel-iot-devkit/sample-videos (check that repository's licence before redistributing).
It shows NORMAL traffic (a parking-lot scene) - it contains no accidents and is only used to test the pipeline
and to confirm that normal traffic does not raise a false alarm.
"""
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/car-detection.mp4"
dest = Path(__file__).resolve().parents[1] / "tests" / "data" / "car-detection.mp4"
dest.parent.mkdir(parents=True, exist_ok=True)
with urllib.request.urlopen(URL, timeout=60) as r:
    data = r.read()
if data[:4] == b"<!DO" or len(data) < 100_000:
    raise SystemExit("download did not return a video (blocked network?). Download it manually from the URL above.")
dest.write_bytes(data)
print(f"OK: {dest} ({len(data) / 1e6:.1f} MB)")
