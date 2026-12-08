# Tuning the accident rules for your camera

Rule thresholds live in `backend/app/ml/kinematics.py` and are **uncalibrated defaults** - perspective, camera height and frame rate change what "fast" and "close" mean. Speeds are in *frame diagonals per second* (resolution independent).

| Constant | Default | Meaning | Raise it to... |
|---|---|---|---|
| `MIN_PRE_SPEED` | 0.03 | a vehicle must move at least this fast before impact | ignore slow-speed contacts |
| `REL_SPEED_MIN` | 0.04 | relative speed of the pair at first contact | ignore gentle queueing |
| `DROP_MIN` | 0.45 | fraction of speed lost after contact | require harder braking/stops |
| `HEADING_MIN` | 30 deg | direction change after contact | require sharper deflection |
| `CONTACT_IOU` / `CONTACT_GAP` | 0.03 / 1.2 % | what counts as "in contact" | require closer overlap |
| `STAT_SPEED` | 0.012 | below this = stationary | |

Runtime settings (Settings page, admin): `accident_threshold` (0.55), `confirm_s`, `cooldown_s`, `frame_stride`, `imgsz`, `conf`.

## Procedure
1. Collect 10-30 minutes of footage from the camera including normal busy traffic (and any real incidents you have).
2. Run it through *Video Analysis*; every flagged event is a candidate. Open each in *Accident History* and Verify/Reject - the **Rejected** count is your false-alarm count.
3. Too many false alarms -> raise `accident_threshold` (0.55 -> 0.65) or `REL_SPEED_MIN`; missed real incidents -> lower them or lower `frame_stride` (denser sampling gives cleaner speed estimates).
4. Once you have labelled footage, train the temporal model (docs/DATASETS.md) and compare it to the rule baseline.
5. Re-measure after every change: precision = verified / (verified + rejected); recall needs known ground-truth incidents.

Frame stride matters: at stride 3 of a 30 fps video the engine sees 10 samples/s, which is fine for speed changes but too coarse for very fast events.
