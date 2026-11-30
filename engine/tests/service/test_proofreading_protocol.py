"""`proofreading.*` end to end (#505): a two-book collection read by a scripted
provider through the real toolkit tools, then what is kept, what a second run
skips, and what stops a run."""
from __future__ import annotations

import csv
import json
import threading
import time

import pytest

from bridge_service import BridgeEngine
from tc_ai_bridge.language_qa_jobs import LanguageQaManager
from tc_ai_bridge.secret_store import AppSettings
from tc_ai_bridge.tc_project import TranslationCoreProject
from tests.support.projects import call
from tests.support.proofreading import (
    JONAH, RUTH, keep_all, link_books, reference_folder, row, scripted_transport, wait_for_proofreading, write_book,
)


@pytest.fixture
def collection(tmp_path):
    # Linked out of canonical order, to show the run does not follow the link's order.
    books = {"jon": write_book(tmp_path / "jon", "jon", JONAH), "rut": write_book(tmp_path / "rut", "rut", RUTH)}
    link_books(books)
    return books


def _reader(name, instructions, text):
    if name == "proofreading_verdicts":
        return keep_all(text)
    if "BOOK: RUT" in text:
        return {"rows": [row("1", "1", "பஞ்சம் உண்டானது", issue_type="Source comparison", severity="High"),
                         row("2", "2", "these words are nowhere"),
                         row("Intro", "", "சிறிய அறிமுகத்தோடு", issue_type="Style")],
                "rejected": [{"lead": "double spaces", "why": "left for the automatic row"}]}
    return {"rows": [row("1", "2", "நினிவேக்குப் போ", severity="Medium")], "rejected": []}


def _engine(tmp_path, path, reader=_reader, sent=None, api_key="sk-test"):
    engine = BridgeEngine(settings=AppSettings(path=tmp_path / "settings.json"))
    engine._language_qa = LanguageQaManager(debounce=0, yield_seconds=0)
    engine._ai_transport = scripted_transport(reader, sent)
    engine.settings.set_api_key(api_key, persist=False)
    assert call(engine, "project.open", {"path": str(path)})["success"]
    return engine


def _with_reference(engine, tmp_path):
    chosen = call(engine, "proofreading.setReference", {"folder": str(reference_folder(tmp_path / "esv"))})
    assert chosen["success"], chosen
    return chosen["result"]


def _run(engine, **params):
    started = call(engine, "proofreading.start", params)
    assert started["success"], started
    return wait_for_proofreading(engine, started["result"]["jobId"])


def test_preflight_says_what_a_run_needs_before_anything_is_sent(tmp_path, collection):
    sent: list = []
    engine = _engine(tmp_path, collection["rut"], sent=sent)
    before = call(engine, "proofreading.preflight")["result"]
    assert before["aiReady"] is True and before["planUsage"] is False and before["running"] is False
    assert before["reference"]["origin"] == "none" and before["reference"]["error"]
    assert before["language"] == {"code": "ta", "label": "Tamil"} and before["profile"]["code"] == "generic"
    # Canonical order, whatever order the collection lists them in.
    assert [b["bookId"] for b in before["books"]] == ["rut", "jon"]
    assert all(b["supported"] and b["previous"] is None and b["estimate"]["requests"] >= 2 for b in before["books"])
    # No reference yet: starting is refused, and says what is missing.
    refused = call(engine, "proofreading.start")
    assert refused["success"] is False and "Choose a reference Bible" in refused["error"]["message"]

    chosen = _with_reference(engine, tmp_path)
    assert (chosen["origin"], chosen["kind"], chosen["files"], chosen["error"]) == ("proofreading", "usfm", "2", "")
    assert call(engine, "proofreading.preflight")["result"]["reference"]["label"] == "esv"
    # Its own choice: the project's Language QA reference Bible is not touched.
    assert engine.settings.reference_bibles == {}
    missing = call(engine, "proofreading.setReference", {"folder": str(tmp_path / "nowhere")})
    assert missing["success"] is False
    assert sent == []  # nothing in this test reached the provider


