"""One print preview at a time, off the dispatcher's thread (#532).

A preview is a compile in a child process (`print_preview_main.py`): a second
or so for a short letter, several for a Gospel. The dispatcher answers one
request at a time, so the compile runs on a thread here and the dialog polls
`printPreview.status`, as every other job in the engine is followed.

Two things differ from the check and proofreading runs:

- **Nothing is held.** A preview reads text the service already gathered and
  writes only its own run folder, so it never refuses another job and no other
  job refuses it.
- **A new preview replaces the one in hand.** The reviewer changed an option;
  the pages being made are no longer wanted. Their process is ended and the
  new one starts. Cancelling is the same act with nothing after it.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

TERMINAL_STATES = frozenset({"succeeded", "failed", "cancelled"})


class PrintPreviewJobError(RuntimeError):
    """A preview that does not exist was asked about."""


class PrintPreviewCancelled(RuntimeError):
    """The work noticed it was no longer wanted."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def end_process_tree(process: "subprocess.Popen[bytes]") -> None:
    """Stop a child and what it started. The frozen helper is a PyInstaller
    onefile: its bootloader runs the real program as a child of its own, and
    ending the bootloader alone leaves that child running with the run folder
    open (CLAUDE.md gotcha 13 is the same fact about the engine)."""
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        else:
            process.terminate()
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        process.wait(timeout=5)
    except (OSError, subprocess.SubprocessError):
        try:
            process.kill()
        except OSError:
            pass


class PrintPreviewJob:
    def __init__(self, summary: dict[str, Any]) -> None:
        self.id = f"ppj-{uuid.uuid4().hex[:12]}"
        self.state = "queued"
        self.stage = "Queued"
        # What the dialog shows beside the pages: the book, the options used,
        # what could not be drawn. Fixed when the job is made.
        self.summary = dict(summary)
        self.result: dict[str, Any] = {}
        self.error: Optional[str] = None
        self.created_at = _now()
        self.finished_at: Optional[str] = None
        self.started_monotonic = time.monotonic()
        self.cancel_event = threading.Event()
        self.process: Optional["subprocess.Popen[bytes]"] = None
        self.lock = threading.RLock()

    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def say(self, stage: str) -> None:
        with self.lock:
            if self.state not in TERMINAL_STATES:
                self.stage = stage

    def attach(self, process: "subprocess.Popen[bytes]") -> None:
        """The work hands over its child so a cancel can end it. A cancel that
        arrived before the child existed ends it here."""
        with self.lock:
            self.process = process
            wanted = not self.cancel_event.is_set()
        if not wanted:
            end_process_tree(process)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "jobId": self.id, "state": self.state, "stage": self.stage,
                **self.summary, **self.result,
                "error": self.error,
                "elapsedSeconds": round(time.monotonic() - self.started_monotonic, 1),
                "createdAt": self.created_at, "finishedAt": self.finished_at,
            }


Work = Callable[[PrintPreviewJob], dict[str, Any]]


class PrintPreviewJobManager:
    """The preview in hand, and the last finished one for `status` and `page`."""

    def __init__(self) -> None:
        self._jobs: dict[str, PrintPreviewJob] = {}
        self._latest_id: Optional[str] = None
        self._lock = threading.RLock()

    def start(self, summary: dict[str, Any], work: Work, *, before: Optional[Callable[[], None]] = None) -> dict[str, Any]:
        """Replace whatever preview is in hand with this one. `before` runs
        after the old one's process has ended and before the new thread starts:
        the service clears the run folder there, when nothing is writing it."""
        with self._lock:
            previous = self._jobs.get(self._latest_id or "")
        if previous is not None:
            self._stop(previous, "Replaced by a newer preview")
        if before is not None:
            before()
        job = PrintPreviewJob(summary)
        with self._lock:
            # Only the newest preview is kept: its pages are the only ones on disk.
            self._jobs = {job.id: job}
            self._latest_id = job.id
        threading.Thread(
            target=self._run, args=(job, work), name=f"bridge-print-preview-{job.id[-8:]}", daemon=True,
        ).start()
        return job.snapshot()

    def job(self, job_id: str = "") -> PrintPreviewJob:
        with self._lock:
            job = self._jobs.get(job_id or self._latest_id or "")
        if job is None:
            raise PrintPreviewJobError(
                "That print preview is no longer available. Refresh the preview." if job_id
                else "No print preview has been made yet."
            )
        return job

    def status(self, job_id: str = "") -> dict[str, Any]:
        return self.job(job_id).snapshot()

    def cancel(self, job_id: str = "") -> dict[str, Any]:
        job = self.job(job_id)
        self._stop(job, "Cancelled")
        return job.snapshot()

    def active(self) -> bool:
        with self._lock:
            job = self._jobs.get(self._latest_id or "")
        return job is not None and job.state not in TERMINAL_STATES

    def _stop(self, job: PrintPreviewJob, stage: str) -> None:
        with job.lock:
            if job.state in TERMINAL_STATES:
                return
            job.cancel_event.set()
            job.state = "cancelled"
            job.stage = stage
            job.finished_at = _now()
            process = job.process
        if process is not None:
            end_process_tree(process)

    def _run(self, job: PrintPreviewJob, work: Work) -> None:
        with job.lock:
            if job.state in TERMINAL_STATES:
                return
            job.state = "running"
            job.stage = "Setting the pages"
        try:
            result = work(job)
        except PrintPreviewCancelled:
            return
        except Exception as exc:  # noqa: BLE001 - a failed preview is a state, not a crash
            with job.lock:
                if job.state not in TERMINAL_STATES:
                    job.state = "failed"
                    job.stage = "Failed"
                    job.error = str(exc) or type(exc).__name__
                    job.finished_at = _now()
            return
        with job.lock:
            if job.state in TERMINAL_STATES:
                return  # cancelled while the last step was finishing
            job.result = dict(result)
            job.state = "succeeded"
            job.stage = "Ready"
            job.finished_at = _now()
