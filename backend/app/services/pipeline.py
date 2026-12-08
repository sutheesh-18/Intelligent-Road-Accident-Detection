"""Frame-by-frame processing: detect -> track -> accident engine -> evidence/alerts."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Union

import cv2
import numpy as np

from ..core.config import get_settings
from ..database.session import session_scope
from ..ml.accident_engine import AccidentEngine, Candidate, EngineConfig
from ..ml.detector import VehicleTracker, draw
from ..models import Camera, ProcessingJob, Video, utcnow
from .accidents import save_accident
from .models import get_accident_model, get_severity_predictor
from .media import VideoFileWriter
from .runtime import RuntimeParams

log = logging.getLogger(__name__)


class JobCancelled(Exception):
    pass


@dataclass
class _Pending:
    cand: Candidate
    screenshot: np.ndarray
    frames: list
    times: list
    finalize_at: float


class VideoProcessor:
    def __init__(self, job_id: int, source: Union[str, int], params: RuntimeParams, cancel: threading.Event,
                 live: bool = False, on_frame: Optional[Callable[[bytes], None]] = None):
        self.job_id, self.source, self.p, self.cancel = job_id, source, params, cancel
        self.live, self.on_frame = live, on_frame
        self.settings = get_settings()

    # -- db helpers ---------------------------------------------------------
    def _job_update(self, **fields) -> None:
        with session_scope() as db:
            job = db.get(ProcessingJob, self.job_id)
            for k, v in fields.items():
                setattr(job, k, v)

    # -- main loop ----------------------------------------------------------
    def run(self) -> dict:
        s, p = self.settings, self.p
        cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            raise RuntimeError("Could not open the video source")
        try:
            return self._loop(cap)
        finally:
            cap.release()

    def _loop(self, cap: cv2.VideoCapture) -> dict:
        s, p = self.settings, self.p
        src_fps = cap.get(cv2.CAP_PROP_FPS)
        src_fps = src_fps if (src_fps and src_fps == src_fps and 1 <= src_fps <= 240) else 25.0
        total = 0 if self.live else int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        ok, first = cap.read()
        if not ok:
            raise RuntimeError("The source produced no frames")
        h0, w0 = first.shape[:2]
        scale = min(1.0, p.max_width / w0)
        pw, ph = int(w0 * scale) // 2 * 2, int(h0 * scale) // 2 * 2
        cap_pos = 0
        with session_scope() as db:
            job = db.get(ProcessingJob, self.job_id)
            cam = db.get(Camera, job.camera_id) if job.camera_id else None
            camera_name = cam.name if cam else "unknown"
            job.status, job.started_at, job.total_frames = "running", utcnow(), total
            if job.video_id:
                v = db.get(Video, job.video_id)
                v.status = "processing"

        tracker = VehicleTracker(p.imgsz, p.conf, p.iou, p.device)
        engine = AccidentEngine(pw, ph, EngineConfig(
            threshold=p.accident_threshold, model_threshold=float(get_accident_model().meta.get('threshold', s.ACCIDENT_MODEL_THRESHOLD)), confirm_s=p.confirm_s,
            cooldown_s=p.cooldown_s, mode=p.decision_mode), get_accident_model())
        severity_model = get_severity_predictor()
        eff_fps = max(1.0, src_fps / p.frame_stride)
        buf: deque = deque()
        pending: list[_Pending] = []
        ann_writer = None
        if p.save_annotated_video and not self.live:
            ann_writer = VideoFileWriter(s.annotated_dir / f"job_{self.job_id}.mp4", eff_fps, (pw, ph))
        preview_dir = s.previews_dir / f"job_{self.job_id}"
        preview_marks = ([int(total * k / 7) for k in range(1, 7)] if total else [])
        previews: list[str] = []
        track_stats: dict[int, dict] = {}
        det_counts: dict[str, int] = {}
        lat: list[float] = []
        t_start = time.perf_counter()
        n_proc, idx, last_report, accidents = 0, 0, time.perf_counter(), 0
        frame = first
        eof_misses = 0

        def finalize(pd: _Pending, now_t: float) -> None:
            nonlocal accidents
            c = pd.cand
            feats = engine.kin.severity_features(c.ids, c.contact_start, now_t, c.rule_score, c.rel_speed, c.n_active)
            sev = severity_model.predict(feats)
            tracking = engine.kin.trajectory(c.ids, c.t - 4.0, now_t)
            clip_fps = max(2.0, min(30.0, (len(pd.times) - 1) / max(1e-3, pd.times[-1] - pd.times[0])))
            with session_scope() as db:
                job = db.get(ProcessingJob, self.job_id)
                acc = save_accident(db, job, c, sev, feats, pd.screenshot, pd.frames, clip_fps, tracking, camera_name)
            if acc:
                accidents += 1
                log.info("Accident %s saved (job %s, t=%.1fs, conf=%.2f, severity=%s/%s)",
                         acc.accident_uid, self.job_id, c.t, c.confidence, sev["severity"], sev["method"])

        try:
            while True:
                if self.cancel.is_set():
                    raise JobCancelled()
                idx += 1
                if (idx - 1) % p.frame_stride == 0:
                    small = cv2.resize(frame, (pw, ph), interpolation=cv2.INTER_AREA) if scale < 1 else frame
                    t = (time.perf_counter() - t_start) if self.live else (idx - 1) / src_fps
                    t0 = time.perf_counter()
                    obs = tracker.track(small)
                    lat.append((time.perf_counter() - t0) * 1000)
                    cand = engine.update(t, idx, obs)
                    for o in obs:
                        det_counts[o.cls_name] = det_counts.get(o.cls_name, 0) + 1
                        st = track_stats.setdefault(o.track_id, {"id": o.track_id, "cls": o.cls_name, "first_t": t,
                                                                 "last_t": t, "frames": 0, "conf_sum": 0.0})
                        st["last_t"], st["frames"], st["conf_sum"] = t, st["frames"] + 1, st["conf_sum"] + o.conf
                    hot = {i for pd in pending for i in pd.cand.ids}
                    ann = draw(small, obs, t, hot, "POSSIBLE ACCIDENT - awaiting verification" if hot else None)
                    buf.append((t, ann))
                    while buf and t - buf[0][0] > p.clip_pre_s + 0.01:
                        buf.popleft()
                    for pd in pending:
                        pd.frames.append(ann)
                        pd.times.append(t)
                    if cand:
                        pending.append(_Pending(cand, ann, [f for _, f in buf], [x for x, _ in buf], t + p.clip_post_s))
                    for pd in [x for x in pending if t >= x.finalize_at]:
                        pending.remove(pd)
                        finalize(pd, t)
                    n_proc += 1
                    if ann_writer:
                        ann_writer.write(ann)
                    if preview_marks and idx >= preview_marks[0]:
                        preview_marks.pop(0)
                        preview_dir.mkdir(parents=True, exist_ok=True)
                        fn = f"{len(previews) + 1}.jpg"
                        cv2.imwrite(str(preview_dir / fn), ann, [cv2.IMWRITE_JPEG_QUALITY, 85])
                        previews.append(fn)
                    if self.on_frame:
                        okj, jpg = cv2.imencode(".jpg", ann, [cv2.IMWRITE_JPEG_QUALITY, 75])
                        if okj:
                            self.on_frame(jpg.tobytes())
                    now = time.perf_counter()
                    if now - last_report > 1.0:
                        last_report = now
                        el = now - t_start
                        self._job_update(processed_frames=n_proc, progress=(idx / total if total else 0.0),
                                         fps=n_proc / el, avg_latency_ms=float(np.mean(lat[-50:])),
                                         accidents_found=accidents)
                ok, frame = cap.read()
                if not ok:
                    if self.live and eof_misses < 20 and not self.cancel.is_set():
                        eof_misses += 1
                        time.sleep(0.2)
                        continue
                    break
                eof_misses = 0
            end_t = (time.perf_counter() - t_start) if self.live else idx / src_fps
            for pd in pending:  # video ended before post-roll completed: save what we have
                finalize(pd, max(pd.times[-1], end_t))
        except JobCancelled:
            for pd in pending:
                try:
                    finalize(pd, pd.times[-1])
                except Exception:
                    log.exception("could not finalize pending accident on cancel")
            raise
        finally:
            if ann_writer:
                try:
                    ann_writer.close()
                except Exception:
                    log.exception("annotated video writer failed")

        elapsed = max(1e-6, time.perf_counter() - t_start)
        tracks = sorted(track_stats.values(), key=lambda x: x["first_t"])
        for tr in tracks:
            tr["mean_conf"] = round(tr.pop("conf_sum") / max(1, tr["frames"]), 3)
            tr["first_t"], tr["last_t"] = round(tr["first_t"], 2), round(tr["last_t"], 2)
        by_class: dict[str, int] = {}
        for tr in tracks:
            by_class[tr["cls"]] = by_class.get(tr["cls"], 0) + 1
        all_conf = [tr["mean_conf"] for tr in tracks]
        summary = {
            "processed_frames": n_proc, "source_frames": idx, "source_fps": round(src_fps, 2),
            "frame_stride": p.frame_stride, "processing_size": [pw, ph],
            "processing_fps": round(n_proc / elapsed, 2),
            "latency_ms_mean": round(float(np.mean(lat)), 1) if lat else 0.0,
            "latency_ms_p95": round(float(np.percentile(lat, 95)), 1) if lat else 0.0,
            "elapsed_s": round(elapsed, 1), "unique_vehicles": len(tracks), "vehicles_by_class": by_class,
            "detections_by_class": det_counts,
            "mean_track_confidence": round(float(np.mean(all_conf)), 3) if all_conf else 0.0,
            "tracks": tracks[:300], "preview_frames": previews, "accidents": accidents,
            "engine_mode": engine.mode, "accident_model_loaded": bool(get_accident_model().available),
            "severity_method": "xgboost" if severity_model.available else "heuristic",
            "annotated_video": f"job_{self.job_id}.mp4" if ann_writer else None,
        }
        self._job_update(processed_frames=n_proc, progress=1.0, fps=n_proc / elapsed,
                         avg_latency_ms=summary["latency_ms_mean"], accidents_found=accidents)
        return summary
