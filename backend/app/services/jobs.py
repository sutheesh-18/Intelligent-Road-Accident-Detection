"""Background job management: file jobs (queued) and live webcam/CCTV sessions."""
from __future__ import annotations

import logging
import threading
from typing import Optional, Union

from ..core.config import get_settings
from ..database.session import session_scope
from ..models import Accident, ProcessingJob, Video, utcnow
from .pipeline import JobCancelled, VideoProcessor
from .runtime import RuntimeParams

log = logging.getLogger(__name__)


class JobManager:
    def __init__(self) -> None:
        self._slots = threading.BoundedSemaphore(max(1, get_settings().MAX_CONCURRENT_JOBS))
        self._cancel: dict[int, threading.Event] = {}
        self._frames: dict[int, bytes] = {}
        self._threads: dict[int, threading.Thread] = {}
        self._lock = threading.Lock()

    # ---- public API ---------------------------------------------------------
    def start_file_job(self, job_id: int, path: str, params: RuntimeParams) -> None:
        self._spawn(job_id, path, params, live=False, blocking=True)

    def start_live_job(self, job_id: int, source: Union[str, int], params: RuntimeParams) -> bool:
        """Returns False when no processing slot is free (CPU protection)."""
        if not self._slots.acquire(blocking=False):
            return False
        self._spawn(job_id, source, params, live=True, blocking=False, slot_held=True)
        return True

    def cancel(self, job_id: int) -> bool:
        ev = self._cancel.get(job_id)
        if ev:
            ev.set()
            return True
        return False

    def is_active(self, job_id: int) -> bool:
        t = self._threads.get(job_id)
        return bool(t and t.is_alive())

    def latest_frame(self, job_id: int) -> Optional[bytes]:
        return self._frames.get(job_id)

    def shutdown(self) -> None:
        for ev in list(self._cancel.values()):
            ev.set()
        for t in list(self._threads.values()):
            t.join(timeout=10)

    # ---- internals ----------------------------------------------------------
    def _spawn(self, job_id, source, params, live, blocking, slot_held=False) -> None:
        ev = threading.Event()
        self._cancel[job_id] = ev
        t = threading.Thread(target=self._run, args=(job_id, source, params, live, blocking, slot_held, ev),
                             name=f"job-{job_id}", daemon=True)
        self._threads[job_id] = t
        t.start()

    def _run(self, job_id, source, params, live, blocking, slot_held, ev) -> None:
        if blocking:
            while not self._slots.acquire(timeout=0.5):
                if ev.is_set():
                    self._finish(job_id, "cancelled", None, {})
                    return
        status, error, summary = "completed", None, {}
        try:
            proc = VideoProcessor(job_id, source, params, ev, live=live,
                                  on_frame=(lambda b: self._frames.__setitem__(job_id, b)) if live else None)
            summary = proc.run()
        except JobCancelled:
            status = "cancelled"
        except Exception as e:
            log.exception("Job %s failed", job_id)
            status, error = "failed", f"{type(e).__name__}: {e}"
        finally:
            self._slots.release()
            self._finish(job_id, status, error, summary)
            self._frames.pop(job_id, None)
            with self._lock:
                self._cancel.pop(job_id, None)

    def _finish(self, job_id: int, status: str, error: Optional[str], summary: dict) -> None:
        try:
            with session_scope() as db:
                job = db.get(ProcessingJob, job_id)
                job.status, job.error, job.finished_at = status, error, utcnow()
                if summary:
                    job.summary = summary
                if status == "completed":
                    job.progress = 1.0
                if job.video_id:
                    v = db.get(Video, job.video_id)
                    if v:
                        v.status = {"completed": "processed", "failed": "failed"}.get(status, "uploaded")
        except Exception:
            log.exception("Could not persist final state of job %s", job_id)


_manager: JobManager | None = None


def get_job_manager() -> JobManager:
    global _manager
    if _manager is None:
        _manager = JobManager()
    return _manager


def recover_interrupted_jobs() -> int:
    """Jobs left queued/running by a crash/restart can never finish - mark them failed."""
    with session_scope() as db:
        rows = db.query(ProcessingJob).filter(ProcessingJob.status.in_(["queued", "running"])).all()
        for j in rows:
            j.status, j.error, j.finished_at = "failed", "Server restarted while the job was running", utcnow()
            if j.video_id and (v := db.get(Video, j.video_id)):
                v.status = "failed"
        return len(rows)
