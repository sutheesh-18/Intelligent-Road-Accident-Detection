"""Vehicle kinematics from tracked bounding boxes + rule-based collision evidence.

All speeds are expressed in *frame diagonals per second* so they do not depend on resolution.
Thresholds are UNCALIBRATED defaults: they are camera/perspective dependent and should be tuned
on footage from the deployment camera (see docs/TUNING.md).
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .features import N_SCENE_FEATURES, SEVERITY_FEATURE_NAMES

MIN_PRE_SPEED = 0.03      # a vehicle must be moving at least this fast before impact
REL_SPEED_MIN = 0.04      # minimum relative speed between the two vehicles at first contact
STAT_SPEED = 0.012        # below this a vehicle counts as stationary
DROP_MIN = 0.45           # fraction of speed lost after contact that counts as "abrupt"
HEADING_MIN = math.radians(30)
CONTACT_IOU = 0.03
CONTACT_GAP = 0.012       # normalised gap (fraction of diagonal)
EVAL_WINDOW_S = 2.5
HEAVY = {"bus", "truck"}


def clip01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else float(x)


@dataclass
class Obs:
    track_id: int
    cls_name: str
    conf: float
    x1: float
    y1: float
    x2: float
    y2: float


class Track:
    def __init__(self, tid: int, cls_name: str, t: float):
        self.id, self.cls, self.first_t, self.last_t = tid, cls_name, t, t
        self.pts: deque = deque(maxlen=600)  # (t, cx, cy, w, h)
        self.n, self.conf_sum = 0, 0.0

    def add(self, t: float, o: Obs, alpha: float = 0.6) -> None:
        cx, cy, w, h = (o.x1 + o.x2) / 2, (o.y1 + o.y2) / 2, o.x2 - o.x1, o.y2 - o.y1
        if self.pts:
            _, pcx, pcy, pw, ph = self.pts[-1]
            cx, cy = alpha * cx + (1 - alpha) * pcx, alpha * cy + (1 - alpha) * pcy
            w, h = alpha * w + (1 - alpha) * pw, alpha * h + (1 - alpha) * ph
        self.pts.append((t, cx, cy, w, h))
        self.last_t, self.n, self.conf_sum = t, self.n + 1, self.conf_sum + o.conf
        self.cls = o.cls_name

    def at(self, t: float):
        """Latest point with time <= t, or None when the track did not exist yet."""
        if not self.pts or t < self.pts[0][0] - 1e-6:
            return None
        for p in reversed(self.pts):
            if p[0] <= t + 1e-6:
                return p
        return None

    @property
    def mean_conf(self) -> float:
        return self.conf_sum / max(1, self.n)

    def box(self, t: Optional[float] = None):
        p = self.pts[-1] if t is None else self.at(t)
        if p is None:
            return None
        _, cx, cy, w, h = p
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2


@dataclass
class PairState:
    contact_start: Optional[float] = None
    last_contact: float = -1e9
    pre_speed: dict = field(default_factory=dict)
    rel_speed: float = 0.0
    head0: dict = field(default_factory=dict)
    aspect0: dict = field(default_factory=dict)
    best_score: float = 0.0
    best_details: dict = field(default_factory=dict)


@dataclass
class FrameAnalysis:
    t: float
    scene_vec: np.ndarray
    best_pair: Optional[tuple] = None  # (id_a, id_b)
    best_score: float = 0.0
    best_details: dict = field(default_factory=dict)
    n_active: int = 0
    single_track: Optional[int] = None


def _iou_gap(a, b) -> tuple[float, float]:
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    iou = inter / ua if ua > 0 else 0.0
    gx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    gy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return iou, math.hypot(gx, gy)


def _ang_diff(a: float, b: float) -> float:
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


class KinematicsEngine:
    def __init__(self, frame_w: int, frame_h: int):
        self.w, self.h = frame_w, frame_h
        self.diag = math.hypot(frame_w, frame_h)
        self.tracks: dict[int, Track] = {}
        self.pairs: dict[tuple, PairState] = {}
        self.active_window = 0.8   # seconds without detection before a track is "inactive"

    # ---- primitives -------------------------------------------------------
    def vel_at(self, tr: Track, t: float, w: float = 0.4):
        p1, p0 = tr.at(t), tr.at(t - w)
        if p1 is None or p0 is None:
            return None
        dt = p1[0] - p0[0]
        if dt < 0.5 * w:
            return None
        return (p1[1] - p0[1]) / dt / self.diag, (p1[2] - p0[2]) / dt / self.diag

    def speed_at(self, tr: Track, t: float, w: float = 0.4) -> float:
        v = self.vel_at(tr, t, w)
        return 0.0 if v is None else math.hypot(*v)

    def heading_at(self, tr: Track, t: float, w: float = 0.5) -> Optional[float]:
        v = self.vel_at(tr, t, w)
        if v is None or math.hypot(*v) < 0.02:
            return None
        return math.atan2(v[1], v[0])

    @staticmethod
    def _aspect(p) -> float:
        return p[3] / max(p[4], 1e-6)

    # ---- per-frame update --------------------------------------------------
    def update(self, t: float, observations: list[Obs]) -> FrameAnalysis:
        for o in observations:
            tr = self.tracks.get(o.track_id)
            if tr is None:
                tr = self.tracks[o.track_id] = Track(o.track_id, o.cls_name, t)
            tr.add(t, o)
        for tid in [k for k, v in self.tracks.items() if t - v.last_t > 25.0]:
            del self.tracks[tid]
        active = [tr for tr in self.tracks.values() if t - tr.last_t <= self.active_window and tr.n >= 2]
        self._update_pairs(t, active)
        return self._analyse(t, active)

    def _update_pairs(self, t: float, active: list[Track]) -> None:
        ids_active = {tr.id for tr in active}
        for i in range(len(active)):
            for j in range(i + 1, len(active)):
                a, b = (active[i], active[j]) if active[i].id < active[j].id else (active[j], active[i])
                key = (a.id, b.id)
                ba, bb = a.box(), b.box()
                iou, gap = _iou_gap(ba, bb)
                in_contact = iou >= CONTACT_IOU or gap / self.diag <= CONTACT_GAP
                st = self.pairs.get(key)
                if in_contact:
                    if st is None:
                        st = self.pairs[key] = PairState()
                    if st.contact_start is None or t - st.last_contact > EVAL_WINDOW_S:
                        self._start_contact(st, a, b, t)
                    st.last_contact = t
        for key in list(self.pairs):
            st = self.pairs[key]
            stale = t - st.last_contact > EVAL_WINDOW_S + 1.0
            if stale or key[0] not in self.tracks or key[1] not in self.tracks:
                del self.pairs[key]

    def _start_contact(self, st: PairState, a: Track, b: Track, t: float) -> None:
        st.contact_start = t
        st.best_score, st.best_details = 0.0, {}
        for v in (a, b):
            st.pre_speed[v.id] = max(self.speed_at(v, t, 0.4), self.speed_at(v, t - 0.3, 0.4))
            st.head0[v.id] = self.heading_at(v, t, 0.5)
            p = v.at(t)
            st.aspect0[v.id] = self._aspect(p) if p else 1.0
        va, vb = self.vel_at(a, t, 0.4), self.vel_at(b, t, 0.4)
        st.rel_speed = 0.0 if (va is None or vb is None) else math.hypot(va[0] - vb[0], va[1] - vb[1])

    def _score_pair(self, st: PairState, a: Track, b: Track, t: float) -> tuple[float, dict]:
        el = t - (st.contact_start or t)
        if st.contact_start is None or el < 0.2 or el > EVAL_WINDOW_S:
            return 0.0, {}
        drops, heads, shapes, stops = [], [], [], []
        for v in (a, b):
            pre, now = st.pre_speed.get(v.id, 0.0), self.speed_at(v, t, 0.4)
            drops.append((pre - now) / pre if pre >= MIN_PRE_SPEED else 0.0)
            stops.append(1.0 if (pre >= 2 * STAT_SPEED and now < STAT_SPEED) else 0.0)
            h0, h1 = st.head0.get(v.id), self.heading_at(v, t, 0.5)
            heads.append(_ang_diff(h0, h1) if (h0 is not None and h1 is not None) else 0.0)
            p = v.at(t)
            shapes.append(abs(self._aspect(p) / max(st.aspect0.get(v.id, 1.0), 1e-6) - 1.0) if p else 0.0)
        pre_max = max(st.pre_speed.get(a.id, 0.0), st.pre_speed.get(b.id, 0.0))
        d, hd = max(drops), max(heads)
        gate = pre_max >= MIN_PRE_SPEED and st.rel_speed >= REL_SPEED_MIN and (d >= DROP_MIN or hd >= HEADING_MIN)
        details = {
            "rel_speed": st.rel_speed, "max_pre_speed": pre_max, "max_drop_ratio": d,
            "max_heading_change_deg": math.degrees(hd), "max_aspect_change": max(shapes),
            "stopped_after_impact": max(stops), "contact_start": st.contact_start, "gate_passed": gate,
        }
        if not gate:
            return 0.0, details
        score = (0.30 * clip01(st.rel_speed / 0.10) + 0.35 * clip01(d / 0.7) + 0.15 * clip01(hd / math.radians(40))
                 + 0.10 * max(stops) + 0.10 * clip01(max(shapes) / 0.4))
        return float(score), details

    def _analyse(self, t: float, active: list[Track]) -> FrameAnalysis:
        speeds, decels, heads, drops, aspects, areas, stat = [], [], [], [], [], [], 0
        for tr in active:
            s = self.speed_at(tr, t, 0.4)
            sp = self.speed_at(tr, t - 0.4, 0.4)
            speeds.append(s)
            decels.append(max(0.0, (sp - s) / 0.4))
            h1, h0 = self.heading_at(tr, t, 0.5), self.heading_at(tr, t - 0.8, 0.5)
            heads.append(_ang_diff(h0, h1) if (h0 is not None and h1 is not None) else 0.0)
            pre = max([self.speed_at(tr, t - k * 0.2, 0.4) for k in range(2, 8)] or [0.0])
            drops.append((pre - s) / pre if pre >= MIN_PRE_SPEED else 0.0)
            pn, pp = tr.at(t), tr.at(t - 0.8)
            if pn and pp:
                aspects.append(abs(self._aspect(pn) / max(self._aspect(pp), 1e-6) - 1))
                areas.append(abs((pn[3] * pn[4]) / max(pp[3] * pp[4], 1e-6) - 1))
            stat += 1 if s < STAT_SPEED else 0
        best_pair, best_score, best_details = None, 0.0, {}
        max_iou, min_gap, max_close, n_contact = 0.0, 1e9, 0.0, 0
        by_id = {tr.id: tr for tr in active}
        for key, st in self.pairs.items():
            a, b = by_id.get(key[0]), by_id.get(key[1])
            if a is None or b is None:
                continue
            iou, gap = _iou_gap(a.box(), b.box())
            max_iou, min_gap = max(max_iou, iou), min(min_gap, gap / self.diag)
            if iou >= CONTACT_IOU or gap / self.diag <= CONTACT_GAP:
                n_contact += 1
            va, vb = self.vel_at(a, t), self.vel_at(b, t)
            if va and vb:
                max_close = max(max_close, math.hypot(va[0] - vb[0], va[1] - vb[1]))
            sc, det = self._score_pair(st, a, b, t)
            if sc > st.best_score:
                st.best_score, st.best_details = sc, det
            if sc > best_score:
                best_pair, best_score, best_details = key, sc, det
        # lone vehicle that abruptly stops from speed (candidate only - capped below default threshold)
        single, single_score = None, 0.0
        for tr, dr, asp in zip(active, drops, aspects + [0.0] * len(active)):
            if dr >= 0.85:
                sc = min(0.55, 0.35 + 0.2 * clip01(asp / 0.4))
                if sc > single_score:
                    single, single_score = tr.id, sc
        n = max(1, len(active))
        vec = np.array([
            clip01(len(active) / 20), clip01(float(np.mean(speeds)) / 0.2 if speeds else 0),
            clip01(max(speeds, default=0) / 0.3), clip01(max(decels, default=0) / 1.0),
            clip01(max(heads, default=0) / math.pi), clip01(max_iou), clip01(1 - min(min_gap, 0.1) / 0.1) if min_gap < 1e8 else 0.0,
            clip01(max_close / 0.2), clip01(max(drops, default=0)), clip01(n_contact / 5),
            stat / n if active else 0.0, clip01(max(aspects, default=0)), clip01(max(areas, default=0)),
            clip01(float(np.std(speeds)) / 0.1 if speeds else 0),
            1.0 if any(tr.cls == "motorcycle" for tr in active) else 0.0, clip01(best_score),
        ], dtype=np.float32)
        assert vec.shape[0] == N_SCENE_FEATURES
        fa = FrameAnalysis(t=t, scene_vec=vec, best_pair=best_pair, best_score=best_score,
                           best_details=best_details, n_active=len(active))
        if best_pair is None and single is not None:
            fa.single_track, fa.best_score = single, single_score
            fa.best_details = {"single_vehicle": True}
        return fa

    # ---- evidence / severity helpers ---------------------------------------
    def trajectory(self, ids: list[int], t0: float, t1: float) -> dict:
        out = {}
        for i in ids:
            tr = self.tracks.get(i)
            if tr:
                out[str(i)] = {
                    "class": tr.cls, "mean_confidence": round(tr.mean_conf, 3),
                    "points": [{"t": round(p[0], 3), "cx": round(p[1], 1), "cy": round(p[2], 1),
                                "w": round(p[3], 1), "h": round(p[4], 1)} for p in tr.pts if t0 <= p[0] <= t1],
                }
        return out

    def severity_features(self, ids: list[int], contact_start: float, now: float, rule_score: float,
                          rel_speed: float, n_active: int) -> dict:
        tracks = [self.tracks[i] for i in ids if i in self.tracks]
        pre_speeds, drops, heads, aspects, areas, disp = [], [], [], [], [], 0.0
        stationary_s = 0.0
        for tr in tracks:
            pre = max(self.speed_at(tr, contact_start, 0.4), self.speed_at(tr, contact_start - 0.3, 0.4))
            pre_speeds.append(pre)
            post_pts = [p for p in tr.pts if p[0] >= contact_start]
            speeds_post = [self.speed_at(tr, p[0], 0.4) for p in post_pts[2:]] or [pre]
            drops.append((pre - min(speeds_post)) / pre if pre >= MIN_PRE_SPEED else 0.0)
            h0, h1 = self.heading_at(tr, contact_start, 0.5), self.heading_at(tr, now, 0.5)
            heads.append(math.degrees(_ang_diff(h0, h1)) if (h0 is not None and h1 is not None) else 0.0)
            p0, p1 = tr.at(contact_start), tr.at(now)
            if p0 and p1:
                aspects.append(abs(self._aspect(p1) / max(self._aspect(p0), 1e-6) - 1))
                areas.append(abs((p1[3] * p1[4]) / max(p0[3] * p0[4], 1e-6) - 1))
                disp = max(disp, math.hypot(p1[1] - p0[1], p1[2] - p0[2]) / self.diag)
        # time during which all involved vehicles were (nearly) stationary after impact
        times = sorted({p[0] for tr in tracks for p in tr.pts if p[0] >= contact_start})
        for t_a, t_b in zip(times, times[1:]):
            if all(self.speed_at(tr, t_b, 0.4) < STAT_SPEED for tr in tracks):
                stationary_s += t_b - t_a
        f = {
            "rel_speed_at_impact": rel_speed, "max_pre_speed": max(pre_speeds, default=0.0),
            "max_drop_ratio": max(drops, default=0.0), "max_heading_change_deg": max(heads, default=0.0),
            "n_involved": float(len(tracks)), "n_active_vehicles": float(n_active),
            "has_motorcycle": float(any(tr.cls == "motorcycle" for tr in tracks)),
            "has_heavy_vehicle": float(any(tr.cls in HEAVY for tr in tracks)),
            "stationary_after_s": stationary_s, "post_displacement": disp,
            "max_aspect_change": max(aspects, default=0.0), "max_area_change": max(areas, default=0.0),
            "rule_score": rule_score,
        }
        assert list(f) == SEVERITY_FEATURE_NAMES
        return {k: round(float(v), 5) for k, v in f.items()}