def test_a_run_reads_the_chosen_books_and_keeps_what_the_toolkit_placed(tmp_path, collection):
    sent: list = []
    engine = _engine(tmp_path, collection["rut"], sent=sent)
    _with_reference(engine, tmp_path)
    done = _run(engine)
    assert done["state"] == "succeeded", done
    assert [(b["bookId"], b["state"]) for b in done["books"]] == [("rut", "done"), ("jon", "done")]
    rut, jon = done["books"]
    # Two of the reader's three Ruth rows could be placed, plus the toolkit's own double-space row.
    assert (rut["findings"], rut["bySeverity"]) == (3, {"High": 1, "Medium": 0, "Low": 2})
    assert (jon["findings"], jon["bySeverity"]) == (1, {"High": 0, "Medium": 1, "Low": 0})
    assert done["findings"] == 4 and done["usage"]["calls"] == 2 and done["usage"]["totalTokens"] == 2200
    assert [s["name"] for s in sent] == ["proofreading_rows", "proofreading_rows"]
    assert "## 5. Row rules" in sent[0]["instructions"]

    # Each book's rows are in its own workbench; the other book's are read without opening it.
    ruth_rows = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]
    assert [(r["chapter"], r["verse"], r["issueType"]) for r in ruth_rows["rows"]] == [
        ("Intro", "", "Style"), ("1", "1", "Source comparison"), ("1", "2", "Punctuation")]
    assert ruth_rows["files"]["workbook"].endswith("RUT_QA_Report.xlsx")
    jonah_rows = call(engine, "proofreading.rows", {"bookId": "jon"})["result"]["rows"]
    assert [r["original"] for r in jonah_rows] == ["நினிவேக்குப் போ"] and len(jonah_rows[0]["id"]) == 20

    report = call(engine, "proofreading.report")["result"]
    assert (report["booksRead"], report["totalBooks"], report["findings"]) == (2, 2, 4)
    assert report["bySeverity"] == {"High": 1, "Medium": 1, "Low": 2}
    assert report["byIssueType"] == {"Possible typo": 1, "Punctuation": 1, "Source comparison": 1, "Style": 1}
    assert report["books"][0]["unplaced"] == 1 and report["books"][0]["reference"] == "esv"
    assert report["files"]["runReport"].endswith("QA_Run_Report.xlsx") and "paratextNotes" in report["files"]

    out = tmp_path / "findings.csv"
    exported = call(engine, "proofreading.export", {"outputPath": str(out), "format": "csv"})["result"]
    assert exported["rows"] == 4
    with out.open(encoding="utf-8-sig", newline="") as handle:
        table = list(csv.reader(handle))
    assert table[0][:4] == ["Book", "Chapter", "Verse", "Issue type"] and [line[0] for line in table[1:]] == [
        "RUT", "RUT", "RUT", "JON"]
    only = call(engine, "proofreading.export", {"outputPath": str(out), "format": "tsv", "books": ["jon"]})
    assert only["result"]["rows"] == 1

    # No Scripture, and nothing but the proofreading table, was written to the book.
    assert json.loads((collection["rut"] / "rut" / "1.json").read_text(encoding="utf-8")) == RUTH["1"]
    assert TranslationCoreProject(collection["jon"]).load_proofreading_results()[0]["severity"] == "Medium"
    # The run is the collection's: it is recorded on every book.
    for root in collection.values():
        recorded = json.loads((root / ".bridge" / "collection.json").read_text(encoding="utf-8"))["proofreadRuns"]
        assert sorted(r["bookId"] for r in recorded) == ["jon", "rut"]


def test_a_single_book_is_proofread_alone_and_stays_a_single_book(tmp_path):
    # 2026-11-26: the dashboard offers the Proofreading bar on a project of one book.
    root = write_book(tmp_path / "rut", "rut", RUTH)
    engine = _engine(tmp_path, root)
    assert [b["bookId"] for b in call(engine, "proofreading.preflight")["result"]["books"]] == ["rut"]
    _with_reference(engine, tmp_path)
    done = _run(engine)
    assert (done["state"], done["totalBooks"]) == ("succeeded", 1), done
    assert [(b["bookId"], b["state"], b["findings"]) for b in done["books"]] == [("rut", "done", 3)]
    assert call(engine, "proofreading.report")["result"]["booksRead"] == 1
    assert [b["state"] for b in _run(engine)["books"]] == ["skipped"]
    # The run is recorded where a collection's is, and that record does not
    # turn the book into a collection.
    recorded = json.loads((root / ".bridge" / "collection.json").read_text(encoding="utf-8"))
    assert [r["bookId"] for r in recorded["proofreadRuns"]] == ["rut"] and "projects" not in recorded
    again = _engine(tmp_path, root)
    assert not call(again, "project.open", {"path": str(root)})["result"].get("importedProjects")
    idle = call(again, "proofreading.status", {})["result"]
    assert [(b["bookId"], b["state"]) for b in idle["books"]] == [("rut", "done")]


