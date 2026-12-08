"""Engine logic tests on hand-built trajectories (unit-test inputs, NOT detection results)."""
import math

import numpy as np

from app.ml.accident_engine import AccidentEngine, EngineConfig
from app.ml.features import N_SCENE_FEATURES, SEVERITY_FEATURE_NAMES, WINDOW_T, make_window
from app.ml.kinematics import Obs
from app.ml.severity import heuristic_class, heuristic_score

W, H = 640, 360


def run(scn, fps=6, dur=8, cfg=None):
    eng = AccidentEngine(W, H, cfg or EngineConfig())
    events = []
    for i in range(int(dur * fps)):
        t = i / fps
        obs = []
        for tid, (f, cls) in scn.items():
            x, y, w, h = f(t)
            obs.append(Obs(tid, cls, 0.9, x - w / 2, y - h / 2, x + w / 2, y + h / 2))
        c = eng.update(t, i, obs)
        if c:
            events.append(c)
    return eng, events


def head_on_crash():
    A = lambda t: (100 + 70 * t, 200, 60, 35) if t < 3 else (310, 200, 60, 35)
    B = lambda t: (540 - 70 * t, 200, 60, 35) if t < 3 else (350, 200, 60, 35)
    return {1: (A, "car"), 2: (B, "car")}


def test_collision_detected_once_with_both_vehicles():
    _, ev = run(head_on_crash())
    assert len(ev) == 1
    assert sorted(ev[0].ids) == [1, 2] and ev[0].detector == "rules" and ev[0].confidence_source == "rule_score"
    assert 0.55 <= ev[0].confidence <= 1.0


def test_overlapping_boxes_alone_are_not_an_accident():
    C = lambda t: (100 + 60 * t, 200, 60, 35)
    D = lambda t: (140 + 60 * t, 205, 60, 35)       # overlaps C in the image all the time, same speed
    assert run({1: (C, "car"), 2: (D, "car")})[1] == []


def test_stationary_adjacent_vehicles_not_accident():
    assert run({1: (lambda t: (300, 200, 60, 35), "car"), 2: (lambda t: (355, 200, 60, 35), "car")})[1] == []


def test_gentle_queueing_not_accident():
    L = lambda t: (400, 200, 60, 35)
    F = lambda t: (min(100 + 210 * (1 - math.exp(-t / 1.8)), 338), 200, 60, 35)
    assert run({1: (L, "car"), 2: (F, "car")})[1] == []


def test_normal_free_flowing_traffic_no_event():
    scn = {i: ((lambda t, i=i: (50 + 60 * t + 120 * i, 150 + 30 * i, 60, 35)), "car") for i in range(1, 4)}
    assert run(scn, dur=6)[1] == []


def test_duplicate_events_suppressed_by_cooldown_and_pair():
    _, ev = run(head_on_crash(), dur=14)
    assert len(ev) == 1


def test_scene_vector_shape_and_range():
    eng, _ = run(head_on_crash())
    v = eng.last_analysis.scene_vec
    assert v.shape == (N_SCENE_FEATURES,) and np.isfinite(v).all() and v.min() >= 0 and v.max() <= 1.0001


def test_window_resampling_shape_and_causality():
    times = np.arange(0, 5, 0.25)
    vecs = np.tile(times[:, None], (1, N_SCENE_FEATURES)).astype(np.float32)
    w = make_window(times, vecs, 4.0)
    assert w.shape == (WINDOW_T, N_SCENE_FEATURES)
    assert w[-1, 0] == 4.0 and w[:, 0].max() <= 4.0      # never uses future values
    assert make_window([], [], 1.0).sum() == 0


def test_severity_features_complete_and_heuristic_monotonic():
    eng, ev = run(head_on_crash(), dur=8)
    c = ev[0]
    f = eng.kin.severity_features(c.ids, c.contact_start, 7.0, c.rule_score, c.rel_speed, c.n_active)
    assert list(f) == SEVERITY_FEATURE_NAMES
    low = {k: 0.0 for k in SEVERITY_FEATURE_NAMES}
    high = {**low, "rel_speed_at_impact": 0.2, "max_drop_ratio": 1.0, "has_motorcycle": 1.0, "stationary_after_s": 3, "max_heading_change_deg": 60}
    assert heuristic_score(low) < heuristic_score(high)
    assert heuristic_class(heuristic_score(low)) == "minor" and heuristic_class(heuristic_score(high)) == "severe"


def test_mode_falls_back_to_rules_without_model():
    assert AccidentEngine(W, H, EngineConfig(mode="hybrid"), None).mode == "rules"
    assert AccidentEngine(W, H, EngineConfig(mode="model"), None).mode == "rules"
