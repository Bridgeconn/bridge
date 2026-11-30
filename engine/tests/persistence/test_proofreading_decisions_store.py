"""`proofreading_decisions` (workbench v14, #528): a reviewer's Reject on a
proofreading finding is kept beside the findings, survives the book being read
again, can be taken back, stays on this computer, and arrives on a v13
database without touching what it held."""
from __future__ import annotations

import json
import sqlite3

import pytest

from tc_ai_bridge import workbench_repository as wr
from tc_ai_bridge.hub_sync import NOT_SYNCED_TABLES, SYNCED_TABLES
from tc_ai_bridge.tc_project import (
    ProjectError, TranslationCoreProject, _workbench_db_path, peek_proofreading_results,
    peek_rejected_proofreading_findings,
)
from tests.support.proofreading import RUTH, write_book


def _row(chapter: str, verse: str, original: str) -> dict[str, str]:
    return {"id": f"{chapter}-{verse}-{original}", "book": "RUT", "chapter": chapter, "verse": verse,
            "issueType": "Possible typo", "severity": "Low", "original": original, "suggested": f"{original}!"}


def test_a_rejection_is_kept_and_can_be_taken_back(tmp_path):
    project = TranslationCoreProject(write_book(tmp_path / "rut", "rut", RUTH))
    assert project.workbench.schema_version() == 14
    assert project.rejected_proofreading_findings() == []

    kept = project.set_proofreading_decision("1-1-a", "rejected", finding=_row("1", "1", "a"))
    assert kept["decision"] == "rejected" and kept["findingId"] == "1-1-a"
    # What the finding said is kept with the decision: the row itself may go.
    assert kept["finding"] == {"chapter": "1", "verse": "1", "issueType": "Possible typo", "severity": "Low",
                               "original": "a", "suggested": "a!"}
    project.set_proofreading_decision("2-1-b", "rejected", finding=_row("2", "1", "b"))
    assert project.rejected_proofreading_findings() == ["1-1-a", "2-1-b"]

    project.set_proofreading_decision("1-1-a", "restored")
    assert project.rejected_proofreading_findings() == ["2-1-b"]

    conn = sqlite3.connect(_workbench_db_path(project.path))
    try:
        stored = conn.execute(
            "SELECT finding_id, decision, revision FROM proofreading_decisions ORDER BY finding_id").fetchall()
        # One row a finding, the later decision a new revision of it, never a deleted row.
        assert stored == [("1-1-a", "restored", 2), ("2-1-b", "rejected", 1)]
        # Every decision is in the append-only change log.
        logged = conn.execute("SELECT COUNT(*) FROM change_log WHERE table_name = 'proofreading_decisions'").fetchone()[0]
        assert logged == 3
    finally:
        conn.close()


def test_only_the_two_decisions_and_a_named_finding_are_taken(tmp_path):
    project = TranslationCoreProject(write_book(tmp_path / "rut", "rut", RUTH))
    with pytest.raises(ProjectError):
        project.set_proofreading_decision("1-1-a", "accepted")
    with pytest.raises(ProjectError):
        project.set_proofreading_decision("  ", "rejected")
    assert project.rejected_proofreading_findings() == []


def test_a_new_run_rewrites_the_findings_and_leaves_the_decisions(tmp_path):
    project = TranslationCoreProject(write_book(tmp_path / "rut", "rut", RUTH))
    project.save_proofreading_results({"1": [_row("1", "1", "a"), _row("1", "2", "b")]})
    project.set_proofreading_decision("1-1-a", "rejected", finding=_row("1", "1", "a"))
    # The book is read again: the same finding comes back under the same id,
    # another is gone. The rejection is still there for the one that came back.
    project.save_proofreading_results({"1": [_row("1", "1", "a")]})
    assert [r["id"] for r in project.load_proofreading_results()] == ["1-1-a"]
    assert project.rejected_proofreading_findings() == ["1-1-a"]