def test_a_second_run_skips_what_is_unchanged_and_rereads_what_is_not(tmp_path, collection):
    sent: list = []
    engine = _engine(tmp_path, collection["rut"], sent=sent)
    _with_reference(engine, tmp_path)
    assert _run(engine)["state"] == "succeeded"

    # A new engine, opened on the other book: the bar shows the recorded run.
    sent.clear()
    engine = _engine(tmp_path, collection["jon"], sent=sent)
    idle = call(engine, "proofreading.status")["result"]
    assert idle["state"] == "idle" and [(b["bookId"], b["state"], b["findings"]) for b in idle["books"]] == [
        ("rut", "done", 3), ("jon", "done", 1)]
    previous = {b["bookId"]: b["previous"] for b in call(engine, "proofreading.preflight")["result"]["books"]}
    assert previous["rut"]["findings"] == 3 and previous["jon"]["reference"] == "esv"

    again = _run(engine)
    assert [(b["bookId"], b["state"], b["findings"]) for b in again["books"]] == [
        ("rut", "skipped", 3), ("jon", "skipped", 1)]
    assert sent == [] and again["usage"]["calls"] == 0

    # Ruth's text changes: only Ruth is read again.
    chapter = collection["rut"] / "rut" / "2.json"
    chapter.write_text(json.dumps({**RUTH["2"], "2": RUTH["2"]["2"] + " மேலும்."}, ensure_ascii=False),
                       encoding="utf-8")
    engine = _engine(tmp_path, collection["rut"], sent=sent)
    changed = _run(engine)
    assert [(b["bookId"], b["state"]) for b in changed["books"]] == [("rut", "done"), ("jon", "skipped")]
    assert [s["name"] for s in sent] == ["proofreading_rows"] and "மேலும்." in sent[0]["input"]

    # Asked to read one unchanged book again, the reader is asked again.
    sent.clear()
    forced = _run(engine, books=["jon"], force=True)
    assert [(b["bookId"], b["state"]) for b in forced["books"]] == [("jon", "done")]
    assert [s["name"] for s in sent] == ["proofreading_rows"]


def test_a_reached_plan_limit_stops_the_run_and_keeps_the_finished_book(tmp_path, collection):
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    state = {"reason": ""}
    engine._ai_halt_reason = lambda: state["reason"]

    def reader(name, instructions, text):
        if "BOOK: RUT" in text:
            state["reason"] = "Your ChatGPT plan limit has been reached."  # true from now on
        return _reader(name, instructions, text)

    engine._ai_transport = scripted_transport(reader)
    stopped = _run(engine)
    assert stopped["state"] == "failed" and stopped["halted"] is True
    assert stopped["error"] == "Your ChatGPT plan limit has been reached."
    assert [(b["bookId"], b["state"]) for b in stopped["books"]] == [("rut", "done"), ("jon", "pending")]
    recorded = json.loads((collection["rut"] / ".bridge" / "collection.json").read_text(encoding="utf-8"))
    assert [r["bookId"] for r in recorded["proofreadRuns"]] == ["rut"]
    # Later, with the limit gone, the run picks up at Jonah.
    state["reason"] = ""
    engine._ai_transport = scripted_transport(_reader)
    resumed = _run(engine)
    assert [(b["bookId"], b["state"]) for b in resumed["books"]] == [("rut", "skipped"), ("jon", "done")]


def test_a_cancel_records_nothing_for_the_book_in_flight(tmp_path, collection):
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)

    def reader(name, instructions, text):
        assert call(engine, "proofreading.cancel")["success"]
        return _reader(name, instructions, text)

    engine._ai_transport = scripted_transport(reader)
    cancelled = _run(engine)
    assert cancelled["state"] == "cancelled"
    assert [(b["bookId"], b["state"]) for b in cancelled["books"]] == [("rut", "pending"), ("jon", "pending")]
    assert "proofreadRuns" not in json.loads(
        (collection["rut"] / ".bridge" / "collection.json").read_text(encoding="utf-8"))
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"] == []


