"""The proofreading run's progress (#528): its percent follows the book being
read, so a run of one book does not stand at 0 until it ends, and it is never
full while a book is still being verified and written."""
from __future__ import annotations

import threading
import time

import pytest

from proofreading_jobs import ProofreadingJobManager, ProofreadingJobSpec, book_share


def _book(state: str, done: int = 0, total: int = 0) -> dict:
    return {"state": state, "chunksDone": done, "chunksTotal": total}


@pytest.mark.parametrize("book, share", [
    (_book("pending", 0, 3), 0.0),          # waiting its turn
    (_book("running", 0, 0), 0.0),          # being prepared: nothing read yet
    (_book("running", 0, 3), 0.125),        # the first of three parts is with the AI
    (_book("running", 1, 3), 0.375),
    (_book("running", 2, 3), 0.625),
    (_book("running", 3, 3), 0.75),         # every part read: verifying, then writing
    (_book("running", 0, 1), 0.25),         # a short book is one part
    (_book("running", 1, 1), 0.5),
    (_book("running", 9, 3), 0.75),         # a count past the total is the total
    (_book("done", 3, 3), 0.0),             # a finished book is a whole book, counted as one
])
def test_a_books_share_moves_with_its_parts_and_stays_below_one(book, share):
    assert book_share(book) == pytest.approx(share)


def test_a_book_of_very_many_parts_is_still_not_whole_until_it_is_recorded():
    assert book_share(_book("running", 500, 500)) < 1


def _wait(predicate, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("the run did not get there")


def test_the_runs_percent_counts_the_book_in_hand():
    """Two books. While the first is read the run is past 0; with the first
    recorded and the second verified but not yet recorded it is short of 100."""
    manager = ProofreadingJobManager()
    step = {"rut": threading.Event(), "jon": threading.Event()}
    at = {"rut": threading.Event(), "jon": threading.Event()}

    def run_book(book, cancelled, report):
        book_id = book["bookId"]
        if book_id == "rut":
            report("Reading chapter 1", 0, 1)
        else:
            report("Verifying every finding against the text", 2, 2)
        at[book_id].set()
        assert step[book_id].wait(10)
        return {"findings": 0, "bySeverity": {}, "usage": {}, "notes": []}

    spec = ProofreadingJobSpec(collection_path="/p", books=(
        {"bookId": "rut", "bookName": "Ruth", "path": "/p/rut"},
        {"bookId": "jon", "bookName": "Jonah", "path": "/p/jon"},
    ))
    started = manager.start(spec, prepare=lambda say: {}, run_book=run_book, record_run=lambda entry: None)
    job_id = started["jobId"]

    assert at["rut"].wait(10)
    # #528: both books are the run's while it has them still to read.
    assert manager.unfinished_books() == {"rut", "jon"}
    reading = manager.status(job_id)
    # One part, in hand: a quarter of the first of two books.
    assert reading["percent"] == 12 and reading["completedBooks"] == 0
    assert [(b["bookId"], b["state"], b["percent"]) for b in reading["books"]] == [
        ("rut", "running", 25), ("jon", "pending", 0)]

    step["rut"].set()
    assert at["jon"].wait(10)
    # Ruth is finished: the run does not touch it again, so it is no longer held.
    assert manager.unfinished_books() == {"jon"}
    verifying = manager.status(job_id)
    # One book finished, and two thirds of the other: not 100 until it is recorded.
    assert verifying["percent"] == 83 and verifying["completedBooks"] == 1
    assert [(b["bookId"], b["state"], b["percent"]) for b in verifying["books"]] == [
        ("rut", "done", 100), ("jon", "running", 67)]

    step["jon"].set()
    _wait(lambda: manager.status(job_id)["state"] == "succeeded")
    finished = manager.status(job_id)
    assert manager.unfinished_books() == set()
    assert finished["percent"] == 100
    assert [b["percent"] for b in finished["books"]] == [100, 100]


def test_a_book_is_not_shown_done_before_its_run_is_recorded():
    """The dashboard reads the record again when the status says one more book
    is done. A status that said so while the record was still being written
    gave it a record without the book, and nothing made it look again."""
    manager = ProofreadingJobManager()
    recording, release = threading.Event(), threading.Event()
    recorded: list[str] = []

    def record_run(entry):
        recording.set()
        assert release.wait(10)
        recorded.append(entry["bookId"])

    spec = ProofreadingJobSpec(collection_path="/p", books=({"bookId": "rut", "bookName": "Ruth", "path": "/p/rut"},))
    started = manager.start(
        spec, prepare=lambda say: {},
        run_book=lambda book, cancelled, report: {"findings": 2, "bySeverity": {}, "usage": {}, "notes": []},
        record_run=record_run)
    job_id = started["jobId"]

    assert recording.wait(10)
    writing = manager.status(job_id)
    assert writing["completedBooks"] == 0 and writing["books"][0]["state"] == "running"
    # Still the run's: its record is being written.
    assert manager.unfinished_books() == {"rut"}

    release.set()
    _wait(lambda: manager.status(job_id)["state"] == "succeeded")
    done = manager.status(job_id)
    assert recorded == ["rut"]
    assert done["completedBooks"] == 1 and done["books"][0]["state"] == "done" and done["books"][0]["findings"] == 2


def test_a_book_whose_run_could_not_be_recorded_says_so():
    manager = ProofreadingJobManager()

    def record_run(entry):
        raise OSError("disk full")

    spec = ProofreadingJobSpec(collection_path="/p", books=({"bookId": "rut", "bookName": "Ruth", "path": "/p/rut"},))
    started = manager.start(
        spec, prepare=lambda say: {},
        run_book=lambda book, cancelled, report: {"findings": 0, "bySeverity": {}, "usage": {}, "notes": []},
        record_run=record_run)
    _wait(lambda: manager.status(started["jobId"])["state"] in {"succeeded", "failed"})
    book = manager.status(started["jobId"])["books"][0]
    assert book["state"] == "done" and "was not recorded: disk full" in book["error"]


def test_no_run_holds_no_book():
    assert ProofreadingJobManager().unfinished_books() == set()