def test_a_sibling_books_rejections_are_read_without_opening_it(tmp_path):
    root = write_book(tmp_path / "rut", "rut", RUTH)
    assert peek_rejected_proofreading_findings(root) == []  # no workbench yet: nothing is created
    assert not _workbench_db_path(root).exists()
    TranslationCoreProject(root).set_proofreading_decision("1-1-a", "rejected")
    assert peek_rejected_proofreading_findings(root) == ["1-1-a"]


def test_decisions_stay_on_this_computer():
    assert "proofreading_decisions" in NOT_SYNCED_TABLES
    assert "proofreading_decisions" not in SYNCED_TABLES


def _build_at(path, version, monkeypatch):
    """A database built by a ladder that stops at `version`, the way an older
    build would have left it."""
    with monkeypatch.context() as m:
        m.setattr(wr, "WORKBENCH_SCHEMA_VERSION", version)
        m.setattr(wr, "_MIGRATIONS", tuple(item for item in wr._MIGRATIONS if item[0] <= version))
        return wr.WorkbenchRepository(path)


def test_a_v13_database_gains_the_table_and_keeps_what_it_held(tmp_path, monkeypatch):
    """0.27.0 left real projects at v13. Opening one with this build must add
    the decisions table and change nothing else: the findings a reviewer has
    are still there, row for row."""
    path = tmp_path / "bridge-workbench.sqlite3"
    old = _build_at(path, 13, monkeypatch)
    assert old.schema_version() == 13
    old._write(
        "proofreading_results", "r1", project_id="proj-1", book_id="tit",
        payload={"schemaVersion": 1, "chapter": "1", "basis": "ai", "rows": [_row("1", "1", "a")]},
        actor_id="human", device_id="dev-1", expected_revision=None,
        extra_columns={"chapter": "1", "basis": "ai"},
    )
    old._write(
        "issue_resolutions", "d1", project_id="proj-1", book_id="tit", payload={"status": "open"},
        actor_id="human", device_id="dev-1", expected_revision=None,
    )
    conn = sqlite3.connect(path)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "proofreading_decisions" not in tables
        before = {
            table: conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in ("proofreading_results", "issue_resolutions", "change_log")
        }
    finally:
        conn.close()

    repo = wr.WorkbenchRepository(path)
    assert repo.schema_version() == wr.WORKBENCH_SCHEMA_VERSION == 14
    conn = sqlite3.connect(path)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "proofreading_decisions" in tables
        assert conn.execute("SELECT COUNT(*) FROM proofreading_decisions").fetchone()[0] == 0
        # Additive only: no v13 row was rewritten or dropped.
        for table, rows in before.items():
            assert conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall() == rows
    finally:
        conn.close()
    assert json.loads(repo.get("proofreading_results", "r1")["payload_json"])["rows"][0]["original"] == "a"

    # The new table is an ordinary mutable one, writable through the generic path.
    repo._write(
        "proofreading_decisions", "pd1", project_id="proj-1", book_id="tit", payload={"decision": "rejected"},
        actor_id="human", device_id="dev-1", expected_revision=None,
        extra_columns={"finding_id": "f1", "decision": "rejected"},
    )
    assert repo.get("proofreading_decisions", "pd1")["decision"] == "rejected"


def test_a_database_newer_than_this_build_is_not_opened(tmp_path, monkeypatch):
    """The other half of the upgrade: a project opened by this build is v14,
    and a v13 build (0.27.0) refuses it rather than misreading it."""
    path = tmp_path / "bridge-workbench.sqlite3"
    wr.WorkbenchRepository(path)
    with pytest.raises(Exception, match="newer than supported"):
        _build_at(path, 13, monkeypatch)


def test_the_findings_of_a_book_are_still_peeked_as_before(tmp_path):
    root = write_book(tmp_path / "rut", "rut", RUTH)
    TranslationCoreProject(root).save_proofreading_results({"1": [_row("1", "1", "a")]})
    assert [r["original"] for r in peek_proofreading_results(root)] == ["a"]
