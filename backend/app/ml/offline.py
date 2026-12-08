"""Offline (non-DB) video analysis used by the dataset-preparation and benchmarking scripts.

It runs the SAME detector, tracker and kinematic feature code as the live pipeline.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

import cv2
import numpy as np

from .detector import VehicleTracker
from .kinematics import KinematicsEngine
from .features import SEVERITY_FEATURE_NAMES


def _event_features(kin: KinematicsEngine, te: float, now: float, n_active: int) -> Optional[dict]:
    best, best_sc = None, -1.0
    for key, st in kin.pairs.items():
        if st.contact_start is not None and te - 2.5 <= st.contact_start <= te + 1.5 and st.best_score > best_sc:
            best, best_sc = key, st.best_score
    if best is not None:
        st = kin.pairs[best]
        return kin.severity_features(list(best), st.contact_start, now, max(best_sc, 0.0), st.rel_speed, n_active)
    # no contact evidence: fall back to the two fastest tracks just before the labelled time
    ranked = sorted(kin.tracks.values(), key=lambda tr: -kin.speed_at(tr, te - 0.5, 0.4))[:2]
    if not ranked or kin.speed_at(ranked[0], te - 0.5, 0.4) <= 0:
        return None
    return kin.severity_features([tr.id for tr in ranked], te, now, 0.0, 0.0, n_active)


def analyze_video(path: str, imgsz: int = 416, conf: float = 0.35, stride: int = 2, max_width: int = 640,
                  device: str = "cpu", event_times: Optional[list[float]] = None, post_s: float = 3.5,
                  progress: Optional[Callable[[float], None]] = None):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    tracker = VehicleTracker(imgsz, conf, 0.5, device)
    kin, times, vecs, out = None, [], [], {}
    pending = sorted(event_times or [])
    idx, t, n_active = 0, 0.0, 0
    lat = []
    t_start = time.perf_counter()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        if (idx - 1) % stride:
            continue
        if kin is None:
            h0, w0 = frame.shape[:2]
            sc = min(1.0, max_width / w0)
            size = (int(w0 * sc) // 2 * 2, int(h0 * sc) // 2 * 2)
            kin = KinematicsEngine(*size)
        small = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        t = (idx - 1) / fps
        t0 = time.perf_counter()
        obs = tracker.track(small)
        lat.append((time.perf_counter() - t0) * 1000)
        fa = kin.update(t, obs)
        n_active = fa.n_active
        times.append(t)
        vecs.append(fa.scene_vec)
        while pending and t >= pending[0] + post_s:
            te = pending.pop(0)
            out[te] = _event_features(kin, te, t, n_active)
        if progress and total:
            progress(idx / total)
    cap.release()
    if kin is not None:
        for te in pending:
            out[te] = _event_features(kin, te, t, n_active)
    el = max(1e-6, time.perf_counter() - t_start)
    info = {"fps": fps, "frames": idx, "processed": len(times), "duration_s": idx / fps, "processing_fps": len(times) / el,
            "latency_ms_mean": float(np.mean(lat)) if lat else 0.0, "latency_ms_p95": float(np.percentile(lat, 95)) if lat else 0.0}
    return np.asarray(times), np.asarray(vecs, dtype=np.float32), out, info
