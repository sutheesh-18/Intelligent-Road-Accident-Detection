"""Accident decision engine: rule evidence (+ optional trained temporal model) -> accident candidates."""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .features import make_window
from .kinematics import KinematicsEngine, Obs
from .temporal_model import TemporalAccidentModel

log = logging.getLogger(__name__)


@dataclass
class EngineConfig:
    threshold: float = 0.55        # rule-score threshold
    model_threshold: float = 0.5   # temporal-model probability threshold
    confirm_s: float = 0.3         # evidence must persist this long
    cooldown_s: float = 10.0       # suppress further events in the same scene
    mode: str = "auto"             # auto | rules | hybrid | model


@dataclass
class Candidate:
    t: float
    frame_index: int
    ids: list
    classes: list
    contact_start: float
    rule_score: float
    rel_speed: float
    n_active: int
    confidence: float
    confidence_source: str
    detector: str
    model_probability: Optional[float] = None
    details: dict = field(default_factory=dict)


class AccidentEngine:
    def __init__(self, frame_w: int, frame_h: int, cfg: EngineConfig, model: Optional[TemporalAccidentModel] = None):
        self.kin = KinematicsEngine(frame_w, frame_h)
        self.cfg, self.model = cfg, model
        m = cfg.mode
        has = bool(model and model.available)
        self.mode = ("hybrid" if has else "rules") if m == "auto" else m
        if self.mode in ("hybrid", "model") and not has:
            log.warning("Mode '%s' requested but no trained accident model is available -> using rules", self.mode)
            self.mode = "rules"
        self._hist: deque = deque(maxlen=400)
        self._above_since: Optional[float] = None
        self._last_fire = -1e9
        self._fired_pairs: set = set()
        self.last_analysis = None
        self.last_model_prob: Optional[float] = None

    def window(self, t: float) -> np.ndarray:
        return make_window([h[0] for h in self._hist], [h[1] for h in self._hist], t)

    def update(self, t: float, frame_index: int, obs: list[Obs]) -> Optional[Candidate]:
        a = self.kin.update(t, obs)
        self.last_analysis = a
        self._hist.append((t, a.scene_vec))
        if t - self._last_fire < self.cfg.cooldown_s:
            self._above_since = None
            return None
        p_model = None
        if self.mode == "model" or (self.mode == "hybrid" and a.best_score >= self.cfg.threshold):
            p_model = self.model.predict_proba(self.window(t))
        self.last_model_prob = p_model if p_model is not None else self.last_model_prob
        if self.mode == "rules":
            cond = a.best_score >= self.cfg.threshold
        elif self.mode == "hybrid":
            cond = a.best_score >= self.cfg.threshold and (p_model or 0) >= self.cfg.model_threshold
        else:
            cond = (p_model or 0) >= self.cfg.model_threshold
        if not cond:
            self._above_since = None
            return None
        self._above_since = self._above_since if self._above_since is not None else t
        if t - self._above_since < self.cfg.confirm_s:
            return None
        # decide involved vehicles
        if a.best_pair:
            ids = list(a.best_pair)
        elif a.single_track is not None:
            ids = [a.single_track]
        else:  # model-only decision with no rule evidence: take the 2 most decelerated tracks
            ranked = sorted(self.kin.tracks.values(), key=lambda tr: -self.kin.speed_at(tr, t - 0.8, 0.4))
            ids = [tr.id for tr in ranked[:2]]
        key = frozenset(ids)
        if not ids or key in self._fired_pairs:
            return None
        self._fired_pairs.add(key)
        self._last_fire, self._above_since = t, None
        d = a.best_details or {}
        use_model = self.mode in ("hybrid", "model")
        return Candidate(
            t=t, frame_index=frame_index, ids=ids,
            classes=[self.kin.tracks[i].cls for i in ids if i in self.kin.tracks],
            contact_start=d.get("contact_start", t - 0.5), rule_score=float(a.best_score),
            rel_speed=float(d.get("rel_speed", 0.0)), n_active=a.n_active,
            confidence=float(p_model if (use_model and p_model is not None) else a.best_score),
            confidence_source="temporal_model" if use_model else "rule_score",
            detector={"rules": "rules", "hybrid": "hybrid", "model": "model"}[self.mode],
            model_probability=p_model, details=d,
        )