def test_a_book_the_reader_fails_on_does_not_stop_the_others(tmp_path, collection):
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)

    def reader(name, instructions, text):
        if "BOOK: RUT" in text:
            return {"rows": "not a list"}  # an answer the client refuses
        return _reader(name, instructions, text)

    def transport(url, headers, body, timeout):
        request = json.loads(body.decode("utf-8"))
        if "BOOK: RUT" in str(request["input"]):
            return 400, json.dumps({"error": {"code": "bad_request", "message": "The request was refused."}}).encode()
        return scripted_transport(_reader)(url, headers, body, timeout)

    engine._ai_transport = transport
    finished = _run(engine)
    assert finished["state"] == "failed" and finished["halted"] is False
    assert [(b["bookId"], b["state"]) for b in finished["books"]] == [("rut", "failed"), ("jon", "done")]
    assert "refused" in finished["books"][0]["error"] and finished["error"] == "1 book(s) could not be read."


def test_proofreading_collection_qa_and_a_check_never_run_at_once(tmp_path, collection):
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    engine._collection_jobs.active = lambda: True
    busy = call(engine, "proofreading.start")
    assert busy["success"] is False and busy["error"]["code"] == "job_conflict"
    assert call(engine, "proofreading.preflight")["result"]["checkRunning"] is True
    engine._collection_jobs.active = lambda: False
    engine._proofreading.jobs.active = lambda: True
    for method, params in (("checks.start", {"scope": "chapter", "chapters": ["1"]}),
                           ("collection.runChecks", {"checks": ["languageQa"]})):
        refused = call(engine, method, params)
        assert refused["success"] is False and "proofreading run is in progress" in refused["error"]["message"]


def test_without_an_ai_provider_nothing_starts(tmp_path, collection):
    sent: list = []
    engine = _engine(tmp_path, collection["rut"], sent=sent, api_key="")
    _with_reference(engine, tmp_path)
    assert call(engine, "proofreading.preflight")["result"]["aiReady"] is False
    refused = call(engine, "proofreading.start")
    assert refused["success"] is False and "API key" in refused["error"]["message"]
    assert sent == [] and call(engine, "proofreading.status")["result"]["state"] == "idle"


def test_a_mostly_empty_book_is_not_sent_and_the_others_are_read(tmp_path):
    """A book whose verses are mostly empty has little to proofread, and the
    toolkit's sweep fails on it. It is refused before anything is sent."""
    books = {"jon": write_book(tmp_path / "jon", "jon", {"1": {"1": "", "2": "", "3": JONAH["1"]["2"]}}),
             "rut": write_book(tmp_path / "rut", "rut", RUTH)}
    link_books(books)
    sent: list = []
    engine = _engine(tmp_path, books["rut"], sent=sent)
    _with_reference(engine, tmp_path)
    finished = _run(engine)
    assert [(b["bookId"], b["state"]) for b in finished["books"]] == [("rut", "done"), ("jon", "failed")]
    assert finished["books"][1]["error"] == "More than half of this book's verses have no text, so it was not read."
    assert all("BOOK: RUT" in s["input"] for s in sent) and sent  # nothing of Jonah reached the provider


def test_the_export_writes_a_formula_like_cell_as_text(tmp_path, collection):
    def reader(name, instructions, text):
        if "BOOK: RUT" in text:
            return {"rows": [row("1", "1", "பஞ்சம் உண்டானது", suggested="=1+1")], "rejected": []}
        return {"rows": [], "rejected": []}

    engine = _engine(tmp_path, collection["rut"], reader=reader)
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["rut"])["state"] == "succeeded"
    # In the app the finding is shown as the reader gave it.
    stored = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"]
    assert "=1+1" in [r["suggested"] for r in stored]
    out = tmp_path / "findings.csv"
    assert call(engine, "proofreading.export", {"outputPath": str(out), "format": "csv"})["success"]
    with out.open(encoding="utf-8-sig", newline="") as handle:
        cells = [cell for line in csv.reader(handle) for cell in line]
    assert "'=1+1" in cells and "=1+1" not in cells


