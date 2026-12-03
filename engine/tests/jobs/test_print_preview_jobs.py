"""The print preview's job manager (#532): one preview in hand, the newest
one wins, and a preview that is no longer wanted leaves no result."""
from __future__ import annotations

import threading
import time

import pytest

from print_preview_jobs import (
    PrintPreviewCancelled, PrintPreviewJobError, PrintPreviewJobManager, TERMINAL_STATES,
)
from tests.support.waits import job_timeout


def _wait(manager: PrintPreviewJobManager, job_id: str) -> dict:
    deadline = time.monotonic() + job_timeout(10)
    while time.monotonic() < deadline:
        snapshot = manager.status(job_id)
        if snapshot["state"] in TERMINAL_STATES:
            return snapshot
        time.sleep(0.01)
    raise AssertionError("the preview job did not finish")


def test_a_preview_carries_its_summary_and_then_its_result():
    manager = PrintPreviewJobManager()
    started = manager.start({"bookId": "PHP", "pages": 0}, lambda job: {"pages": 6, "pageWidth": 595.0})
    assert started["bookId"] == "PHP" and started["state"] in {"queued", "running", "succeeded"}
    done = _wait(manager, started["jobId"])
    assert (done["state"], done["stage"], done["pages"], done["pageWidth"]) == ("succeeded", "Ready", 6, 595.0)
    assert done["error"] is None and done["finishedAt"]
    assert manager.active() is False


def test_a_failure_is_a_state_with_its_reason():
    manager = PrintPreviewJobManager()

    def work(job):
        raise RuntimeError("The pages could not be set: unknown variable")

    done = _wait(manager, manager.start({}, work)["jobId"])
    assert done["state"] == "failed" and done["error"] == "The pages could not be set: unknown variable"


def test_a_new_preview_replaces_the_one_in_hand():
    manager = PrintPreviewJobManager()
    release = threading.Event()
    seen: list[bool] = []

    def slow(job):
        release.wait(job_timeout(10))
        seen.append(job.cancelled())
        if job.cancelled():
            raise PrintPreviewCancelled()
        return {"pages": 1}

    order: list[str] = []
    first = manager.start({"n": 1}, slow)
    assert manager.active() is True
    second = manager.start({"n": 2}, lambda job: {"pages": 2}, before=lambda: order.append("prepared"))
    release.set()
    assert _wait(manager, second["jobId"])["pages"] == 2
    # The first one is gone: only the newest preview's pages are on disk.
    with pytest.raises(PrintPreviewJobError, match="no longer available"):
        manager.status(first["jobId"])
    assert order == ["prepared"]
    deadline = time.monotonic() + job_timeout(5)
    while not seen and time.monotonic() < deadline:
        time.sleep(0.01)
    assert seen == [True]


def test_cancel_leaves_no_result_even_if_the_work_finishes_afterwards():
    manager = PrintPreviewJobManager()
    entered, release = threading.Event(), threading.Event()

    def work(job):
        entered.set()
        release.wait(job_timeout(10))
        return {"pages": 9}

    started = manager.start({"pages": 0}, work)
    assert entered.wait(job_timeout(5))
    cancelled = manager.cancel(started["jobId"])
    assert (cancelled["state"], cancelled["stage"]) == ("cancelled", "Cancelled")
    release.set()
    time.sleep(0.1)
    assert manager.status(started["jobId"])["state"] == "cancelled"
    assert manager.status(started["jobId"])["pages"] == 0


def test_asking_before_any_preview_says_so():
    with pytest.raises(PrintPreviewJobError, match="No print preview has been made yet"):
        PrintPreviewJobManager().status()
