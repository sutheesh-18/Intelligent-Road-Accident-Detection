#!/usr/bin/env python
"""Dataset preparation.

  frames       extract frames from videos (for annotating vehicles / building a YOLO dataset)
  yolo-split   split a YOLO-format dataset (images/ + labels/) into train / validation / test
  accident     build labelled temporal windows for the accident model from a manifest CSV
  severity     build the severity feature table from a manifest CSV

See docs/DATASETS.md for manifest formats, annotation instructions and dataset licences.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

from common import PROCESSED as PROC, ROOT, VIDEO_EXT, assign_splits, stratified_splits


def cmd_frames(a):
    out = Path(a.out)
    vids = [p for p in Path(a.videos).rglob("*") if p.suffix.lower() in VIDEO_EXT]
    if not vids:
        sys.exit(f"no videos found under {a.videos}")
    n_total = 0
    for v in vids:
        cap = cv2.VideoCapture(str(v))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, int(round(fps * a.every_s)))
        (out / "images").mkdir(parents=True, exist_ok=True)
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i % step == 0:
                h, w = frame.shape[:2]
                if a.max_width and w > a.max_width:
                    frame = cv2.resize(frame, (a.max_width, int(h * a.max_width / w)), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(out / "images" / f"{v.stem}_{i:06d}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                n_total += 1
            i += 1
        cap.release()
    print(f"extracted {n_total} frames from {len(vids)} video(s) -> {out / 'images'}")
    print("Next: annotate with 4 classes (0 car, 1 motorcycle, 2 bus, 3 truck) in YOLO format into the labels/ folder.")


def cmd_yolo_split(a):
    src = Path(a.src)
    imgs = sorted([p for p in (src / "images").iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}])
    if not imgs:
        sys.exit(f"no images in {src / 'images'}")
    labelled = [p for p in imgs if (src / "labels" / f"{p.stem}.txt").exists()]
    if len(labelled) < len(imgs):
        print(f"WARNING: {len(imgs) - len(labelled)} image(s) without a label file are skipped (empty .txt = background image)")
    group = lambda p: p.stem.rsplit("_", 1)[0]          # frames of the same video stay together
    split_of = assign_splits([group(p) for p in labelled], a.seed)
    out = Path(a.out)
    for sp in ("train", "validation", "test"):
        for kind in ("images", "labels"):
            d = out / sp / kind
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)
    counts = {"train": 0, "validation": 0, "test": 0}
    for p in labelled:
        sp = split_of[group(p)]
        shutil.copy2(p, out / sp / "images" / p.name)
        shutil.copy2(src / "labels" / f"{p.stem}.txt", out / sp / "labels" / f"{p.stem}.txt")
        counts[sp] += 1
    yaml = (f"path: {out.resolve().as_posix()}\ntrain: train/images\nval: validation/images\ntest: test/images\n"
            "names:\n  0: car\n  1: motorcycle\n  2: bus\n  3: truck\n")
    (out / "vehicle_data.yaml").write_text(yaml)
    print("split sizes (images):", counts, "->", out / "vehicle_data.yaml")


def _read_manifest(path: str):
    p = Path(path)
    if not p.exists():
        sys.exit(f"manifest not found: {p}")
    with open(p, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        v = Path(r["video"])
        r["video"] = str(v if v.is_absolute() else (p.parent / v))
        if not Path(r["video"]).exists():
            sys.exit(f"video listed in manifest does not exist: {r['video']}")
    return rows


def cmd_accident(a):
    from app.ml.features import MODEL_HZ, WINDOW_T, make_window
    from app.ml.offline import analyze_video
    rows = _read_manifest(a.manifest)
    split_of = assign_splits([r["video"] for r in rows], a.seed)
    for r in rows:
        if r.get("split"):
            split_of[r["video"]] = r["split"]
    data = {"train": [], "validation": [], "test": []}
    for n, r in enumerate(rows, 1):
        label = r["label"].strip().lower()
        if label not in ("accident", "normal"):
            sys.exit(f"label must be 'accident' or 'normal', got {label!r}")
        start = float(r["accident_start_s"]) if label == "accident" else None
        if label == "accident" and start is None:
            sys.exit(f"accident video needs accident_start_s: {r['video']}")
        print(f"[{n}/{len(rows)}] {Path(r['video']).name} ({label}) -> {split_of[r['video']]}")
        times, vecs, _, info = analyze_video(r["video"], a.imgsz, a.conf, a.stride, a.max_width, a.device)
        if len(times) < 2:
            print("   skipped: too short")
            continue
        t = WINDOW_T / MODEL_HZ
        while t <= times[-1]:
            if label == "normal" or t < start - 0.5:
                y = 0
            elif start <= t <= start + a.positive_span_s:
                y = 1
            else:
                y = None     # ambiguous (just before impact / long after) -> ignored
            if y is not None:
                data[split_of[r["video"]]].append((make_window(times, vecs, t), y, r["video"]))
            t += a.step_s
    PROC.mkdir(parents=True, exist_ok=True)
    summary = {}
    for sp, items in data.items():
        if not items:
            summary[sp] = {"windows": 0, "positive": 0}
            continue
        X = np.stack([i[0] for i in items]).astype(np.float32)
        y = np.array([i[1] for i in items], dtype=np.int64)
        v = np.array([Path(i[2]).name for i in items])
        np.savez_compressed(PROC / f"accident_windows_{sp}.npz", X=X, y=y, video=v)
        summary[sp] = {"windows": int(len(y)), "positive": int(y.sum()), "videos": int(len(set(v)))}
    (PROC / "accident_dataset_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


def cmd_severity(a):
    from app.ml.features import SEVERITY_CLASSES, SEVERITY_FEATURE_NAMES
    from app.ml.offline import analyze_video
    rows = _read_manifest(a.manifest)
    by_video: dict[str, list] = {}
    for r in rows:
        sev = r["severity"].strip().lower()
        if sev not in SEVERITY_CLASSES:
            sys.exit(f"severity must be one of {SEVERITY_CLASSES}, got {sev!r}")
        by_video.setdefault(r["video"], []).append((float(r["event_time_s"]), sev))
    vids = sorted(by_video)
    vid_label = [by_video[v][0][1] for v in vids]
    split_of = stratified_splits(vids, vid_label, a.seed)
    for r in rows:
        if r.get("split"):
            split_of[r["video"]] = r["split"]
    out_rows = []
    for n, v in enumerate(vids, 1):
        print(f"[{n}/{len(vids)}] {Path(v).name}")
        _, _, feats, _ = analyze_video(v, a.imgsz, a.conf, a.stride, a.max_width, a.device,
                                      event_times=[t for t, _ in by_video[v]], post_s=a.post_s)
        for t, sev in by_video[v]:
            f = feats.get(t)
            if f is None:
                print(f"   skipped event at {t}s: no vehicles tracked")
                continue
            out_rows.append({"video": Path(v).name, "event_time_s": t, "split": split_of[v], "severity": sev, **f})
    PROC.mkdir(parents=True, exist_ok=True)
    dest = PROC / "severity_features.csv"
    with open(dest, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["video", "event_time_s", "split", "severity", *SEVERITY_FEATURE_NAMES])
        w.writeheader()
        w.writerows(out_rows)
    print(f"{len(out_rows)} labelled events -> {dest}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frames"); f.add_argument("--videos", required=True); f.add_argument("--out", default=str(ROOT / "datasets/raw/frames"))
    f.add_argument("--every-s", type=float, default=1.0); f.add_argument("--max-width", type=int, default=960); f.set_defaults(fn=cmd_frames)
    y = sub.add_parser("yolo-split"); y.add_argument("--src", required=True); y.add_argument("--out", default=str(ROOT / "datasets"))
    y.add_argument("--seed", type=int, default=42); y.set_defaults(fn=cmd_yolo_split)
    for name, fn in (("accident", cmd_accident), ("severity", cmd_severity)):
        s = sub.add_parser(name); s.add_argument("--manifest", required=True); s.add_argument("--seed", type=int, default=42)
        s.add_argument("--imgsz", type=int, default=416); s.add_argument("--conf", type=float, default=0.35)
        s.add_argument("--stride", type=int, default=2); s.add_argument("--max-width", type=int, default=640)
        s.add_argument("--device", default="cpu")
        if name == "accident":
            s.add_argument("--step-s", type=float, default=0.25); s.add_argument("--positive-span-s", type=float, default=2.0)
        else:
            s.add_argument("--post-s", type=float, default=3.5)
        s.set_defaults(fn=fn)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