def test_a_book_that_lost_a_chapter_is_read_again_and_loses_that_chapters_findings(tmp_path, collection):
    """The staged text of such a book can be word for word what it was: the
    export keeps the source's words for a chapter the book no longer has. So
    the unchanged-book skip is also asked which chapters the last run read."""
    def reader(name, instructions, text):
        if "BOOK: RUT" in text:
            return {"rows": [row("1", "1", "பஞ்சம் உண்டானது"), row("2", "1", "நகோமிக்கு")], "rejected": []}
        return {"rows": [], "rejected": []}

    sent: list = []
    engine = _engine(tmp_path, collection["rut"], reader=reader, sent=sent)
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["rut"])["state"] == "succeeded"
    first = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"]
    assert "2" in {r["chapter"] for r in first}
    recorded = json.loads((collection["rut"] / ".bridge" / "collection.json").read_text(encoding="utf-8"))
    assert recorded["proofreadRuns"][0]["chapters"] == ["1", "2"]

    # Unchanged: skipped, as before.
    sent.clear()
    assert [b["state"] for b in _run(engine, books=["rut"])["books"]] == ["skipped"]
    assert sent == []

    # Chapter 2 goes; the book's source file, and so its staged text, is as it was.
    (collection["rut"] / "rut" / "2.json").unlink()
    (collection["rut"] / ".apps" / "translationCore" / "alignmentData" / "rut" / "2.json").unlink()
    engine = _engine(tmp_path, collection["rut"], reader=reader, sent=sent)
    again = _run(engine, books=["rut"])
    assert [b["state"] for b in again["books"]] == ["done"] and [s["name"] for s in sent] == ["proofreading_rows"]
    assert "== TRANSLATION, chapter 1 " in sent[0]["input"]
    rows = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"]
    assert "பஞ்சம் உண்டானது" in [r["original"] for r in rows]
    assert "நகோமிக்கு" not in [r["original"] for r in rows]  # the reader's row for the chapter that is gone


def test_a_run_recorded_before_chapters_were_kept_is_still_skipped_by_its_hash(tmp_path, collection):
    sent: list = []
    engine = _engine(tmp_path, collection["rut"], sent=sent)
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["rut"])["state"] == "succeeded"
    # As the first build recorded it: no list of chapters.
    for root in collection.values():
        path = root / ".bridge" / "collection.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for run in data["proofreadRuns"]:
            run.pop("chapters")
        path.write_text(json.dumps(data), encoding="utf-8")
    sent.clear()
    engine = _engine(tmp_path, collection["rut"], sent=sent)
    assert [b["state"] for b in _run(engine, books=["rut"])["books"]] == ["skipped"]
    assert sent == []


def test_a_reviewer_rejects_a_finding_and_takes_it_back(tmp_path, collection):
    """#528: Reject sets one finding of the open book aside and Restore brings
    it back. The finding stays a row in the report, marked; nothing is written
    to Scripture, and reading the book again does not undo the decision."""
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["rut"])["state"] == "succeeded"
    before = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]
    assert before["rejected"] == []
    target = before["rows"][0]
    text_before = {chapter: dict(TranslationCoreProject(collection["rut"]).target_chapter(chapter))
                   for chapter in TranslationCoreProject(collection["rut"]).chapters()}

    decided = call(engine, "proofreading.decide", {"findingId": target["id"], "decision": "rejected"})
    assert decided["success"], decided
    assert decided["result"] == {"bookId": "rut", "findingId": target["id"], "decision": "rejected",
                                 "rejected": [target["id"]]}
    after = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]
    assert after["rejected"] == [target["id"]]
    assert after["rows"] == before["rows"]  # still a row in the report, as it was

    # A file that leaves the app says which findings were set aside.
    out = tmp_path / "findings.csv"
    assert call(engine, "proofreading.export", {"outputPath": str(out), "format": "csv"})["success"]
    with out.open(encoding="utf-8-sig", newline="") as handle:
        lines = list(csv.DictReader(handle))
    assert [line["Rejected"] for line in lines] == ["Yes"] + [""] * (len(lines) - 1)

    # The book is read again, every chapter rewritten: the rejection holds,
    # because the same finding on the same words has the same id.
    assert _run(engine, books=["rut"], force=True)["state"] == "succeeded"
    again = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]
    assert target["id"] in [row["id"] for row in again["rows"]]
    assert again["rejected"] == [target["id"]]

    restored = call(engine, "proofreading.decide", {"findingId": target["id"], "decision": "restored"})
    assert restored["success"] and restored["result"]["rejected"] == []
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rejected"] == []

    # No decision reached Scripture.
    project = TranslationCoreProject(collection["rut"])
    assert {chapter: dict(project.target_chapter(chapter)) for chapter in project.chapters()} == text_before


