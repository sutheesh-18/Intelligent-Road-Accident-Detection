"""CSV / PDF report generation (reportlab)."""
from __future__ import annotations

import csv
import io
import json
from datetime import timedelta
from typing import Iterable

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..core.config import get_settings
from ..models import Accident, utcnow

DISCLAIMER = ("Severity is a VISUAL estimate derived from vehicle motion in ordinary traffic video. It does not "
              "measure real injury severity. All detections are AI suggestions that require human verification.")
CSV_COLUMNS = ["accident_id", "detected_at_utc", "camera", "video", "video_time_s", "detector", "confidence",
               "confidence_source", "severity", "severity_method", "severity_confidence", "vehicles", "status",
               "verification_note"]


def _safe(v):
    """Neutralise spreadsheet formula injection."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def accidents_csv(rows: Iterable[Accident]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for a in rows:
        sv = a.severity
        w.writerow([_safe(x) for x in [
            a.accident_uid, a.detected_at.isoformat(timespec="seconds") + "Z", a.camera.name if a.camera else "",
            a.video.original_name if a.video else "", f"{a.event_time_s:.2f}", a.detector, f"{a.confidence:.3f}",
            a.confidence_source, sv.severity if sv else "", sv.method if sv else "",
            "" if not sv or sv.confidence is None else f"{sv.confidence:.3f}", "|".join(a.involved_classes),
            a.status, a.verification_note or ""]])
    return buf.getvalue()


def _table(data, widths=None):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f9")])]))
    return t


def _doc(buf, title):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                             bottomMargin=16 * mm, title=title)


def accident_pdf(a: Accident) -> bytes:
    st, buf = getSampleStyleSheet(), io.BytesIO()
    s, sv = get_settings(), a.severity
    el = [Paragraph(f"Accident Report {a.accident_uid}", st["Title"]),
          Paragraph(f"Generated {utcnow():%Y-%m-%d %H:%M} UTC", st["Normal"]), Spacer(1, 6 * mm)]
    rows = [["Field", "Value"],
            ["Camera", a.camera.name if a.camera else "-"], ["Source video", a.video.original_name if a.video else "live stream"],
            ["Detected at (UTC)", f"{a.detected_at:%Y-%m-%d %H:%M:%S}"], ["Time in video/stream", f"{a.event_time_s:.1f} s"],
            ["Detection engine", a.detector], ["Detection confidence", f"{a.confidence:.2f} ({a.confidence_source.replace('_', ' ')})"],
            ["Vehicles involved", ", ".join(f"#{i} {c}" for i, c in zip(a.involved_track_ids, a.involved_classes))],
            ["Verification status", a.status.upper()], ["Verification note", a.verification_note or "-"]]
    if sv:
        conf = "n/a (heuristic - no trained model)" if sv.confidence is None else f"{sv.confidence:.2f}"
        rows += [["Visual severity", f"{sv.severity.upper()} via {sv.method} ({sv.model_version})"], ["Severity confidence", conf]]
    el += [_table(rows, [50 * mm, 120 * mm]), Spacer(1, 5 * mm)]
    shot = next((e for e in a.evidence if e.kind == "screenshot"), None)
    if shot and (s.screenshots_dir / shot.file_name).exists():
        el += [Paragraph("Evidence screenshot", st["Heading3"]), Image(str(s.screenshots_dir / shot.file_name), width=170 * mm, height=95 * mm, kind="proportional")]
    if sv:
        el += [Spacer(1, 4 * mm), Paragraph("Features used for severity", st["Heading3"]),
               _table([["Feature", "Value"]] + [[k, f"{v:.3f}"] for k, v in sv.features.items()], [90 * mm, 40 * mm])]
    el += [Spacer(1, 5 * mm), Paragraph(f"<i>{DISCLAIMER}</i>", st["Normal"])]
    _doc(buf, a.accident_uid).build(el)
    return buf.getvalue()


def summary_pdf(stats: dict) -> bytes:
    st, buf = getSampleStyleSheet(), io.BytesIO()
    el = [Paragraph("Accident Statistics Summary", st["Title"]), Paragraph(f"Generated {utcnow():%Y-%m-%d %H:%M} UTC", st["Normal"]), Spacer(1, 5 * mm),
          _table([["Metric", "Value"], ["Videos uploaded", stats["total_videos"]], ["Videos processed", stats["videos_processed"]],
                  ["Accidents detected", stats["total_accidents"]], ["Minor (visual)", stats["severity"]["minor"]],
                  ["Moderate (visual)", stats["severity"]["moderate"]], ["Severe (visual)", stats["severity"]["severe"]],
                  ["Pending verification", stats["pending_verification"]], ["Verified", stats["verified"]], ["Rejected (false alarms)", stats["rejected"]]],
                 [90 * mm, 40 * mm])]
    d = stats["detection"]
    el += [Spacer(1, 5 * mm), Paragraph("Detection statistics (completed jobs)", st["Heading3"]),
           _table([["Metric", "Value"], ["Jobs completed", d["jobs_completed"]], ["Unique vehicles tracked", d["unique_vehicles"]],
                   ["Mean processing FPS", d["avg_fps"]], ["Mean detector latency (ms)", d["avg_latency_ms"]]] +
                  [[f"Vehicles: {k}", v] for k, v in d["vehicles_by_class"].items()], [90 * mm, 40 * mm]),
           Spacer(1, 5 * mm), Paragraph(f"<i>{DISCLAIMER}</i>", st["Normal"])]
    _doc(buf, "Summary").build(el)
    return buf.getvalue()


def model_eval_pdf(metrics: dict) -> bytes:
    st, buf = getSampleStyleSheet(), io.BytesIO()
    el = [Paragraph("Model Evaluation Report", st["Title"]), Paragraph(f"Generated {utcnow():%Y-%m-%d %H:%M} UTC", st["Normal"]), Spacer(1, 5 * mm)]
    names = {"vehicle": "Vehicle detection (YOLO)", "accident": "Accident detection (1D-CNN + LSTM)", "severity": "Severity classification (XGBoost)"}
    for k, title in names.items():
        el.append(Paragraph(title, st["Heading2"]))
        m = metrics.get(k)
        if not m:
            el += [Paragraph("No evaluation results exist. This component has not been trained/evaluated yet "
                             "(run the scripts in /training). No figures are reported.", st["Normal"]), Spacer(1, 3 * mm)]
            continue
        flat = [[a, json.dumps(b) if isinstance(b, (dict, list)) else (f"{b:.4f}" if isinstance(b, float) else str(b))] for a, b in m.items()]
        from reportlab.platypus import Paragraph as P
        el += [_table([["Item", "Value"]] + [[P(a, st["BodyText"]), P(str(b)[:900], st["BodyText"])] for a, b in flat], [45 * mm, 125 * mm]), Spacer(1, 4 * mm)]
    _doc(buf, "Model evaluation").build(el)
    return buf.getvalue()
