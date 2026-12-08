"""Feature definitions shared by the runtime engine and the training scripts."""
SCENE_FEATURE_NAMES = [
    "n_active", "mean_speed", "max_speed", "max_decel", "max_heading_change", "max_pair_iou",
    "min_pair_proximity", "max_closing_speed", "max_speed_drop", "n_contact_pairs",
    "frac_stationary", "max_aspect_change", "max_area_change", "speed_std", "has_motorcycle",
    "best_pair_rule_score",
]
N_SCENE_FEATURES = len(SCENE_FEATURE_NAMES)
MODEL_HZ = 8          # temporal model sampling rate (Hz); runtime resamples to this
WINDOW_T = 16         # timesteps per window -> 2 seconds of context

SEVERITY_CLASSES = ["minor", "moderate", "severe"]
SEVERITY_FEATURE_NAMES = [
    "rel_speed_at_impact", "max_pre_speed", "max_drop_ratio", "max_heading_change_deg", "n_involved",
    "n_active_vehicles", "has_motorcycle", "has_heavy_vehicle", "stationary_after_s",
    "post_displacement", "max_aspect_change", "max_area_change", "rule_score",
]


def make_window(times, vecs, t):
    """Resample a (time, feature-vector) history to a fixed [WINDOW_T, F] window ending at time t.

    Shared by the runtime engine and the dataset builder so training/inference windows are identical.
    """
    import numpy as np
    w = np.zeros((WINDOW_T, N_SCENE_FEATURES), dtype=np.float32)
    if len(times) == 0:
        return w
    times = np.asarray(times)
    for k in range(WINDOW_T):
        tk = t - (WINDOW_T - 1 - k) / MODEL_HZ
        idx = int(np.searchsorted(times, tk + 1e-6, side="right")) - 1
        if idx >= 0:
            w[k] = vecs[idx]
    return w