def test_a_decision_needs_a_finding_of_the_open_book_and_one_of_the_two_words(tmp_path, collection):
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["rut"])["state"] == "succeeded"
    target = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"][0]

    unknown = call(engine, "proofreading.decide", {"findingId": "no-such-finding", "decision": "rejected"})
    assert not unknown["success"] and "not in this book's proofreading report" in unknown["error"]["message"]
    for bad in ({"findingId": target["id"], "decision": "accepted"}, {"findingId": "", "decision": "rejected"},
                {"decision": "rejected"}, {"findingId": target["id"]}):
        refused = call(engine, "proofreading.decide", bad)
        assert not refused["success"], bad
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rejected"] == []
    # A rejection of a finding that has since gone can still be taken back.
    assert call(engine, "proofreading.decide", {"findingId": "no-such-finding", "decision": "restored"})["success"]


def test_a_cancel_does_not_wait_for_the_request_in_hand(tmp_path, collection):
    """#528: one request to the reader can take minutes and cannot be stopped,
    and a cancel used to wait for it. The run now stops at once: the answer is
    no longer waited for and is dropped when it comes, and what the request
    cost is still counted, once."""
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    entered, release = threading.Event(), threading.Event()

    def reader(name, instructions, text):
        entered.set()
        assert release.wait(60), "the test never let the request finish"
        return _reader(name, instructions, text)

    engine._ai_transport = scripted_transport(reader)
    started = call(engine, "proofreading.start", {"books": ["rut"]})
    assert started["success"], started
    assert entered.wait(60), "no request was sent"

    asked = time.monotonic()
    assert call(engine, "proofreading.cancel")["success"]
    cancelled = wait_for_proofreading(engine, started["result"]["jobId"], timeout=15)
    waited = time.monotonic() - asked
    assert cancelled["state"] == "cancelled"
    assert not release.is_set(), "the run ended because the request ended, not because of the cancel"
    assert waited < 10, f"the cancel waited {waited:.1f}s for a request it cannot stop"
    # Nothing of the book in flight was kept, and nothing counted yet: the request is still out.
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"] == []
    assert int(engine.settings.get_ai_usage_totals().get("tokens", 0)) == 0

    # The request comes back after the run is over: its cost is counted, its answer is not used.
    release.set()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and int(engine.settings.get_ai_usage_totals().get("tokens", 0)) == 0:
        time.sleep(0.05)
    assert int(engine.settings.get_ai_usage_totals().get("tokens", 0)) == 1100
    time.sleep(0.5)
    assert int(engine.settings.get_ai_usage_totals().get("tokens", 0)) == 1100  # counted once
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"] == []
    # And the run can be started again straight away.
    assert _run(engine, books=["rut"])["state"] == "succeeded"


def test_a_cancelled_second_reading_keeps_the_report_the_book_had(tmp_path, collection):
    """A book that has a report is read again and the run is cancelled part
    way: the report it had is still there, row for row, with its record. A
    report is replaced only by a reading that finished."""
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["rut"])["state"] == "succeeded"
    before = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"]
    assert before
    record_before = call(engine, "proofreading.report")["result"]["books"]

    def reader(name, instructions, text):
        assert call(engine, "proofreading.cancel")["success"]
        return _reader(name, instructions, text)

    engine._ai_transport = scripted_transport(reader)
    again = _run(engine, books=["rut"], force=True)
    assert again["state"] == "cancelled"
    assert [(b["bookId"], b["state"]) for b in again["books"]] == [("rut", "pending")]
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"] == before
    assert call(engine, "proofreading.report")["result"]["books"] == record_before


