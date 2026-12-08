"""Video helpers: probing and H.264 writing (browser-playable) with a safe fallback."""
from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

log = logging.getLogger(__name__)


def ffmpeg_exe() -> Optional[str]:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def probe_video(path: Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("File could not be opened as a video (corrupt or unsupported codec)")
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        ok, _ = cap.read()
        if not ok or w <= 0 or h <= 0:
            raise ValueError("Video contains no readable frames")
        if fps <= 0 or fps != fps:
            fps = 25.0
        return {"fps": float(fps), "frame_count": frames, "width": w, "height": h,
                "duration_s": frames / fps if frames > 0 else 0.0}
    finally:
        cap.release()


class VideoFileWriter:
    """Streams BGR frames to an H.264 MP4 through ffmpeg; falls back to OpenCV mp4v."""

    def __init__(self, path: Path, fps: float, size: tuple[int, int]):
        self.path, self.fps, self.size = Path(path), max(1.0, float(fps)), size
        self.proc, self.cv = None, None
        exe = ffmpeg_exe()
        w, h = size
        if exe:
            cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                   "-r", f"{self.fps:.3f}", "-i", "-", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-an",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p",
                   "-movflags", "+faststart", str(self.path)]
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        else:
            log.warning("ffmpeg not found - clips will use mp4v and may not play in browsers")
            self.cv = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, size)

    def write(self, frame: np.ndarray) -> None:
        if self.proc:
            self.proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        else:
            self.cv.write(frame)

    def close(self) -> None:
        if self.proc:
            try:
                self.proc.stdin.close()
                err = self.proc.stderr.read().decode(errors="ignore")
                if self.proc.wait(timeout=120) != 0:
                    raise RuntimeError(f"ffmpeg failed: {err[-300:]}")
            finally:
                self.proc = None
        elif self.cv:
            self.cv.release()


def write_clip(path: Path, frames: list[np.ndarray], fps: float) -> int:
    h, w = frames[0].shape[:2]
    wr = VideoFileWriter(path, fps, (w, h))
    try:
        for f in frames:
            wr.write(f)
    finally:
        wr.close()
    return Path(path).stat().st_size