def test_a_finished_book_is_open_for_work_while_the_run_reads_the_next(tmp_path, collection):
    """#528 (Joel for the team, 2026-12-01): a run holds only the books it has
    still to read. With Ruth finished and Jonah being read, Ruth can be
    edited, re-checked and decided on; an AI review, a check job and a
    second run still wait for the run. The run ends as if nothing happened."""
    engine = _engine(tmp_path, collection["rut"])
    _with_reference(engine, tmp_path)
    entered, release = threading.Event(), threading.Event()

    def reader(name, instructions, text):
        if "BOOK: JON" in text and name != "proofreading_verdicts":
            entered.set()
            assert release.wait(60), "the test never let Jonah's request finish"
        return _reader(name, instructions, text)

    engine._ai_transport = scripted_transport(reader)
    started = call(engine, "proofreading.start", {})
    assert started["success"], started
    assert entered.wait(120), "the run never reached Jonah"
    try:
        during = call(engine, "proofreading.status", {"jobId": started["result"]["jobId"]})["result"]
        assert [(b["bookId"], b["state"]) for b in during["books"]] == [("rut", "done"), ("jon", "running")]

        # Ruth's report is there, and a finding of it can be rejected and restored.
        rows = call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"]
        assert rows
        rejected = call(engine, "proofreading.decide", {"findingId": rows[0]["id"], "decision": "rejected"})
        assert rejected["success"], rejected
        assert call(engine, "proofreading.decide", {"findingId": rows[0]["id"], "decision": "restored"})["success"]

        # Ruth can be edited, and the re-check that follows a save runs.
        before = call(engine, "verse.get", {"chapter": "2", "verse": "2"})["result"]["text"]
        edited = call(engine, "verse.edit", {"chapter": "2", "verse": "2", "newText": before + " ஆமென்.",
                                           "expectedOldText": before})
        assert edited["success"], edited
        assert call(engine, "verse.runChecks", {"chapter": "2", "verse": "2", "checks": ["local"]})["success"]
        assert call(engine, "verse.get", {"chapter": "2", "verse": "2"})["result"]["text"] == before + " ஆமென்."

        # What still waits for the run, on every book.
        review = call(engine, "ai.review.start", {"scope": "verse", "chapter": "1", "verse": "1"})
        assert not review["success"] and "proofreading run is in progress" in review["error"]["message"]
        assert not call(engine, "checks.start", {"scope": "chapter", "chapters": ["1"]})["success"]
        assert not call(engine, "collection.runChecks", {})["success"]
        assert not call(engine, "proofreading.start", {"books": ["rut"]})["success"]
    finally:
        release.set()
    finished = wait_for_proofreading(engine, started["result"]["jobId"])
    assert finished["state"] == "succeeded"
    assert [(b["bookId"], b["state"]) for b in finished["books"]] == [("rut", "done"), ("jon", "done")]
    # Ruth's report is the one the run made of the text it read; the edit came after.
    assert call(engine, "proofreading.rows", {"bookId": "rut"})["result"]["rows"] == rows


def test_a_book_the_run_has_still_to_read_takes_no_decision(tmp_path, collection):
    """The other half: while the run has the open book still to read, its
    findings are about to be rewritten, and a decision on them is refused."""
    engine = _engine(tmp_path, collection["jon"])
    _with_reference(engine, tmp_path)
    assert _run(engine, books=["jon"])["state"] == "succeeded"
    target = call(engine, "proofreading.rows", {"bookId": "jon"})["result"]["rows"][0]
    entered, release = threading.Event(), threading.Event()

    def reader(name, instructions, text):
        entered.set()
        assert release.wait(60), "the test never let the request finish"
        return _reader(name, instructions, text)

    engine._ai_transport = scripted_transport(reader)
    started = call(engine, "proofreading.start", {"books": ["jon"], "force": True})
    assert started["success"], started
    assert entered.wait(120), "no request was sent"
    try:
        refused = call(engine, "proofreading.decide", {"findingId": target["id"], "decision": "rejected"})
        assert not refused["success"]
        assert "still to be read by the proofreading run" in refused["error"]["message"]
    finally:
        release.set()
    assert wait_for_proofreading(engine, started["result"]["jobId"])["state"] == "succeeded"
    assert call(engine, "proofreading.rows", {"bookId": "jon"})["result"]["rejected"] == []
    # Once the run has read it, the book takes decisions again.
    assert call(engine, "proofreading.decide", {"findingId": target["id"], "decision": "rejected"})["success"]
