"""
BridgeEngine: the single sidecar dispatcher for Bridge.

Composes two things behind ONE protocol:
  1. GreekRoomEngine       — offline QA adapters (Wildebeest, OWL, ...)
  2. tc_ai_bridge          — the existing, working business logic
                             (project reading, alignment, local QA,
                             settings/secrets, transaction journal,
                             Paratext/Logos connectors)

Per the architecture doc: this replaces `ui.py` as the thing that calls
tc_ai_bridge's modules. Nothing in tc_ai_bridge itself was rewritten —
only wrapped. See docs/ARCHITECTURE.md for the reasoning.
"""
from __future__ import annotations

import atexit
import copy
import hashlib
import json
import uuid
import os
import re
import shutil
import sys
import threading
import time
import unicodedata
import uuid
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from greek_room_engine.engine import GreekRoomEngine
from greek_room_engine.adapters.usfm_adapter import UsfmCheckerCancelled, UsfmCheckerError
from greek_room_engine.adapters.names_adapter import NamesCheckError
from greek_room_engine.models.finding import QaFinding, FindingCategory, Severity, FindingStatus, EvidenceItem
from greek_room_engine.protocol import EngineRequest, EngineResponse

from tc_ai_bridge.version import BRIDGE_VERSION as _BRIDGE_VERSION
from tc_ai_bridge.tc_project import (
    peek_review_decisions,
    TranslationCoreProject, ProjectError, peek_learned_fixes, peek_progress_totals, read_triage_records,
)
from tc_ai_bridge.project_import import (
    apply_resource_materialization,
    collection_final_stage,
    collection_projects,
    collection_qa_runs,
    ensure_bridge_original_language,
    import_checkpoint,
    add_books,
    import_source,
    inspect_add_books,
    inspect_import,
    select_import_books,
    lazy_import_pending,
    materialize_lazy_project,
    record_collection_qa_run,
)
from collection_jobs import (FINAL_STAGE_ROWS, CollectionJobConflict, CollectionJobError, CollectionJobManager,
                             CollectionJobSpec)
from proofreading_jobs import ProofreadingJobConflict, ProofreadingJobError
from proofreading_service import ProofreadingService
from print_preview_jobs import PrintPreviewJobError
from print_preview_service import PrintPreviewService
from tc_ai_bridge.housestyle import (
    LEARN_IGNORES, PREFER_USES, PROPOSE_PROJECT_BOOKS, PROPOSE_RULE_DECISIONS, PROPOSE_RULE_IGNORE_RATE,
    HouseStyleLearner, bundled_seed, name_suggestions, project_proposals,
)
from tc_ai_bridge.original_language_resources import resource_inventory
from tc_ai_bridge.lexicon_resources import lexicon_entry_for_strong, HEBREW_PREFIX_LABELS
from tc_ai_bridge.morphology_codes import decode_morph
from tc_ai_bridge.project_registry import (
    ProjectIdentityError, ProjectRegistry, canonical_path_key, source_fingerprints,
)
from tc_ai_bridge.passage_semantic_repository import (
    DATABASE_SCHEMA_VERSION,
    FoundationConflict,
    FoundationValidationError,
)
from tc_ai_bridge.passage_semantic_runtime import PassageSemanticRuntime
from tc_ai_bridge.analysis_jobs import (
    AnalysisJobConflict,
    AnalysisJobError,
    AnalysisJobManager,
    AnalysisJobNotFound,
)
from tc_ai_bridge.local_checks import run_local_qa
from tc_ai_bridge.language_qa import FINDING_SOURCE as LANGUAGE_QA_SOURCE, UNSPECIFIED_DECISION_SOURCE
from tc_ai_bridge.language_qa_jobs import LanguageQaManager, project_pack_name, project_rule_pack
from tc_ai_bridge import check_timing
from tc_ai_bridge import language_qa_checker_settings as checker_settings_rpc
from tc_ai_bridge import quotation_rules
from tc_ai_bridge.language_packs import indic_qa_adapter
from tc_ai_bridge.language_qa_learned import learned_pair
from tc_ai_bridge import language_qa_scope
from tc_ai_bridge.language_qa import text_hash as language_qa_text_hash
from tc_ai_bridge.language_qa import word_occurrences as language_qa_word_occurrences
from tc_ai_bridge.language_qa import lift_inline_usfm as language_qa_lift
from tc_ai_bridge.language_packs.reference_text import ReferenceHolder
from tc_ai_bridge.language_packs.related_words import RelatedWords
from tc_ai_bridge.language_packs.registry import packs_dir
from tc_ai_bridge.language_packs.loader import OVERRIDES_PATH, load_project_overrides, overrides_path
from tc_ai_bridge.language_packs.registry import available as available_language_packs
from tc_ai_bridge.workbench_repository import WorkbenchConflict, WorkbenchValidationError, natural_row_id
from tc_ai_bridge.alignment_engine import (
    AlignmentError, apply_proposal, make_inventory, realign, unalign_bottom,
    validate_preparation_proposal,
)
from tc_ai_bridge.aligned_usfm import (
    ALIGNMENT_NOT_SERIALIZABLE, NO_SOURCE_TOKENS_DETAIL, AlignedUsfmError, render_aligned_verse,
    render_unaligned_verse, unaligned_reason,
)
from tc_ai_bridge.alignment_reliability import (
    alignment_fingerprint, compile_link_proposal, structural_issues, target_token_fingerprint,
)
from tc_ai_bridge.ai_client import AIError, AIReviewCancelled, OpenAIResponsesClient, Transport
from tc_ai_bridge.chatgpt_plan_client import ChatGPTPlanClient
from tc_ai_bridge.chatgpt_session import SIGNED_OUT_MESSAGE, ChatGPTSession
from tc_ai_bridge.chatgpt_signin import SignInError
from tc_ai_bridge.ai_review_payload import ReviewPayloadOptions
from tc_ai_bridge.ai_review_windows import WindowReviewSession, WindowSettings
from tc_ai_bridge.correction_wording import (
    ConfiguredCorrectionSuggestionProvider,
    CorrectionWordingService,
)
from tc_ai_bridge.correction_application import CorrectionApplicationService
from tc_ai_bridge.correction_affected_analysis import CorrectionAffectedAnalysisService
from tc_ai_bridge.correction_verification import CorrectionVerificationService
from tc_ai_bridge.knowledge_base import KnowledgeBaseError
from tc_ai_bridge.paratext_connector import ParatextConnectorClient, ParatextConnectorError
from tc_ai_bridge.logos_connector import LogosConnectorClient, LogosConnectorError
from tc_ai_bridge import paratext_install
from tc_ai_bridge import paratext_link
from paratext_session import ParatextSession
from tc_ai_bridge.navigation import NavigationSyncCoordinator
from tc_ai_bridge import paratext_outbox as outbox_module
from tc_ai_bridge.paratext_outbox import OutboxError, ParatextOutbox
from tc_ai_bridge import paratext_review
from tc_ai_bridge.paratext_proposals import (
    REGION_BODY, REGION_HEADING, REGION_INTRODUCTION, REGION_STRUCTURE, thread_proposals,
)
from tc_ai_bridge.models import QAIssue, TokenRef, VerseAlignment
from tc_ai_bridge.secret_store import AppSettings
from tc_ai_bridge.workspace_repository import WorkspaceRepository, project_path_key, WorkspaceError
from tc_ai_bridge.resource_materializer import materialize_book_checks
from tc_ai_bridge.usfm import strip_usfm, whitespace_tokens
from tc_ai_bridge.usfm_verse import (
    PARAGRAPH_MARKERS, WHITESPACE_TOKEN_TRIM_CHARS, edit_markup, lift_verse, marker_balance_issues, marker_names,
)
from tc_ai_bridge.usfm_parser import (
    HEADING_MARKERS, INTRODUCTION_MARKERS, TITLE_MARKER, UsfmParseError, identify_usfm, opening_paragraphs,
    parse_usfm, read_usfm_text,
)
from tc_ai_bridge import versification as versification_tool
from tc_ai_bridge import alignment_gaps
from tc_ai_bridge import alignment_null_decisions as null_decisions_tool
from tc_ai_bridge import cross_verse_links as cross_verse_tool
from tc_ai_bridge import alignment_agreement, alignment_gap_checks, alignment_window
from tc_ai_bridge.plugins import PluginRegistry
from tc_ai_bridge import alignment_statistics as corpus_stats_tool
from tc_ai_bridge import cross_verse_proposals, cross_verse_ai_proposals
from tc_ai_bridge.reporting import LANGUAGE_QA_MEDIUM_ADVISORY, ReportService, publication_gate
from tc_ai_bridge.qa_report import (
    aggregate_qa_report,
    build_book_qa_report,
    unopened_book_report,
    write_report_rows,
)
from tc_ai_bridge.triage import (
    OVERRIDE_VERDICTS,
    run_book_triage,
)
from tc_ai_bridge.semantic_review_policy import native_tc_apply_allowed
from tc_ai_bridge.authorization import (
    Action, AuthorizationError, Role, action_for_method, authorize, effective_role, refuse_named_actor,
)
from check_jobs import (
    CheckJobConflict,
    CheckJobError,
    CheckJobManager,
    CheckJobNotFound,
    CheckJobSpec,
    CHECK_NAMES,
    FINDING_GROUPS,
    GREEK_ROOM_CHECK,
    LANGUAGE_QA_CHECK,
    LOCAL_GROUPS,
    expand_checks,
    finding_check,
    finding_dict_check,
    groups_ran,
)
from tc_ai_bridge import alignment_reset, alignment_source_split, alignment_reset_jobs
import alignment_auto_align_jobs as auto_align_jobs
from tc_ai_bridge.model_router import DEFAULT_REVIEW_MODEL, estimate_cost
from ai_review_jobs import (
    AIReviewJobConflict,
    AIReviewJobError,
    AIReviewJobManager,
    AIReviewJobNotFound,
    AIReviewJobSpec,
)
from import_jobs import (
    ImportJobConflict,
    ImportJobError,
    ImportJobManager,
    ImportJobNotFound,
)
from report_jobs import (
    ReportBook,
    ReportJobConflict,
    ReportJobError,
    ReportJobManager,
    ReportJobNotFound,
    ReportNotReady,
)
from triage_jobs import (
    TriageBook,
    TriageJobConflict,
    TriageJobError,
    TriageJobManager,
    TriageJobNotFound,
)

# Re-exported, not redefined: project_import stamps the same number into each
# imported project's manifest (#176), and a second literal here is exactly how
# 0.12.0 shipped a sidecar still reporting 0.11.0 (#170). Kept in step with
# package.json by tests/service/test_version_consistency.py.
BRIDGE_VERSION = _BRIDGE_VERSION

# tc_ai_bridge's QAIssue.severity strings -> our shared Severity enum
_SEVERITY_MAP = {
    "critical": Severity.HIGH,
    "high": Severity.HIGH,
    "medium": Severity.MEDIUM,
    "editorial": Severity.LOW,
    "info": Severity.INFO,
}


def _trace(message: str) -> None:
    """One diagnostic line on stderr.

    stdout is the JSON-lines protocol and must stay clean; stderr is relayed by
    the Rust shell (sidecar.rs) into the diagnostics panel and
    ``engine-events.log`` under the app log directory, which is where a
    tester looking for "why did that open take a minute" can find it.
    """
    print(f"[trace] {message}", file=sys.stderr, flush=True)


class _PhaseTimer:
    """Wall-clock seconds per named phase of one request, for `_trace` lines."""

    def __init__(self) -> None:
        self._start = time.perf_counter()
        self._last = self._start
        self.phases: list[tuple[str, float]] = []

    def mark(self, phase: str) -> None:
        now = time.perf_counter()
        self.phases.append((phase, now - self._last))
        self._last = now

    def summary(self) -> str:
        total = time.perf_counter() - self._start
        return f"total={total:.2f}s " + " ".join(f"{p}={s:.2f}s" for p, s in self.phases)


def _termbase_coverage(book_id: str, rules: list[dict[str, Any]], text_map: dict[str, str]) -> dict[str, Any]:
    """One book's termbase coverage for the collection report (Phase 4.4):
    approved renderings the book never uses, and rejected ones still present.
    A substring count over the verse text: Tamil attaches case endings to the
    rendering, so a whole-token match would miss inflected uses."""
    text = "\n".join(text_map.values())
    issues = []
    for rule in rules:
        approved = [r for r in rule.get("approvedRenderings") or [] if isinstance(r, str) and r]
        rejected = [r for r in rule.get("rejectedRenderings") or [] if isinstance(r, str) and r]
        never_seen = [r for r in approved if r not in text]
        still_present = [{"rendering": r, "count": text.count(r)} for r in rejected if r in text]
        if never_seen or still_present:
            issues.append({"conceptId": str(rule.get("conceptId") or ""),
                           "approvedNeverSeen": never_seen, "rejectedStillPresent": still_present})
    return {"bookId": book_id, "concepts": len(rules), "issues": issues}


def _stable_finding_id(*, chapter: str, verse: str, engine: str,
                        check_type: str, disambiguator: str = "") -> str:
    """Deterministic finding id, NOT a random uuid4.

    QaFinding previously defaulted to uuid4() ids, meaning the SAME finding
    got a DIFFERENT id every time verse.runChecks was called — so a saved
    decision (keyed by finding id) could never be matched back to the
    finding it was made on next time checks ran. This makes ids stable
    across runs as long as the underlying finding is the same (same
    chapter/verse/engine/check_type/disambiguator).
    """
    key = f"{chapter}:{verse}:{engine}:{check_type}:{disambiguator}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:20]


# Markers that start something other than a run of text inside one paragraph:
# a chapter, a verse, another paragraph, a heading, a line of the header or the
# introduction. None may be typed into a heading or an introduction line.
_BLOCK_MARKERS = (
    PARAGRAPH_MARKERS | HEADING_MARKERS | INTRODUCTION_MARKERS
    | {"c", "v", "id", "ide", "usfm", "h", "toc1", "toc2", "toc3", "toca1", "toca2", "toca3",
       "mt", "mt1", "mt2", "mt3", "mt4", "mte", "mte1", "mte2", "cl", "cd", "rem", "sts"}
)


def _one_paragraph(text: Any, what: str) -> str:
    """The text of one heading or one introduction line as it may be stored
    (#507): whitespace runs collapsed, as the import stores it, and refused
    when it holds a marker that would start a new block. Inline markers
    (`\\k`, `\\bk`, `\\ior`, a footnote) are left to the reviewer; their
    balance is reported with the save, as it is for a verse."""
    if not isinstance(text, str):
        raise ProjectError("newText must be the new text")
    cleaned = " ".join(text.split())
    if not cleaned:
        raise ProjectError(f"{what} may not be left empty.")
    for name in marker_names(cleaned):
        if name.lower() in _BLOCK_MARKERS:
            raise ProjectError(
                f"{what} is one paragraph: it cannot hold \\{name}. Nothing was written."
            )
    return cleaned


def verse_display(text: str) -> dict[str, Any]:
    """The display payload for one stored verse string (#91 Phase 2):
    `{plain, notes, removed, styles, warnings, paras}` from the fragment
    reader, all offsets in code points. Attached wherever the protocol hands
    the frontend a verse's text, so the frontend never parses USFM."""
    return lift_verse(text).to_dict()


def _first_token_span(text: str, token: str) -> Optional[tuple[int, int]]:
    """Locate `token`'s first whole-word occurrence in the raw verse string,
    as code-point offsets into that string -- the one a QaFinding's
    start_offset/end_offset is highlighted against on the frontend.

    The token came from `whitespace_tokens`, i.e. from the visible text, so
    it is looked for there with the same boundary rule and the fragment
    reader maps the span back to raw offsets (#91 Phase 1b). A token that
    sits against markup (`\\nd Lord\\nd*,`) is found this way where a scan of
    the raw string could not see it; one whose span would cross removed
    markup has no single raw span and gets None, as before."""
    lifted = lift_verse(text)
    for match in re.finditer(r"\S+", lifted.plain):
        chunk = match.group()
        stripped = chunk.strip(WHITESPACE_TOKEN_TRIM_CHARS)
        if stripped != token:
            continue
        start = match.start() + chunk.index(stripped)
        return lifted.raw_span(start, start + len(stripped))
    return None


def _categorize_qaissue(issue: QAIssue) -> FindingCategory:
    """Maps tc_ai_bridge's QAIssue codes to our shared FindingCategory,
    based on the real code/title patterns in local_checks.py — NOT a
    guess. 'translationWords'/'translationNotes' only appear baked into
    the title string (QAIssue has no separate `tool` field), so we check
    both code prefix and title text."""
    code = issue.code
    title = issue.title.lower()

    if code.startswith("ALIGN_") or code == "WA_INVALID":
        return FindingCategory.ALIGNMENT
    if code.startswith("USFM_"):
        return FindingCategory.STRUCTURE
    if code.endswith("_REPEAT_WORD"):
        return FindingCategory.REPETITION
    if code.endswith("_DOUBLE_SPACE") or code.endswith("_HIDDEN_CHAR"):
        return FindingCategory.UNICODE
    if code in ("TC_INVALIDATED", "TC_STALE_AFTER_EDIT", "TC_PENDING"):
        if "translationwords" in title:
            return FindingCategory.TRANSLATION_WORD
        if "translationnotes" in title:
            return FindingCategory.TRANSLATION_NOTE
        return FindingCategory.CONSISTENCY
    return FindingCategory.CONSISTENCY


# #273: codes whose disambiguator was the detail text, which carries a count
# (or sample words) and so changed whenever the count did. Now their group_id
# (the token, the marker), or nothing for the one-per-verse ones.
_COUNTED_DETAIL_CODES = frozenset({
    "ALIGN_DUP_TOP", "ALIGN_DUP_BOTTOM", "ALIGN_BANK_OVERLAP", "ALIGN_UNALIGNED_TOP",
    "ALIGN_UNALIGNED_BOTTOM", "ALIGN_TARGET_MISMATCH", "TC_COMMENTS", "TC_VERSE_EDITS", "USFM_BALANCE",
})
# #273: the tC states that shared TC_PENDING's id, so an Ignore on a pending
# item also hid the later stale or invalidated warning. TC_PENDING keeps the id.
_TC_STATE_CODES = frozenset({"TC_INVALIDATED", "TC_STALE_AFTER_EDIT"})


def _issue_disambiguators(issue: QAIssue) -> tuple[str, str]:
    """(the disambiguator now, the one before #273)."""
    before = issue.group_id or issue.detail
    if issue.code in _TC_STATE_CODES:
        return f"{issue.group_id}|{issue.code}", before
    if issue.code in _COUNTED_DETAIL_CODES:
        return issue.group_id, issue.detail
    return before, before


def _usfm_anchor_verse(finding: QaFinding, book_verses: list[Any]) -> Optional[str]:
    """The chapter verse key a USFM-checker finding is shown on (#303).

    Its exact reference when that is a key ("5a", "3-4"); else its number when
    that is a key; else the first key with that number ("Duplicate verse
    number 5" in a chapter keyed 5a, 5b lands on 5a); else the chapter's
    first verse, since the UI can only request verses that exist (a "missing
    verse 4" finding, or one with no verse at all)."""
    keys = [str(value) for value in book_verses]
    if not keys:
        return None
    ref = finding.verse_ref
    if ref and ref in keys:
        return ref
    if finding.verse:
        if str(finding.verse) in keys:
            return str(finding.verse)
        for key in keys:
            match = re.match(r"\d+", key)
            if match and int(match.group(0)) == finding.verse:
                return key
    return keys[0]


def _legacy_finding_id(finding: QaFinding) -> Optional[str]:
    """The id this finding had before #273, where that differs: set on the
    finding when it was built (local, tC, Wildebeest) or derived from what a
    cached one carries (the USFM checker's)."""
    legacy = getattr(finding, "_legacy_id", None)
    if legacy:
        return legacy
    if finding.engine == "usfm":
        return _stable_finding_id(
            chapter=str(finding.chapter), verse=str(finding.verse), engine=finding.engine,
            check_type=finding.check_type, disambiguator=finding.explanation,
        )
    return None


def _qaissue_to_finding(issue: QAIssue, *, project_id: str, book: str,
                         chapter: str, verse: str,
                         resource_versions: dict[str, str] | None = None) -> QaFinding:
    """Adapts tc_ai_bridge's QAIssue (tN/tW/local QA) into the same
    QaFinding shape Greek Room findings use, so the UI never has to know
    which engine produced a given finding (architecture doc §6)."""
    engine_name = issue.source or "local"
    # disambiguates multiple issues of the same check_type in one verse
    disambiguator, before = _issue_disambiguators(issue)
    stable_id = _stable_finding_id(
        chapter=chapter, verse=verse, engine=engine_name,
        check_type=issue.check_id or issue.code, disambiguator=disambiguator,
    )
    finding = QaFinding(
        id=stable_id,
        project_id=project_id,
        # USFM permits verse bridges (for example 3-4) and segments (3a).
        # QaFinding currently stores numeric anchors, while the project/UI
        # retain the exact string reference. Use the first numeric component
        # so valid Scripture does not crash the checking pass.
        book=book,
        chapter=int(next(iter(re.findall(r"\d+", str(chapter))), "0")),
        verse=int(next(iter(re.findall(r"\d+", str(verse))), "0")),
        engine=engine_name,
        check_type=issue.check_id or issue.code,
        category=_categorize_qaissue(issue),
        severity=_SEVERITY_MAP.get(issue.severity, Severity.MEDIUM),
        confidence=issue.confidence if issue.confidence is not None else 0.5,
        explanation=f"{issue.title} — {issue.detail}".strip(" —"),
        engine_version=BRIDGE_VERSION,
        resource_versions=dict(resource_versions) if resource_versions else {},
        # A local check's one-click fix (#203): raw code-point span plus the
        # replacement, the same contract names/Language QA fixes use.
        start_offset=issue.start_offset,
        end_offset=issue.end_offset,
        original_text=issue.original_text,
        suggested_replacement=issue.suggested_replacement,
    )
    if before != disambiguator:
        finding._legacy_id = _stable_finding_id(  # type: ignore[attr-defined]
            chapter=chapter, verse=verse, engine=engine_name,
            check_type=issue.check_id or issue.code, disambiguator=before,
        )
        # A tC state's old id is the pending item's: a decision on it says
        # nothing about which state it was made on, so it is never moved.
        finding._legacy_movable = issue.code not in _TC_STATE_CODES  # type: ignore[attr-defined]
    return finding


class Methods:
    PING = "ping"
    ENGINE_INFO = "engine.info"

    PROJECT_OPEN = "project.open"
    PROJECT_LIST = "project.list"
    PROJECT_LIST_BOOK_PROGRESS = "project.listBookProgress"
    PROJECT_FORGET = "project.forget"
    PROJECT_DELETE = "project.delete"
    # #238: the projects list's management. A display name and an archive
    # flag in the registry only; nothing on disk changes.
    PROJECT_RENAME = "project.rename"
    # #237: the Users screen and the startup picker. list and setCurrent are
    # anyone's; the rest is a project_admin's (authorization.py).
    USERS_LIST = "users.list"
    USERS_CREATE = "users.create"
    USERS_RENAME = "users.rename"
    USERS_DEACTIVATE = "users.deactivate"
    USERS_SET_ROLE = "users.setRole"
    # #279: roles per project (the open book and its collection).
    TEAM_ROLES = "team.roles"
    TEAM_SET_ROLE = "team.setRole"
    USERS_SET_CURRENT = "users.setCurrent"
    # #240: assign a book or a chapter to a user; "My work" reads these.
    # #80: the team hub, device side. join/leave/link are explicit setup
    # clicks; syncNow only wakes the sync thread; nothing here is on a path a
    # translator waits for.
    HUB_STATUS = "hub.status"
    HUB_JOIN = "hub.join"
    HUB_LEAVE = "hub.leave"
    HUB_LINK = "hub.link"
    HUB_SYNC_NOW = "hub.syncNow"
    HUB_CONFLICTS = "hub.conflicts"
    HUB_RESOLVE_CONFLICT = "hub.resolveConflict"
    # #46: host a hub on this machine, as a child of this engine that lives
    # only while Bridge is open (DECISIONS 2026-10-23); probe asks whether a
    # hub answers at an address.
    HUB_START = "hub.start"
    HUB_STOP = "hub.stop"
    HUB_PROBE = "hub.probe"
    ASSIGNMENTS_LIST = "assignments.list"
    ASSIGNMENTS_SET = "assignments.set"
    ASSIGNMENTS_CLEAR = "assignments.clear"
    PROJECT_ARCHIVE = "project.archive"
    PROJECT_UNARCHIVE = "project.unarchive"
    PROJECT_SCAN = "project.scan"
    PROJECT_REPORT = "project.report"
    PROJECT_COLLECTION_REPORT = "project.collectionReport"
    # Whole-collection QA report (qa_report.py + report_jobs.py): a
    # background build polled by status, fetched once with get, and an
    # export of whatever rows the report screen has filtered down to.
    REPORT_GENERATE = "report.generate"
    REPORT_STATUS = "report.status"
    REPORT_GET = "report.get"
    REPORT_CANCEL = "report.cancel"
    REPORT_EXPORT = "report.export"
    # Optional, online-only AI triage of Greek Room findings (triage.py +
    # triage_jobs.py). An overlay on the report: it scores how likely each
    # finding is to be a false positive so the report screen can hide the
    # noisiest ones. Nothing in the offline check/report flow depends on it.
    TRIAGE_RUN = "triage.run"
    TRIAGE_STATUS = "triage.status"
    TRIAGE_CANCEL = "triage.cancel"
    TRIAGE_OVERRIDE = "triage.override"
    TRIAGE_CLEAR = "triage.clear"
    TRIAGE_RESULTS = "triage.results"
    PROJECT_INSPECT_IMPORT = "project.inspectImport"
    PROJECT_IMPORT = "project.import"
    # The same import as a background job (#231): start returns at once with
    # a snapshot, status is polled, cancel ends it with nothing on disk. The
    # sync project.import stays for scripts, tests and the smoke check.
    PROJECT_IMPORT_START = "project.import.start"
    PROJECT_IMPORT_STATUS = "project.import.status"
    PROJECT_IMPORT_CANCEL = "project.import.cancel"
    # Adding books to an existing project from Project Home: inspect is
    # read-only (which books, which already exist); start runs add_books as an
    # import job (same snapshot, same status/cancel methods, same lock).
    PROJECT_INSPECT_ADD_BOOKS = "project.inspectAddBooks"
    PROJECT_ADD_BOOKS_START = "project.addBooks.start"
    CHAPTER_VERSES = "chapter.verses"
    CHAPTER_VERSE_DATA = "chapter.verseData"

    CHECKS_START = "checks.start"
    HOUSESTYLE_LIST = "housestyle.list"
    HOUSESTYLE_NAME_SUGGESTIONS = "housestyle.nameSuggestions"
    HOUSESTYLE_RECORD = "housestyle.record"
    HOUSESTYLE_SET_STATE = "housestyle.setState"
    HOUSESTYLE_EXPORT = "housestyle.export"
    HOUSESTYLE_IMPORT = "housestyle.import"
    COLLECTION_RUN_CHECKS = "collection.runChecks"
    COLLECTION_QA_STATUS = "collection.qaStatus"
    COLLECTION_PAUSE_CHECKS = "collection.pauseChecks"
    COLLECTION_CANCEL_CHECKS = "collection.cancelChecks"
    # #505: the proofreading run, started from the dashboard.
    PROOFREADING_PREFLIGHT = "proofreading.preflight"
    PROOFREADING_SET_REFERENCE = "proofreading.setReference"
    PROOFREADING_START = "proofreading.start"
    PROOFREADING_STATUS = "proofreading.status"
    PROOFREADING_PAUSE = "proofreading.pause"
    PROOFREADING_CANCEL = "proofreading.cancel"
    PROOFREADING_REPORT = "proofreading.report"
    PROOFREADING_ROWS = "proofreading.rows"
    PROOFREADING_EXPORT = "proofreading.export"
    # #528: a reviewer's Reject on one finding of the open book, or its Restore.
    PROOFREADING_DECIDE = "proofreading.decide"
    # #532: a print preview of the open book. Typst pages from the stored text,
    # in a derived run folder; nothing is written to the project.
    PRINT_PREVIEW_START = "printPreview.start"
    PRINT_PREVIEW_STATUS = "printPreview.status"
    PRINT_PREVIEW_CANCEL = "printPreview.cancel"
    PRINT_PREVIEW_PAGE = "printPreview.page"
    PRINT_PREVIEW_SAVE_PDF = "printPreview.savePdf"
    PRINT_PREVIEW_FONTS = "printPreview.fonts"
    PRINT_PREVIEW_ADD_FONT = "printPreview.addFont"
    PRINT_PREVIEW_REMOVE_FONT = "printPreview.removeFont"
    LANGUAGE_QA_STATUS = "languageQa.status"
    LANGUAGE_QA_PAUSE = "languageQa.pause"
    LANGUAGE_QA_INLINE = "languageQa.inline"
    LANGUAGE_QA_HISTORY = "languageQa.history"
    LANGUAGE_QA_VERSE = "languageQa.verse"
    LANGUAGE_QA_SET_PACK = "languageQa.setPack"
    LANGUAGE_QA_CHECKER_SETTINGS_GET = "languageQa.checkerSettings.get"
    LANGUAGE_QA_CHECKER_SETTINGS_SET = "languageQa.checkerSettings.set"
    LANGUAGE_QA_QUOTATION_RULES_GET = "languageQa.quotationRules.get"
    LANGUAGE_QA_QUOTATION_RULES_SET = "languageQa.quotationRules.set"
    LANGUAGE_QA_LEARNED_LIST = "languageQa.learned.list"
    LANGUAGE_QA_LEARNED_FORGET = "languageQa.learned.forget"
    LANGUAGE_QA_LEARNED_RESTORE = "languageQa.learned.restore"
    LANGUAGE_QA_SCOPE_FIND = "languageQa.scopeFind"
    LANGUAGE_QA_SCOPE_APPLY = "languageQa.scopeApply"
    LANGUAGE_QA_BATCH_UNDO = "languageQa.batchUndo"
    LANGUAGE_QA_BATCHES = "languageQa.batches"
    LANGUAGE_QA_FLAGS_LIST = "languageQa.flags.list"
    LANGUAGE_QA_FLAGS_ADD = "languageQa.flags.add"
    LANGUAGE_QA_FLAGS_UPDATE = "languageQa.flags.update"
    LANGUAGE_QA_FLAGS_DELETE = "languageQa.flags.delete"
    LANGUAGE_QA_REVIEW_PREVIEW = "languageQa.reviewImport.preview"
    LANGUAGE_QA_REVIEW_APPLY = "languageQa.reviewImport.apply"
    LANGUAGE_QA_WORDS_ADD = "languageQa.words.add"
    LANGUAGE_QA_WORDS_LIST = "languageQa.words.list"
    LANGUAGE_QA_BOOK_WORDS = "languageQa.bookWords"
    LANGUAGE_QA_OCCURRENCES = "languageQa.occurrences"
    LANGUAGE_QA_REFERENCE = "languageQa.reference"
    LANGUAGE_QA_SET_REFERENCE = "languageQa.setReference"
    LANGUAGE_QA_RELATED = "languageQa.related"
    CHECKS_STATUS = "checks.status"
    CHECKS_CANCEL = "checks.cancel"
    CHECKS_RETRY = "checks.retry"

    VERSE_GET = "verse.get"
    VERSE_RUN_CHECKS = "verse.runChecks"
    VERSE_DECIDE = "verse.decide"
    VERSE_EDIT = "verse.edit"
    VERSE_HISTORY = "verse.history"
    # #507: one marker edit (\k, \qs, a poetry line) on the string the verse
    # editor holds. Writes nothing; the editor saves through verse.edit.
    VERSE_MARKUP = "verse.markup"
    # #507 (decided 2026-11-23, DECISIONS.md): the text of a heading or of a
    # psalm title before verse 1, through tc_project.apply_heading_edit.
    HEADING_EDIT = "heading.edit"
    # #507: the book's introduction (\is, \ip, \iot, \io1 ...), read from
    # headers.json; and the text of one of its lines (apply_header_edit).
    BOOK_INTRODUCTION = "book.introduction"
    BOOK_INTRODUCTION_EDIT = "book.introduction.edit"

    CHECK_LIST_FOR_VERSE = "check.listForVerse"
    # #272: the chapter's stored findings, when still current.
    CHECK_LOAD_CHAPTER_FINDINGS = "check.loadChapterFindings"
    CHECK_VALIDATE_SELECTION = "check.validateSelection"
    CHECK_SAVE_SELECTION = "check.saveSelection"
    CHECK_CLEAR_SELECTION = "check.clearSelection"

    ALIGNMENT_RESET_CHAPTER_PREVIEW = "alignment.resetChapter.preview"
    ALIGNMENT_RESET_CHAPTER_START = "alignment.resetChapter.start"
    ALIGNMENT_RESET_CHAPTER_STEP = "alignment.resetChapter.step"
    ALIGNMENT_RESET_CHAPTER_STATUS = "alignment.resetChapter.status"
    ALIGNMENT_RESET_CHAPTER_CANCEL = "alignment.resetChapter.cancel"
    ALIGNMENT_RESET_VERSE = "alignment.resetVerse"
    ALIGNMENT_RESTORE_RESET = "alignment.restoreReset"
    ALIGNMENT_RESET_STATUS = "alignment.resetStatus"
    ALIGNMENT_SPLIT_SOURCE = "alignment.splitSource"
    ALIGNMENT_GET = "alignment.get"
    ALIGNMENT_GET_RANGE = "alignment.getRange"
    ALIGNMENT_GAP_SCAN = "alignment.gapScan"
    ALIGNMENT_CROSS_VERSE_PROPOSE = "alignment.crossVerse.propose"
    ALIGNMENT_CROSS_VERSE_AI_PROPOSE = "alignment.crossVerse.aiPropose"
    ALIGNMENT_CROSS_VERSE_LINK = "alignment.crossVerse.link"
    ALIGNMENT_CROSS_VERSE_UNLINK = "alignment.crossVerse.unlink"
    ALIGNMENT_NULL_SET = "alignment.null.set"
    ALIGNMENT_NULL_CLEAR = "alignment.null.clear"
    ALIGNMENT_WINDOW_AUTO_ALIGN = "alignment.window.autoAlign"
    ALIGNMENT_AUTO_ALIGN_REVERT = "alignment.autoAlign.revert"
    ALIGNMENT_AUTO_ALIGN_VERDICT = "alignment.autoAlign.verdict"
    ALIGNMENT_AUTO_ALIGN_START = "alignment.autoAlign.start"
    ALIGNMENT_AUTO_ALIGN_STATUS = "alignment.autoAlign.status"
    ALIGNMENT_AUTO_ALIGN_CANCEL = "alignment.autoAlign.cancel"
    ALIGNMENT_AUTO_ALIGN_RETRY = "alignment.autoAlign.retry"
    ALIGNMENT_AUTO_ALIGN_ESTIMATE = "alignment.autoAlign.estimate"
    ALIGNMENT_STATUS = "alignment.status"
    ALIGNMENT_REALIGN = "alignment.realign"
    ALIGNMENT_UNALIGN = "alignment.unalign"
    ALIGNMENT_SAVE = "alignment.save"
    ALIGNMENT_COMPLETE = "alignment.complete"
    ALIGNMENT_UNDO = "alignment.undo"
    ALIGNMENT_BACKUPS = "alignment.backups"
    ALIGNMENT_RESTORE = "alignment.restore"

    LEXICON_GET_ENTRY = "lexicon.getEntry"

    SETTINGS_GET = "settings.get"
    SETTINGS_SET = "settings.set"

    TERMINOLOGY_LIST = "terminology.list"
    TERMINOLOGY_RECORD = "terminology.record"

    EXPORT_ALIGNED = "export.aligned"
    EXPORT_NON_ALIGNED = "export.nonAligned"

    ALIGNMENT_AI_PROPOSE = "alignment.aiPropose"
    ALIGNMENT_AI_APPLY_PROPOSAL = "alignment.aiApplyProposal"

    AI_REVIEW_START = "ai.review.start"
    AI_REVIEW_STATUS = "ai.review.status"
    AI_REVIEW_CANCEL = "ai.review.cancel"
    AI_REVIEW_RETRY = "ai.review.retry"
    AI_REVIEW_LIST_CHAPTER = "ai.review.listForChapter"

    # #506: Sign in with ChatGPT, for running the AI on a ChatGPT plan.
    AI_CHATGPT_STATUS = "ai.chatgpt.status"
    AI_CHATGPT_SIGN_IN = "ai.chatgpt.signIn"
    AI_CHATGPT_CANCEL_SIGN_IN = "ai.chatgpt.cancelSignIn"
    AI_CHATGPT_SIGN_OUT = "ai.chatgpt.signOut"
    AI_CHATGPT_MODELS = "ai.chatgpt.models"

    PASSAGE_SEMANTIC_STATUS = "passageSemantic.status"
    PASSAGE_SEMANTIC_PROJECT_METADATA = "passageSemantic.getProjectMetadata"
    PASSAGE_SEMANTIC_CURRENT_PASSAGE = "passageSemantic.getCurrentPassage"
    PASSAGE_SEMANTIC_STALE_SUMMARY = "passageSemantic.getStaleSummary"
    PASSAGE_SEMANTIC_MIGRATION_REPORT = "passageSemantic.getMigrationReport"
    PASSAGE_SEMANTIC_REBUILD_PASSAGE = "passageSemantic.rebuildCurrentPassage"
    SOURCE_SEMANTIC_BUILD_RANGE = "sourceSemantic.buildRange"
    SOURCE_SEMANTIC_GET_RANGE = "sourceSemantic.getRange"
    SOURCE_SEMANTIC_GET_UNIT = "sourceSemantic.getUnit"
    SOURCE_SEMANTIC_GET_COVERAGE_ACCOUNTS = "sourceSemantic.getCoverageAccounts"
    SOURCE_SEMANTIC_GET_DIAGNOSTICS = "sourceSemantic.getDiagnostics"
    TARGET_SEMANTIC_BUILD_RANGE = "targetSemantic.buildRange"
    TARGET_SEMANTIC_GET_RANGE = "targetSemantic.getRange"
    TARGET_SEMANTIC_GET_UNIT = "targetSemantic.getUnit"
    TARGET_SEMANTIC_GET_DIAGNOSTICS = "targetSemantic.getDiagnostics"
    TARGET_SEMANTIC_GET_SEARCH_SPANS = "targetSemantic.getSearchSpans"
    TARGET_SEMANTIC_GET_CAPABILITIES = "targetSemantic.getCapabilities"
    SEMANTIC_LOCATION_RUN_RANGE = "semanticLocation.runRange"
    SEMANTIC_LOCATION_STATUS = "semanticLocation.status"
    SEMANTIC_LOCATION_GET_RANGE = "semanticLocation.getRange"
    SEMANTIC_LOCATION_GET_RELATIONSHIP = "semanticLocation.getRelationship"
    SEMANTIC_LOCATION_GET_CANDIDATES = "semanticLocation.getCandidates"
    SEMANTIC_LOCATION_GET_DIAGNOSTICS = "semanticLocation.getDiagnostics"
    MEANING_ANALYSIS_RUN_RANGE = "meaningAnalysis.runRange"
    MEANING_ANALYSIS_STATUS = "meaningAnalysis.status"
    MEANING_ANALYSIS_GET_RANGE = "meaningAnalysis.getRange"
    MEANING_ANALYSIS_GET_ASSESSMENT = "meaningAnalysis.getAssessment"
    MEANING_ANALYSIS_GET_COMPONENTS = "meaningAnalysis.getComponents"
    MEANING_ANALYSIS_GET_DIAGNOSTICS = "meaningAnalysis.getDiagnostics"
    QA_AUDIT_RUN_RANGE = "qaAudit.runRange"
    QA_AUDIT_STATUS = "qaAudit.status"
    QA_AUDIT_GET_RANGE = "qaAudit.getRange"
    QA_AUDIT_GET_SOURCE_COVERAGE = "qaAudit.getSourceCoverage"
    QA_AUDIT_GET_TARGET_SUPPORT = "qaAudit.getTargetSupport"
    QA_AUDIT_GET_FINDING = "qaAudit.getFinding"
    QA_AUDIT_GET_DIAGNOSTICS = "qaAudit.getDiagnostics"
    QA_REVIEW_GET_QUEUE = "qaReview.getQueue"
    QA_REVIEW_GET_FINDING = "qaReview.getFinding"
    QA_REVIEW_DECIDE_FINDING = "qaReview.decideFinding"
    QA_REVIEW_ADD_NOTE = "qaReview.addNote"
    # Stage 9B correction data surface. Apply is the explicit-human-only
    # Stage 9B.3b operation; it never starts affected analysis.
    CORRECTION_GET_ELIGIBILITY = "correction.getEligibility"
    CORRECTION_GET_REVIEW_CONTEXT = "correction.getReviewContext"
    CORRECTION_GET_PROPOSAL = "correction.getProposal"
    CORRECTION_LIST_FOR_FINDING = "correction.listForFinding"
    CORRECTION_CREATE_PROPOSAL = "correction.createProposal"
    CORRECTION_EDIT_PROPOSAL = "correction.editProposal"
    CORRECTION_REJECT_PROPOSAL = "correction.rejectProposal"
    CORRECTION_REGENERATE_PROPOSAL = "correction.regenerateProposal"
    CORRECTION_GET_PROPOSAL_HISTORY = "correction.getProposalHistory"
    CORRECTION_APPLY_PROPOSAL = "correction.applyProposal"
    CORRECTION_GET_APPLICATION_STATUS = "correction.getApplicationStatus"
    CORRECTION_REANALYZE_AFFECTED = "correction.reanalyzeAffected"
    CORRECTION_VERIFY_APPLICATION = "correction.verifyApplication"
    CORRECTION_GET_VERIFICATION = "correction.getVerification"
    CORRECTION_ACKNOWLEDGE_CORRECTED = "correction.acknowledgeCorrected"
    SEMANTIC_REVIEW_DECIDE_LOCATION = "semanticReview.decideLocation"
    SEMANTIC_REVIEW_DECIDE_MEANING = "semanticReview.decideMeaning"
    REVIEW_HISTORY_GET_ENTITY_HISTORY = "reviewHistory.getEntityHistory"
    ANALYSIS_JOB_START = "analysisJob.start"
    ANALYSIS_JOB_STATUS = "analysisJob.status"
    ANALYSIS_JOB_CANCEL = "analysisJob.cancel"
    ANALYSIS_JOB_GET_RECENT = "analysisJob.getRecent"
    ANALYSIS_JOB_GET_SCOPE_STATUS = "analysisJob.getScopeStatus"

    PARATEXT_GET_STATE = "paratext.getState"
    PARATEXT_SET_REFERENCE = "paratext.setReference"
    # #282: install Bridge's Paratext connector on this PC (paratext_install.py).
    PARATEXT_CONNECTOR_STATUS = "paratext.connectorStatus"
    PARATEXT_INSTALL_CONNECTOR = "paratext.installConnector"
    # #356: the open book's link to its Paratext project folder (paratext_link.py).
    PARATEXT_LINK_STATUS = "paratext.linkStatus"
    PARATEXT_RELINK = "paratext.relink"
    PARATEXT_REFRESH = "paratext.refresh"
    PARATEXT_BOOK_NAMES = "paratext.bookNames"
    # #357: the linked project's Paratext Project Notes, read-only.
    PARATEXT_NOTES_FOR_CHAPTER = "paratext.notesForChapter"
    PARATEXT_NOTES_FOR_VERSE = "paratext.notesForVerse"
    PARATEXT_NOTE_THREAD = "paratext.noteThread"

    ISSUE_RESOLUTION_LIST = "issueResolution.list"
    ISSUE_RESOLUTION_SAVE = "issueResolution.save"
    ISSUE_RESOLUTION_QUEUE_PARATEXT = "issueResolution.queueParatext"
    ISSUE_RESOLUTION_RETRY_PARATEXT = "issueResolution.retryParatext"
    # #358 decision 3: the reviewer's one click after a Paratext `done`.
    ISSUE_RESOLUTION_RESOLVE_FROM_PARATEXT = "issueResolution.resolveFromParatext"
    # #358: Paratext write-back through connector 0.8.0.
    PARATEXT_OUTBOX = "paratext.outbox"
    PARATEXT_THREADS_FOR = "paratext.threadsFor"
    PARATEXT_FLUSH_OUTBOX = "paratext.flushOutbox"
    PARATEXT_REPLY_THREAD = "paratext.replyThread"
    PARATEXT_RESOLVE_THREAD = "paratext.resolveThread"
    PARATEXT_LINK_THREAD = "paratext.linkThread"
    # #426: a note written from the Paratext notes panel, with no Bridge
    # record behind it, through the same outbox.
    PARATEXT_CREATE_NOTE = "paratext.createNote"
    # #426/#433: a Paratext thread for a finding or a correction proposal.
    PARATEXT_QUEUE_RECORD = "paratext.queueRecord"
    # #428/#431/#432/#433/#434: the Paratext QA review queue (paratext_review.py).
    PARATEXT_REVIEW_QUEUE = "paratextReview.queue"
    PARATEXT_REVIEW_PREVIEW = "paratextReview.preview"
    PARATEXT_REVIEW_DECIDE = "paratextReview.decide"
    PARATEXT_REVIEW_SAVE_STATE = "paratextReview.saveState"
    PARATEXT_REVIEW_REVERT_LATEST = "paratextReview.revertLatest"
    PARATEXT_REVIEW_EXPORT_CSV = "paratextReview.exportCsv"
    PARATEXT_REVIEW_REPORT = "paratextReview.report"
    PARATEXT_REVIEW_LATEST_REPORT = "paratextReview.latestReport"
    # #431 / #434: reconciliation of interrupted applies, the saved reports.
    PARATEXT_REVIEW_RECONCILE = "paratextReview.reconcile"
    PARATEXT_REVIEW_UNCERTAIN = "paratextReview.uncertain"
    PARATEXT_REVIEW_REPORTS = "paratextReview.reports"

    LOGOS_GET_STATE = "logos.getState"
    LOGOS_SET_REFERENCE = "logos.setReference"

    NAVIGATION_STATUS = "navigation.status"
    NAVIGATION_POLL = "navigation.poll"
    NAVIGATION_BRIDGE_CHANGED = "navigation.bridgeChanged"
    NAVIGATION_RESOLVE = "navigation.resolve"


class BridgeEngine:
    def __init__(self, settings: Optional[AppSettings] = None, ai_transport: Optional[Transport] = None) -> None:
        # ai_transport lets tests inject a fake OpenAI-Responses-shaped
        # transport (the same Callable[[url, headers, body, timeout],
        # (status, bytes)] shape ai_client.OpenAIResponsesClient already
        # accepts) instead of a real network call — mirrors that class's
        # own existing dependency-injection pattern, extended one level up
        # so BridgeEngine's AI protocol methods are unit-testable without a
        # real API key. None in production means "use the real network".
        self._ai_transport = ai_transport
        # LogosConnectorClient owns one persistent -STA PowerShell subprocess (COM
        # automation needs a single-threaded apartment) — unlike ParatextConnectorClient's
        # stateless per-call named-pipe open, spawning a fresh PowerShell process on every
        # poll would be far too slow (real measured startup well over a second). Created
        # lazily on first use, reused for the rest of this process's life.
        self._logos_client: Optional[LogosConnectorClient] = None
        # #282: installs Bridge's Paratext connector off the dispatcher thread.
        self._connector_installer = paratext_install.ConnectorInstaller()
        self.greek_room = GreekRoomEngine()
        self.project: Optional[TranslationCoreProject] = None
        # #507: the last preserved `<book>.usfm` decoded for `_paragraph_openers`,
        # as ((path, mtime_ns, size), text). One book; replaced on a different key.
        self._preserved_source_cache: Optional[tuple[tuple[str, int, int], str]] = None
        # #112 step two: project.open returns before the PassageSemanticRuntime
        # exists and a worker builds it. `passage_semantic_runtime` is a
        # property that waits for that build, so every path that needs the
        # runtime (a Scripture edit, an alignment write, a semantic RPC) still
        # sees it, and a read that never touches it never waits. The event is
        # set whenever no build is in flight.
        self._passage_semantic_runtime_value: PassageSemanticRuntime | None = None
        self._semantic_build_done = threading.Event()
        self._semantic_build_done.set()
        self._semantic_build_thread: threading.Thread | None = None
        self._passage_semantic_status: dict[str, Any] = {
            "available": False, "readOnly": True, "state": "NO_PROJECT",
        }
        # USFM structural checks run once per whole book (not once per
        # verse — each run spawns a subprocess loading a real tag/Unicode
        # database, far too slow to repeat per verse.runChecks call). Keyed
        # by project path so switching books/projects naturally invalidates.
        # Not invalidated by verse.edit — see _usfm_findings_for_book.
        self._usfm_findings_by_book: dict[str, list[QaFinding]] = {}
        self._usfm_errors_by_book: dict[str, str] = {}
        # #228: which verses an active cross-verse link or null decision
        # touches, for the per-verse alignment status; see
        # _cross_verse_touch_index for the cache key.
        self._cross_verse_index_key: tuple[str, str, int] | None = None
        self._cross_verse_index: dict[tuple[str, str], dict[str, list[str]]] = {}
        # Names/transliteration spelling-consistency is also inherently
        # whole-book (there's nothing to compare a single verse's spelling
        # against), so it's cached the same way as USFM findings — not
        # invalidated by verse.edit either, see _names_findings_for_book.
        self._names_findings_by_book: dict[str, list[QaFinding]] = {}
        self._names_errors_by_book: dict[str, str] = {}
        # Wildebeest findings have no whole-book cache: they're computed
        # per verse when Greek Room is run, from the Run Greek Room action or
        # an elective check job (#252; until then live on verse selection).
        # A whole-book Wildebeest cache was tried for the project report's
        # exception queue (issue #24) and reverted the same day — see
        # build_project_report's docstring for why computing it inline
        # there is unsafe (blocks the single-threaded stdio dispatcher).
        # Layer-2 corpus-consistency findings (see _consistency_findings_for_book)
        # — whole-book like USFM/names above, and for the same reason: this
        # scans every completed verse's alignment, too slow to redo per verse.
        self._consistency_findings_by_book: dict[str, list[QaFinding]] = {}
        # UAlign-style corpus statistics (Phase 6) scan every COMPLETED verse
        # across the open book's whole collection — see
        # alignment_statistics.py's own docstring for why this is a fresh
        # implementation against Bridge's own data rather than a vendored
        # ualign.py. Cached per primary project path like the caches above,
        # but ALSO invalidated by any alignment mutation that changes which
        # verses are complete for the current book (_save_alignment,
        # complete_alignment, undo_alignment) — unlike USFM/names findings,
        # this cache is cheap enough (a linear scan over already-completed
        # verses, not a subprocess or whole-book vocabulary comparison) that
        # keeping it fresh on every mutation is worth it rather than waiting
        # for the next project.open.
        self._corpus_stats_by_book: dict[str, corpus_stats_tool.CorpusStatsTable] = {}
        self._checker_lock = threading.RLock()
        self._import_lock = threading.Lock()
        self._check_jobs = CheckJobManager()
        self._collection_jobs = CollectionJobManager()
        # #505: the proofreading run (the bundled toolkit with Bridge's AI as
        # its reader). Its own job, beside Collection QA's; the two and a check
        # job never run at once.
        self._proofreading = ProofreadingService(self)
        # #532: the print preview. It holds nothing and is held by nothing: it
        # reads the open book once, at the click, and writes its own run folder.
        self._print_preview = PrintPreviewService(self)
        self._housestyle_learner = HouseStyleLearner()
        self._language_qa = LanguageQaManager()
        # #356: the open book's Paratext session, kept across books of one
        # Paratext project and replaced when the Guid changes.
        self._paratext: ParatextSession | None = None
        # #277: books whose overrides file a hub pull rewrote; the dispatcher
        # rebinds Language QA on its next request (the pull is on the hub thread).
        self._language_qa_rebind_paths: set[str] = set()
        # #280: a live pass keeps the dashboard's Language QA clean count current.
        self._language_qa.on_published = self._refresh_progress_language_qa
        self._ai_review_jobs = AIReviewJobManager()
        self._auto_align_jobs = auto_align_jobs.AutoAlignJobManager()  # #221
        self._analysis_jobs = AnalysisJobManager()
        self._correction_application_service: CorrectionApplicationService | None = None
        self._correction_affected_analysis_service: CorrectionAffectedAnalysisService | None = None
        self._correction_verification_service: CorrectionVerificationService | None = None
        self._report_jobs = ReportJobManager()
        self._import_jobs = ImportJobManager()  # #231
        self._triage_jobs = TriageJobManager()
        # Guards each book's triage store against a triage.override arriving
        # on the dispatcher thread while the triage worker is mid-merge. One
        # process-wide lock is enough: a triage write is a small whole-file
        # rewrite, and only one triage run exists at a time.
        self._triage_lock = threading.RLock()
        # AppSettings() with no path defaults to a real, persistent location
        # (%LOCALAPPDATA%/Bridge/data/settings.json on Windows — a subfolder
        # of the NSIS install dir, not the dir itself, so an uninstall can't
        # wipe user data as a side effect; see _default_app_root()'s
        # docstring in secret_store.py for the legacy-path migration), and
        # get_api_key() also checks OPENAI_API_KEY. That's correct for
        # production use — settings should survive restarts — but tests must
        # inject an isolated instance rather than touch the real machine's
        # settings. See tests/test_bridge_service.py.
        self.settings = settings if settings is not None else AppSettings()
        # #506: the ChatGPT sign-in, built on first use (see `chatgpt_session`).
        self._chatgpt: ChatGPTSession | None = None
        self._configure_language_qa()
        # Reference Bibles (one per folder) and related-word indexes, built on
        # background threads on first use and kept for the session.
        self._reference_holders: dict[str, Any] = {}
        # #289: the open project's key for its reference Bible -- the
        # collection id, so every book of a collection shares one folder, or
        # the project id of a single book. Set when project.open registers it.
        self._reference_key = ""
        self._related: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
        self._related_lock = threading.Lock()
        # Resolved lazily by current_actor_id(): working it out opens the
        # workspace database, and plenty of requests never write anything (#78).
        self._local_user: dict[str, str] | None = None
        # (open project's path string, canonical_path_key of it): _is_open_project_path.
        self._open_project_path_key: tuple[str, str] | None = None

        # Connector I/O is deliberately performed by NavigationSyncCoordinator's
        # daemon probe rather than this service's single-threaded stdio request loop.
        self._navigation = NavigationSyncCoordinator(
            paratext_client=lambda: ParatextConnectorClient(),
            logos_client=self._logos_client_instance,
            paratext_expected=self._expected_paratext_project,
            after_paratext_probe=self._background_outbox_flush,
        )
        self._outbox_flushed_at = 0.0
        # Whether the open book's outbox has anything for the probe's flusher:
        # set on the request thread (open, queue, flush), read on the probe's,
        # so an idle probe never opens a database connection.
        self._outbox_work = False
        self._navigation.configure(
            paratext=self.settings.paratext_navigation,
            logos=self.settings.logos_navigation,
        )

        # Keep imported projects in the same application-owned folder as settings.
        settings_root = self.settings.path.parent
        self.project_root = settings_root / "projects"
        # The app-level workspace database (TEAM_ARCHITECTURE.md section 4):
        # settings already opened it beside settings.json. One instance,
        # shared with the registry and injected into every project this engine
        # opens, so the per-project workbench writes and the cross-project
        # progress cache agree on which installation they belong to.
        self.workspace: WorkspaceRepository = self.settings.workspace
        self.project_registry = ProjectRegistry(
            settings_root / "project-registry.json", self.project_root, workspace=self.workspace,
        )
        # #338: what the workspace database's recovery ladder did at this
        # start, or None. Reported on engine.info and project.open, never
        # fatal (the progressCache pattern). The registry's first list
        # rediscovers data\projects whatever survived; a hub-joined install
        # re-pulls users and roles in start_background_warmup.
        self._workspace_recovery: dict[str, Any] | None = self._settle_workspace_recovery()

    # -- #338: workspace recovery ---------------------------------------------

    def _settle_workspace_recovery(self) -> dict[str, Any] | None:
        recovery = getattr(self.workspace, "recovery", None)
        if not recovery:
            return None
        report = dict(recovery)
        try:
            # Tier 4, always: the managed projects on disk are the truth for
            # the registry. Whatever the backup gave back only adds the
            # external paths and the other stores.
            listed = self.project_registry.list_projects(refresh_managed=True)
            report["rediscoveredManaged"] = sum(1 for e in listed if e.get("managed"))
            report["registeredProjects"] = len(listed)
        except Exception as exc:  # noqa: BLE001 -- the report must never fail the start
            report["registryError"] = str(exc)
        joined = bool(self.settings.hub_url and self.settings.get_hub_token())
        report["hubJoined"] = joined
        report["hubRepull"] = {"state": "pending"} if joined else {
            "state": "not-joined",
            "detail": ("Rejoin the hub from Settings > Team: the hub address was in the rebuilt database."
                       if report.get("outcome") == "rebuilt" and self.settings.get_hub_token() else ""),
        }
        _trace(f"workspace recovery: {report.get('outcome')} quarantined={report.get('quarantined')}")
        return report

    def _hub_repull_users(self) -> None:
        """After a recovery on a hub-joined install, the hub is the source for
        who the users are and what role each holds (#338): every hub user is
        written under its hub id, and this device's own role follows."""
        from tc_ai_bridge.hub_sync import HubError

        report = self._workspace_recovery
        if not report or report.get("hubRepull", {}).get("state") != "pending":
            return
        try:
            users = self._hub_client().users()
        except (HubError, ProjectError) as exc:
            report["hubRepull"] = {"state": "failed", "error": str(exc)}
            _trace(f"workspace recovery: hub re-pull failed: {exc}")
            return
        written = 0
        for user in users:
            user_id = str(user.get("userId") or "")
            if not user_id:
                continue
            self.workspace.upsert_user(user_id, str(user.get("displayName") or ""), str(user.get("role") or "reviewer"))
            written += 1
        identity = self.settings.hub_identity
        mine = next((u for u in users if str(u.get("userId") or "") == str(identity.get("userId") or "")), None)
        if mine is not None and str(mine.get("role") or "") != str(identity.get("role") or ""):
            identity["role"] = mine.get("role")
            self.settings.set_hub(self.settings.hub_url, self.settings.get_hub_token(), identity)
        report["hubRepull"] = {"state": "done", "users": written}
        self._local_user = None

    # -- identity -------------------------------------------------------

    def local_user(self) -> dict[str, str]:
        """The one local user: a stable id plus the name they chose (#78).

        Identity here is a chosen name plus a device, never a password
        (`docs/DECISIONS.md`, 2026-09-11). The name seeds from the OS account
        for someone who has never set one, and is editable in Settings.
        """
        request_user = getattr(self, "_request_user", None)
        if request_user is not None:
            # #80: on the hub a request runs as its device token's user.
            return request_user
        if self._local_user is None:
            self._local_user = self.workspace.get_or_create_local_user(
                self.settings.reviewer_name, current_user_id=self.settings.current_user_id,
            )
            self._local_user.setdefault("role", Role.PROJECT_ADMIN.value)
        return self._local_user

    # -- users (#237) ------------------------------------------------------

    def users_list(self) -> dict[str, Any]:
        current = self.local_user()["userId"]
        users = [{**user, "current": user["userId"] == current} for user in self.workspace.list_users()]
        return {"users": users, "currentUserId": current}

    def users_create(self, display_name: str, role: str) -> dict[str, Any]:
        parsed = Role(str(role or "").strip() or Role.EDITOR.value)
        return self.workspace.create_user(display_name, parsed.value)

    def users_rename(self, user_id: str, display_name: str) -> dict[str, Any]:
        user = self.workspace.rename_user(user_id, display_name)
        if user["userId"] == self.local_user()["userId"]:
            # The Settings "Reviewer name" is this user's name: keep them in step.
            self.settings.reviewer_name = user["displayName"]
            self.refresh_local_user()
        return user

    def users_deactivate(self, user_id: str) -> dict[str, Any]:
        if user_id == self.local_user()["userId"]:
            raise ProjectError("You cannot deactivate yourself; sign in as someone else first.")
        admins = [
            u for u in self.workspace.list_users()
            if u["active"] and u["role"] == Role.PROJECT_ADMIN.value and u["userId"] != user_id
        ]
        target = self.workspace.get_user(user_id)
        if target is None:
            raise ProjectError("Unknown user.")
        if target["role"] == Role.PROJECT_ADMIN.value and not admins:
            raise ProjectError("The last project admin cannot be deactivated.")
        return self.workspace.set_user_active(user_id, False)

    # -- per-project roles (#279) ---------------------------------------------

    def team_roles(self) -> dict[str, Any]:
        """team.roles: each user's role on the open project (None: their
        installation role applies), and the signed-in user's effective role
        there, which the top bar shows."""
        self._require_project()
        roles = self.project.team_roles()
        me = self.local_user()
        users = [
            {"userId": user["userId"], "displayName": user["displayName"], "installationRole": user["role"],
             "projectRole": roles.get(user["userId"])}
            for user in self.workspace.list_users() if user.get("active", True)
        ]
        return {
            "users": users,
            "effectiveRole": effective_role(me, self.project, Action.WRITE).value,
            "projectRole": roles.get(me["userId"]),
        }

    def team_set_role(self, user_id: str, role: Optional[str]) -> dict[str, Any]:
        """team.setRole: `user_id`'s role on the open project, or back to their
        installation role (None). Written to every materialized book of the
        collection, so a project is one role whichever book is open."""
        self._require_project()
        parsed = Role(str(role).strip()) if role else None
        if self.workspace.get_user(user_id) is None:
            raise ProjectError("Unknown user.")
        set_by = self.local_user()["userId"]
        for project in self._collection_book_projects():
            project.set_team_role(user_id, parsed.value if parsed else None, set_by=set_by)
        return self.team_roles()

    def users_set_role(self, user_id: str, role: str) -> dict[str, Any]:
        parsed = Role(str(role or "").strip())
        target = self.workspace.get_user(user_id)
        if target is None:
            raise ProjectError("Unknown user.")
        if (
            target["role"] == Role.PROJECT_ADMIN.value and parsed is not Role.PROJECT_ADMIN
            and not [u for u in self.workspace.list_users()
                     if u["active"] and u["role"] == Role.PROJECT_ADMIN.value and u["userId"] != user_id]
        ):
            raise ProjectError("The last project admin must keep that role.")
        self.workspace.set_user_role(user_id, parsed.value)
        if user_id == self.local_user()["userId"]:
            self.refresh_local_user()
        return self.workspace.get_user(user_id) or {}

    def users_set_current(self, user_id: str) -> dict[str, Any]:
        """The startup picker's choice (#237). Local mode: a name, no password."""
        target = self.workspace.get_user(user_id)
        if target is None or not target["active"]:
            raise ProjectError(f"{target['displayName'] if target else 'That user'} is deactivated." if target else "Unknown user.")
        self.settings.current_user_id = user_id
        self.settings.reviewer_name = target["displayName"]
        user = self.refresh_local_user()
        return {"currentUserId": user["userId"], "displayName": user["displayName"], "role": user.get("role")}

    # -- the team hub, device side (#80) -----------------------------------

    def _hub_client(self):
        from tc_ai_bridge.hub_sync import HubClient

        url = self.settings.hub_url
        if not url:
            raise ProjectError("This device has not joined a hub.")
        return HubClient(url, self.settings.get_hub_token(), transport=getattr(self, "_hub_transport", None))

    def hub_status(self) -> dict[str, Any]:
        project = self.project
        link = self.settings.hub_links.get(str(project.path)) if project is not None else None
        state = None
        conflicts = 0
        if project is not None and link:
            state = project.workbench.sync_state(link)
            conflicts = len(project.workbench.sync_conflicts(link))
        thread = getattr(self, "_hub_thread", None)
        return {
            "joined": bool(self.settings.hub_url and self.settings.get_hub_token()),
            "url": self.settings.hub_url, "identity": self.settings.hub_identity,
            "linkedHubProjectId": link or "", "sync": state, "openConflicts": conflicts,
            "syncing": bool(thread is not None and thread.is_alive() and getattr(self, "_hub_busy", False)),
            "server": self._hub_server_view(),
        }

    def hub_join(self, url: str, join_code: str, display_name: str) -> dict[str, Any]:
        from tc_ai_bridge.hub_sync import HubClient, HubError

        name = str(display_name or "").strip() or self.local_user()["displayName"]
        try:
            client = HubClient(url, transport=getattr(self, "_hub_transport", None))
            # #81: the hub keeps this device's own stable user id, so an
            # assignment made on the dashboard is "my work" here.
            joined = client.join(join_code, name, self.workspace.get_or_create_device_id(),
                                 user_id=self.local_user()["userId"])
        except HubError as exc:
            raise ProjectError(str(exc)) from exc
        self.settings.set_hub(url, str(joined.get("token") or ""), {
            "userId": joined.get("userId"), "displayName": joined.get("displayName"), "role": joined.get("role"),
        })
        self._start_hub_thread()
        return self.hub_status()

    def hub_leave(self) -> dict[str, Any]:
        self.settings.clear_hub()
        return self.hub_status()

    def hub_link(self) -> dict[str, Any]:
        """Link the open book to the hub. The first device registers it under
        its own project id; a later device adopts that id so row ids match
        everywhere, which it may do only while it has nothing synced under its
        old id (DECISIONS 2026-10-15)."""
        from tc_ai_bridge.hub_sync import SYNCED_TABLES, HubError

        self._require_project()
        project = self.project
        local_id = project.workbench_identity.project_id
        sha = str(((project.import_metadata() or {}).get("source") or {}).get("sha256") or "") \
            if hasattr(project, "import_metadata") else ""
        if not sha:
            imported = project.path / ".bridge" / "import.json"
            try:
                sha = str(json.loads(imported.read_text(encoding="utf-8-sig")).get("source", {}).get("sha256") or "")
            except (OSError, ValueError):
                sha = ""
        if not sha:
            raise ProjectError("This book has no import provenance (.bridge/import.json), so it cannot be linked.")
        try:
            linked = self._hub_client().link(project.book_id, sha, local_id)
        except HubError as exc:
            raise ProjectError(str(exc)) from exc
        hub_id = str(linked.get("hubProjectId") or "")
        if hub_id != local_id:
            synced = sum(
                len(project.workbench.rows(table, project_id=local_id)) for table in SYNCED_TABLES
            )
            if synced:
                raise ProjectError(
                    "This book already holds decisions made before linking, under its own id. "
                    "Link a fresh import of the book instead; nothing has been changed."
                )
            self.project_registry.adopt_project_id(project.path, hub_id)
            path = str(project.path)
            self.open_project(path, await_semantic=True)
        self.settings.set_hub_link(str(self.project.path), hub_id)
        self._start_hub_thread()
        return {**self.hub_status(), "created": bool(linked.get("created"))}

    @staticmethod
    def _mirror_language_qa_overrides(project: TranslationCoreProject) -> list[str]:
        """#277: every pack overrides file of `project` into its project_state
        row, where it differs (a malformed file is left alone). Returns the
        packs written."""
        root = Path(project.path) / OVERRIDES_PATH
        packs = {path.name for path in root.iterdir() if path.is_dir()} if root.is_dir() else set()
        packs |= set(project.language_qa_overrides_states())
        written = []
        for pack in sorted(packs):
            document, problems = load_project_overrides(project.path, pack)
            if not problems and project.save_language_qa_overrides_state(pack, document):
                written.append(pack)
        return written

    def _apply_pulled_language_qa_overrides(self, project: TranslationCoreProject) -> list[str]:
        """#277: after a pull, write each pack's overrides file where its
        project_state row now differs, as the dialog would have, and have the
        dispatcher rebind Language QA on its next request (this runs on the
        hub thread). A conflicted row is not applied by the pull, so its file
        stays as it was. Returns the packs rewritten."""
        rewritten = []
        for pack, document in project.language_qa_overrides_states().items():
            on_disk, problems = load_project_overrides(project.path, pack)
            if not problems and (on_disk or None) == document:
                continue
            path = overrides_path(project.path, pack)
            if document is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_name(f".overrides-{uuid.uuid4().hex}.json")
                temp.write_text(json.dumps(document, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                encoding="utf-8")
                os.replace(temp, path)
            rewritten.append(pack)
        if rewritten:
            self._language_qa_rebind_paths.add(str(project.path))
        return rewritten

    def hub_sync_once(self) -> dict[str, Any]:
        """One push-and-pull for the open book, on the calling thread."""
        from tc_ai_bridge.hub_sync import HubError, sync_project

        project = self.project
        if project is None:
            return {"skipped": "no project"}
        link = self.settings.hub_links.get(str(project.path))
        if not link or not self.settings.hub_url:
            return {"skipped": "not linked"}
        try:
            # #277: a file written before the row existed, or by hand, travels too.
            self._mirror_language_qa_overrides(project)
        except Exception as exc:  # noqa: BLE001 -- never fails the sync
            _trace(f"language QA overrides not mirrored: {exc}")
        try:
            client = self._hub_client()
            result = sync_project(project.workbench, client, link)
        except HubError as exc:
            return {"error": str(exc)}
        try:
            result["languageQaOverrides"] = self._apply_pulled_language_qa_overrides(project)
        except Exception as exc:  # noqa: BLE001
            result["languageQaOverridesError"] = str(exc)
        try:
            # Pulled assignments change what "My work" shows (#240's cache).
            project.sync_assignments_cache()
        except Exception:  # noqa: BLE001
            pass
        try:
            # #81: the dashboard's progress line. Derived and display-only:
            # it never travels back to a device.
            rollup = project.load_progress_rollup()
            # Recomputed rather than read: a book no check job has touched yet
            # has no totals row, and the dashboard still needs its chapter
            # and verse counts.
            self._recompute_progress_totals(project, rollup)
            client.post_progress(link, {
                "bookId": project.book_id, "bookName": project.summary.book_name,
                "projectName": str((project.manifest.get("bridge_project") or {}).get("name") or ""),
                "chapters": list(project.chapters()), "totals": dict(rollup.get("totals") or {}),
            })
        except Exception as exc:  # noqa: BLE001 -- a snapshot failure never fails the sync
            result["progressError"] = str(exc)
        return result

    def hub_sync_now(self) -> dict[str, Any]:
        """Wake the sync thread; never waits on the network."""
        self._start_hub_thread()
        event = getattr(self, "_hub_wake", None)
        if event is not None:
            event.set()
        return self.hub_status()

    def hub_conflicts(self) -> dict[str, Any]:
        self._require_project()
        link = self.settings.hub_links.get(str(self.project.path))
        conflicts = self.project.workbench.sync_conflicts(link) if link else []
        names = self.workspace.user_display_names()
        for item in conflicts:
            item["theirActorName"] = names.get(item["theirActorId"], "")
        return {"hubProjectId": link or "", "conflicts": conflicts}

    def hub_resolve_conflict(self, conflict_id: int, resolution: str) -> dict[str, Any]:
        self._require_project()
        if resolution not in {"kept-mine", "redecided"}:
            raise ProjectError("A conflict is settled by keeping your own decision or by deciding again.")
        self.project.workbench.resolve_sync_conflict(int(conflict_id), resolution)
        return self.hub_conflicts()

    # -- a hub hosted on this machine (#46, DECISIONS 2026-10-23) ------------

    HUB_DEFAULT_PORT = 8765
    HUB_START_TIMEOUT_SECONDS = 30.0

    def _hub_server_state(self) -> dict[str, Any]:
        state = getattr(self, "_hub_server", None)
        if state is None:
            self._hub_server_lock = threading.Lock()
            self._hub_server_proc = None
            state = self._hub_server = {
                "state": "stopped", "pid": None, "host": "", "port": self.HUB_DEFAULT_PORT,
                "dataDir": "", "startedAt": None, "error": None,
            }
        return state

    @staticmethod
    def _port_in_use(port: int) -> bool:
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            # A listener on loopback accepts in about a millisecond; a closed
            # port on Windows waits out the whole timeout, and hub.status
            # pays it.
            sock.settimeout(0.1)
            return sock.connect_ex(("127.0.0.1", int(port))) == 0

    def _hub_server_view(self) -> dict[str, Any]:
        """What Settings > Team shows about a hub on this machine. Local checks
        only: the child's exit code and a loopback connect, never the network."""
        import socket

        from tc_ai_bridge.secret_store import hub_data_dir

        state = self._hub_server_state()
        with self._hub_server_lock:
            proc = self._hub_server_proc
            # A child that dies while starting is the start watcher's to
            # report, with its log; here only a running hub that vanished.
            if proc is not None and state["state"] == "running" and proc.poll() is not None:
                state.update(state="stopped", error=f"The hub stopped (exit code {proc.returncode}).")
                self._hub_server_proc = None
            view = dict(state)
        port = int(view["port"])
        data_dir = Path(view["dataDir"] or hub_data_dir())
        code = None
        try:
            code = (data_dir / "admin-join-code.txt").read_text(encoding="utf-8").splitlines()[0].strip() or None
        except (OSError, IndexError):
            pass
        view.update(
            url=f"http://127.0.0.1:{port}",
            lanUrl=f"http://{socket.gethostname()}:{port}",
            dataDir=str(data_dir),
            adminJoinCode=code if view["state"] == "running" else None,
            portInUse=view["state"] != "running" and self._port_in_use(port),
            autostart=self.settings.hub_server_autostart,
        )
        return view

    @staticmethod
    def hub_serve_command(host: str, port: int, data_dir: str, parent_pid: int) -> list[str]:
        """The frozen exe re-invokes itself with --serve; from source it is
        `python main.py --serve`."""
        args = ["--serve", "--data-dir", str(data_dir), "--host", str(host), "--port", str(int(port)),
                "--parent-pid", str(int(parent_pid))]
        if getattr(sys, "frozen", False):
            return [sys.executable, *args]
        return [sys.executable, str(Path(__file__).resolve().parent / "main.py"), *args]

    def hub_start(self, host: str = "0.0.0.0", port: int = HUB_DEFAULT_PORT, data_dir: str = "") -> dict[str, Any]:
        """Start a hub as this engine's child. Returns at once with state
        `starting`; a watcher thread moves it to `running` once /health
        answers, or `failed` with the end of hub.log."""
        import subprocess

        from tc_ai_bridge.secret_store import hub_data_dir

        state = self._hub_server_state()
        with self._hub_server_lock:
            if state["state"] in {"starting", "running"}:
                raise ProjectError(f"A hub is already running here on port {state['port']}.")
            if self._port_in_use(port):
                raise ProjectError(f"Something on this machine already answers on port {int(port)}, "
                                   "probably a hub. Join it instead.")
            root = Path(data_dir) if data_dir else hub_data_dir()
            root.mkdir(parents=True, exist_ok=True)
            log_path = root / "hub.log"
            # The child must never write to this engine's stdout: that is the
            # JSON-lines pipe to the shell, and serve() prints a banner.
            log = log_path.open("a", encoding="utf-8")
            try:
                proc = subprocess.Popen(
                    self.hub_serve_command(host, port, str(root), os.getpid()),
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    cwd=None if getattr(sys, "frozen", False) else str(Path(__file__).resolve().parent),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as exc:
                log.close()
                raise ProjectError(f"The hub could not be started: {exc}") from exc
            log.close()
            self._hub_server_proc = proc
            state.update(state="starting", pid=proc.pid, host=str(host), port=int(port), dataDir=str(root),
                         startedAt=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), error=None)
        if not getattr(self, "_hub_server_atexit", False):
            # Closing Bridge ends the hub but keeps autostart: hub_stop() is
            # the person's choice, this is not.
            atexit.register(self._kill_hub_on_exit)
            self._hub_server_atexit = True
        threading.Thread(target=self._watch_hub_start, args=(proc, log_path), name="bridge-hub-start",
                         daemon=True).start()
        return self.hub_status()

    def _watch_hub_start(self, proc: Any, log_path: Path) -> None:
        from tc_ai_bridge.hub_sync import probe_hub

        state = self._hub_server_state()
        deadline = time.monotonic() + self.HUB_START_TIMEOUT_SECONDS
        url = f"http://127.0.0.1:{state['port']}"
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                self._hub_start_ended(proc, "failed", self._hub_log_tail(log_path)
                                      or f"The hub exited at once (exit code {proc.returncode}).")
                return
            if probe_hub(url, timeout=1.0, transport=getattr(self, "_hub_transport", None))["reachable"]:
                # Saved before the state flips, so whoever sees `running`
                # also sees autostart.
                self.settings.set_hub_server_autostart(True)
                self._hub_start_ended(proc, "running", None)
                return
            time.sleep(0.25)
        self._hub_start_ended(proc, "failed", "The hub did not answer within "
                              f"{int(self.HUB_START_TIMEOUT_SECONDS)} s. {self._hub_log_tail(log_path)}".strip())
        self._kill_hub_tree(proc)

    def _hub_start_ended(self, proc: Any, outcome: str, error: str | None) -> None:
        state = self._hub_server_state()
        with self._hub_server_lock:
            if self._hub_server_proc is not proc or state["state"] != "starting":
                return  # stopped meanwhile
            state.update(state=outcome, error=error)
            if outcome == "failed":
                self._hub_server_proc = None

    @staticmethod
    def _hub_log_tail(log_path: Path, lines: int = 20) -> str:
        try:
            return "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
        except OSError:
            return ""

    @staticmethod
    def _kill_hub_tree(proc: Any) -> None:
        import subprocess

        if proc.poll() is not None:
            return
        if os.name == "nt":
            # A tree kill, as the shell does for this engine (CLAUDE.md gotcha
            # 13): the onefile bootloader's Python child holds the port.
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            proc.terminate()
        try:
            proc.wait(5)
        except Exception:  # noqa: BLE001 -- best effort; --parent-pid is the backstop
            proc.kill()

    def _kill_hub_on_exit(self) -> None:
        proc = getattr(self, "_hub_server_proc", None)
        if proc is not None:
            self._kill_hub_tree(proc)

    def hub_stop(self) -> dict[str, Any]:
        """Stop the hub this engine started; a hub started any other way is
        not this device's to stop. Idempotent."""
        state = self._hub_server_state()
        with self._hub_server_lock:
            proc = self._hub_server_proc
            self._hub_server_proc = None
            state.update(state="stopped", pid=None, error=None)
        if proc is not None:
            self._kill_hub_tree(proc)
        self.settings.set_hub_server_autostart(False)
        return self.hub_status()

    def hub_probe(self, url: str) -> dict[str, Any]:
        from tc_ai_bridge.hub_sync import HubError, probe_hub

        try:
            return probe_hub(str(url or "").strip(), transport=getattr(self, "_hub_transport", None))
        except HubError as exc:
            raise ProjectError(str(exc)) from exc

    HUB_SYNC_INTERVAL_SECONDS = 60.0

    def _start_hub_thread(self) -> None:
        """A slow daemon poll while a hub is configured. It never holds the
        dispatcher, and an unreachable hub costs only a recorded error."""
        if not self.settings.hub_url:
            return
        thread = getattr(self, "_hub_thread", None)
        if thread is not None and thread.is_alive():
            return
        self._hub_wake = threading.Event()

        def loop() -> None:
            while self.settings.hub_url:
                self._hub_busy = True
                try:
                    self.hub_sync_once()
                except Exception as exc:  # noqa: BLE001 -- the loop must survive anything
                    _trace(f"hub sync failed: {exc}")
                finally:
                    self._hub_busy = False
                self._hub_wake.wait(self.HUB_SYNC_INTERVAL_SECONDS)
                self._hub_wake.clear()

        self._hub_thread = threading.Thread(target=loop, name="bridge-hub-sync", daemon=True)
        self._hub_thread.start()

    # -- assignments (#240) ------------------------------------------------

    def _assignment_view(self, assignment: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
        assignee = str(assignment.get("assigneeId") or "")
        known = names.get(assignee, "") if assignee else ""
        return {**assignment, "assigneeName": known or str(assignment.get("assigneeName") or "")}

    def assignments_list(self) -> dict[str, Any]:
        self._require_project()
        names = self.workspace.user_display_names()
        return {
            "bookId": self.project.book_id, "path": str(self.project.path),
            "assignments": [self._assignment_view(a, names) for a in self.project.list_assignments()],
        }

    def assignments_set(self, chapter: str, user_id: str) -> dict[str, Any]:
        self._require_project()
        user = self.workspace.get_user(user_id)
        if user is None or not user["active"]:
            raise ProjectError("Choose an active user to assign to.")
        self.project.set_assignment(chapter, user_id, assigned_by=self.current_actor_id(),
                                    assignee_name=str(user.get("displayName") or ""))
        return self.assignments_list()

    def assignments_clear(self, chapter: str) -> dict[str, Any]:
        self._require_project()
        self.project.clear_assignment(chapter)
        return self.assignments_list()

    def _needs_user_choice(self) -> bool:
        active = [u for u in self.workspace.list_users() if u["active"]]
        return len(active) > 1 and not self.settings.current_user_id

    def refresh_local_user(self) -> dict[str, str]:
        """Re-read the local user (a role change, #236; a rename or a switch,
        #237). The cached dict is what authorize() reads on every request."""
        self._local_user = None
        return self.local_user()

    def _authorize(self, method: str, params: Any) -> None:
        """Before every method (#236): the signed-in user's role must allow
        the method's action, and the request may not name its own actor
        (#183). A method missing from the table is refused rather than let
        through; the pinning test keeps the table total."""
        refuse_named_actor(params if isinstance(params, dict) else None)
        try:
            action = action_for_method(method)
        except KeyError:
            raise AuthorizationError(f"'{method}' is not a classified method; refusing it.") from None
        authorize(self.local_user(), self.project, action)

    def current_actor_id(self) -> str:
        """The stable `user_id` to stamp on a write.

        Not the display name. Writes used to record `settings.reviewer_name`,
        so renaming yourself in Settings left your old rows under the old name
        and new rows under the new one -- the same person appearing as two
        actors, with no way to tell they were one. The id never changes, so a
        rename re-labels everything that person has ever written.
        """
        return self.local_user()["userId"]

    # -- lifecycle ------------------------------------------------------

    def info(self) -> dict[str, Any]:
        return {
            "bridgeVersion": BRIDGE_VERSION,
            # V11-011: the only prior way to confirm what's actually running
            # was Windows' "Installed apps" list, which reports what was
            # installed, not what this process loaded. Both values come from
            # the same constants everything else in this process already
            # uses (BRIDGE_VERSION, DATABASE_SCHEMA_VERSION) -- no separate
            # build-stamped source of truth exists to read a commit id from.
            "companionSchemaVersion": DATABASE_SCHEMA_VERSION,
            "projectOpen": self.project is not None,
            "greekRoom": self.greek_room.info(),
            # #338: None after a healthy open of workspace.sqlite3.
            "workspaceRecovery": self._workspace_recovery,
        }

    def start_background_warmup(self) -> None:
        # #338: a hub-joined install re-pulls users and roles after a
        # recovery, off the dispatcher: the desktop never waits on the hub.
        if self._workspace_recovery and self._workspace_recovery.get("hubRepull", {}).get("state") == "pending":
            threading.Thread(target=self._hub_repull_users, name="bridge-recovery-repull", daemon=True).start()
        # #80: resume the hub poll on a device that had joined one.
        try:
            self._start_hub_thread()
        except Exception:  # noqa: BLE001 -- never let the hub delay startup
            pass
        # #46: a hub this device started and did not stop comes back with it.
        if self.settings.hub_server_autostart:
            try:
                self.hub_start()
            except Exception as exc:  # noqa: BLE001 -- the reason shows in Settings > Team
                _trace(f"hub autostart failed: {exc}")
        """Slow loads, started off the dispatcher once the sidecar is ready
        (main.py only: tests that build a BridgeEngine never pay them). Today:
        uroman for the names check, which engine.info used to build, ~5 s
        with nothing else answered (#242)."""
        self.greek_room.preload_async()

    @property
    def passage_semantic_runtime(self) -> PassageSemanticRuntime | None:
        self._await_semantic_runtime()
        return self._passage_semantic_runtime_value

    @passage_semantic_runtime.setter
    def passage_semantic_runtime(self, runtime: PassageSemanticRuntime | None) -> None:
        self._passage_semantic_runtime_value = runtime

    def _await_semantic_runtime(self, timeout: float | None = None) -> bool:
        """Block until the in-flight runtime build (if any) has ended. The
        build thread itself never waits: the runtime's constructor reads the
        project, whose own property calls back here."""
        if threading.current_thread() is self._semantic_build_thread:
            return True
        return self._semantic_build_done.wait(timeout)

    def semantic_runtime_pending(self) -> bool:
        return not self._semantic_build_done.is_set()

    def open_project(self, path: str, project_id: str = "", *, await_semantic: bool = False,
                     prepare_in_background: bool = False) -> dict[str, Any]:
        """project.open. Returns once the translationCore project is loaded and
        registered; the PassageSemanticRuntime is built on a worker afterwards
        (#112 step two) and `passageSemantic` on the result says `BUILDING`.
        `awaitSemantic` (scripts, tests) waits for that build before returning,
        which is what every open did before.

        A lazy sibling of a collection (never opened since the import) is
        normalised first. With `prepareInBackground` (the desktop client) that
        runs as an import job on a worker and this returns at once with
        `{"state": "preparing", "jobId": ...}`; the client polls
        `project.import.status` and opens again when it has succeeded (#210:
        inline it held the single request thread for a minute on a 66-book
        Bible while a check ran, and every status poll behind it timed out).
        Without the flag it runs inline, as it always did.
        """
        if prepare_in_background and lazy_import_pending(path):
            return self.start_prepare(path)
        # A build still running for the outgoing project must end before that
        # project is replaced, or it would attach to the wrong one.
        self._await_semantic_runtime()
        self._usfm_findings_by_book.clear()
        self._usfm_errors_by_book.clear()
        self._names_findings_by_book.clear()
        self._names_errors_by_book.clear()
        self._consistency_findings_by_book.clear()
        self._corpus_stats_by_book.clear()
        timer = _PhaseTimer()
        materialize_lazy_project(path)
        timer.mark("materialize_lazy")
        ensure_bridge_original_language(path)
        timer.mark("original_language")
        candidate = TranslationCoreProject(path, workspace=self.workspace, reviewer_name=self.settings.reviewer_name)
        timer.mark("load_project")
        if project_id:
            existing = self.project_registry.get(project_id)
            if existing:
                existing_book = str(existing.get("bookId") or "").lower()
                existing_language = str(existing.get("targetLanguageId") or "").lower()
                candidate_target = candidate.manifest.get("target_language", {})
                candidate_language = str(
                    candidate_target.get("id") or "" if isinstance(candidate_target, dict) else ""
                ).lower()
                if existing_book and existing_book != candidate.book_id.lower():
                    raise ProjectError(
                        f"The selected folder is {candidate.book_id.upper()}, but the missing "
                        f"project is {existing_book.upper()}. Choose the original project folder."
                    )
                if existing_language and candidate_language and existing_language != candidate_language:
                    raise ProjectError(
                        "The selected folder has a different target language from the missing project."
                    )
        try:
            registered = self.project_registry.register(
                path, touch=True, project_id=project_id, opened_by=self.current_actor_id(),
            )
        except ProjectIdentityError as exc:
            raise ProjectError(str(exc)) from exc
        timer.mark("register")
        self._reference_key = str(registered.get("collectionId") or registered.get("projectId") or "")
        if not getattr(self, '_active_session', ''):  # #79: the scan follows the desktop session only
            self._language_qa.unbind()
        # #113: the outgoing project lets go of its database files first.
        if self.project is not candidate:
            self._close_project_db_handles()
        self.project = candidate
        self._attach_paratext(candidate.path)
        self._note_outbox_work()
        self.passage_semantic_runtime = None
        self._correction_application_service = None
        self._correction_affected_analysis_service = None
        self._correction_verification_service = None
        # Filesystem recovery must precede semantic initialization. Otherwise
        # the semantic runtime could fingerprint a partially written chapter
        # that the translationCore journal then rolls back.
        tc_recovery = candidate.recover_incomplete_transactions()
        timer.mark("tc_recovery")
        recovery_failed = any(
            str(item.get("status") or "") == "recovery_required"
            for item in tc_recovery
        )
        # The workspace progress cache is repaired on every open, after
        # recovery (which may roll back what it would otherwise have cached).
        # A cache problem must not make the project unopenable -- the record
        # is the workbench, the cache is a copy -- but it must not vanish
        # either, so it comes back on the open result.
        try:
            progress_cache = {"state": candidate.sync_progress_cache()}
        except Exception as exc:
            progress_cache = {"state": "error", "error": str(exc)}
        try:
            candidate.sync_assignments_cache()  # #240, same discipline, same reason
        except Exception:  # noqa: BLE001 -- a cache problem never blocks an open
            pass
        timer.mark("progress_cache")
        if recovery_failed:
            self._passage_semantic_status = {
                "available": False, "readOnly": True,
                "state": "RECOVERY_REQUIRED",
                "correctionWritesBlocked": True,
                "translationCoreRecovery": tc_recovery,
                "error": "An incomplete translationCore filesystem transaction could not be rolled back safely.",
            }
            info = self._project_info()
            siblings = collection_projects(path)
            if siblings:
                info["importedProjects"] = siblings
            info.update({
                "projectId": registered["projectId"],
                "collectionId": registered.get("collectionId", ""),
                "managed": registered.get("managed", False),
                "passageSemantic": dict(self._passage_semantic_status),
                "progressCache": progress_cache,
            })
            timer.mark("project_info")
            _trace(f"project.open {candidate.book_id} RECOVERY_REQUIRED {timer.summary()}")
            if not getattr(self, '_active_session', ''):  # #79: the scan follows the desktop session only
                self._bind_language_qa(candidate, blocked_reason="Project recovery requires attention.")
            return info
        self._passage_semantic_status = {
            "available": False, "readOnly": True, "state": "BUILDING",
        }
        candidate.expect_passage_semantic_runtime(self._await_semantic_runtime)
        self._semantic_build_done.clear()
        self._semantic_build_thread = threading.Thread(
            target=self._build_semantic_runtime,
            args=(candidate, str(registered["projectId"]), tc_recovery),
            name=f"bridge-semantic-{candidate.book_id}", daemon=True,
        )
        self._semantic_build_thread.start()
        if await_semantic:
            self._await_semantic_runtime()
            timer.mark("semantic_runtime")
        info = self._project_info()
        siblings = collection_projects(path)
        if siblings:
            info["importedProjects"] = siblings
        info.update({
            "projectId": registered["projectId"],
            "collectionId": registered.get("collectionId", ""),
            "managed": registered.get("managed", False),
            "passageSemantic": dict(self._passage_semantic_status),
            "progressCache": progress_cache,
            "workspaceRecovery": self._workspace_recovery,
        })
        timer.mark("project_info")
        _trace(f"project.open {candidate.book_id} {timer.summary()}")
        if not getattr(self, '_active_session', ''):  # #79: the scan follows the desktop session only
            self._bind_language_qa(candidate)
        # Rebuilt from the book's decisions on first use: anything recorded
        # while the book was closed (an import, another device) is picked up.
        self._housestyle_learner.forget(str(candidate.path))
        return info

    def _build_semantic_runtime(self, candidate: TranslationCoreProject, project_id: str,
                                tc_recovery: list[dict[str, Any]]) -> None:
        """The worker half of project.open (#112 step two). Same outcome as
        the old inline build: READY with the runtime attached, or
        RECOVERY_REQUIRED with the diagnostic and Scripture/tC access intact.
        Attaches to `candidate` only; open_project waits for this thread
        before it replaces the project, so there is no other project to
        attach to by mistake."""
        started = time.perf_counter()
        try:
            runtime = PassageSemanticRuntime(candidate, project_id, actor_id=self.current_actor_id())
            self._passage_semantic_runtime_value = runtime
            self._correction_application_service = CorrectionApplicationService(runtime, self.edit_verse)
            self._analysis_jobs.bind_runtime(runtime)
            self._correction_affected_analysis_service = CorrectionAffectedAnalysisService(
                runtime, self._analysis_jobs,
            )
            self._correction_verification_service = CorrectionVerificationService(
                runtime, self._analysis_jobs,
            )
            self._passage_semantic_status = {
                "state": "READY", **runtime.status(),
                "translationCoreRecovery": tc_recovery,
            }
            _trace(
                f"project.open {candidate.book_id} semantic_runtime total={time.perf_counter() - started:.2f}s"
                f" [{runtime.init_timing_summary()}]"
            )
        except Exception as exc:  # noqa: BLE001 -- the diagnostic is the result
            # Scripture/tC access remains fully usable. Semantic APIs expose the
            # recovery diagnostic rather than making project.open fail.
            runtime = None
            self._passage_semantic_runtime_value = None
            self._passage_semantic_status = {
                "available": False, "readOnly": True,
                "state": "RECOVERY_REQUIRED", "error": str(exc),
            }
            _trace(f"project.open {candidate.book_id} semantic_runtime FAILED {exc}")
        finally:
            # This thread is done with both databases: let go of its pooled
            # connections now (#113), not when the pool next notices a dead
            # thread -- on Windows an open handle blocks a move or delete of
            # the project folder that a caller may do right after the open.
            for holder in (runtime, candidate):
                try:
                    if holder is not None:
                        holder.release_thread_db_handles()
                except Exception:  # noqa: BLE001
                    pass
            # Attach before releasing the waiters: a reader that wakes must
            # see the final value, never the pre-build None.
            candidate.attach_passage_semantic_runtime(runtime)
            self._semantic_build_done.set()

    # The totals the list sums per collection (#238): the shape
    # `_recompute_progress_totals` writes, less the finding counts.
    _LIST_PROGRESS_KEYS = (
        "chapterCount", "checkedChapterCount", "verseCount", "checkedVerseCount", "reviewedVerseCount",
        "alignedVerseCount", "alignedKnownVerseCount", "languageQaCheckedVerseCount", "languageQaCleanVerseCount",
    )

    def list_projects(self) -> dict[str, Any]:
        """project.list: one row per project or collection, with the cached
        progress summed over the collection's books (#238) and who opened it
        last, from the workspace alone -- no project database is opened."""
        rows = self.project_registry.list_projects(collapse_collections=True, include_conflicts=True)
        all_entries = self.project_registry.list_projects(refresh_managed=False)
        by_collection: dict[str, list[dict[str, Any]]] = {}
        for entry in all_entries:
            collection_id = str(entry.get("collectionId") or "")
            if collection_id:
                by_collection.setdefault(collection_id, []).append(entry)
        keys = [str(entry.get("pathKey") or "") for entry in all_entries if entry.get("pathKey")]
        cached = self.workspace.progress_cache_by_keys(keys) if keys else {}
        names = self.workspace.user_display_names()
        for row in rows:
            collection_id = str(row.get("collectionId") or "")
            members = by_collection.get(collection_id) or [row]
            totals = {key: 0 for key in self._LIST_PROGRESS_KEYS}
            counted = 0
            for member in members:
                hit = cached.get(str(member.get("pathKey") or ""))
                if not hit:
                    continue
                counted += 1
                member_totals = hit.get("totals") if isinstance(hit.get("totals"), dict) else {}
                for key in self._LIST_PROGRESS_KEYS:
                    value = member_totals.get(key)
                    if isinstance(value, (int, float)):
                        totals[key] += int(value)
            row["progress"] = {**totals, "booksWithProgress": counted} if counted else None
            # The collection's latest open, whoever did it, so a sibling opened
            # yesterday is not hidden behind a representative opened last month.
            latest = max(
                (m for m in members if m.get("lastOpenedAt")),
                key=lambda m: str(m.get("lastOpenedAt") or ""), default=None,
            )
            if latest is not None:
                row["lastOpenedAt"] = latest.get("lastOpenedAt")
                row["lastOpenedBy"] = latest.get("lastOpenedBy") or ""
            opened_by = str(row.get("lastOpenedBy") or "")
            row["lastOpenedByName"] = names.get(opened_by, "") if opened_by else ""
        return {"projects": rows}

    def rename_project(self, project_id: str, name: str) -> dict[str, Any]:
        if not project_id:
            raise ProjectError("projectId is required")
        if self.project_registry.get(project_id) is None:
            raise ProjectError("Project not found")
        changed = self.project_registry.rename(project_id, name)
        return {"projectId": project_id, "displayName": str(name or "").strip(), "books": len(changed)}

    def set_project_archived(self, project_id: str, archived: bool) -> dict[str, Any]:
        if not project_id:
            raise ProjectError("projectId is required")
        if self.project_registry.get(project_id) is None:
            raise ProjectError("Project not found")
        changed = self.project_registry.set_archived(project_id, archived)
        return {"projectId": project_id, "archived": archived, "books": len(changed)}

    def list_book_progress(self) -> dict[str, Any]:
        """Progress rollups for every book in the currently open collection,
        for the project dashboard. Lazy siblings are never materialized just
        to compute stats — their progress comes back null and the frontend
        renders a distinct 'not yet opened' state.

        Reads the workspace `project_progress_cache` in one query rather than
        each sibling's own workbench database (#77): a 66-book Bible would
        otherwise mean opening 66 SQLite files to draw one dashboard. A
        materialized sibling with no cache entry (the workspace database was
        reset, or the folder came from another machine) is peeked read-only
        once and its entry written, so the next call is one query again.
        """
        self._require_project()
        siblings = collection_projects(str(self.project.path))
        if not siblings:
            siblings = [{
                "path": str(self.project.path), "bookId": self.project.book_id,
                "bookName": self.project.summary.book_name, "lazy": False,
            }]
        rows: list[tuple[dict[str, Any], Path, bool, bool, str]] = []
        for entry in siblings:
            path = Path(str(entry.get("path") or ""))
            lazy = bool(entry.get("lazy"))
            missing = not path.is_dir()
            key = project_path_key(path) if not lazy and not missing else ""
            rows.append((entry, path, lazy, missing, key))
        cached = self.workspace.progress_cache_by_keys([key for *_, key in rows if key])
        # #240: the dashboard's "My work" needs every book's assignments, from
        # the cache in one query, never a sibling's database.
        assignment_cache = self.workspace.assignments_cache_by_keys([key for *_, key in rows if key])
        names = self.workspace.user_display_names()
        refill: list[dict[str, Any]] = []
        books: list[dict[str, Any]] = []
        for entry, path, lazy, missing, key in rows:
            progress = None
            if key:
                hit = cached.get(key)
                if hit is None:
                    peeked = peek_progress_totals(path)
                    if peeked is not None:
                        refill.append({**peeked, "projectPath": path})
                        hit = peeked
                if hit is not None:
                    progress = {**hit["totals"], "updatedAt": hit["updatedAt"]}
            books.append({
                "assignments": [
                    self._assignment_view(a, names)
                    for a in (assignment_cache.get(key, {}).get("assignments", []) if key else [])
                ],
                "path": str(path), "bookId": str(entry.get("bookId") or ""),
                "bookName": str(entry.get("bookName") or ""), "lazy": lazy,
                "missing": missing, "progress": progress,
            })
        # Written after the walk, as one commit: a cold cache on a fully
        # opened Bible is 66 peeks, and one fsync rather than 66.
        self.workspace.upsert_progress_cache_many(refill)
        return {"books": books}

    def forget_project(self, project_id: str) -> dict[str, Any]:
        if not project_id:
            raise ProjectError("projectId is required")
        paths = [str(entry.get("path") or "") for entry in self.project_registry.group_entries(project_id)]
        forgotten = self.project_registry.forget(project_id)
        if forgotten:
            self.workspace.forget_progress_cache([path for path in paths if path])
            self.workspace.forget_assignments_cache([path for path in paths if path])
        return {"forgotten": forgotten}

    def delete_project(self, project_id: str) -> dict[str, Any]:
        if not project_id:
            raise ProjectError("projectId is required")
        entry = self.project_registry.get(project_id)
        if entry is None:
            raise ProjectError("Project not found")
        managed = bool(entry.get("managed"))
        self.workspace.forget_progress_cache([
            str(sibling.get("path") or "") for sibling in self.project_registry.group_entries(project_id)
            if sibling.get("path")
        ])
        if managed:
            # #113: a pooled handle on the open project's databases would make
            # the rmtree below fail on Windows; let go of them first.
            self._close_project_db_handles()
            managed_root = self.project_registry.managed_root
            for sibling in self.project_registry.group_entries(project_id):
                sibling_path = Path(str(sibling.get("path") or ""))
                if not sibling_path.exists():
                    continue
                resolved = sibling_path.resolve(strict=False)
                if resolved != managed_root and managed_root not in resolved.parents:
                    continue
                shutil.rmtree(resolved, ignore_errors=True)
        forgotten = self.project_registry.forget(project_id)
        return {"deleted": forgotten, "managed": managed}

    def _project_info(self) -> dict[str, Any]:
        self._require_project()
        summary = self.project.summary  # property, not a method
        target = self.project.manifest.get("target_language", {})
        resource = self.project.manifest.get("resource", {})
        bridge_project = self.project.manifest.get("bridge_project", {})
        original_language = resource_inventory(self.project.book_id)
        project_original_language = self.project.manifest.get("bridge_original_language", {})
        project_original_version = str(
            self.project.manifest.get("tc_orig_lang_check_version_wordAlignment") or ""
        )
        original_language.update({
            "projectVersion": project_original_version,
            "projectResource": project_original_language,
            "versionMismatch": bool(
                isinstance(project_original_language, dict)
                and project_original_language
                and (
                    str(project_original_language.get("version") or "") != str(original_language.get("version") or "")
                    or str(project_original_language.get("commit") or "") != str(original_language.get("commit") or "")
                )
            ),
        })
        return {
            "path": str(summary.path),
            "bookId": summary.book_id,
            "bookName": summary.book_name,
            "targetLanguage": summary.target_language,
            "targetLanguageId": str(target.get("id") or "") if isinstance(target, dict) else "",
            "targetLanguageDirection": str(target.get("direction") or "") if isinstance(target, dict) else "",
            "projectName": str(bridge_project.get("name") or summary.book_name) if isinstance(bridge_project, dict) else summary.book_name,
            "bibleName": str(resource.get("name") or resource.get("id") or "") if isinstance(resource, dict) else "",
            "tcVersion": summary.tc_version,
            "chapters": self.project.chapters(),
            "checkTypes": self.project.check_types(),
            "originalLanguageResource": original_language,
        }

    def inspect_project_import(self, path: str, metadata: dict[str, Any] | None = None,
                               selected_book_ids: list[str] | None = None) -> dict[str, Any]:
        """Read-only detection/validation used before the metadata form."""
        preview = select_import_books(inspect_import(path), selected_book_ids)
        preview["duplicates"] = self.project_registry.classify(preview, metadata)
        return preview

    def import_project(self, path: str, metadata: dict[str, Any],
                       destination_root: str = "", allow_duplicate: bool = False,
                       selected_book_ids: list[str] | None = None) -> dict[str, Any]:
        """Normalize USFM/SFM, Paratext folders, or tC archives, then open it.

        Existing translationCore state is copied intact. Raw Scripture becomes
        a tC-compatible primary book immediately; other books in a collection
        are copied into application storage and normalized when first opened.
        TranslationNotes/translationWords indexes are prepared by the checking
        job instead of blocking navigation into the editor.
        """
        if not self._import_lock.acquire(blocking=False):
            raise ProjectError("Another project import is already running.")
        try:
            result = self._import_and_register(path, metadata, destination_root, allow_duplicate, selected_book_ids=selected_book_ids)
        finally:
            self._import_lock.release()
        timer = _PhaseTimer()
        # The sync RPC means "everything is done when this returns", scripts
        # and tests rely on that, so it also waits for the semantic runtime
        # (#112 step two); the import job leaves the open to the client.
        info = self.open_project(result["primaryProjectPath"], await_semantic=True)
        timer.mark("open_primary")
        info["import"] = result
        info["importedProjects"] = result["projects"]
        _trace(f"project.import open {timer.summary()}")
        return info

    def _import_and_register(self, path: str, metadata: dict[str, Any], destination_root: str = "",
                             allow_duplicate: bool = False, *,
                             progress: Callable[[dict[str, Any]], None] | None = None,
                             cancel: Callable[[], bool] | None = None,
                             selected_book_ids: list[str] | None = None) -> dict[str, Any]:
        """Inspect, write and register the import; the caller holds _import_lock.

        Never reads or writes self.project, so the import job (#231) runs it on
        a worker thread while the dispatcher keeps answering. The registry is
        locked internally for the same reason. ``progress`` and ``cancel`` are
        import_source's checkpoints; the sync RPC passes neither.
        """
        timer = _PhaseTimer()
        import_checkpoint(progress, cancel, phase="inspect")
        preview = select_import_books(inspect_import(path), selected_book_ids)
        timer.mark("inspect")
        import_checkpoint(progress, cancel, phase="classify", bookCount=len(preview.get("books") or []))
        duplicate = self.project_registry.classify(preview, metadata)
        timer.mark("classify")
        if duplicate["classification"] == "exactDuplicate" and not allow_duplicate:
            raise ProjectError(
                "This source has already been imported. Open the existing project, "
                "or explicitly choose Import as separate copy."
            )
        root = Path(destination_root).resolve() if destination_root else self.project_root
        result = import_source(
            path, root, metadata, progress=progress, cancel=cancel,
            identity_in_use=self.project_registry.identity_in_use,
            **({"selected_book_ids": selected_book_ids} if selected_book_ids is not None else {}),
        )
        timer.mark("import_source")
        # Past import_source the books are on disk; a cancel from here on is
        # too late and is ignored rather than leaving unregistered folders.
        if progress is not None:
            progress({"phase": "register", "bookCount": len(result["projects"])})
        # A folder that is being (re)populated is a new project even at an
        # old path; whatever the cache said about that path is void.
        self.workspace.forget_progress_cache([
            str(imported.get("path") or "") for imported in result["projects"] if imported.get("path")
        ])
        fingerprints = source_fingerprints(preview)
        for imported in result["projects"]:
            book_id = str(imported.get("bookId") or "").lower()
            registered = self.project_registry.register(
                imported["path"],
                source_fingerprint=fingerprints.get(book_id, ""),
                project_id=str(imported.get("projectId") or ""),
                collection_id=str(imported.get("collectionId") or ""),
            )
            imported.update({
                "projectId": registered["projectId"],
                "collectionId": registered.get("collectionId", ""),
            })
        timer.mark("register")
        _trace(f"project.import {len(result['projects'])} book(s) {timer.summary()}")
        return result

    def start_import(self, path: str, metadata: dict[str, Any],
                     destination_root: str = "", allow_duplicate: bool = False,
                       selected_book_ids: list[str] | None = None) -> dict[str, Any]:
        """project.import.start (#231): the same import on a worker thread.

        The import lock is taken here, on the dispatcher, so the sync RPC and
        a second start are refused at once rather than queued; the worker
        releases it when it ends, whichever way it ends.
        """
        if not self._import_lock.acquire(blocking=False):
            raise ProjectError("Another project import is already running.")

        def run(progress: Callable[[dict[str, Any]], None], cancel: Callable[[], bool]) -> dict[str, Any]:
            try:
                return self._import_and_register(
                    path, metadata, destination_root, allow_duplicate, progress=progress, cancel=cancel,
                    selected_book_ids=selected_book_ids,
                )
            finally:
                self._import_lock.release()

        try:
            return self._import_jobs.start(run, source_path=str(path))
        except BaseException:
            self._import_lock.release()
            raise

    def _add_books_target(self, project_id: str) -> dict[str, Any]:
        if not project_id:
            raise ProjectError("projectId is required")
        entry = self.project_registry.get(project_id)
        if entry is None:
            raise ProjectError("Project not found")
        if entry.get("conflict"):
            raise ProjectError("This project's identity is in conflict; resolve that first.")
        path = Path(str(entry.get("path") or ""))
        if not path.is_dir():
            raise ProjectError("Project folder is missing. Locate it first, then add books.")
        return entry

    def inspect_add_books(self, project_id: str, paths: list[str]) -> dict[str, Any]:
        """project.inspectAddBooks: read-only. The books the chosen files or
        folders hold, each flagged `exists` when the project already has it."""
        entry = self._add_books_target(project_id)
        preview = inspect_add_books(str(entry["path"]), list(paths or []))
        preview["projectId"] = project_id
        return preview

    def start_add_books(self, project_id: str, paths: list[str],
                        replace_book_ids: list[str] | None = None) -> dict[str, Any]:
        """project.addBooks.start: add_books on the import job manager, so the
        add is refused while an import runs and polled through
        project.import.status like one. Registers every book of the (possibly
        new) collection when the write has landed, and drops the cached
        progress of a replaced book."""
        entry = self._add_books_target(project_id)
        root = str(entry["path"])
        replace = [str(book_id) for book_id in (replace_book_ids or []) if str(book_id or "").strip()]
        if not self._import_lock.acquire(blocking=False):
            raise ProjectError("Another project import is already running.")

        def run(progress: Callable[[dict[str, Any]], None], cancel: Callable[[], bool]) -> dict[str, Any]:
            try:
                timer = _PhaseTimer()
                if self.project is not None and replace:
                    # A replaced folder may be the open book's (#113): let go of
                    # its database handles before its folder is moved away.
                    # The parse is cached, so this second inspect is cheap.
                    wanted = {book_id.lower() for book_id in replace}
                    replacing = {
                        Path(str(book.get("existingPath") or "")).resolve(strict=False)
                        for book in inspect_add_books(root, list(paths or []))["books"]
                        if book.get("exists") and str(book.get("bookId") or "").lower() in wanted
                    }
                    if Path(str(self.project.path)).resolve(strict=False) in replacing:
                        self._close_project_db_handles()
                result = add_books(root, list(paths or []), replace_book_ids=replace, progress=progress, cancel=cancel)
                timer.mark("add_books")
                progress({"phase": "register", "bookCount": len(result["projects"])})
                replaced_paths = [str(book.get("path") or "") for book in result["replaced"]]
                if replaced_paths:
                    self.workspace.forget_progress_cache(replaced_paths)
                    self.workspace.forget_assignments_cache(replaced_paths)
                for book in result["projects"]:
                    registered = self.project_registry.register(
                        str(book["path"]),
                        project_id=str(book.get("projectId") or ""),
                        collection_id=str(result["collectionId"] or ""),
                    )
                    book.update({"projectId": registered["projectId"], "collectionId": registered.get("collectionId", "")})
                timer.mark("register")
                _trace(f"project.addBooks {len(result['added'])} added, {len(result['replaced'])} replaced {timer.summary()}")
                return result
            finally:
                self._import_lock.release()

        try:
            return self._import_jobs.start(run, source_path=root)
        except BaseException:
            self._import_lock.release()
            raise

    def start_prepare(self, path: str) -> dict[str, Any]:
        """Normalise a lazy sibling on the import job manager (#210). Shares
        the import lock, so it is refused while an import runs, and uses the
        same snapshot (phase "normalize", chapter x of y) the import screen
        already draws."""
        if not self._import_lock.acquire(blocking=False):
            raise ProjectError("Another project import is already running.")

        def run(progress: Callable[[dict[str, Any]], None], cancel: Callable[[], bool]) -> dict[str, Any]:
            try:
                timer = _PhaseTimer()
                materialize_lazy_project(path, progress=progress, cancel=cancel)
                timer.mark("materialize_lazy")
                _trace(f"project.open prepare {Path(path).name} {timer.summary()}")
                return {"path": str(path), "prepared": True}
            finally:
                self._import_lock.release()

        try:
            snapshot = self._import_jobs.start(run, source_path=str(path))
        except BaseException:
            self._import_lock.release()
            raise
        return {"state": "preparing", "path": str(path), "jobId": snapshot["jobId"], "job": snapshot}

    def import_status(self, job_id: str = "") -> dict[str, Any]:
        return self._import_jobs.status(job_id)

    def cancel_import(self, job_id: str = "") -> dict[str, Any]:
        return self._import_jobs.cancel(job_id)

    def _ensure_resource_indexes(self, project: TranslationCoreProject) -> None:
        """Prepare raw-import tN/tW indexes on demand, once per book."""
        import_path = project.path / ".bridge" / "import.json"
        if not import_path.is_file():
            return
        try:
            import_data = json.loads(import_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return
        capabilities = import_data.get("capabilities")
        if not isinstance(capabilities, dict) or not any(
            capabilities.get(tool) == "requires-resource-index"
            for tool in ("translationNotes", "translationWords")
        ):
            return
        resources_root = project.path.parent.parent / "resources"
        materialization = materialize_book_checks(project.path, project.book_id, resources_root)
        apply_resource_materialization(project.path, materialization)

    @staticmethod
    def _resource_indexes_pending(project: TranslationCoreProject) -> bool:
        """Return quickly when a raw import still needs its tN/tW indexes.

        Materialization belongs to the background-check preflight.  Interactive
        review requests must never perform that potentially expensive work on
        the single stdio dispatcher thread, otherwise every later request
        (including checks.status/cancel) queues behind it.
        """
        import_path = project.path / ".bridge" / "import.json"
        if not import_path.is_file():
            return False
        try:
            import_data = json.loads(import_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return False
        capabilities = import_data.get("capabilities")
        return isinstance(capabilities, dict) and any(
            capabilities.get(tool) == "requires-resource-index"
            for tool in ("translationNotes", "translationWords")
        )

    def scan_project(self) -> dict[str, Any]:
        if not self.project:
            raise ProjectError("No project open — call project.open first")
        return {
            "chapters": self.project.chapters(),
            "checkTypes": self.project.check_types(),
            "indexTools": self.project.index_tools(),
        }

    def chapter_verses(self, chapter: str) -> list[str]:
        self._require_project()
        return self.project.verses(chapter)

    @staticmethod
    def _pinned_resource_versions(project: TranslationCoreProject) -> dict[str, str]:
        """Bundled-resource versions this project's tN/tW indexes and
        wordAlignment resources were built against, as already stamped on
        manifest.json by apply_resource_materialization/ensure_bridge_
        original_language. Absent for existing translationCore/
        translationStudio imports Bridge never materialized itself — that's
        an honest 'version not tracked', not an error."""
        manifest = project.manifest
        versions = {
            "translationNotes": manifest.get("tc_en_check_version_translationNotes"),
            "translationWords": manifest.get("tc_en_check_version_translationWords"),
            "originalLanguage": manifest.get("tc_orig_lang_check_version_wordAlignment"),
        }
        return {k: str(v) for k, v in versions.items() if v}

    def build_project_report(self) -> dict[str, Any]:
        """Deterministic QA/publication report for the current book, via the
        existing tc_ai_bridge.reporting.ReportService — never previously
        exposed over the protocol (see docs/BUILD_LOG.md). Book-scoped for
        now, same as ReportService itself; a whole-collection rollup is a
        separate, larger piece of work (multi-book aggregation).

        Deliberately does NOT warm the local-finding caches here (tried in
        issue #24, reverted the same day): the stdio dispatcher in
        stdio_transport.py is a single-threaded `for line in sys.stdin`
        loop — nothing else the sidecar does is concurrent with a request
        handler. project.report is called on every book/dashboard view, so
        synchronously computing whole-book USFM/Names/Wildebeest here (fast
        enough on a 1-2 verse test fixture to look fine) blocked the entire
        sidecar long enough on a real ~800-verse book (1 Samuel) that even
        an unrelated project.open for a different book queued behind it and
        timed out client-side. exception_first_queue still merges whatever
        local findings already happen to be cached (from a prior
        verse.runChecks/checks.start pass) — a book nobody has opened at
        all in this session just won't have any yet, same as before #24.
        Warming these safely needs a background job (CheckJobManager/
        AIReviewJobManager's own pattern), not inline in this handler.
        """
        self._require_project()
        return ReportService(self.project, **self._report_options()).build_book_report()

    def _report_options(self) -> dict[str, Any]:
        """The publication gate's Language QA advisory threshold: open medium
        findings above it add an advisory line (default 50)."""
        try:
            value = int(self.settings.data.get("language_qa_medium_advisory", LANGUAGE_QA_MEDIUM_ADVISORY))
        except (AttributeError, TypeError, ValueError):
            value = LANGUAGE_QA_MEDIUM_ADVISORY
        return {"language_qa_medium_advisory": value}

    def _materialized_collection_books(self) -> list[ReportBook]:
        """Every book in the currently open collection whose directory exists,
        or just the current book when it isn't part of a multi-book collection
        -- same sibling resolution list_book_progress already uses. Unlike
        _report_books, a registered but missing sibling is skipped rather than
        listed."""
        self._require_project()
        siblings = collection_projects(str(self.project.path))
        if not siblings:
            siblings = [{
                "path": str(self.project.path), "bookId": self.project.book_id,
                "bookName": self.project.summary.book_name, "lazy": False,
            }]
        books: list[ReportBook] = []
        for entry in siblings:
            path = str(entry.get("path") or "")
            if not Path(path).is_dir():
                continue
            books.append(ReportBook(
                path=path, book_id=str(entry.get("bookId") or ""),
                book_name=str(entry.get("bookName") or ""),
            ))
        return books

    def build_collection_report(self) -> dict[str, Any]:
        """Project-level rollup across every book in the current collection
        -- builds each sibling's own build_book_report() against a freshly
        constructed TranslationCoreProject (never self.project) and
        aggregates them with ReportService.build_collection_report.
        Synchronous: fine for a handful of books, but this does not solve
        the whole-Bible performance question (see issue #17) -- a 66-book
        collection sequentially building 66 full reports in one request
        could run long."""
        books = self._materialized_collection_books()
        reports: list[dict[str, Any]] = []
        for book in books:
            materialize_lazy_project(book.path)
            reports.append(ReportService(
                TranslationCoreProject(
                    book.path, workspace=self.workspace,
                    reviewer_name=self.settings.reviewer_name,
                ), **self._report_options(),
            ).build_book_report())
        return ReportService.build_collection_report(reports)

    # -- whole-collection QA report ---------------------------------------

    def _report_books(self) -> list[ReportBook]:
        """Every sibling in the open collection, lazy and missing ones
        included -- unlike _materialized_collection_books, the report must list a book
        that was never opened (as 'not checked') rather than skip it."""
        self._require_project()
        siblings = collection_projects(str(self.project.path))
        if not siblings:
            siblings = [{
                "path": str(self.project.path), "bookId": self.project.book_id,
                "bookName": self.project.summary.book_name, "lazy": False,
            }]
        books: list[ReportBook] = []
        for entry in siblings:
            path = str(entry.get("path") or "")
            books.append(ReportBook(
                path=path, book_id=str(entry.get("bookId") or ""),
                book_name=str(entry.get("bookName") or ""),
                lazy=bool(entry.get("lazy")), missing=not Path(path).is_dir(),
            ))
        return books

    def _report_project_name(self) -> str:
        self._require_project()
        bridge_project = self.project.manifest.get("bridge_project", {})
        if isinstance(bridge_project, dict) and bridge_project.get("name"):
            return str(bridge_project["name"])
        resource = self.project.manifest.get("resource", {})
        if isinstance(resource, dict) and resource.get("name"):
            return str(resource["name"])
        return self.project.summary.book_name

    def _build_report_book(self, book: ReportBook) -> dict[str, Any]:
        """Runs on the report job's worker thread. Never materializes a lazy
        sibling: a book nobody has opened has had no checks, and reading it
        would turn 'generate a report' into 'normalize the whole Bible'."""
        if book.missing or book.lazy:
            return unopened_book_report(
                book_id=book.book_id, book_name=book.book_name, path=book.path,
                lazy=book.lazy, missing=book.missing,
            )
        try:
            project = TranslationCoreProject(book.path, workspace=self.workspace, reviewer_name=self.settings.reviewer_name)
        except ProjectError as exc:
            return unopened_book_report(
                book_id=book.book_id, book_name=book.book_name, path=book.path,
                lazy=False, missing=False, error=str(exc),
            )
        return build_book_qa_report(project, book_name=book.book_name)

    def start_qa_report(self) -> dict[str, Any]:
        books = self._report_books()
        project_name = self._report_project_name()
        return self._report_jobs.start(
            books, build_book=self._build_report_book,
            assemble=lambda reports: aggregate_qa_report(project_name, reports),
        )

    def qa_report_status(self, job_id: str = "") -> dict[str, Any]:
        return self._report_jobs.status(job_id)

    def qa_report_get(self, job_id: str = "") -> dict[str, Any]:
        return self._report_jobs.get(job_id)

    def cancel_qa_report(self, job_id: str = "") -> dict[str, Any]:
        return self._report_jobs.cancel(job_id)

    def export_qa_report(self, output_path: str, fmt: str, rows: list[dict[str, Any]],
                         columns: list[dict[str, str]] | None = None) -> dict[str, Any]:
        if not str(output_path or "").strip():
            raise ProjectError("outputPath is required")
        try:
            return write_report_rows(output_path, fmt, rows, columns)
        except ValueError as exc:
            raise ProjectError(str(exc)) from exc

    # -- AI triage (optional, online-only) --------------------------------
    #
    # Scores how likely each persisted Greek Room finding is to be a false
    # positive, so the report screen can hide the noisiest ones behind a
    # slider. Strictly an overlay: no check, report, decision or export path
    # reads a triage verdict, and triage never rewrites a finding.

    def _triage_books(self, book: str = "") -> list[TriageBook]:
        """Books to triage. Unlike the report's book list this skips lazy and
        missing siblings: a book nobody has opened has had no checks, so it
        has no findings to triage, and materializing it to discover that
        would turn 'triage this collection' into 'normalize the whole Bible'."""
        books: list[TriageBook] = []
        wanted = str(book or "").strip().lower()
        for entry in self._report_books():
            if entry.lazy or entry.missing:
                continue
            if wanted and entry.book_id.lower() != wanted:
                continue
            books.append(TriageBook(
                path=entry.path, book_id=entry.book_id, book_name=entry.book_name,
            ))
        return books

    def _triage_client(self) -> tuple[Any, str]:
        """(client, "") when triage can run, (None, reason) when it cannot.

        Goes through _ai_client rather than testing settings.get_api_key()
        directly so that triage.results' "available" flag and triage.run's
        "unavailable" state can never disagree about whether the button
        should be enabled — they ask the same question the same way.
        """
        try:
            return self._ai_client("triage"), ""
        except AIError as exc:
            return None, str(exc)

    def start_triage(self, book: str = "", force: bool = False) -> dict[str, Any]:
        """Start a background triage run.

        Returns an "unavailable" status rather than raising when no API key
        is configured: triage is optional and online-only, and a project with
        no key is a supported state, not an error the reviewer must dismiss.
        """
        self._require_project()
        client, reason = self._triage_client()
        if client is None:
            return {
                "state": "unavailable",
                "message": reason,
                "jobId": "",
                "totalBooks": 0,
            }

        books = self._triage_books(book)
        if not books:
            # Not "no findings" — a book that has been opened but never
            # checked is still a valid target; the run simply finds nothing
            # and succeeds. This is the narrower case of nothing to look at.
            return {
                "state": "unavailable",
                "message": (
                    f"No opened book '{book}' in this collection." if book else
                    "No books in this collection have been opened yet, so there is "
                    "nothing to triage. Open a book and run checks first."
                ),
                "jobId": "",
                "totalBooks": 0,
            }

        model = client.model
        settings = self.settings
        lock = self._triage_lock

        def run_book(entry: TriageBook, progress: Any, cancel: threading.Event) -> dict[str, Any]:
            project = TranslationCoreProject(entry.path, workspace=self.workspace, reviewer_name=self.settings.reviewer_name)

            def record_usage() -> None:
                settings.record_ai_usage(client.last_usage.total_tokens, client.last_cost_usd)

            return run_book_triage(
                project,
                call_model=client.triage_batch,
                model=model,
                lock=lock,
                force=force,
                cancel=cancel,
                progress=progress,
                on_usage=record_usage,
            )

        return self._triage_jobs.start(books, run_book=run_book, force=force)

    def triage_status(self, job_id: str = "") -> dict[str, Any]:
        return self._triage_jobs.status(job_id)

    def cancel_triage(self, job_id: str = "") -> dict[str, Any]:
        return self._triage_jobs.cancel(job_id)

    def _triage_project_for_book(self, book: str) -> TranslationCoreProject:
        wanted = str(book or "").strip().lower()
        if not wanted or wanted == self.project.book_id:
            return self.project
        for entry in self._report_books():
            if entry.book_id.lower() == wanted and not entry.missing and not entry.lazy:
                return TranslationCoreProject(entry.path, workspace=self.workspace, reviewer_name=self.settings.reviewer_name)
        raise ProjectError(f"No opened book '{book}' in this collection.")

    def override_triage(self, book: str, finding_hash: str, verdict: str = "") -> dict[str, Any]:
        """Record (or clear) a reviewer's thumbs up/down on one triage verdict.

        An override always wins over the model's verdict and is never
        re-sent to the model, so this is also how a reviewer stops paying for
        a finding they have already judged.
        """
        self._require_project()
        key = str(finding_hash or "").strip()
        if not key:
            raise ProjectError("A triage hash is required.")
        value = str(verdict or "").strip().lower()
        if value and value not in OVERRIDE_VERDICTS:
            raise ProjectError(
                f"verdict must be one of {', '.join(OVERRIDE_VERDICTS)}, or empty to clear."
            )
        project = self._triage_project_for_book(book)
        with self._triage_lock:
            records = project.load_triage_records()
            record = records.get(key)
            if not isinstance(record, dict):
                raise ProjectError(f"No triage result for '{key}'.")
            if value:
                record["userOverride"] = {
                    "verdict": value, "timestamp": project.timestamp_iso(),
                }
            else:
                record["userOverride"] = None
            records[key] = record
            project.save_triage_records(records)
        return {"bookId": project.book_id, "hash": key, "record": record}

    def clear_triage(self, book: str = "") -> dict[str, Any]:
        """Drop cached verdicts so the next run re-buys them — the escape
        hatch for a prompt-tuning session."""
        self._require_project()
        active = self._triage_jobs.active()
        if active is not None:
            raise TriageJobConflict(
                f"Triage run {active['jobId']} is {active['state']}; cancel it before clearing."
            )
        cleared: list[str] = []
        with self._triage_lock:
            for entry in self._triage_books(book):
                try:
                    project = TranslationCoreProject(entry.path, workspace=self.workspace, reviewer_name=self.settings.reviewer_name)
                except ProjectError:
                    continue
                if project.clear_triage_records():
                    cleared.append(project.book_id)
        return {"cleared": cleared}

    def triage_results(self, book: str = "") -> dict[str, Any]:
        """Every stored verdict for the collection, as {hash: record}.

        Read straight off disk per book rather than from a job, so verdicts
        survive a restart and the report screen can merge them without a
        triage run having happened this session. Hashes embed the book id, so
        one flat map cannot collide across books.
        """
        self._require_project()
        entries: dict[str, Any] = {}
        books: list[dict[str, Any]] = []
        wanted = str(book or "").strip().lower()
        for entry in self._report_books():
            if entry.missing or (wanted and entry.book_id.lower() != wanted):
                continue
            records = read_triage_records(entry.path, entry.book_id) or {}
            entries.update(records)
            books.append({
                "bookId": entry.book_id, "bookName": entry.book_name,
                "count": len(records),
            })
        active = self._triage_jobs.active()
        client, reason = self._triage_client()
        return {
            "entries": entries,
            "books": books,
            "total": len(entries),
            "running": active is not None,
            "jobId": active["jobId"] if active else "",
            "available": client is not None,
            "unavailableReason": reason,
        }

    # -- verse-level operations ------------------------------------------

    def get_verse(self, chapter: str, verse: str) -> dict[str, Any]:
        self._require_project()
        text = self.project.target_verse_text(chapter, verse)
        alignment = self.project.load_verse_alignment(chapter, verse)
        return {
            "chapter": chapter, "verse": verse,
            "text": text,
            "display": verse_display(text),
            "alignment": alignment.to_dict(),
            "alignmentStatus": self._alignment_verse_status(self.project, chapter, verse),
        }

    def get_chapter_verse_data(self, chapter: str) -> dict[str, Any]:
        """Bulk fetch: text + alignment for every verse in a chapter, in
        ONE call. Used on project open instead of looping verse.get per
        verse — a chapter with N verses used to mean N sequential round
        trips before the editor ever appeared, which for a real project
        (dozens of verses) looked exactly like the app hanging. This
        collapses that to a single request."""
        self._require_project()
        verses = self.project.verses(chapter)
        out: dict[str, Any] = {}
        for v in verses:
            text = self.project.target_verse_text(chapter, v)
            out[v] = {
                "text": text,
                # What the reader shows (#91 Phase 2): plain text, notes, style
                # spans and the raw ranges removed, all code-point offsets. The
                # frontend renders this and never parses USFM itself. `text`
                # stays: the editor edits the raw string and fixes splice it.
                "display": verse_display(text),
                "alignment": self.project.load_verse_alignment(chapter, v).to_dict(),
                "alignmentStatus": self._alignment_verse_status(self.project, chapter, v),
            }
        # Headings ride along on the same call rather than earning an RPC of
        # their own: the editor needs them exactly when it needs the verses, and
        # this call exists precisely to avoid a second round trip (#180). Keyed
        # by the verse each heading introduces; `{}` for a project imported
        # before #180 or a book with no headings.
        headings = self.project.chapter_headings(chapter)
        return {
            "chapter": chapter, "verses": out,
            "headings": headings,
            # verse -> the paragraph marker it opens in ("q1", "p" ...), for
            # the verses whose stored neighbours cannot say: the chapter's
            # first verse and each verse a heading introduces (#507).
            "openers": self._paragraph_openers(chapter, verses, headings),
            # verse -> recorded edits, for the change-history mark. A directory
            # listing per edited verse; no record is read here.
            "editCounts": self.project.verse_edit_counts(chapter),
        }

    def _paragraph_openers(
        self, chapter: str, verses: list[str], headings: dict[str, Any],
    ) -> dict[str, str]:
        """The paragraph each verse opens in, where only the preserved source
        knows it (#507). Every verse's `display.paras` lists the paragraph
        markers inside its own stored text, and the last of them is the
        paragraph the next verse opens in, so the reader carries that forward.
        The marker before a chapter's first verse, and the one after a section
        heading, are in no stored verse; `usfm_parser.opening_paragraphs` reads
        those from `<book>.usfm`. `{}` when the project has no preserved source
        or it cannot be read: the reader then draws those verses as prose,
        which is what it drew before."""
        if not verses:
            return {}
        source_path = self.project.usfm_path()
        if source_path is None:
            return {}
        known = set(verses)
        wanted = [verses[0], *(verse for verse in headings if verse in known and verse != verses[0])]
        try:
            return opening_paragraphs(self._preserved_source_text(source_path), chapter, wanted)
        except (OSError, UsfmParseError):
            return {}

    def _preserved_source_text(self, source_path: Path) -> str:
        """The decoded `<book>.usfm`, kept for the next read of the same file.
        One book; replaced when another book or a changed file is read."""
        stat = source_path.stat()
        key = (str(source_path), stat.st_mtime_ns, stat.st_size)
        cached = self._preserved_source_cache
        if cached is None or cached[0] != key:
            cached = (key, read_usfm_text(source_path))
            self._preserved_source_cache = cached
        return cached[1]

    # -- headings and the book's introduction (#507) ----------------------
    #
    # Decided 2026-11-23 (DECISIONS.md), by Joel with the team while the
    # maintainer was on leave: a reviewer may change the text of a heading, of
    # a psalm title that stands before verse 1, and of a line of the book's
    # introduction, from the editor. None of the three is a verse's text, and
    # none goes through the Scripture writer: headings and titles through
    # tc_project.apply_heading_edit (the one writer of headings.json), the
    # introduction through tc_project.apply_header_edit (the one writer of
    # headers.json after import). Both are journalled with a backup and the
    # before and after, and both refuse a text that changed since the edit was
    # started. A marker is never changed here and no line is added or removed.

    def _reviewer_name(self) -> str:
        return self.settings.reviewer_name or "Bridge Reviewer"

    def edit_heading(self, params: dict[str, Any]) -> dict[str, Any]:
        """heading.edit: the text of one heading the verse introduces."""
        self._require_project()
        chapter, verse = str(params.get("chapter") or ""), str(params.get("verse") or "")
        try:
            index = int(params.get("index"))
        except (TypeError, ValueError):
            raise ProjectError("index must be the heading's place among the verse's headings") from None
        headings = self._verse_headings(chapter, verse)
        if not 0 <= index < len(headings):
            raise ProjectError(f"Verse {chapter}:{verse} has no heading {index}; nothing was written.")
        current = headings[index]
        what = "A psalm title" if str(current.get("tag") or "") == TITLE_MARKER else "A heading"
        new_text = _one_paragraph(params.get("newText"), what)
        result = self.project.apply_heading_edit(
            chapter, verse, index, new_text,
            expected_old_text=str(params.get("expectedOldText", current.get("text") or "")),
            username=self._reviewer_name(),
        )
        # Language QA reads headings (language_qa_headings), so its scan of
        # this chapter is out of date.
        self._language_qa.invalidate(chapter)
        return {
            "chapter": chapter, "verse": verse, "index": index,
            "headings": self._verse_headings(chapter, verse),
            "warnings": marker_balance_issues(new_text),
            "journalTransactionId": str(result.get("journalTransactionId") or ""),
        }

    def _book_header_lines(self) -> tuple[list[dict[str, str]], bool]:
        """The book's header and introduction lines, and whether they came from
        `headers.json`. A project with no such file is read from its preserved
        source instead, by the same parser the import uses."""
        stored = self.project.book_headers()
        if stored is not None:
            return stored, True
        source_path = self.project.usfm_path()
        if source_path is None:
            return [], False
        try:
            headers = identify_usfm(self._preserved_source_text(source_path)).headers
        except (OSError, UsfmParseError):
            return [], False
        return [{"tag": item.tag, "content": item.content} for item in headers], False

    @staticmethod
    def _introduction_entry(index: int, line: dict[str, str]) -> dict[str, Any]:
        text = str(line.get("content") or "")
        return {
            # `index` is the line's place in headers.json, not among the
            # introduction's lines: it is what book.introduction.edit takes.
            "index": index, "tag": str(line.get("tag") or "").lower(), "text": text,
            # An introduction line is a fragment like a verse: the same reader
            # says what it shows (\ior, \bk, \k spans; notes lifted out).
            "display": verse_display(text),
        }

    def book_introduction(self) -> dict[str, Any]:
        """book.introduction: the introduction's lines in order, each with the
        display payload a verse has. Empty for a book with none."""
        self._require_project()
        lines, _stored = self._book_header_lines()
        return {
            "bookId": self.project.book_id,
            "entries": [
                self._introduction_entry(index, line) for index, line in enumerate(lines)
                # A line with no text (\ib, \ie) shows nothing and holds
                # nothing to edit.
                if str(line.get("tag") or "").lower() in INTRODUCTION_MARKERS
                and str(line.get("content") or "").strip()
            ],
        }

    def edit_introduction(self, params: dict[str, Any]) -> dict[str, Any]:
        """book.introduction.edit: the text of one line of the introduction."""
        self._require_project()
        try:
            index = int(params.get("index"))
        except (TypeError, ValueError):
            raise ProjectError("index must be the line's place in the book's headers") from None
        lines, stored = self._book_header_lines()
        if not 0 <= index < len(lines) or str(lines[index].get("tag") or "").lower() not in INTRODUCTION_MARKERS:
            raise ProjectError("That line is not part of the book's introduction; nothing was written.")
        new_text = _one_paragraph(params.get("newText"), "A line of the introduction")
        result = self.project.apply_header_edit(
            index, new_text,
            expected_old_text=str(params.get("expectedOldText", lines[index].get("content") or "")),
            username=self._reviewer_name(),
            headers=None if stored else lines,
        )
        saved = (self.project.book_headers() or [])[index]
        return {
            "entry": self._introduction_entry(index, saved),
            "warnings": marker_balance_issues(new_text),
            "journalTransactionId": str(result.get("journalTransactionId") or ""),
        }

    def verse_markup(self, params: dict[str, Any]) -> dict[str, Any]:
        """verse.markup (#507): one marker edit on the string the verse editor
        holds -- `style` (switch `\\k` or `\\qs` on a selection), `level` (a
        line's poetry level), `break` (start a line at the cursor), `join`
        (run a line on from the one above). `text` is the editor's unsaved
        string, and `start`/`end` its selection in code points. The answer is
        the new string, the selection in it, whether anything changed, and the
        reason when nothing did.

        Nothing is written and no project is read: the reviewer sees the
        result in the editor and saves it, or not, through `verse.edit`. It is
        an RPC because finding a marker in a verse string is the engine's job
        (gotcha 14); the frontend never parses USFM."""
        text = params.get("text")
        if not isinstance(text, str):
            raise ProjectError("text must be the verse string being edited")
        try:
            start = int(params.get("start", 0))
            end = int(params.get("end", start))
        except (TypeError, ValueError):
            raise ProjectError("start and end must be code-point offsets") from None
        return edit_markup(
            text, str(params.get("action") or ""), start=start, end=end,
            marker=str(params.get("marker") or ""), opening=str(params.get("opening") or ""),
        ).to_dict()

    VERSE_HISTORY_LIMIT = 500

    def verse_history(self, params: dict[str, Any]) -> dict[str, Any]:
        """verse.history: the native checkData/verseEdits records that every
        Scripture edit writes (apply_scripture_edit), newest first. One verse
        (chapter + verse), a chapter (chapter only) or the open book (neither).
        Reading only: undoing an entry is an ordinary verse.edit."""
        self._require_project()
        project = self.project
        chapter, verse = params.get("chapter"), params.get("verse")
        for name, value in (("chapter", chapter), ("verse", verse)):
            if value is not None and (not isinstance(value, str) or not value):
                raise ProjectError(f"{name} must be a non-empty string when given")
        if verse is not None and chapter is None:
            raise ProjectError("verse needs its chapter")
        limit = params.get("limit", self.VERSE_HISTORY_LIMIT)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 5000:
            raise ProjectError("limit must be an integer from 1 to 5000")
        chapters = [chapter] if chapter is not None else [str(c) for c in project.chapters()]
        entries: list[dict[str, Any]] = []
        for ch in chapters:
            verses = [verse] if verse is not None else list(project.verse_edit_counts(ch))
            for v in verses:
                for record in project.verse_edit_history(ch, v):
                    entries.append(self._verse_history_entry(ch, v, record))
        entries.sort(key=lambda e: e["timestamp"], reverse=True)
        return {"entries": entries[:limit], "total": len(entries), "truncated": len(entries) > limit}

    @staticmethod
    def _verse_history_entry(chapter: str, verse: str, record: dict[str, Any]) -> dict[str, Any]:
        before = record.get("verseBefore") if isinstance(record.get("verseBefore"), str) else ""
        after = record.get("verseAfter") if isinstance(record.get("verseAfter"), str) else ""
        context = record.get("contextId") if isinstance(record.get("contextId"), dict) else {}
        return {
            "chapter": chapter, "verse": verse,
            "timestamp": str(record.get("modifiedTimestamp") or ""),
            "username": str(record.get("username") or ""),
            "verseBefore": before, "verseAfter": after,
            # Visible text of both, so the history diff never parses USFM.
            "plainBefore": verse_display(before)["plain"], "plainAfter": verse_display(after)["plain"],
            "tags": [str(t) for t in record.get("tags") or [] if isinstance(t, str)],
            "groupId": str(context.get("groupId") or ""),
            "batchId": context.get("batchId") if isinstance(context.get("batchId"), str) else None,
            "undoes": context.get("undoes") if isinstance(context.get("undoes"), str) else None,
        }

    def list_checks_for_verse(self, chapter: str, verse: str) -> dict[str, Any]:
        self._require_project()
        project = self.project
        # Never wait behind whole-book USFM/names preparation on the stdio
        # dispatcher.  A blocking request here prevents even checks.status
        # and checks.cancel from being read until Rust's 30-second timeout.
        if self._resource_indexes_pending(project):
            # #478: a fresh profile's check selection is Language QA only, so
            # nothing asks for the tN/tW indexes and this answer used to say
            # "Preparing…" for good. It now says whether a run is under way
            # (one may be building them) and, when none is, what to do.
            running = self._check_jobs.active()
            return {
                "chapter": str(chapter), "verse": str(verse), "checks": [],
                "state": "preparing", "retryAfterMs": 750 if running else 2000,
                "pending": "resourceIndexes", "running": running,
                "message": (
                    "Preparing translationNotes and translationWords resources…" if running
                    else "translationNotes and translationWords are not prepared for this book yet. "
                    "Tick Translation Notes and Translation Words under Checks and run the chapter "
                    "once; the AI review needs them too."
                ),
            }
        if not self._checker_lock.acquire(blocking=False):
            return {
                "chapter": str(chapter), "verse": str(verse), "checks": [],
                "state": "preparing", "retryAfterMs": 750,
                "message": "Translation checks are running; review data will appear shortly.",
            }
        try:
            self.project.invalidate_index_cache()
            checks = self.project.check_reviews_for_verse(chapter, verse)
            ai_review_state = self.project.ai_review_cache_status(chapter, verse)
            cached_ai = self.project.load_ai_review_result(chapter, verse) if ai_review_state == "current" else None
            ai_reviews = list((cached_ai or {}).get("checkReviews") or [])
            ai_by_identity = {
                (str(item.get("tool") or ""), str(item.get("check_id") or "")): item
                for item in ai_reviews if isinstance(item, dict)
            }
            evaluation = {
                "pass": "passed", "not_applicable": "passed",
                "problem": "issue_open", "review": "needs_review",
            }
            outcomes = dict((cached_ai or {}).get("automaticSelection") or {})
            for check in checks:
                identity = (str(check.get("tool") or ""), str(check.get("checkId") or ""))
                ai_item = ai_by_identity.get(identity)
                if ai_item:
                    check["evaluationStatus"] = evaluation.get(str(ai_item.get("verdict") or ""), "needs_review")
                elif ai_review_state == "stale":
                    check["evaluationStatus"] = "needs_review"
                outcome = outcomes.get(f"{identity[0]}:{identity[1]}")
                check["automaticSelection"] = (
                    {
                        "outcome": str(outcome.get("outcome") or ""),
                        "reason": str(outcome.get("reason") or ""),
                    }
                    if isinstance(outcome, dict) else None
                )
        finally:
            self._checker_lock.release()
        return {
            "chapter": str(chapter), "verse": str(verse), "checks": checks,
            "state": "ready", "retryAfterMs": 0, "message": "",
            "aiReviewState": ai_review_state,
            "aiReviews": ai_reviews,
            "aiQaIssues": list((cached_ai or {}).get("qaIssues") or []),
            "aiSummary": str((cached_ai or {}).get("summary") or ""),
        }

    def validate_check_selection(
        self, chapter: str, verse: str, tool: str, group_id: str, check_id: str,
        selections: Any, nothing_to_select: bool,
    ) -> dict[str, Any]:
        self._require_project()
        with self._checker_lock:
            return self.project.validate_check_selection(
                chapter, verse, tool, group_id, check_id, selections, nothing_to_select,
            )

    def save_check_selection(
        self, chapter: str, verse: str, tool: str, group_id: str, check_id: str,
        selections: list[dict[str, Any]], nothing_to_select: bool, provenance: str,
        expected_fingerprint: str, metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_project()
        accepted_advanced_proposal = (
            provenance == "human"
            and str((metadata or {}).get("interface") or "") == "advanced-ai-proposal"
            and bool((metadata or {}).get("acceptedAIProposal"))
        )
        if (
            accepted_advanced_proposal
            and nothing_to_select
            and str((metadata or {}).get("verdict") or "") == "problem"
        ):
            raise ProjectError(
                "An AI-reported translation problem cannot be saved as Nothing to Select. "
                "Leave it pending, select the affected target text, or resolve the issue."
            )
        with self._checker_lock:
            result = self.project.save_check_selection(
                chapter, verse, tool, group_id, check_id, selections, nothing_to_select,
                provenance, expected_fingerprint,
                username=self.settings.reviewer_name or "Bridge Reviewer",
                audit_metadata=metadata,
            )
            if provenance == "bridge_ai" or accepted_advanced_proposal:
                self.project.rebase_ai_review_fingerprint(chapter, verse)
                # In Advanced mode the model result remains advisory until the
                # reviewer explicitly applies it. That explicit mutation is the
                # human confirmation which may close a safely grounded pass.
                saved_ai = self.project.load_ai_review_result(chapter, verse) or {}
                if self.project.ai_review_cache_status(chapter, verse) == "current":
                    result["resolutionLifecycle"] = self.project.reconcile_issue_resolutions_after_ai_review(
                        chapter, verse, list(saved_ai.get("checkReviews") or []),
                        model=str(saved_ai.get("model") or ""),
                        summary=str(saved_ai.get("summary") or ""),
                        allow_automatic_resolution=True,
                    )
            return result

    def clear_check_selection(
        self, chapter: str, verse: str, tool: str, group_id: str, check_id: str,
        provenance: str, expected_fingerprint: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._require_project()
        with self._checker_lock:
            return self.project.clear_check_selection(
                chapter, verse, tool, group_id, check_id, provenance, expected_fingerprint,
                username=self.settings.reviewer_name or "Bridge Reviewer",
                audit_metadata=metadata,
            )

    # -- word alignment ---------------------------------------------------

    @staticmethod
    def _target_token_inventory(text: str) -> list[TokenRef]:
        words = whitespace_tokens(text)
        totals = Counter(words)
        seen: Counter[str] = Counter()
        result: list[TokenRef] = []
        for word in words:
            seen[word] += 1
            result.append(TokenRef(word, seen[word], totals[word], type="bottomWord"))
        return result

    def _alignment_verse_status(
        self, project: TranslationCoreProject, chapter: str, verse: str,
    ) -> str:
        """The verse's alignment status as the UI shows it.

        `invalid`, and translationCore's `untouched` / `partial` / `complete`,
        as before -- plus `complete_cross_verse` (#228): the verse is not
        tC-complete, but its remaining gaps, net of active cross-verse links
        and null decisions (the same rule `gaps` and `gapScan` use), are none,
        and at least one token was closed that way. So the ✓ can be earned on
        a verse the tool itself linked. Export is unchanged: `canComplete`
        still asks translationCore's question. A verse no link or null touches
        pays nothing new; the chapter-level index decides that.
        """
        if project.word_alignment_state(chapter, verse) == "invalid":
            return "invalid"
        work_state = project.alignment_work_state(chapter, verse)
        if work_state == "complete":
            return work_state
        touched = self._cross_verse_touch_index(project).get((str(chapter), str(verse)))
        if not touched:
            return work_state
        alignment = project.load_verse_alignment(chapter, verse)
        inventory = make_inventory(alignment)

        def resolve(signatures: list[str], lookup: dict[str, str]) -> list[str]:
            # Stored as signatures, never ids (#117); resolved per load.
            return [token_id for signature in signatures if (token_id := lookup.get(signature))]

        realized = resolve(touched["realized"], inventory.top_sig_to_id)
        accounted = resolve(touched["accounted"], inventory.bottom_sig_to_id)
        null_source = resolve(touched["nullSource"], inventory.top_sig_to_id)
        null_target = resolve(touched["nullTarget"], inventory.bottom_sig_to_id)
        remaining_sources, remaining_targets = alignment_gaps.gap_ids(
            inventory, alignment_gaps.group_views(alignment, inventory),
            realized_ids=realized, accounted_ids=accounted,
            null_source_ids=null_source, null_target_ids=null_target,
        )
        if alignment_gaps.complete_via_cross_verse(
            source_available=bool(inventory.top_ids),
            remaining_sources=remaining_sources, remaining_targets=remaining_targets,
            closed_ids=[*realized, *accounted, *null_source, *null_target],
        ):
            return alignment_gaps.STATUS_COMPLETE_CROSS_VERSE
        return work_state

    def _cross_verse_touch_index(
        self, project: TranslationCoreProject,
    ) -> dict[tuple[str, str], dict[str, list[str]]]:
        """Which verses an active link or null decision touches, as the stored
        signatures, for `_alignment_verse_status` (#228). Two queries, kept
        until the workbench's write generation moves (the #241 counter) or
        another book is current, so a chapter load or a chapter scan pays for
        them once instead of three connections per verse."""
        try:
            generation = int(project.workbench.write_generation)
        except Exception:
            generation = -1
        identity = project.workbench_identity
        key = (identity.project_id, project.book_id, generation)
        if generation >= 0 and self._cross_verse_index_key == key:
            return self._cross_verse_index
        index: dict[tuple[str, str], dict[str, list[str]]] = {}

        def entry(chapter: Any, verse: Any) -> dict[str, list[str]]:
            return index.setdefault(
                (str(chapter or ""), str(verse or "")),
                {"realized": [], "accounted": [], "nullSource": [], "nullTarget": []},
            )

        try:
            links = project.cross_verse_links.active_links()
        except Exception:
            links = []
        for link in links:
            source, target = link.get("source") or {}, link.get("target") or {}
            entry(source.get("chapter"), source.get("verse"))["realized"].append(str(source.get("signature") or ""))
            entry(target.get("chapter"), target.get("verse"))["accounted"].append(str(target.get("signature") or ""))
        try:
            decisions = project.null_decisions.active_decisions()
        except Exception:
            decisions = []
        for decision in decisions:
            side = "nullSource" if decision.get("side") == "source" else "nullTarget"
            entry(decision.get("chapter"), decision.get("verse"))[side].append(
                str((decision.get("token") or {}).get("signature") or ""),
            )
        self._cross_verse_index_key = key
        self._cross_verse_index = index
        return index

    def alignment_status(self, chapter: str = "") -> dict[str, Any]:
        self._require_project()
        project_chapters = self.project.chapters()
        chapters = [str(chapter)] if chapter else project_chapters
        counts = {"complete": 0, "complete_cross_verse": 0, "partial": 0, "untouched": 0, "invalid": 0}
        verses: dict[str, str] = {}
        # One verification of each chapter file for the whole scan (#412): the
        # per-verse status reads the chapter up to three times per verse, and a
        # chapter Bridge saved seconds ago is otherwise re-verified every time.
        with self.project.chapter_snapshot():
            for ch in chapters:
                if ch not in project_chapters:
                    raise ProjectError(f"Chapter {ch} does not exist in this project.")
                for verse in self.project.verses(ch):
                    if verse == "front":
                        continue
                    status = self._alignment_verse_status(self.project, ch, verse)
                    counts[status] += 1
                    verses[f"{ch}:{verse}"] = status
        return {"chapter": str(chapter), "counts": counts, "verses": verses}

    def _alignment_context(
        self, chapter: str, verse: str, *, chapter_counts: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Build the full alignment view for one verse.

        `chapter_counts` lets a caller that already holds
        `alignment_status(chapter)["counts"]` pass it in instead of having
        every verse rescan the whole chapter (alignment.getRange does this
        once for N verses). Left as None, the chapter is scanned here exactly
        as before.

        The whole build runs in one chapter snapshot (#412): the verse's
        alignment, its work state and the chapter-wide status all read the
        same chapter file, and right after a save that file is inside the
        cache's distrust window.
        """
        self._require_project()
        with self.project.chapter_snapshot():
            return self._alignment_context_in_snapshot(chapter, verse, chapter_counts=chapter_counts)

    def _alignment_context_in_snapshot(
        self, chapter: str, verse: str, *, chapter_counts: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        alignment = self.project.load_verse_alignment(chapter, verse)
        inventory = make_inventory(alignment)
        expected_bottom = self._target_token_inventory(
            self.project.target_verse_text(chapter, verse)
        )
        expected_signatures = [token.signature for token in expected_bottom]
        actual_bottom = alignment.all_bottom()
        actual_signatures = [token.signature for token in actual_bottom]
        issues = list(structural_issues(alignment))
        missing = [signature for signature in expected_signatures if signature not in actual_signatures]
        extra = [signature for signature in actual_signatures if signature not in expected_signatures]
        duplicate_top = [
            key for key, count in Counter(t.signature for t in alignment.all_top()).items()
            if count > 1
        ]
        duplicate_bottom = [key for key, count in Counter(actual_signatures).items() if count > 1]
        if missing:
            issues.append(f"{len(missing)} target token(s) are missing from alignment data.")
        if extra:
            issues.append(f"{len(extra)} alignment token(s) are absent from current target text.")
        if duplicate_top:
            issues.append(f"{len(duplicate_top)} source token(s) occur in more than one alignment group.")
        # structural_issues already names each duplicated target token and the
        # groups (or wordBank) holding it; the bare count is only a fallback (#149).
        if duplicate_bottom and not any(issue.startswith("target token ") for issue in issues):
            issues.append(f"{len(duplicate_bottom)} target token(s) occur more than once in alignment data.")
        # A group with non-adjacent target words is no longer an issue here
        # (#339): aligned USFM writes one milestone nest per contiguous run,
        # as translationCore's own exporter does, so it neither blocks
        # completion nor the export.

        top_tokens = [
            {"id": token_id, **token.to_dict()}
            for token_id, token in inventory.top_ids.items()
        ]
        # Present target words in verse order, independent of group order.
        bottom_tokens: list[dict[str, Any]] = []
        seen_bottom_ids: set[str] = set()
        for token in expected_bottom:
            token_id = inventory.bottom_sig_to_id.get(token.signature)
            if token_id:
                bottom_tokens.append({
                    "id": token_id,
                    **inventory.bottom_ids[token_id].to_dict(bottom=True),
                })
                seen_bottom_ids.add(token_id)
        for token_id, token in inventory.bottom_ids.items():
            if token_id not in seen_bottom_ids:
                bottom_tokens.append({"id": token_id, **token.to_dict(bottom=True)})

        groups = alignment_gaps.group_views(alignment, inventory)
        # The gap sets are computed once, below, after the cross-verse links are
        # known -- #137. A link-blind pair used to be built here as well and
        # then overwritten a few lines down by the link-aware one, so it was
        # dead work on every alignment.get and every verse of every getRange.
        source_direction = "rtl" if any(
            token.strong.upper().startswith("H") or token.morph.startswith("He,")
            for token in alignment.all_top()
        ) else "ltr"
        target = self.project.manifest.get("target_language", {})
        target_direction = str(target.get("direction") or "ltr") if isinstance(target, dict) else "ltr"
        source_available = bool(top_tokens)
        work_state = self._alignment_verse_status(self.project, chapter, verse)
        can_complete = (
            source_available
            and not issues
            and not alignment.word_bank
            and bool(alignment.alignments)
            and all(group.top_words and group.bottom_words for group in alignment.alignments)
        )
        # #117: Bridge-private cross-verse links touching this verse. They never
        # enter `groups` (tC alignment stays verse-local); they only annotate.
        # A target word accounted for by a link, or a source token realized in
        # another verse, stops counting as a gap here, and `fullyAccounted`
        # is what lets the editors drop the "not fully aligned" flag while
        # `status` / `completionState` keep telling the tC truth.
        cross = self._cross_verse_annotations(str(chapter), str(verse), inventory)
        # #216: null decisions close a gap the same way a link does -- the
        # token is accounted for, by a named reason, with no tC group.
        nulls = self._null_annotations(str(chapter), str(verse), inventory)
        remaining_sources, remaining_targets = alignment_gaps.gap_ids(
            inventory, groups,
            realized_ids=cross["realizedIds"], accounted_ids=cross["accountedIds"],
            null_source_ids=nulls["sourceIds"], null_target_ids=nulls["targetIds"],
        )
        gaps = {"sourceUnmatched": len(remaining_sources), "targetUnmatched": len(remaining_targets)}
        fully_accounted = (
            not remaining_sources and not remaining_targets
            and bool(cross["accountedIds"] or cross["realizedIds"] or nulls["sourceIds"] or nulls["targetIds"])
        )
        tc_matched = (
            sum(1 for group in groups if group["bottomIds"] for _ in group["topIds"])
            + sum(len(group["bottomIds"]) for group in groups)
        )
        accounted_by = {
            "tc": tc_matched,
            "crossVerse": len(cross["realizedIds"]) + len(cross["accountedIds"]),
            "null": len(nulls["sourceIds"]) + len(nulls["targetIds"]),
        }
        # The Bridge-level "nothing left to do" (#216): every token has a home
        # -- a tC group, a cross-verse link or a reasoned null -- and the verse
        # has a source and no structural problem. `status` and
        # `completionState` keep telling the translationCore truth beside it.
        accounted = (
            source_available and not issues
            and not remaining_sources and not remaining_targets
        )
        return {
            "sourceLayout": alignment_source_split.layout(self.project, str(chapter), str(verse)),
            "chapter": str(chapter), "verse": str(verse),
            "alignment": alignment.to_dict(),
            "topTokens": top_tokens, "bottomTokens": bottom_tokens, "groups": groups,
            "status": work_state,
            "crossVerseLinks": cross["links"],
            "crossVerseGroups": cross["groups"],
            "crossVerseAccountedIds": cross["accountedIds"],
            "crossVerseRealizedIds": cross["realizedIds"],
            "crossVerseAccounted": len(cross["accountedIds"]),
            "crossVerseRealized": len(cross["realizedIds"]),
            "fullyAccounted": fully_accounted,
            "nullDecisions": {"source": nulls["source"], "target": nulls["target"]},
            "accountedBy": accounted_by,
            "accounted": accounted,
            "autoAlign": self._auto_align_summary(str(chapter), str(verse), alignment),
            "completionState": self.project.word_alignment_state(chapter, verse),
            "sourceAvailable": source_available,
            "sourceMessage": "" if source_available else (
                "This verse has no original-language source tokens. Import a translationCore project "
                "or aligned USFM 3 containing source alignment milestones before creating alignments."
            ),
            "sourceDirection": source_direction, "targetDirection": target_direction,
            "issues": issues, "canComplete": can_complete,
            "gaps": gaps,
            "history": self.project.alignment_history(chapter, verse)[:20],
            "chapterStatus": (
                chapter_counts if chapter_counts is not None
                else self.alignment_status(chapter)["counts"]
            ),
        }

    def get_alignment(self, chapter: str, verse: str) -> dict[str, Any]:
        return self._alignment_context(chapter, verse)

    def get_alignment_range(self, chapter: str, verses: list[str]) -> dict[str, Any]:
        """alignment.getRange: the alignment.get context for several verses of
        one chapter in a single round-trip (#116, cross-verse alignment view).

        Verse strings are opaque -- bridges ("3-4") and lettered segments
        ("3a") are real input (CLAUDE.md gotcha 12) and are passed through
        unchanged, never parsed as integers. Caller order is preserved;
        duplicates keep their first occurrence. The chapter status is
        computed once and shared by every context instead of being rescanned
        per verse.
        """
        self._require_project()
        chapter = str(chapter)
        if not isinstance(verses, list) or not verses:
            raise ProjectError("alignment.getRange requires a non-empty list of verses.")
        if chapter not in self.project.chapters():
            raise ProjectError(f"Chapter {chapter} does not exist in this project.")
        known = set(self.project.verses(chapter))
        ordered: list[str] = []
        for raw in verses:
            verse = str(raw)
            if verse not in known:
                raise ProjectError(f"Verse {chapter}:{verse} does not exist in this project.")
            if verse not in ordered:
                ordered.append(verse)
        counts = self.alignment_status(chapter)["counts"]
        contexts = [
            self._alignment_context(chapter, verse, chapter_counts=counts) for verse in ordered
        ]
        return {"chapter": chapter, "verses": contexts, "chapterStatus": counts}

    def gap_scan(self, chapter: str) -> dict[str, Any]:
        """alignment.gapScan: every verse of one chapter with its alignment gaps
        *named*, not merely counted (#137).

        Deliberately not `[self._alignment_context(c, v) for v in verses]`:
        `load_alignment_chapter` re-reads and re-parses the whole chapter JSON on
        every call and caches nothing, so that shape costs one full chapter parse
        per verse, plus each verse's history, chapter-status and target-text
        reads -- none of which a gap needs. This reads the chapter once and the
        link table once.

        Verse strings stay opaque throughout (bridges "3-4", segments "3a" --
        CLAUDE.md gotcha 12). A verse whose alignment entry is missing or
        unparseable contributes an entry with `readable: false` rather than
        failing the scan: a chapter-wide view that dies on one bad verse is
        useless exactly when it is most needed.
        """
        self._require_project()
        chapter = str(chapter)
        if chapter not in self.project.chapters():
            raise ProjectError(f"Chapter {chapter} does not exist in this project.")
        chapter_data = self.project.load_alignment_chapter(chapter)

        # One read of the link table for the whole chapter. `links_for_verse`
        # would be two queries per verse; only *active* links close a gap.
        realized_by_verse: dict[tuple[str, str], list[str]] = {}
        accounted_by_verse: dict[tuple[str, str], list[str]] = {}
        try:
            active_links = self.project.cross_verse_links.active_links()
        except Exception:
            active_links = []
        for link in active_links:
            source, target = link.get("source") or {}, link.get("target") or {}
            realized_by_verse.setdefault(
                (str(source.get("chapter") or ""), str(source.get("verse") or "")), [],
            ).append(str(source.get("signature") or ""))
            accounted_by_verse.setdefault(
                (str(target.get("chapter") or ""), str(target.get("verse") or "")), [],
            ).append(str(target.get("signature") or ""))
        # #216: and one read of the null decisions, for the same reason.
        null_by_verse: dict[tuple[str, str, str], list[str]] = {}
        try:
            active_nulls = self.project.null_decisions.active_decisions()
        except Exception:
            active_nulls = []
        for decision in active_nulls:
            null_by_verse.setdefault(
                (str(decision.get("chapter") or ""), str(decision.get("verse") or ""), str(decision.get("side") or "")), [],
            ).append(str((decision.get("token") or {}).get("signature") or ""))

        verses: list[dict[str, Any]] = []
        total_null = 0
        total_source = total_target = verses_with_gaps = 0
        for verse in self.project.verses(chapter):
            raw = chapter_data.get(verse)
            try:
                if raw is None:
                    raise ProjectError(f"No alignment data for {chapter}:{verse}")
                alignment = VerseAlignment.from_dict(raw)
                inventory = make_inventory(alignment)
            except Exception:
                verses.append({
                    "chapter": chapter, "verse": verse, "readable": False,
                    "sourceGaps": [], "targetGaps": [],
                    "gaps": {"sourceUnmatched": 0, "targetUnmatched": 0},
                })
                continue
            # Signatures are what the link store persists; resolve them to this
            # load's positional ids here, the same way _cross_verse_annotations
            # does per verse.
            realized = [
                token_id for signature in realized_by_verse.get((chapter, verse), ())
                if (token_id := inventory.top_sig_to_id.get(signature))
            ]
            accounted = [
                token_id for signature in accounted_by_verse.get((chapter, verse), ())
                if (token_id := inventory.bottom_sig_to_id.get(signature))
            ]
            null_source = [
                token_id for signature in null_by_verse.get((chapter, verse, "source"), ())
                if (token_id := inventory.top_sig_to_id.get(signature))
            ]
            null_target = [
                token_id for signature in null_by_verse.get((chapter, verse, "target"), ())
                if (token_id := inventory.bottom_sig_to_id.get(signature))
            ]
            source_ids, target_ids = alignment_gaps.gap_ids(
                inventory, alignment_gaps.group_views(alignment, inventory),
                realized_ids=realized, accounted_ids=accounted,
                null_source_ids=null_source, null_target_ids=null_target,
            )
            total_null += len(null_source) + len(null_target)
            total_source += len(source_ids)
            total_target += len(target_ids)
            if source_ids or target_ids:
                verses_with_gaps += 1
            verses.append({
                "chapter": chapter, "verse": verse, "readable": True,
                "sourceGaps": alignment_gaps.describe_tokens(inventory, source_ids, bottom=False),
                "targetGaps": alignment_gaps.describe_tokens(inventory, target_ids, bottom=True),
                "gaps": {"sourceUnmatched": len(source_ids), "targetUnmatched": len(target_ids)},
                "crossVerseRealized": len(realized), "crossVerseAccounted": len(accounted),
                "nullDecided": {"source": len(null_source), "target": len(null_target)},
                "sourceAvailable": bool(inventory.top_ids),
            })
        return {
            "chapter": chapter, "verses": verses,
            "totals": {
                "sourceUnmatched": total_source, "targetUnmatched": total_target,
                "versesWithGaps": verses_with_gaps, "verses": len(verses),
                "nullDecided": total_null,
            },
        }

    def _corpus_stats(
        self, project: Optional[TranslationCoreProject] = None,
    ) -> corpus_stats_tool.CorpusStatsTable:
        """The book's corpus statistics, built once and cached until an
        alignment mutation invalidates it (see `_corpus_stats_by_book`)."""
        project = project or self.project
        book_key = str(project.path)
        table = self._corpus_stats_by_book.get(book_key)
        if table is None:
            table = corpus_stats_tool.build_corpus_stats(project)
            self._corpus_stats_by_book[book_key] = table
        return table

    def propose_cross_verse(self, chapter: str, verses: list[str]) -> dict[str, Any]:
        """alignment.crossVerse.propose: for each unmatched source token in the
        range, where it was probably realized in another verse (#138/#139).

        Read-only. Accepting a proposal is a separate, human-initiated
        `alignment.crossVerse.link` call -- nothing here writes, and there is no
        confidence at which a link is created automatically.
        """
        self._require_project()
        chapter = str(chapter)
        if not isinstance(verses, list) or not verses:
            raise ProjectError(
                "alignment.crossVerse.propose requires a non-empty list of verses."
            )
        scan = self.gap_scan(chapter)
        by_verse = {entry["verse"]: entry for entry in scan["verses"]}
        wanted: list[str] = []
        for raw in verses:
            verse = str(raw)
            if verse not in by_verse:
                raise ProjectError(f"Verse {chapter}:{verse} does not exist in this project.")
            if verse not in wanted:
                wanted.append(verse)
        # An unreadable verse contributes no gaps rather than failing the call,
        # the same way it does in the scan itself.
        gaps = {
            verse: by_verse[verse] for verse in wanted if by_verse[verse].get("readable")
        }
        result = cross_verse_proposals.propose(
            gaps, self._corpus_stats(),
            chapter=chapter, verse_order=self.project.verses(chapter),
        )
        result["verses"] = wanted
        return result

    def _cross_verse_gloss_table(self, gaps_by_verse: dict[str, Any]) -> dict[str, str]:
        """One short English gloss per distinct Strong's number in the source gaps.

        A model asked to judge whether a Tamil word realizes `θεοῦ` does far better
        told that it means "God"; the reviewer reading the reason back needs the
        same. Keyed on Strong's and resolved once per number, because a range
        routinely repeats one.
        """
        glosses: dict[str, str] = {}
        for entry in gaps_by_verse.values():
            for token in entry.get("sourceGaps", ()):
                strong = str(token.get("strong") or "")
                if not strong or strong in glosses:
                    continue
                try:
                    glosses[strong] = self._gloss_for_strong(strong, str(token.get("morph") or ""))
                except Exception:
                    # A missing gloss weakens the prompt; it must never fail the
                    # request. The lexicon is a bundled convenience, not a source
                    # of truth about the alignment.
                    glosses[strong] = ""
        return glosses

    def _gloss_for_strong(self, strong: str, morph: str) -> str:
        """A short English gloss for one (possibly compound) Strong's value.

        Language normally comes from the morph code, but a token can reach here
        without one -- older alignment data, and any producer that writes `strong`
        without `x-morph`. The H/G prefix still says which lexicon to read, so
        fall back to it rather than silently returning nothing: a prompt that
        says `θεοῦ` and a prompt that says `θεοῦ (God)` are not the same prompt.
        """
        language_id, _ = decode_morph(morph)
        parts = [part for part in strong.split(":") if part]
        glosses: list[str] = []
        for part in parts:
            language = language_id or ("hbo" if part[:1].upper() == "H" else "el-x-koine")
            entry = lexicon_entry_for_strong(part, language)
            if not entry:
                prefix = HEBREW_PREFIX_LABELS.get(part) if language == "hbo" else None
                if prefix:
                    glosses.append(prefix)
                continue
            # `usage` (what the KJV rendered it as) over `meaning` (the dictionary
            # definition), for the same reason the alignment labels prefer it
            # (#145): a translator wants the renderings, not the definition.
            text = str(entry.get("usage") or entry.get("meaning") or "").strip()
            if text:
                glosses.append(text)
        return "; ".join(glosses)[:160]

    def ai_propose_cross_verse(self, chapter: str, verses: list[str]) -> dict[str, Any]:
        """alignment.crossVerse.aiPropose: the same question as
        `alignment.crossVerse.propose`, asked of a model as well (#146).

        Read-only, exactly like its offline sibling: this returns proposals and
        writes nothing. A link is still written only by
        `alignment.crossVerse.link`, whether the reviewer clicked Accept or the
        caller is applying a proposal this marked `autoLinkable`.

        `autoLinkable` is set only where the model's pick and the offline
        scorer's top candidate are the same uncontested pair, so the automatic
        write rests on two independent methods agreeing -- never on the model's
        own confidence, which is as uncalibrated as everything else in this
        pipeline.

        Returns a structured `unavailable` rather than raising when no API key is
        configured, the shape `start_triage` established: an offline project is a
        supported state, not an error the reviewer has to dismiss.
        """
        self._require_project()
        chapter = str(chapter)
        if not isinstance(verses, list) or not verses:
            raise ProjectError("A cross-verse AI proposal needs at least one verse.")
        try:
            client = self._ai_client("alignment")
        except AIError as exc:
            return {
                "chapter": chapter, "verses": [str(v) for v in verses], "proposals": [],
                "calibrationVersion": cross_verse_ai_proposals.AI_PROPOSAL_CALIBRATION_VERSION,
                "unavailable": {"reason": "no-api-key", "message": str(exc)},
            }

        # The offline pass first: it is the other half of the agreement gate, and
        # it is also what makes a disagreement visible rather than invisible.
        offline = self.propose_cross_verse(chapter, verses)
        wanted = [str(verse) for verse in offline.get("verses", verses)]
        scan = self.gap_scan(chapter)
        gaps_by_verse = {
            str(entry["verse"]): entry for entry in scan.get("verses", ())
            if str(entry["verse"]) in set(wanted) and entry.get("readable")
        }
        verse_texts: dict[str, str] = {}
        for verse in gaps_by_verse:
            try:
                verse_texts[verse] = strip_usfm(self.project.target_verse_text(chapter, verse))
            except Exception:
                verse_texts[verse] = ""

        def call_model(instructions: str, input_text: str) -> dict[str, Any]:
            return client.propose_cross_verse_links(
                instructions, input_text, cross_verse_ai_proposals.LINK_SCHEMA,
            )

        result = cross_verse_ai_proposals.propose_with_model(
            gaps_by_verse, offline, call_model,
            chapter=chapter,
            verse_order=[str(v) for v in self.project.verses(chapter)],
            verse_texts=verse_texts,
            glosses=self._cross_verse_gloss_table(gaps_by_verse),
            error=AIError,
        )
        if result.get("modelConsulted"):
            # #473: which model answered, recorded with the result.
            result["model"] = client.model
            result["reasoningEffort"] = client._effective_reasoning_effort()
            usage = getattr(client, "last_usage", None)
            self.settings.record_ai_usage(
                getattr(usage, "total_tokens", 0) or 0, getattr(client, "last_cost_usd", 0.0) or 0.0,
            )
        result["chapter"] = chapter
        result["verses"] = wanted
        # The offline pass's own proposals are returned alongside, so the strip can
        # show what statistics alone found even when the model returned nothing.
        result["corpusProposals"] = offline.get("proposals", [])
        if offline.get("unavailable"):
            result["corpusUnavailable"] = offline["unavailable"]
        return result

    def _cross_verse_annotations(self, chapter: str, verse: str, inventory) -> dict[str, Any]:
        """Links touching one verse, with this verse's positional ids resolved
        from the stored signatures (ids are never persisted, #117)."""
        links = []
        accounted_ids: list[str] = []
        realized_ids: list[str] = []
        for link in self.project.cross_verse_links.links_for_verse(chapter, verse):
            source, target = link.get("source", {}), link.get("target", {})
            entry = dict(link)
            entry["sourceTopId"] = None
            entry["targetBottomId"] = None
            if source.get("chapter") == chapter and source.get("verse") == verse:
                entry["sourceTopId"] = inventory.top_sig_to_id.get(source.get("signature", ""))
            if target.get("chapter") == chapter and target.get("verse") == verse:
                entry["targetBottomId"] = inventory.bottom_sig_to_id.get(target.get("signature", ""))
            if link.get("state") == "active":
                if entry["sourceTopId"]:
                    realized_ids.append(entry["sourceTopId"])
                if entry["targetBottomId"]:
                    accounted_ids.append(entry["targetBottomId"])
            links.append(entry)
        # #217: the same rows, folded into their composite groups. A pair is a
        # row; a group is what the reviewer decided.
        groups: dict[str, dict[str, Any]] = {}
        for entry in links:
            group_id = cross_verse_tool.group_of(entry)
            group = groups.setdefault(group_id, {
                "groupId": group_id, "state": entry.get("state"),
                "sourceChapter": entry["source"]["chapter"], "sourceVerse": entry["source"]["verse"],
                "targetChapter": entry["target"]["chapter"], "targetVerse": entry["target"]["verse"],
                "sources": {}, "targets": {}, "linkIds": [],
            })
            group["sources"].setdefault(entry["source"]["signature"], {
                "word": entry["source"]["word"], "topId": entry["sourceTopId"],
            })
            group["targets"].setdefault(entry["target"]["signature"], {
                "word": entry["target"]["word"], "bottomId": entry["targetBottomId"],
            })
            group["linkIds"].append(entry["id"])
        group_list = []
        for group in groups.values():
            sources, targets = list(group.pop("sources").values()), list(group.pop("targets").values())
            group.update({
                "sources": sources, "targets": targets,
                "relation": cross_verse_tool.relation(len(sources), len(targets)),
                "sourceTopIds": [s["topId"] for s in sources if s["topId"]],
                "targetBottomIds": [t["bottomId"] for t in targets if t["bottomId"]],
            })
            group_list.append(group)
        return {
            "links": links, "groups": group_list,
            "accountedIds": list(dict.fromkeys(accounted_ids)),
            "realizedIds": list(dict.fromkeys(realized_ids)),
        }

    def _null_annotations(self, chapter: str, verse: str, inventory) -> dict[str, Any]:
        """One verse's null decisions (#216), with positional ids resolved from
        the stored signatures. Only an *active* decision closes a gap. A source
        decision whose signature this load cannot resolve is reported `stale`
        rather than dropped: no edit path removes a source token, so it means
        the source pack itself changed, and the reviewer should see that."""
        found: dict[str, list[dict[str, Any]]] = {"source": [], "target": []}
        ids: dict[str, list[str]] = {"source": [], "target": []}
        for decision in self.project.null_decisions.decisions_for_verse(chapter, verse):
            side = decision.get("side")
            if side not in found:
                continue
            signature = (decision.get("token") or {}).get("signature", "")
            lookup = inventory.top_sig_to_id if side == "source" else inventory.bottom_sig_to_id
            token_id = lookup.get(signature)
            active = decision.get("state") == "active"
            found[side].append({
                "id": token_id, "decisionId": decision.get("id"),
                "word": (decision.get("token") or {}).get("word", ""),
                "reason": decision.get("reason"), "note": decision.get("note", ""),
                "origin": decision.get("origin", "human"), "state": decision.get("state"),
                "invalidReason": decision.get("invalidReason"),
                "stale": active and token_id is None,
            })
            if active and token_id:
                ids[side].append(token_id)
        return {
            "source": found["source"], "target": found["target"],
            "sourceIds": ids["source"], "targetIds": ids["target"],
        }

    def _null_ref(self, ref: Any) -> tuple[str, str, str, str]:
        if not isinstance(ref, dict):
            raise ProjectError("A null decision needs {chapter, verse, side, id}.")
        chapter, verse = str(ref.get("chapter") or ""), str(ref.get("verse") or "")
        side, token_id = str(ref.get("side") or ""), str(ref.get("id") or "")
        if not chapter or not verse or not side or not token_id:
            raise ProjectError("A null decision needs chapter, verse, side and the token id.")
        if chapter not in self.project.chapters():
            raise ProjectError(f"Chapter {chapter} does not exist in this project.")
        if verse not in set(self.project.verses(chapter)):
            raise ProjectError(f"Verse {chapter}:{verse} does not exist in this project.")
        return chapter, verse, side, token_id

    def set_null_decision(self, params: Any, *, origin: str = "human") -> dict[str, Any]:
        """alignment.null.set (#216): record that one token has no counterpart,
        for a reason. Refused when the token already has a counterpart -- a
        source word in a group with target words, a target word in any group, or
        either end of an active cross-verse link: a null is a home of its own,
        and a token has one home."""
        self._require_project()
        chapter, verse, side, token_id = self._null_ref(params)
        side, reason = null_decisions_tool.validate(side, str(params.get("reason") or ""), origin)
        alignment = self.project.load_verse_alignment(chapter, verse)
        inventory = make_inventory(alignment)
        token = (inventory.top_ids if side == "source" else inventory.bottom_ids).get(token_id)
        if token is None:
            raise AlignmentError("That word is not in this verse any more. Reload before marking it.")
        if side == "source":
            if any(group.bottom_words and any(t.signature == token.signature for t in group.top_words)
                   for group in alignment.alignments):
                raise AlignmentError(
                    f"{token.word} is already aligned within {chapter}:{verse}; unalign it before marking it {reason.lower()}."
                )
        else:
            if any(t.signature == token.signature for t in alignment.aligned_bottom()):
                raise AlignmentError(
                    f"{token.word} is already aligned within {chapter}:{verse}; unalign it before marking it {reason.lower()}."
                )
            current = {t.signature for t in self._target_token_inventory(self.project.target_verse_text(chapter, verse))}
            if token.signature not in current:
                raise AlignmentError(f"{token.word} is no longer in the text of {chapter}:{verse}.")
        cross = self._cross_verse_annotations(chapter, verse, inventory)
        if token_id in (cross["realizedIds"] if side == "source" else cross["accountedIds"]):
            raise AlignmentError(
                f"{token.word} is linked to another verse; remove that link before marking it {reason.lower()}."
            )
        decision = self.project.null_decisions.set(
            chapter, verse, side, token, reason, note=str(params.get("note") or ""), origin=origin,
        )
        return self._null_result(decision)

    def clear_null_decision(self, decision_id: str) -> dict[str, Any]:
        self._require_project()
        if not decision_id:
            raise ProjectError("Clearing a null decision needs its decisionId.")
        decision = self.project.null_decisions.clear(decision_id)
        return self._null_result(decision)

    def _null_result(self, decision: dict[str, Any]) -> dict[str, Any]:
        # A null decision is alignment state Stage 6B/8 read (#218), so it
        # stales downstream records exactly as a link change does.
        if self.passage_semantic_runtime is not None:
            self.passage_semantic_runtime.synchronize_alignment_state()
        self._refresh_progress_alignment(str(decision["chapter"]))
        return {
            "decision": decision,
            "context": self._alignment_context(decision["chapter"], decision["verse"]),
        }

    def _cross_verse_ref(self, ref: Any, id_key: str) -> tuple[str, str, str]:
        if not isinstance(ref, dict):
            raise ProjectError("A cross-verse link needs source and target as {chapter, verse, id} objects.")
        chapter, verse, token_id = str(ref.get("chapter") or ""), str(ref.get("verse") or ""), str(ref.get(id_key) or "")
        if not chapter or not verse or not token_id:
            raise ProjectError(f"A cross-verse link end needs chapter, verse and {id_key}.")
        if chapter not in self.project.chapters():
            raise ProjectError(f"Chapter {chapter} does not exist in this project.")
        if verse not in set(self.project.verses(chapter)):
            raise ProjectError(f"Verse {chapter}:{verse} does not exist in this project.")
        return chapter, verse, token_id

    def _cross_verse_result(self, link: dict[str, Any]) -> dict[str, Any]:
        source, target = link["source"], link["target"]
        # #119: a link is alignment state Stage 6B reads as evidence, so the
        # same digest-keyed staling that follows a tC alignment save follows
        # a link change -- in this session, not only after a reopen.
        if self.passage_semantic_runtime is not None:
            self.passage_semantic_runtime.synchronize_alignment_state()
        for chapter in {str(source["chapter"]), str(target["chapter"])}:
            self._refresh_progress_alignment(chapter)
        return {
            "link": link,
            "source": self._alignment_context(source["chapter"], source["verse"]),
            "target": self._alignment_context(target["chapter"], target["verse"]),
        }

    def link_cross_verse(
        self, source: Any, target: Any, origin: str = "", *,
        sources: Any = None, targets: Any = None, run_id: str = "",
    ) -> dict[str, Any]:
        """Record that source token(s) of one verse are realized by target
        word(s) of another verse (#117), as one composite group (#217).

        Two shapes: the original single pair `{source, target}`, or
        `{sources: [...], targets: [...]}` for a 1:N, N:1 or N:M group. Either
        way every end must have no other home -- not aligned within its own
        verse, not marked null, not at either end of a different active link.

        A single pair onto a source or target that is *already* in a group
        between the same two verses extends that group (unlink, then link the
        union): dragging a second word onto a cross-verse realization means
        "this one too", and refusing it would make the drag useless. A group
        reaching a third verse is refused instead -- one group spans exactly
        two verses.

        Refused when both ends are the same verse (that is what
        alignment.realign is for), or when a target word is not in the current
        text. Nothing in alignmentData/ changes.
        """
        self._require_project()
        source_refs = list(sources) if isinstance(sources, list) and sources else [source]
        target_refs = list(targets) if isinstance(targets, list) and targets else [target]
        parsed_sources = [self._cross_verse_ref(ref, "topId") for ref in source_refs]
        parsed_targets = [self._cross_verse_ref(ref, "bottomId") for ref in target_refs]
        if len({(c, v) for c, v, _ in parsed_sources}) != 1 or len({(c, v) for c, v, _ in parsed_targets}) != 1:
            raise AlignmentError(
                "A cross-verse group links words of one source verse to words of one other verse."
            )
        s_chapter, s_verse, _ = parsed_sources[0]
        t_chapter, t_verse, _ = parsed_targets[0]
        if (s_chapter, s_verse) == (t_chapter, t_verse):
            raise AlignmentError(
                "Both words are in the same verse; align them in that verse instead of linking across verses."
            )
        s_alignment = self.project.load_verse_alignment(s_chapter, s_verse)
        s_inventory = make_inventory(s_alignment)
        t_alignment = self.project.load_verse_alignment(t_chapter, t_verse)
        t_inventory = make_inventory(t_alignment)
        s_tokens = []
        for _, _, top_id in parsed_sources:
            token = s_inventory.top_ids.get(top_id)
            if token is None:
                raise AlignmentError("The source token id is not in that verse any more. Reload before linking.")
            s_tokens.append(token)
        t_tokens = []
        for _, _, bottom_id in parsed_targets:
            token = t_inventory.bottom_ids.get(bottom_id)
            if token is None:
                raise AlignmentError("The target word id is not in that verse any more. Reload before linking.")
            t_tokens.append(token)
        current = {t.signature for t in self._target_token_inventory(self.project.target_verse_text(t_chapter, t_verse))}
        for s_token in s_tokens:
            self._refuse_if_null_decided(s_chapter, s_verse, "source", s_token)
            for group in s_alignment.alignments:
                if group.bottom_words and any(t.signature == s_token.signature for t in group.top_words):
                    raise AlignmentError(
                        f"{s_token.word} is already aligned within {s_chapter}:{s_verse}; unalign it there first."
                    )
        for t_token in t_tokens:
            self._refuse_if_null_decided(t_chapter, t_verse, "target", t_token)
            if any(t.signature == t_token.signature for t in t_alignment.aligned_bottom()):
                raise AlignmentError(
                    f"{t_token.word} is already aligned within {t_chapter}:{t_verse}; unalign it there first."
                )
            if t_token.signature not in current:
                raise AlignmentError(
                    f"{t_token.word} is no longer in the text of {t_chapter}:{t_verse}."
                )

        # One home (#217): an end already in an active group either extends
        # that group (same two verses, single-pair call) or is refused.
        store = self.project.cross_verse_links
        existing_groups: dict[str, list[dict[str, Any]]] = {}
        for s_token in s_tokens:
            for link in self._active_links_for_end(s_chapter, s_verse, "source", s_token.signature):
                existing_groups.setdefault(cross_verse_tool.group_of(link), []).append(link)
        for t_token in t_tokens:
            for link in self._active_links_for_end(t_chapter, t_verse, "target", t_token.signature):
                existing_groups.setdefault(cross_verse_tool.group_of(link), []).append(link)
        extend: list[dict[str, Any]] = []
        for group_id in existing_groups:
            members = [m for m in store.group_members(group_id) if m.get("state") == "active"]
            if not members:
                continue
            first = members[0]
            same_verses = (
                (first["source"]["chapter"], first["source"]["verse"]) == (s_chapter, s_verse)
                and (first["target"]["chapter"], first["target"]["verse"]) == (t_chapter, t_verse)
            )
            if not same_verses or len(s_tokens) > 1 or len(t_tokens) > 1:
                held = existing_groups[group_id][0]
                src, tgt = held["source"], held["target"]
                raise AlignmentError(
                    f"{src['word']} ({src['chapter']}:{src['verse']}) is already linked to "
                    f"{tgt['word']} ({tgt['chapter']}:{tgt['verse']}); remove that link first."
                )
            extend.extend(members)
        if extend:
            held_sources = {m["source"]["signature"] for m in extend}
            held_targets = {m["target"]["signature"] for m in extend}
            source_sigs = held_sources | {t.signature for t in s_tokens}
            target_sigs = held_targets | {t.signature for t in t_tokens}
            if source_sigs == held_sources and target_sigs == held_targets:
                held = extend[0]
                raise AlignmentError(
                    f"{held['source']['word']} ({s_chapter}:{s_verse}) is already linked to "
                    f"{held['target']['word']} ({t_chapter}:{t_verse})."
                )
            s_tokens = [t for t in s_inventory.top_ids.values() if t.signature in source_sigs]
            t_tokens = [t for t in t_inventory.bottom_ids.values() if t.signature in target_sigs]
            if len(s_tokens) != len(source_sigs) or len(t_tokens) != len(target_sigs):
                raise AlignmentError("A word of that cross-verse group is no longer in its verse. Reload first.")
            group_ids = {cross_verse_tool.group_of(m) for m in extend}
            for group_id in group_ids:
                store.unlink_group(group_id, origin=str(origin or ""), extra={"extendedInto": True})
        written = store.link_group(
            s_chapter, s_verse, s_tokens, t_chapter, t_verse, t_tokens,
            origin=str(origin or ""), run_id=run_id,
        )
        result = self._cross_verse_result(written[0])
        result["group"] = {
            "groupId": written[0]["groupId"], "relation": written[0]["relation"],
            "linkIds": [w["id"] for w in written], "extended": bool(extend),
        }
        return result

    def _active_links_for_end(self, chapter: str, verse: str, side: str, signature: str) -> list[dict[str, Any]]:
        found = []
        for link in self.project.cross_verse_links.links_for_verse(chapter, verse):
            end = link.get(side, {})
            if (link.get("state") == "active" and end.get("chapter") == chapter
                    and end.get("verse") == verse and end.get("signature") == signature):
                found.append(link)
        return found

    def _refuse_if_homed_elsewhere(
        self, chapter: str, verse: str, current: VerseAlignment, proposed: VerseAlignment,
    ) -> None:
        """One token, one home (#217). A token that *gains* a counterpart in
        this save -- a source word entering a group with target words, a target
        word entering any group -- must not already be at an end of an active
        cross-verse link or carry an active null decision. Tokens leaving a
        group never conflict, and a token that was already grouped before this
        save is left alone (a pre-existing double home is reported by the
        verse context, not made worse or silently repaired here)."""
        def grouped_tops(alignment: VerseAlignment) -> set[str]:
            return {t.signature for g in alignment.alignments if g.bottom_words for t in g.top_words}

        def grouped_bottoms(alignment: VerseAlignment) -> set[str]:
            return {t.signature for t in alignment.aligned_bottom()}

        gained_tops = grouped_tops(proposed) - grouped_tops(current)
        gained_bottoms = grouped_bottoms(proposed) - grouped_bottoms(current)
        if not gained_tops and not gained_bottoms:
            return
        words = {t.signature: t.word for t in proposed.all_top()}
        words.update({t.signature: t.word for t in proposed.all_bottom()})
        for link in self.project.cross_verse_links.links_for_verse(chapter, verse):
            if link.get("state") != "active":
                continue
            for side, gained in (("source", gained_tops), ("target", gained_bottoms)):
                end = link.get(side, {})
                if end.get("chapter") == chapter and end.get("verse") == verse and end.get("signature") in gained:
                    other = link["target"] if side == "source" else link["source"]
                    raise AlignmentError(
                        f"{end.get('word')} in {chapter}:{verse} is linked to {other.get('word')} in "
                        f"{other.get('chapter')}:{other.get('verse')}; remove that link before aligning it here."
                    )
        for decision in self.project.null_decisions.decisions_for_verse(chapter, verse):
            if decision.get("state") != "active":
                continue
            gained = gained_tops if decision.get("side") == "source" else gained_bottoms
            signature = (decision.get("token") or {}).get("signature")
            if signature in gained:
                raise AlignmentError(
                    f"{words.get(signature, (decision.get('token') or {}).get('word', ''))} in {chapter}:{verse} is marked "
                    f"{str(decision.get('reason', '')).lower()}; clear that before aligning it."
                )

    def _refuse_if_null_decided(self, chapter: str, verse: str, side: str, token) -> None:
        """A token marked as having no counterpart cannot also be linked
        (#216): one token, one home. The reviewer clears the decision first."""
        for decision in self.project.null_decisions.decisions_for_verse(chapter, verse):
            if (decision.get("state") == "active" and decision.get("side") == side
                    and (decision.get("token") or {}).get("signature") == token.signature):
                raise AlignmentError(
                    f"{token.word} in {chapter}:{verse} is marked {str(decision.get('reason', '')).lower()}; "
                    "clear that first."
                )

    def unlink_cross_verse(self, link_id: str, group_id: str = "") -> dict[str, Any]:
        """Remove a link's whole group (#217), by any of its link ids or by
        its `groupId`. A composite group is one realization; removing one pair
        of it would leave a claim nobody made."""
        self._require_project()
        if not link_id and not group_id:
            raise ProjectError("A cross-verse unlink needs the link id or the group id.")
        if link_id:
            link = self.project.cross_verse_links.unlink(link_id)
        else:
            link = self.project.cross_verse_links.unlink_group(group_id)[0]
        return self._cross_verse_result(link)

    # ---- automatic two-pass alignment (#219) -----------------------------------

    def _auto_window_verses(self, chapter: str, verses: Any) -> list[str]:
        """Validate a window: 1..5 known verses of one chapter, contiguous in
        the chapter's own order (verse strings stay opaque, gotcha 12)."""
        if not isinstance(verses, list) or not verses:
            raise ProjectError("Automatic alignment needs a list of verses.")
        if chapter not in self.project.chapters():
            raise ProjectError(f"Chapter {chapter} does not exist in this project.")
        order = [str(v) for v in self.project.verses(chapter) if str(v) != "front"]
        wanted = list(dict.fromkeys(str(v) for v in verses))
        for verse in wanted:
            if verse not in order:
                raise ProjectError(f"Verse {chapter}:{verse} does not exist in this project.")
        if len(wanted) > alignment_window.MAX_WINDOW_VERSES:
            raise ProjectError(
                f"Automatic alignment takes at most {alignment_window.MAX_WINDOW_VERSES} verses at a time; "
                "use the chapter job for more."
            )
        positions = sorted(order.index(v) for v in wanted)
        if positions[-1] - positions[0] + 1 != len(positions):
            raise ProjectError("Automatic alignment needs consecutive verses.")
        return [order[i] for i in positions]

    def _auto_align_summary(self, chapter: str, verse: str, alignment) -> dict[str, Any] | None:
        """The last automatic pass on this verse (#219), as every alignment
        context reports it. `stale` when the verse or its alignment changed
        after the pass, so its verdict may no longer describe it."""
        try:
            verdict = self._auto_verdict(chapter, verse)
        except Exception:
            return None
        if not verdict:
            return None
        try:
            stale = (
                verdict.get("alignmentFingerprint") != alignment_fingerprint(alignment)
                or verdict.get("targetFingerprint") != target_token_fingerprint(
                    alignment, self.project.target_verse_text(chapter, verse))
            )
        except Exception:
            stale = True
        return {
            "verdict": verdict.get("verdict"), "runId": verdict.get("runId", ""),
            "createdAt": verdict.get("createdAt", ""), "stale": bool(stale) and verdict.get("verdict") != "REVERTED",
            "issues": len(verdict.get("issues") or ()), "suggestions": len(verdict.get("suggestions") or ()),
        }

    def _auto_verdict(self, chapter: str, verse: str) -> dict[str, Any] | None:
        identity = self.project.workbench_identity
        row_id = natural_row_id(identity.project_id, self.project.book_id, "alignment_verdicts", str(chapter), str(verse))
        row = self.project.workbench.get("alignment_verdicts", row_id)
        if row is None:
            return None
        try:
            payload = json.loads(row["payload_json"])
        except (TypeError, ValueError):
            return None
        return payload if isinstance(payload, dict) else None

    def _write_auto_verdict(self, chapter: str, verse: str, payload: dict[str, Any]) -> None:
        identity = self.project.workbench_identity
        row_id = natural_row_id(identity.project_id, self.project.book_id, "alignment_verdicts", str(chapter), str(verse))
        self.project.workbench._write(
            "alignment_verdicts", row_id,
            project_id=identity.project_id, book_id=self.project.book_id, payload=payload,
            actor_id=identity.actor_id, device_id=identity.device_id, expected_revision=None,
            extra_columns={"chapter": str(chapter), "verse": str(verse)},
        )

    def _auto_owned(self, chapter: str, verses: list[str]) -> dict[str, set]:
        """What earlier automatic passes wrote in these verses and is still
        exactly as written, from their ledgers: tC groups (by their signature
        sets), link groups and null decisions. Everything else a token is in is
        a reviewer's home."""
        owned: dict[str, set] = {"groups": set(), "links": set(), "nulls": set()}
        for verse in verses:
            ledger = (self._auto_verdict(chapter, verse) or {}).get("applied") or {}
            for group in ledger.get("groups", ()):
                owned["groups"].add((verse, frozenset(group.get("tops", ())), frozenset(group.get("bottoms", ()))))
            owned["links"].update(str(g) for g in ledger.get("links", ()))
            owned["nulls"].update(str(n) for n in ledger.get("nulls", ()))
        return owned

    def _build_auto_window(self, chapter: str, verses: list[str], owned: dict[str, set]):
        """The window both passes see, with every token marked homed when a
        reviewer (not an earlier automatic pass) gave it a home."""
        window_verses = []
        first_alignment = None
        glosses_input: dict[str, Any] = {}
        texts: list[str] = []
        for verse in verses:
            alignment = self.project.load_verse_alignment(chapter, verse)
            first_alignment = first_alignment or alignment
            inventory = make_inventory(alignment)
            text = self.project.target_verse_text(chapter, verse)
            texts.append(text)
            human_tops: set[str] = set()
            human_bottoms: set[str] = set()
            for group in alignment.alignments:
                tops = frozenset(t.signature for t in group.top_words)
                bottoms = frozenset(t.signature for t in group.bottom_words)
                if not bottoms:
                    continue
                if (verse, tops, bottoms) in owned["groups"]:
                    continue
                human_tops |= tops
                human_bottoms |= bottoms
            for link in self.project.cross_verse_links.links_for_verse(chapter, verse):
                if link.get("state") != "active":
                    continue
                # An earlier pass's link group is this pass's to re-decide only
                # when both its ends are inside this window; one reaching a verse
                # this window cannot see stays put, as a fixed home.
                inside = all(
                    end.get("chapter") == chapter and end.get("verse") in verses
                    for end in (link["source"], link["target"])
                )
                if cross_verse_tool.group_of(link) in owned["links"] and inside:
                    continue
                if (link["source"]["chapter"], link["source"]["verse"]) == (chapter, verse):
                    human_tops.add(link["source"]["signature"])
                if (link["target"]["chapter"], link["target"]["verse"]) == (chapter, verse):
                    human_bottoms.add(link["target"]["signature"])
            for decision in self.project.null_decisions.decisions_for_verse(chapter, verse):
                if decision.get("state") != "active" or decision.get("id") in owned["nulls"]:
                    continue
                signature = (decision.get("token") or {}).get("signature")
                (human_tops if decision.get("side") == "source" else human_bottoms).add(signature)
            sources = [
                alignment_window.WindowToken(
                    alignment_agreement.TokenKey("source", verse, token.signature), token.word, token_id,
                    strong=token.strong, lemma=token.lemma, morph=token.morph,
                    homed=token.signature in human_tops,
                )
                for token_id, token in inventory.top_ids.items()
            ]
            targets = []
            for token in self._target_token_inventory(text):
                token_id = inventory.bottom_sig_to_id.get(token.signature)
                if not token_id:
                    continue
                targets.append(alignment_window.WindowToken(
                    alignment_agreement.TokenKey("target", verse, token.signature), token.word, token_id,
                    homed=token.signature in human_bottoms,
                ))
            glosses_input[verse] = {"sourceGaps": [{"strong": t.strong, "morph": t.morph} for t in inventory.top_ids.values()]}
            window_verses.append(alignment_window.WindowVerse(verse, strip_usfm(text), sources, targets))
        language = PluginRegistry().detect_project(self.project, first_alignment, " ".join(texts))
        reference = f"{self.project.book_id.upper()} {chapter}:{verses[0]}" + (f"-{verses[-1]}" if len(verses) > 1 else "")
        window = alignment_window.build_window(
            chapter, window_verses, reference=reference,
            glosses=self._cross_verse_gloss_table(glosses_input),
            source_language=getattr(language, "source_name", ""), target_language=getattr(language, "target_name", ""),
        )
        return window, str(getattr(language, "prompt_guidance", "") or "")

    def _auto_corpus(self, chapter: str, verses: list[str]) -> "alignment_agreement.CorpusCheck":
        try:
            offline = self.propose_cross_verse(chapter, verses)
        except Exception as exc:  # optional evidence: a failure costs the check, not the run
            return alignment_agreement.CorpusCheck(checked=False, reason=f"error: {exc}")
        if offline.get("unavailable"):
            return alignment_agreement.CorpusCheck(
                checked=False, reason=str((offline["unavailable"] or {}).get("reason") or "unavailable"),
            )
        check = alignment_agreement.CorpusCheck(checked=True)
        for proposal in offline.get("proposals", ()) or ():
            source, target = proposal.get("source") or {}, proposal.get("target") or {}
            s_key = alignment_agreement.TokenKey("source", str(source.get("verse", "")), str(source.get("signature", "")))
            t_key = alignment_agreement.TokenKey("target", str(target.get("verse", "")), str(target.get("signature", "")))
            check.best.setdefault(s_key, t_key)
            if proposal.get("contested"):
                check.contested.add(t_key)
        return check

    def _token_id(self, chapter: str, verse: str, side: str, signature: str) -> str | None:
        inventory = make_inventory(self.project.load_verse_alignment(chapter, verse))
        lookup = inventory.top_sig_to_id if side == "source" else inventory.bottom_sig_to_id
        return lookup.get(signature)

    def _revert_auto_writes(
        self, chapter: str, verse: str, ledger: dict[str, Any], *, run_id: str,
        window: list[str] | None = None,
    ) -> dict[str, Any]:
        """Undo what one automatic pass wrote in one verse -- only what is still
        exactly as it was written. A group, link or decision a reviewer has
        since changed is left alone and reported in `skipped`."""
        skipped: list[str] = []
        kept_links: list[str] = []
        extra = {"revertOf": ledger.get("runId", ""), "supersededBy": run_id} if run_id else {"revertOf": ledger.get("runId", "")}
        store = self.project.cross_verse_links
        for group_id in ledger.get("links", ()):
            members = [m for m in store.group_members(str(group_id)) if m.get("state") == "active"]
            if not members:
                continue
            if window is not None and not all(
                m[end]["chapter"] == chapter and m[end]["verse"] in window
                for m in members for end in ("source", "target")
            ):
                # Reaches outside the window that is re-deciding: not ours to undo.
                kept_links.append(str(group_id))
                continue
            store.unlink_group(str(group_id), origin="ai-auto", extra=extra)
        for decision_id in ledger.get("nulls", ()):
            decision = self.project.null_decisions.get(str(decision_id))
            if decision is None:
                continue
            if decision.get("origin") != "ai-auto":
                skipped.append(f"null {decision_id}")
                continue
            self.project.null_decisions.clear(str(decision_id), origin="ai-auto", extra=extra)
        groups = ledger.get("groups", ())
        if groups:
            current = self.project.load_verse_alignment(chapter, verse)
            intact = {
                (frozenset(t.signature for t in g.top_words), frozenset(t.signature for t in g.bottom_words))
                for g in current.alignments if g.bottom_words
            }
            bottoms = set()
            for group in groups:
                key = (frozenset(group.get("tops", ())), frozenset(group.get("bottoms", ())))
                if key in intact:
                    bottoms |= set(key[1])
                else:
                    skipped.append("group " + "+".join(sorted(group.get("tops", ()))))
            if bottoms:
                proposed = unalign_bottom(current, [t for t in current.aligned_bottom() if t.signature in bottoms])
                self._save_alignment(chapter, verse, proposed, current.to_dict(), "ai_auto_revert")
        return {"skipped": skipped, "keptLinks": kept_links}

    def auto_align_window(
        self, chapter: str, verses: Any, *, apply: bool = True, run_id: str = "", job_id: str = "",
        passes: dict[str, Any] | None = None,
        report: Callable[[dict[str, Any]], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """alignment.window.autoAlign (#219): ask the window twice, write what
        both passes agree on, suggest the rest, report what neither placed.

        `passes` lets the chapter job (#221) hand in passes it already asked
        for, so reconciling across windows needs no second request. `report`
        and `cancelled` are the job's checkpoints (#242): the pass about to be
        asked, then reconcile and apply; a cancel seen at any of them ends the
        window with AutoAlignCancelled before its write.
        Returns a structured `unavailable` -- never raises -- when no provider
        is configured: offline is a supported state. Nothing is ever sent on
        open, import or check; this runs only on an explicit request.
        """
        self._require_project()
        chapter = str(chapter)
        ordered = self._auto_window_verses(chapter, verses)
        run_id = run_id or f"aa-{uuid.uuid4().hex[:12]}"
        base = {
            "chapter": chapter, "verses": ordered, "runId": run_id,
            "calibrationVersion": alignment_agreement.AGREEMENT_CALIBRATION_VERSION,
        }
        owned = self._auto_owned(chapter, ordered)
        window, guidance = self._build_auto_window(chapter, ordered, owned)
        usage = {"calls": 0, "totalTokens": 0, "estimatedCostUSD": 0.0}

        def checkpoint(**event: Any) -> None:
            if cancelled is not None and cancelled():
                raise auto_align_jobs.AutoAlignCancelled(
                    "Automatic alignment was cancelled before anything was written."
                )
            if report is not None:
                report(event)

        if passes is None:
            try:
                client = self._ai_client("alignment")
            except AIError as exc:
                return {**base, "results": [], "unavailable": {"reason": "no-api-key", "message": str(exc)}}
            # #473: the model behind every verdict of this run, on the run
            # result and (below) on each stored verdict row.
            base["model"] = client.model
            base["reasoningEffort"] = client.reasoning_effort

            def call_model(instructions: str, input_text: str, direction: str) -> dict[str, Any]:
                raw = client.propose_window_alignment(instructions, input_text, alignment_window.SCHEMA, direction)
                tokens = int(getattr(getattr(client, "last_usage", None), "total_tokens", 0) or 0)
                cost = float(getattr(client, "last_cost_usd", 0.0) or 0.0)
                self.settings.record_ai_usage(tokens, cost)
                usage["calls"] += 1
                usage["totalTokens"] += tokens
                usage["estimatedCostUSD"] = round(usage["estimatedCostUSD"] + cost, 6)
                return raw

            checkpoint(**{"pass": 1, "of": 2, "direction": alignment_window.SOURCE_FIRST})
            pass_a = alignment_window.ask(window, call_model, alignment_window.SOURCE_FIRST, guidance=guidance, error=AIError)
            checkpoint(**{"pass": 2, "of": 2, "direction": alignment_window.TARGET_FIRST})
            pass_b = alignment_window.ask(window, call_model, alignment_window.TARGET_FIRST, guidance=guidance, error=AIError)
        else:
            pass_a = alignment_window.decode(passes.get(alignment_window.SOURCE_FIRST), window, alignment_window.SOURCE_FIRST, error=AIError)
            pass_b = alignment_window.decode(passes.get(alignment_window.TARGET_FIRST), window, alignment_window.TARGET_FIRST, error=AIError)
        checkpoint(stage="reconcile")
        corpus = self._auto_corpus(chapter, ordered)
        agreement = alignment_agreement.agree(
            pass_a, pass_b, tokens=window.tokens(), corpus=corpus, homed=window.homed(),
        )
        # The last checkpoint before anything is written.
        checkpoint(stage="apply")
        return self._apply_agreement(
            chapter, ordered, window, agreement, base=base, apply=apply, run_id=run_id, job_id=job_id,
            usage=usage, notes=[*pass_a.notes, *pass_b.notes],
        )

    def _apply_agreement(
        self, chapter: str, ordered: list[str], window, agreement, *, base: dict[str, Any], apply: bool,
        run_id: str, job_id: str, usage: dict[str, Any], notes: list[str],
    ) -> dict[str, Any]:
        TokenKey = alignment_agreement.TokenKey
        suggestions = list(agreement.suggestions)

        # Partition agreed edges: same-verse ones become tC groups per verse;
        # cross-verse ones become link groups, one per connected component. A
        # component reaching more than one source or target verse cannot be one
        # group (#217) and is offered instead.
        same_verse: dict[str, list[tuple]] = {}
        parent: dict[TokenKey, TokenKey] = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        cross_edges = []
        for (source, target), info in agreement.agreed_edges.items():
            if source.verse == target.verse:
                same_verse.setdefault(source.verse, []).append((source, target, info))
            else:
                cross_edges.append((source, target, info))
                parent[find(source)] = find(target)
        components: dict[TokenKey, list[tuple]] = {}
        for edge in cross_edges:
            components.setdefault(find(edge[0]), []).append(edge)
        cross_groups = []
        for edges in components.values():
            source_verses = {e[0].verse for e in edges}
            target_verses = {e[1].verse for e in edges}
            if len(source_verses) != 1 or len(target_verses) != 1:
                for source, target, info in edges:
                    suggestions.append(alignment_agreement.Suggestion(
                        kind="link", status="UNCERTAIN",
                        votes={alignment_window.SOURCE_FIRST: True, alignment_window.TARGET_FIRST: True},
                        source=source, target=target, confidence=int(info.get("confidence", 0)),
                        reason=alignment_agreement._join(info.get("reason"), "this realization spans more than two verses"),
                    ))
                continue
            cross_groups.append(edges)

        applied = {verse: {"groups": [], "links": [], "nulls": []} for verse in ordered}
        reverted: dict[str, Any] = {}
        failures: list[str] = []
        if apply:
            with self._checker_lock:
                # 1. Supersede the previous automatic pass's own writes.
                for verse in ordered:
                    ledger = (self._auto_verdict(chapter, verse) or {}).get("applied") or {}
                    if any(ledger.get(k) for k in ("groups", "links", "nulls")):
                        ledger = {**ledger, "runId": (self._auto_verdict(chapter, verse) or {}).get("runId", "")}
                        reverted[verse] = self._revert_auto_writes(chapter, verse, ledger, run_id=run_id, window=ordered)
                for verse, outcome in reverted.items():
                    applied[verse]["links"].extend(outcome.get("keptLinks", ()))
                # 2. Same-verse groups: compile agreed edges into legal tC groups.
                #    Thresholds are 0.0 on purpose: agreement is the gate, and
                #    AUTO_LINK_THRESHOLD (the AI review's own gate) is untouched.
                for verse, edges in same_verse.items():
                    current = self.project.load_verse_alignment(chapter, verse)
                    inventory = make_inventory(current)
                    links = []
                    for source, target, info in edges:
                        top_id = inventory.top_sig_to_id.get(source.signature)
                        bottom_id = inventory.bottom_sig_to_id.get(target.signature)
                        if top_id and bottom_id:
                            links.append({"top_id": top_id, "bottom_id": bottom_id,
                                          "confidence": int(info.get("confidence", 0)) / 100.0,
                                          "reason": info.get("reason", "")})
                    if not links:
                        continue
                    try:
                        proposal = compile_link_proposal(
                            current, {"links": links, "implicit_top_ids": [], "target_only_ids": []},
                            mode="gap_fill", auto_threshold=0.0, review_threshold=0.0,
                        )
                        if proposal.get("conflicts"):
                            raise AlignmentError("a compiled group would touch an existing reviewer group")
                        validate_preparation_proposal(current, proposal)
                        proposed = apply_proposal(current, proposal)
                        if proposed.to_dict() != current.to_dict():
                            self._save_alignment(chapter, verse, proposed, current.to_dict(), "ai_auto_align")
                    except AlignmentError as exc:
                        failures.append(f"{chapter}:{verse}: {exc}")
                        for source, target, info in edges:
                            suggestions.append(alignment_agreement.Suggestion(
                                kind="link", status="UNCERTAIN",
                                votes={alignment_window.SOURCE_FIRST: True, alignment_window.TARGET_FIRST: True},
                                source=source, target=target, confidence=int(info.get("confidence", 0)),
                                reason=alignment_agreement._join(info.get("reason"), f"not applied: {exc}"),
                            ))
                        continue
                    for group in proposal.get("groups", ()):
                        if group.get("origin") == "ai_compiled" and group.get("bottom_ids"):
                            applied[verse]["groups"].append({
                                "tops": sorted(inventory.top_ids[t].signature for t in group["top_ids"]),
                                "bottoms": sorted(inventory.bottom_ids[b].signature for b in group["bottom_ids"]),
                                "relation": group.get("relation", ""),
                            })
                # 3. Cross-verse groups, through the one link writer.
                for edges in cross_groups:
                    sources = sorted({e[0] for e in edges})
                    targets = sorted({e[1] for e in edges})
                    s_verse, t_verse = sources[0].verse, targets[0].verse
                    try:
                        s_refs = [{"chapter": chapter, "verse": s_verse,
                                   "topId": self._token_id(chapter, s_verse, "source", k.signature)} for k in sources]
                        t_refs = [{"chapter": chapter, "verse": t_verse,
                                   "bottomId": self._token_id(chapter, t_verse, "target", k.signature)} for k in targets]
                        if any(not r["topId"] for r in s_refs) or any(not r["bottomId"] for r in t_refs):
                            raise AlignmentError("a word is no longer in its verse")
                        linked = self.link_cross_verse(
                            None, None, "ai-auto", sources=s_refs, targets=t_refs, run_id=run_id,
                        )
                    except (AlignmentError, ProjectError) as exc:
                        failures.append(f"{chapter}:{s_verse}->{t_verse}: {exc}")
                        for source, target, info in edges:
                            suggestions.append(alignment_agreement.Suggestion(
                                kind="link", status="UNCERTAIN",
                                votes={alignment_window.SOURCE_FIRST: True, alignment_window.TARGET_FIRST: True},
                                source=source, target=target, confidence=int(info.get("confidence", 0)),
                                reason=alignment_agreement._join(info.get("reason"), f"not applied: {exc}"),
                            ))
                        continue
                    group_id = linked["group"]["groupId"]
                    applied[s_verse]["links"].append(group_id)
                    if group_id not in applied[t_verse]["links"]:
                        applied[t_verse]["links"].append(group_id)
                # 4. Agreed nulls.
                by_key = window.by_key()
                for key, info in agreement.agreed_nulls.items():
                    inventory = make_inventory(self.project.load_verse_alignment(chapter, key.verse))
                    lookup = inventory.top_sig_to_id if key.side == "source" else inventory.bottom_sig_to_id
                    pool = inventory.top_ids if key.side == "source" else inventory.bottom_ids
                    token_id = lookup.get(key.signature)
                    if not token_id or key not in by_key:
                        continue
                    try:
                        decision = self.project.null_decisions.set(
                            chapter, key.verse, key.side, pool[token_id], info["reason"],
                            note=info.get("note", ""), origin="ai-auto", run_id=run_id,
                        )
                    except AlignmentError as exc:
                        failures.append(f"{chapter}:{key.verse}: {exc}")
                        continue
                    applied[key.verse]["nulls"].append(decision["id"])
            if self.passage_semantic_runtime is not None:
                self.passage_semantic_runtime.synchronize_alignment_state()

        # Verdicts, one per verse.
        results = []
        for verse in ordered:
            context = self._alignment_context(chapter, verse)
            verse_tokens = {k for k in window.tokens() if k.verse == verse}
            issues = []
            remaining = self._remaining_gap_signatures(context)
            for key, notes_for in agreement.unplaced.items():
                if key.verse != verse:
                    continue
                if apply and key.signature not in remaining[key.side]:
                    continue
                token = window.by_key().get(key)
                issues.append({
                    "kind": "POSSIBLE_OMISSION" if key.side == "source" else "POSSIBLE_ADDITION",
                    "side": key.side, "signature": key.signature,
                    "word": token.word if token else "", "id": self._token_id(chapter, verse, key.side, key.signature),
                    "note": " · ".join(notes_for) or (
                        "Neither pass found this meaning anywhere in the passage." if key.side == "source"
                        else "Neither pass found a source word for this."
                    ),
                })
            verse_suggestions = [
                self._suggestion_view(chapter, s, window) for s in suggestions
                if any(t.verse == verse for t in s.tokens())
            ]
            if not apply:
                settled = (
                    {k for k in verse_tokens if k in window.homed()}
                    | {k for pair in agreement.agreed_edges for k in pair}
                    | set(agreement.agreed_nulls)
                )
                clean = not issues and not verse_suggestions and verse_tokens <= settled
            else:
                clean = not issues and not verse_suggestions and bool(context.get("accounted"))
            verdict = "ALIGNED_CLEAN" if clean else "NEEDS_REVIEW"
            alignment = self.project.load_verse_alignment(chapter, verse)
            payload = {
                "chapter": chapter, "verse": verse, "verdict": verdict, "runId": run_id,
                "jobId": job_id, "applyRequested": apply,
                "calibrationVersion": alignment_agreement.AGREEMENT_CALIBRATION_VERSION,
                "corpus": agreement.corpus, "issues": issues, "suggestions": verse_suggestions,
                "applied": applied[verse] if apply else {"groups": [], "links": [], "nulls": []},
                "reverted": reverted.get(verse, {}),
                "alignmentFingerprint": alignment_fingerprint(alignment),
                "targetFingerprint": target_token_fingerprint(alignment, self.project.target_verse_text(chapter, verse)),
                "window": ordered, "usage": usage, "createdAt": self.project.workbench._now(),
                "model": str(base.get("model") or ""), "reasoningEffort": str(base.get("reasoningEffort") or ""),
            }
            self._write_auto_verdict(chapter, verse, payload)
            results.append({
                "verse": verse, "verdict": verdict, "applied": payload["applied"], "issues": issues,
                "suggestions": verse_suggestions, "context": self._alignment_context(chapter, verse),
            })
        return {
            **base, "corpus": agreement.corpus, "results": results, "usage": usage,
            "notes": notes, "failures": failures,
        }

    @staticmethod
    def _remaining_gap_signatures(context: dict[str, Any]) -> dict[str, set[str]]:
        """The signatures of a context's live gaps, per side -- net of tC
        groups, links and nulls, exactly as `gap_ids` counts them."""
        top_sig = {t["id"]: f"{t['word']}␟{t['occurrence']}␟{t['occurrences']}" for t in context["topTokens"]}
        bottom_sig = {t["id"]: f"{t['word']}␟{t['occurrence']}␟{t['occurrences']}" for t in context["bottomTokens"]}
        matched_top = {i for g in context["groups"] if g["bottomIds"] for i in g["topIds"]}
        grouped_bottom = {i for g in context["groups"] for i in g["bottomIds"]}
        nulls = context.get("nullDecisions") or {"source": [], "target": []}
        realized = set(context.get("crossVerseRealizedIds") or ()) | {
            n["id"] for n in nulls["source"] if n.get("state") == "active" and n.get("id")}
        accounted = set(context.get("crossVerseAccountedIds") or ()) | {
            n["id"] for n in nulls["target"] if n.get("state") == "active" and n.get("id")}
        return {
            "source": {s for i, s in top_sig.items() if i not in matched_top and i not in realized},
            "target": {s for i, s in bottom_sig.items() if i not in grouped_bottom and i not in accounted},
        }

    def _suggestion_view(self, chapter: str, suggestion, window) -> dict[str, Any]:
        by_key = window.by_key()

        def end(key):
            if key is None:
                return None
            token = by_key.get(key)
            return {
                "side": key.side, "chapter": chapter, "verse": key.verse, "signature": key.signature,
                "word": token.word if token else "", "id": self._token_id(chapter, key.verse, key.side, key.signature),
            }

        return {
            "kind": suggestion.kind, "status": suggestion.status, "votes": suggestion.votes,
            "source": end(suggestion.source), "target": end(suggestion.target), "token": end(suggestion.token),
            "reason": suggestion.reason, "note": suggestion.note, "confidence": suggestion.confidence,
        }

    def auto_align_revert(self, chapter: str, verse: str) -> dict[str, Any]:
        """alignment.autoAlign.revert: undo what the last automatic pass wrote
        in one verse, where it is still exactly as written."""
        self._require_project()
        chapter, verse = str(chapter), str(verse)
        verdict = self._auto_verdict(chapter, verse)
        if verdict is None:
            raise AlignmentError(f"No automatic alignment has run on {chapter}:{verse}.")
        ledger = {**(verdict.get("applied") or {}), "runId": verdict.get("runId", "")}
        with self._checker_lock:
            outcome = self._revert_auto_writes(chapter, verse, ledger, run_id="")
        if self.passage_semantic_runtime is not None:
            self.passage_semantic_runtime.synchronize_alignment_state()
        verdict.update({"verdict": "REVERTED", "applied": {"groups": [], "links": [], "nulls": []},
                        "revertedAt": self.project.workbench._now(), "reverted": outcome})
        self._write_auto_verdict(chapter, verse, verdict)
        return {"chapter": chapter, "verse": verse, "skipped": outcome["skipped"],
                "context": self._alignment_context(chapter, verse)}

    def auto_align_verdict(self, chapter: str, verse: str) -> dict[str, Any]:
        self._require_project()
        return {"chapter": str(chapter), "verse": str(verse), "verdict": self._auto_verdict(str(chapter), str(verse))}

    # ---- chapter / book job (#221) ------------------------------------------------

    def _auto_job_windows(self, scope: str, chapters: Any, verses: Any = None) -> dict[str, list[list[str]]]:
        self._require_project()
        if scope not in {"chapter", "book", "window"}:
            raise ProjectError("Automatic alignment runs on a window, a chapter or a book.")
        if scope == "window":
            # #242: the page's one window as a job, so the two provider calls
            # run on the worker and the dispatcher keeps answering.
            if not isinstance(chapters, list) or len(chapters) != 1:
                raise ProjectError("A window job names exactly one chapter.")
            chapter = str(chapters[0])
            return {chapter: [self._auto_window_verses(chapter, verses)]}
        if scope == "book":
            wanted = [str(c) for c in self.project.chapters()]
        else:
            if not isinstance(chapters, list) or not chapters:
                raise ProjectError("A chapter job needs the chapter to align.")
            wanted = [str(c) for c in chapters]
        known = set(str(c) for c in self.project.chapters())
        windows: dict[str, list[list[str]]] = {}
        for chapter in wanted:
            if chapter not in known:
                raise ProjectError(f"Chapter {chapter} does not exist in this project.")
            verses = [str(v) for v in self.project.verses(chapter) if str(v) != "front"]
            windows[chapter] = auto_align_jobs.windows_for(verses, window=3, overlap=1)
        return windows

    def auto_align_estimate(self, scope: str = "chapter", chapters: Any = None, verses: Any = None) -> dict[str, Any]:
        """alignment.autoAlign.estimate: what a job would cost, worked out
        offline from the real window payloads. About three characters per token
        for the mixed Greek/Hebrew/Tamil text is a rough rule, so this is an
        estimate to show before the click, not a quote."""
        windows = self._auto_job_windows(scope, chapters, verses)
        count = sum(len(w) for w in windows.values())
        input_tokens = 0
        for chapter, chapter_windows in windows.items():
            for window in chapter_windows:
                built, guidance = self._build_auto_window(chapter, window, {"groups": set(), "links": set(), "nulls": set()})
                chars = len(json.dumps(built.payload, ensure_ascii=False)) + len(alignment_window.INSTRUCTIONS[alignment_window.SOURCE_FIRST]) + len(guidance)
                input_tokens += 2 * (chars // 3 + 1)
        output_tokens = count * 2 * 1500
        model, _effort = self.settings.ai_task_choice("alignment")
        try:
            cost = estimate_cost(model, input_tokens, output_tokens)
        except Exception:
            cost = 0.0
        return {
            "scope": scope, "chapters": list(windows), "windows": count, "calls": count * 2,
            "estimatedInputTokens": input_tokens, "estimatedOutputTokens": output_tokens,
            "estimatedCostUSD": round(cost, 4), "model": model,
            "hasApiKey": bool(self.settings.get_api_key()),
            # #506: on a ChatGPT plan the run uses plan allowance, not dollars.
            "aiReady": self._ai_ready(), "planUsage": self._uses_chatgpt_plan(),
        }

    def start_auto_align_job(self, scope: str = "chapter", chapters: Any = None, apply: bool = True,
                             verses: Any = None) -> dict[str, Any]:
        windows = self._auto_job_windows(scope, chapters, verses)
        try:
            self._ai_client("alignment")
        except AIError as exc:
            return {"state": "failed", "unavailable": {"reason": "no-api-key", "message": str(exc)}}
        spec = auto_align_jobs.AutoAlignJobSpec(
            scope=scope, chapters=tuple(windows), windows=windows, apply=bool(apply),
        )
        return self._start_auto_align(spec)

    def _start_auto_align(self, spec) -> dict[str, Any]:
        def run_window(chapter: str, verses: list[str], job_id: str, *, report=None, cancelled=None) -> dict[str, Any]:
            return self.auto_align_window(
                chapter, verses, apply=spec.apply, job_id=job_id, report=report, cancelled=cancelled,
            )
        try:
            # The same stop the AI review job has (#506): a run over several
            # chapters must not send, and fail, every window left after a
            # ChatGPT plan's limit was reached.
            return self._auto_align_jobs.start(spec, run_window=run_window, halt=self._ai_halt_reason)
        except auto_align_jobs.AutoAlignJobConflict as exc:
            raise ProjectError(str(exc)) from exc

    def auto_align_job_status(self, job_id: str = "") -> dict[str, Any]:
        try:
            return self._auto_align_jobs.status(job_id)
        except auto_align_jobs.AutoAlignJobNotFound as exc:
            raise ProjectError(str(exc)) from exc

    def cancel_auto_align_job(self, job_id: str = "") -> dict[str, Any]:
        try:
            return self._auto_align_jobs.cancel(job_id)
        except auto_align_jobs.AutoAlignJobNotFound as exc:
            raise ProjectError(str(exc)) from exc

    def retry_auto_align_job(self, job_id: str) -> dict[str, Any]:
        try:
            spec = self._auto_align_jobs.spec_for_retry(job_id)
        except (auto_align_jobs.AutoAlignJobNotFound, auto_align_jobs.AutoAlignJobConflict) as exc:
            raise ProjectError(str(exc)) from exc
        return self._start_auto_align(spec)

    def get_lexicon_entry(self, strong: str, morph: str) -> dict[str, Any]:
        """Look up lexicon glosses + decoded morphology for one source token.

        `strong` and `morph` come straight off an AlignmentToken; both may be
        compound (colon-joined) when the surface word is a lexeme plus a
        Hebrew proclitic prefix (e.g. strong "b:H7225", morph "He,R:Ncfsa") —
        this decodes and looks up each morpheme segment independently.
        """
        language_id, morph_segments = decode_morph(morph)
        strong_parts = [part for part in str(strong or "").split(":") if part]

        segment_count = max(len(strong_parts), len(morph_segments), 1)
        segments: list[dict[str, Any]] = []
        for index in range(segment_count):
            strong_part = strong_parts[index] if index < len(strong_parts) else ""
            morph_segment = morph_segments[index] if index < len(morph_segments) else None
            entry = (
                lexicon_entry_for_strong(strong_part, language_id)
                if strong_part and language_id else None
            )
            prefix_label = (
                HEBREW_PREFIX_LABELS.get(strong_part)
                if not entry and language_id == "hbo" else None
            )
            segments.append({
                "strong": strong_part or None,
                "morphLabel": morph_segment.label if morph_segment else None,
                "partOfSpeech": morph_segment.part_of_speech if morph_segment else None,
                "lemma": entry.get("lemma") if entry else None,
                "translit": entry.get("translit") if entry else None,
                "pron": entry.get("pron") if entry else None,
                "meaning": (entry.get("meaning") if entry else None) or prefix_label,
                "usage": entry.get("usage") if entry else None,
                "source": entry.get("derivation") if entry else None,
            })
        return {"languageId": language_id, "segments": segments}

    @staticmethod
    def _tokens_for_ids(
        inventory, top_ids: list[str], bottom_ids: list[str],
    ) -> tuple[list[TokenRef], list[TokenRef]]:
        unknown_top = [token_id for token_id in top_ids if token_id not in inventory.top_ids]
        unknown_bottom = [token_id for token_id in bottom_ids if token_id not in inventory.bottom_ids]
        if unknown_top or unknown_bottom:
            raise AlignmentError(
                "The alignment changed or contains unknown token IDs. Reload before saving."
            )
        return (
            [inventory.top_ids[token_id] for token_id in dict.fromkeys(top_ids)],
            [inventory.bottom_ids[token_id] for token_id in dict.fromkeys(bottom_ids)],
        )

    @staticmethod
    def _validate_alignment_identity(current: VerseAlignment, proposed: VerseAlignment) -> None:
        if Counter(t.signature for t in current.all_top()) != Counter(t.signature for t in proposed.all_top()):
            raise AlignmentError("A save may regroup source tokens but may not add, remove, or duplicate them.")
        if Counter(t.signature for t in current.all_bottom()) != Counter(t.signature for t in proposed.all_bottom()):
            raise AlignmentError("A save may regroup target tokens but may not add, remove, or duplicate them.")

    def _finish_alignment_mutation(self, chapter: str, verse: str) -> dict[str, Any]:
        """Shared tail for every alignment-mutating path (manual realign/unalign/save,
        AI auto-align, undo/restore): clear pending/invalid caches, then automatically
        mark the verse complete the moment every word is grouped — no separate human
        "Mark alignment complete" click. `mark_word_alignment_pending` runs first even
        when the verse turns out to still be complete, so an edit that keeps a
        previously human-completed verse fully aligned re-earns "completed" through
        the same check rather than leaving a stale marker in place.
        """
        self.project.mark_word_alignment_pending(chapter, verse)
        self._corpus_stats_by_book.pop(str(self.project.path), None)
        self._consistency_findings_by_book.pop(str(self.project.path), None)
        # #412: the chapter was written moments ago, so every read below
        # falls inside the cache's two-second distrust window. One snapshot
        # for the whole tail verifies it against disk once; the context, the
        # completion re-check, the semantic digest and the progress recount
        # then share that parse instead of each verse re-decoding the file.
        # The completion marker is not a chapter file, so the snapshot holds
        # across it.
        with self.project.chapter_snapshot():
            # The chapter is scanned once here and its counts handed to the
            # context and to the progress recount, which each used to walk
            # every verse again (#412). The scan after a completion marker
            # is the one scan that must repeat: one verse's status changed.
            counts = self.alignment_status(chapter)["counts"]
            context = self._alignment_context(chapter, verse, chapter_counts=counts)
            if context["canComplete"] and context["completionState"] != "completed":
                self.project.mark_word_alignment_completed(
                    chapter, verse, username=self.settings.reviewer_name or "Bridge Reviewer",
                )
                counts = self.alignment_status(chapter)["counts"]
                context = self._alignment_context(chapter, verse, chapter_counts=counts)
            # V11-000a: the alignment content is already written by this point
            # (save_verse_alignment / restore_verse_alignment_history ran before
            # this shared tail), so this picks up the fresh book-wide digest and
            # stales any Stage 6B/7/8 record that depends on it -- in this same
            # session, not only after a restart.
            if self.passage_semantic_runtime is not None:
                self.passage_semantic_runtime.synchronize_alignment_state()
            self._refresh_progress_alignment(chapter, chapter_counts=counts)
        return context

    def _save_alignment(
        self,
        chapter: str,
        verse: str,
        proposed: VerseAlignment,
        expected_original: dict[str, Any],
        operation: str,
    ) -> dict[str, Any]:
        current = self.project.load_verse_alignment(chapter, verse)
        self._validate_alignment_identity(current, proposed)
        self._refuse_if_homed_elsewhere(str(chapter), str(verse), current, proposed)
        self.project.save_verse_alignment(
            chapter, verse, proposed,
            expected_original=expected_original,
            operation=operation,
        )
        return self._finish_alignment_mutation(chapter, verse)

    def realign_words(
        self,
        chapter: str,
        verse: str,
        top_ids: list[str],
        bottom_ids: list[str],
        expected_original: dict[str, Any],
    ) -> dict[str, Any]:
        current = self.project.load_verse_alignment(chapter, verse)
        inventory = make_inventory(current)
        selected_top, selected_bottom = self._tokens_for_ids(inventory, top_ids, bottom_ids)
        proposed = realign(current, selected_top, selected_bottom)
        return self._save_alignment(chapter, verse, proposed, expected_original, "realign")

    def unalign_words(
        self,
        chapter: str,
        verse: str,
        bottom_ids: list[str],
        expected_original: dict[str, Any],
    ) -> dict[str, Any]:
        current = self.project.load_verse_alignment(chapter, verse)
        inventory = make_inventory(current)
        _, selected_bottom = self._tokens_for_ids(inventory, [], bottom_ids)
        proposed = unalign_bottom(current, selected_bottom)
        return self._save_alignment(chapter, verse, proposed, expected_original, "unalign")

    def save_alignment(
        self,
        chapter: str,
        verse: str,
        value: dict[str, Any],
        expected_original: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise AlignmentError("Alignment must be an object.")
        return self._save_alignment(
            chapter, verse, VerseAlignment.from_dict(value), expected_original, "save",
        )

    def complete_alignment(self, chapter: str, verse: str) -> dict[str, Any]:
        context = self._alignment_context(chapter, verse)
        if not context["sourceAvailable"]:
            raise AlignmentError(context["sourceMessage"])
        if not context["canComplete"]:
            detail = "; ".join(context["issues"]) or "unaligned source or target words remain"
            raise AlignmentError(f"Alignment cannot be completed: {detail}.")
        self.project.mark_word_alignment_completed(
            chapter, verse, username=self.settings.reviewer_name or "Bridge Reviewer",
        )
        # V11-000a review fix (F6): unlike realign/unalign/save/undo, this RPC
        # does not go through _finish_alignment_mutation, so it must refresh
        # the alignment invalidation memo itself -- otherwise a location run
        # published after this call is over-invalidated the next time the
        # project is reopened (docs/archive/V11-000a_REVIEW_FIX_PROMPT.md F6).
        if self.passage_semantic_runtime is not None:
            self.passage_semantic_runtime.synchronize_alignment_state()
        self._corpus_stats_by_book.pop(str(self.project.path), None)
        self._consistency_findings_by_book.pop(str(self.project.path), None)
        return self._alignment_context(chapter, verse)

    def undo_alignment(
        self,
        chapter: str,
        verse: str,
        expected_original: dict[str, Any],
        history_id: str = "",
    ) -> dict[str, Any]:
        """alignment.undo / alignment.restore (#391): the restored alignment
        goes through `_save_alignment`, the one write path, so it gets the same
        identity check (the backup must hold this verse's current tokens) and
        the same one-home check (a word since linked across verses or marked
        null is refused, naming the partner verse) as a manual save. A restore
        that would violate either is refused with that message and nothing is
        written; the reviewer unlinks or clears first and restores again."""
        restored = self.project.load_verse_alignment_history(chapter, verse, history_id=history_id)
        return self._save_alignment(chapter, verse, restored, expected_original, "restore")

    # -- #506: Sign in with ChatGPT ------------------------------------------

    @property
    def chatgpt_session(self) -> ChatGPTSession:
        if self._chatgpt is None:
            self._chatgpt = ChatGPTSession(self.settings)
        return self._chatgpt

    def _uses_chatgpt_plan(self) -> bool:
        """Settings > AI provider is on "ChatGPT account"."""
        return self.settings.provider == "chatgpt"

    def _ai_ready(self) -> bool:
        """Whether an AI request could be sent now: signed in when the provider
        is the ChatGPT account, an API key otherwise."""
        if self._uses_chatgpt_plan():
            return self.chatgpt_session.is_signed_in()
        return bool(self.settings.get_api_key())

    def _ai_halt_reason(self) -> str:
        """Why a running AI job should stop asking, or empty (#506). Only the
        ChatGPT plan has such a state: its limit, or a lapsed sign-in."""
        if self._uses_chatgpt_plan():
            return self.chatgpt_session.halt_reason()
        return ""

    def chatgpt_models(self, refresh: bool = False) -> dict[str, Any]:
        try:
            return {"models": self.chatgpt_session.models(refresh=bool(refresh)), "error": None}
        except SignInError as exc:
            return {"models": [], "error": {"code": exc.code, "message": str(exc)}}

    def _ai_client(self, task: str = "review") -> OpenAIResponsesClient:
        """The client for one AI task (#473): `review` (the tN/tW review, its
        gap-fill alignment inside `prepare_verse_review`, correction wording),
        `alignment` (the proposal, cross-verse links, the window auto-align)
        or `triage`. The model and reasoning effort come from
        `AppSettings.ai_task_choice`; in one-model mode every task gets the
        configured model at medium, as before."""
        kwargs: dict[str, Any] = {}
        if self._ai_transport is not None:
            kwargs["transport"] = self._ai_transport
        model, reasoning_effort = self.settings.ai_task_choice(task)
        client: OpenAIResponsesClient
        if self._uses_chatgpt_plan():
            # #506: the signed-in ChatGPT plan instead of an API key. Same
            # client, same requests; `ChatGPTPlanClient` says what differs.
            if not self.chatgpt_session.is_signed_in():
                raise AIError(SIGNED_OUT_MESSAGE)
            client = ChatGPTPlanClient(
                self.chatgpt_session, model=model, reasoning_effort=reasoning_effort, **kwargs
            )
        else:
            api_key = self.settings.get_api_key()
            if not api_key:
                raise AIError(
                    "No OpenAI-compatible API key is configured. Add one in Settings before "
                    "requesting an AI alignment proposal."
                )
            client = OpenAIResponsesClient(
                api_key, model=model, base_url=self.settings.api_base_url,
                reasoning_effort=reasoning_effort, **kwargs
            )
        # #500: the review request's experiments, all off unless set.
        client.review_options = ReviewPayloadOptions.from_settings(self.settings.ai_review)
        return client

    def propose_ai_alignment(self, chapter: str, verse: str, mode: str = "gap_fill") -> dict[str, Any]:
        """Ask AI for individual token links, then compile them deterministically into
        legal tC groups via alignment_reliability.compile_link_proposal. Read-only: the
        proposal is returned for human review and is not written to project files —
        alignment.aiApplyProposal is a separate, explicit step. gap_fill (the default)
        protects every existing non-empty group; audit is a read-only whole-verse
        comparison not meant to be applied directly (see compile_link_proposal's own
        docstring — an audit proposal is rejected by alignment.aiApplyProposal's
        validate_preparation_proposal safety check if it would detach an established
        group)."""
        self._require_project()
        client = self._ai_client("alignment")
        alignment = self.project.load_verse_alignment(chapter, verse)
        proposal = client.propose_alignment(self.project, chapter, verse, alignment, mode=mode)
        self.settings.record_ai_usage(client.last_usage.total_tokens, client.last_cost_usd)
        return {
            # The proposal's internal field names (top_ids/bottom_ids/requires_human_review/...)
            # match alignment_reliability.compile_link_proposal's own schema verbatim, unlike this
            # file's usual camelCase protocol convention — it must round-trip byte-for-byte back
            # into alignment.aiApplyProposal's apply_proposal() call, which reads those exact
            # snake_case keys. Re-keying it here would risk a lossy/asymmetric conversion for no
            # benefit, since the frontend only needs to read top_ids/bottom_ids generically to
            # resolve token labels, the same way it already does for existing alignment groups.
            "proposal": proposal,
            # #473: which model proposed it.
            "model": client.model,
            "reasoningEffort": client._effective_reasoning_effort(),
            "usage": {
                "totalTokens": client.last_usage.total_tokens,
                "cachedInputTokens": client.last_usage.cached_input_tokens,
                "estimatedCostUSD": round(client.last_cost_usd, 6),
            },
        }

    def apply_ai_alignment_proposal(
        self, chapter: str, verse: str, proposal: dict[str, Any], expected_original: dict[str, Any],
    ) -> dict[str, Any]:
        """Human-triggered, explicit step that actually writes a previously returned AI
        proposal to the project — never called automatically by propose_ai_alignment.
        Goes through the exact same identity-preserving save pipeline as a manual
        realign/save (_save_alignment), so an AI proposal can add no protection an
        ordinary manual edit wouldn't also get."""
        self._require_project()
        current = self.project.load_verse_alignment(chapter, verse)
        validate_preparation_proposal(current, proposal)
        proposed = apply_proposal(current, proposal)
        return self._save_alignment(chapter, verse, proposed, expected_original, "ai_propose_apply")

    @staticmethod
    def _safe_ai_selection_reason(review: Any) -> str:
        """Return an empty string only when a model proposal is safe to auto-apply.

        Structured-output validation proves shape and token identity.  This second,
        deterministic policy gate proves that the conclusion is decisive, grounded,
        and complete enough to write without asking.  The native persistence layer
        remains the final authority and independently blocks overwriting
        imported/human choices -- which is what makes running this unconditionally
        safe, including when the reviewer has manual override enabled and may edit
        the result afterwards.
        """
        if review.verdict not in {"pass", "problem", "not_applicable"}:
            return "AI verdict requires human review"
        if float(review.confidence or 0.0) < 0.82:
            return "AI confidence is below the 82% automatic-selection threshold"
        if not review.evidence_used:
            return "No bundled evidence was cited"
        selection_state = str(getattr(review, "selection_state", "") or "")
        if selection_state and not native_tc_apply_allowed(review):
            return "Stage 3 mapping is not safe for a verse-local automatic selection"
        if review.verdict == "not_applicable" and not review.nothing_to_select:
            return "Not-applicable verdict must explicitly select nothing"
        if review.nothing_to_select:
            if review.verdict == "problem":
                return "An unresolved translation problem cannot be completed as nothing-to-select"
            return "" if not review.proposed_selections else "Proposal contradicts nothing-to-select"
        if not review.proposed_selections:
            return "No exact target selection was proposed"
        return ""

    def _apply_safe_ai_selections(
        self,
        project: TranslationCoreProject,
        chapter: str,
        verse: str,
        reviews: list[Any],
        *,
        model: str,
        qa_issues: list[Any] | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        applied: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        qa_issues = list(qa_issues or [])
        for review in reviews:
            reason = self._safe_ai_selection_reason(review)
            identity = {
                "tool": review.tool, "groupId": review.group_id, "checkId": review.check_id,
            }
            contradictory = [
                issue for issue in qa_issues
                if (
                    str(getattr(issue, "check_id", "") or "") == str(review.check_id)
                    or (
                        not str(getattr(issue, "check_id", "") or "")
                        and str(getattr(issue, "group_id", "") or "") == str(review.group_id)
                    )
                )
                and str(getattr(issue, "severity", "") or "") in {"critical", "high", "medium"}
                and float(getattr(issue, "confidence", 0.0) or 0.0) >= 0.75
            ]
            if contradictory:
                reason = "Contradictory QA evidence requires human review"
            if reason:
                skipped.append({**identity, "reason": reason})
                continue
            try:
                with self._checker_lock:
                    validation = project.validate_check_selection(
                        chapter, verse, review.tool, review.group_id, review.check_id,
                        review.proposed_selections, review.nothing_to_select,
                    )
                    if not validation.get("valid"):
                        skipped.append({
                            **identity,
                            "reason": " ".join(validation.get("errors") or ["Selection validation failed"]),
                        })
                        continue
                    mutation = project.save_check_selection(
                        chapter, verse, review.tool, review.group_id, review.check_id,
                        validation.get("selections") or [], review.nothing_to_select,
                        "bridge_ai", str(validation.get("stateFingerprint") or ""),
                        username="Bridge AI",
                        audit_metadata={
                            "interface": "automatic", "model": model,
                            "confidence": review.confidence, "verdict": review.verdict,
                            "evidenceGrounded": True,
                        },
                    )
                applied.append({**identity, "review": mutation.get("review")})
            except ProjectError as exc:
                # Protected imported/human choices and concurrent changes are a safe
                # per-check skip, not a reason to lose every other verse result.
                skipped.append({**identity, "reason": str(exc)})
        if applied:
            with self._checker_lock:
                project.rebase_ai_review_fingerprint(chapter, verse)
        # Written last so the reason a check stayed pending outlives this job
        # result and can be shown whenever the reviewer reopens the verse. Under
        # the same lock as the rebase above: both rewrite the one review record
        # that a concurrent list_checks_for_verse reads.
        with self._checker_lock:
            project.record_ai_selection_outcomes(chapter, verse, applied, skipped)
        return applied, skipped

    def _run_ai_review_for_project(
        self,
        project: TranslationCoreProject,
        chapter: str,
        verse: str,
        mode: str,
        progress_callback: Callable[[int, str], None],
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        self._begin_ai_review_verse(project, chapter, verse, cancel_event)
        client: OpenAIResponsesClient | None = None
        usage_mark = 0
        try:
            with self._checker_lock:
                self._ensure_resource_indexes(project)
            client = self._ai_client()
            # #513: asked once, just before the review is stored.
            client.cancel_check = cancel_event.is_set
            usage_mark = client.usage_mark()
            alignment = project.load_verse_alignment(chapter, verse)
            proposal, review_alignment, reviews, issues, summary, meta = client.prepare_verse_review(
                project, chapter, verse, alignment, progress_callback=progress_callback,
            )
        except Exception as exc:
            # #476: what the failed verse already spent -- a mapping or gap-fill
            # call that was answered, or a call that was sent and never
            # answered -- is billed all the same, so it reaches the lifetime
            # counter here; before, a verse that failed after its first call
            # counted as free. #513: a cancelled verse's calls are counted the
            # same way, and only here: nothing below this handler runs for it.
            if client is not None:
                spent, spent_cost = client.usage_since(usage_mark)
                if spent.calls:
                    self.settings.record_ai_usage(spent.total_tokens, spent_cost)
            # #515: no review was stored, so a saved issue on the verse is
            # either put back as it was (the run was cancelled) or told the
            # recheck failed. A provider error that arrives after Cancel was
            # pressed is a cancelled run; it used to be recorded as neither,
            # which left the issue at "rechecking".
            if isinstance(exc, AIReviewCancelled) or cancel_event.is_set():
                project.mark_issue_resolutions_recheck(
                    chapter, verse, "cancelled",
                    reason="AI review was cancelled; no lifecycle conclusion was accepted.",
                )
            else:
                project.mark_issue_resolutions_recheck(
                    chapter, verse, "failed",
                    reason="Automatic AI recheck failed.", error=str(exc),
                )
            raise
        # #513: outside the handler above on purpose. `_finish_ai_review_verse`
        # adds the verse's usage to the lifetime counter as its first step; a
        # failure after that used to land in the handler, which added the same
        # calls a second time. The window run has always been shaped this way.
        try:
            return self._finish_ai_review_verse(
                project, chapter, verse, client, alignment, proposal, review_alignment,
                reviews, issues, summary, meta, progress_callback,
            )
        except Exception as exc:
            # A failure here is not the cancel: the review was stored and the
            # verse could not be finished. Recorded whether or not a cancel is
            # pending (#515), so the issue is never left at "rechecking".
            project.mark_issue_resolutions_recheck(
                chapter, verse, "failed",
                reason="Automatic AI recheck failed.", error=str(exc),
            )
            raise

    def _begin_ai_review_verse(
        self, project: TranslationCoreProject, chapter: str, verse: str, cancel_event: threading.Event,
    ) -> None:
        """What happens before a verse's first AI call, in either run."""
        if cancel_event.is_set():
            project.mark_issue_resolutions_recheck(
                chapter, verse, "cancelled", reason="AI review was cancelled before this verse started.",
            )
            raise AIError("AI review cancelled before the verse started.")
        project.mark_issue_resolutions_recheck(
            chapter, verse, "running", reason="Automatic AI recheck started.",
        )

    def _finish_ai_review_verse(
        self,
        project: TranslationCoreProject,
        chapter: str,
        verse: str,
        client: OpenAIResponsesClient,
        alignment: Any,
        proposal: dict[str, Any] | None,
        review_alignment: Any,
        reviews: list[Any],
        issues: list[Any],
        summary: str,
        meta: dict[str, Any],
        progress_callback: Callable[[int, str], None],
    ) -> dict[str, Any]:
        """Everything after a verse's review is stored: the usage counter, the
        gap-fill alignment, the safe selections and the issue lifecycle. One
        body for the single-verse run and the window run (#502), so a verse
        is finished the same way whichever request reviewed it.

        A cancel is not looked at here (#513). It is looked at once, before the
        review is stored; a verse that reaches this point has a new stored
        review and is finished, so the review, the alignment and the
        selections never disagree. It used to be checked here, after the
        store: the new answer had already replaced the earlier review, and
        was then marked cancelled."""
        # #476: the sum of the verse's calls (mapping, gap-fill, review).
        total_tokens = int(meta.get("total_tokens_for_prepare", 0) or 0)
        cost = float(meta.get("estimated_cost_usd", 0.0) or 0.0)
        self.settings.record_ai_usage(total_tokens, cost)
        if proposal is not None and review_alignment.to_dict() != alignment.to_dict():
            progress_callback(90, "Saving AI-filled alignment gaps")
            try:
                with self._checker_lock:
                    self._save_alignment(
                        chapter, verse, review_alignment, alignment.to_dict(), "ai_review_auto_align",
                    )
                    # The verse alignment is part of review_input_fingerprint,
                    # and prepare_verse_review already stamped the stored review
                    # with the fingerprint from BEFORE this write. Without the
                    # rebase the review invalidates itself: the UI showed
                    # "Verse changed - the previous AI review is stale" the
                    # instant the review finished. Only _apply_safe_ai_selections
                    # rebased, and only when it applied something, so Manual mode
                    # (which applies nothing) always went stale.
                    project.rebase_ai_review_fingerprint(chapter, verse)
            except Exception:
                # A concurrent edit or a validation edge case here must not sink the
                # tN/tW review this verse otherwise completed; the verse simply stays
                # unaligned and is picked up by the alignment-popup/verse-list flag.
                pass
        # Safe, evidence-grounded selections are applied for every review.
        # `mode` (allow-manual-override) decides whether the reviewer may
        # then hand-edit the result, not whether the AI is allowed to fill
        # it in -- gating the write on the mode meant turning override on
        # silently stopped tN/tW words being selected at all.
        progress_callback(94, "Applying safe evidence-grounded selections")
        applied, skipped = self._apply_safe_ai_selections(
            project, chapter, verse, reviews, model=str(meta.get("model") or client.model),
            qa_issues=issues,
        )
        review_dicts = [item.to_dict() for item in reviews]
        lifecycle = project.reconcile_issue_resolutions_after_ai_review(
            chapter, verse, review_dicts,
            model=str(meta.get("model") or client.model), summary=summary,
        )
        progress_callback(100, "Verse AI review complete")
        return {
            "summary": summary,
            "checkReviews": review_dicts,
            "qaIssues": [item.to_dict() for item in issues],
            "alignmentProposal": proposal,
            "alignmentWasAIProposed": bool(proposal is not None),
            "appliedSelections": applied,
            "skippedSelections": skipped,
            "resolutionLifecycle": lifecycle,
            # #472: `cachedInputTokens` is what the provider served from
            # its prefix cache; the AI tab shows it beside the total.
            "usage": {
                "totalTokens": total_tokens,
                "cachedInputTokens": int((meta.get("usage") or {}).get("cachedInputTokens", 0) or 0),
                "estimatedCostUSD": round(cost, 6),
                # #476: how many requests the verse made, and how many
                # went unanswered (their input estimated, output unknown).
                "calls": int((meta.get("usage") or {}).get("calls", 0) or 0),
                "unansweredCalls": int((meta.get("usage") or {}).get("unansweredCalls", 0) or 0),
            },
        }

    def _run_ai_review_windows(
        self,
        project: TranslationCoreProject,
        chapter: str,
        verses: list[str],
        mode: str,
        report: Any,
        cancel_event: threading.Event,
    ) -> None:
        """One chapter's verses reviewed several to a request (#502). Each
        verse is begun and finished by the same two methods as the
        single-verse run; `WindowReviewSession` does what lies between."""
        engine = self
        with self._checker_lock:
            self._ensure_resource_indexes(project)
        client = self._ai_client()
        window_settings = WindowSettings.from_settings(self.settings.ai_review)

        class Reporter:
            def begin(self, verse: str) -> None:
                engine._begin_ai_review_verse(project, chapter, verse, cancel_event)

            def stage(self, verse: str, percent: int, text: str) -> None:
                report.stage(verse, percent, text)

            def window(self, window_verses: list[str]) -> None:
                report.window(window_verses)

            def done(self, verse: str, prepared: Any, reviews: list[Any], issues: list[Any],
                     summary: str, meta: dict[str, Any]) -> None:
                try:
                    payload = engine._finish_ai_review_verse(
                        project, chapter, verse, client, prepared.alignment, prepared.proposal,
                        prepared.review_alignment, reviews, issues, summary, meta,
                        lambda percent, text: report.stage(verse, percent, text),
                    )
                except Exception as exc:
                    # The verse's usage reached the lifetime counter at the
                    # top of `_finish_ai_review_verse`; it is not counted again.
                    # A failure, not the cancel, whether or not one is pending
                    # (#515): the review was stored and could not be finished.
                    project.mark_issue_resolutions_recheck(
                        chapter, verse, "failed",
                        reason="Automatic AI recheck failed.", error=str(exc),
                    )
                    report.result(verse, error=str(exc))
                    return
                payload["batch"] = meta.get("batch")
                report.result(verse, payload)

            def failed(self, verse: str, error: Exception, usage: Any, cost: float) -> None:
                # #476: what a failed verse spent is billed all the same.
                if getattr(usage, "calls", 0):
                    engine.settings.record_ai_usage(usage.total_tokens, cost)
                # #515: nothing was stored for this verse. With a cancel
                # pending it is a cancelled run and a saved issue goes back as
                # it was; it used to be recorded as neither.
                if cancel_event.is_set():
                    project.mark_issue_resolutions_recheck(
                        chapter, verse, "cancelled",
                        reason="AI review was cancelled; no lifecycle conclusion was accepted.",
                    )
                else:
                    project.mark_issue_resolutions_recheck(
                        chapter, verse, "failed",
                        reason="Automatic AI recheck failed.", error=str(error),
                    )
                report.result(verse, error=str(error))

            def cancelled(self, verse: str, usage: Any = None, cost: float = 0.0) -> None:
                # #513: a cancelled verse stores nothing, but what it already
                # sent (its mapping and gap-fill calls, its share of a window
                # that was answered) is billed all the same.
                if getattr(usage, "calls", 0):
                    engine.settings.record_ai_usage(usage.total_tokens, cost)
                project.mark_issue_resolutions_recheck(
                    chapter, verse, "cancelled",
                    reason="AI review was cancelled before this verse's review was stored.",
                )

        WindowReviewSession(client, project, chapter, verses, window_settings).run(
            Reporter(), cancel_event, halt=self._ai_halt_reason,
        )

    def _start_ai_review_spec(
        self, project: TranslationCoreProject, spec: AIReviewJobSpec,
    ) -> dict[str, Any]:
        # Fail immediately with the familiar settings error instead of starting a
        # background job whose first verse can only fail for a missing API key.
        self._ai_client()
        # #502: with "verses per request" at 1 and neither option on (the
        # defaults) there is no `run_chapter`, and the job is the single-verse
        # loop it has always been.
        windowed = WindowSettings.from_settings(self.settings.ai_review).windowed
        return self._ai_review_jobs.start(
            spec,
            run_verse=lambda ch, vs, reviewer_mode, progress, cancel: self._run_ai_review_for_project(
                project, ch, vs, reviewer_mode, progress, cancel,
            ),
            run_chapter=(
                (lambda ch, verses, reviewer_mode, report, cancel: self._run_ai_review_windows(
                    project, ch, verses, reviewer_mode, report, cancel,
                )) if windowed else None
            ),
            halt=self._ai_halt_reason,
        )

    def start_ai_review_job(
        self, scope: str, chapter: str = "", verse: str = "", mode: str = "",
    ) -> dict[str, Any]:
        self._require_project()
        project = self.project
        resolved_mode = str(mode or self.settings.reviewer_mode or "basic").lower()
        available = project.chapters()
        if scope == "book":
            chapters = available
        else:
            if not chapter or str(chapter) not in available:
                raise ProjectError(f"Chapter {chapter or '?'} does not exist in this project.")
            chapters = [str(chapter)]
        requested = {
            item: [value for value in project.verses(item) if value != "front"]
            for item in chapters
        }
        if scope == "verse":
            if not verse or str(verse) not in requested[str(chapter)]:
                raise ProjectError(f"Verse {chapter}:{verse or '?'} does not exist in this project.")
            chapter_verses = {str(chapter): [str(verse)]}
            skipped_current = 0
        else:
            # Chapter/book buttons are resumable by default. Already-current cached
            # reviews are real completed work and should not consume API calls again.
            chapter_verses = {
                ch: [vs for vs in values if project.ai_review_cache_status(ch, vs) != "current"]
                for ch, values in requested.items()
            }
            skipped_current = sum(len(values) for values in requested.values()) - sum(
                len(values) for values in chapter_verses.values()
            )
        spec = AIReviewJobSpec(
            scope=scope, mode=resolved_mode, project_path=str(project.path),
            chapters=tuple(chapters), chapter_verses=chapter_verses,
            skipped_current=skipped_current,
        )
        return self._start_ai_review_spec(project, spec)

    def ai_review_job_status(self, job_id: str = "") -> dict[str, Any]:
        return self._ai_review_jobs.status(job_id)

    def cancel_ai_review_job(self, job_id: str = "") -> dict[str, Any]:
        return self._ai_review_jobs.cancel(job_id)

    def retry_ai_review_job(self, job_id: str) -> dict[str, Any]:
        self._require_project()
        spec = self._ai_review_jobs.spec_for_retry(job_id)
        if str(self.project.path) != spec.project_path:
            raise ProjectError("Reopen the original project before retrying this AI review job.")
        return self._start_ai_review_spec(self.project, spec)

    @staticmethod
    def _compact_ai_review(item: dict[str, Any]) -> dict[str, Any]:
        compact = copy.deepcopy(item)
        compact["evidence_used"] = [
            {
                key: copy.deepcopy(evidence.get(key))
                for key in ("kind", "title", "identifier", "version", "provider", "authoritative")
                if evidence.get(key) not in (None, "")
            }
            for evidence in list(item.get("evidence_used") or []) if isinstance(evidence, dict)
        ]
        return compact

    def list_ai_reviews_for_chapter(self, chapter: str) -> dict[str, Any]:
        """Restore compact current reviews for chapter-wide inline highlighting."""
        self._require_project()
        if str(chapter) not in self.project.chapters():
            raise ProjectError(f"Chapter {chapter} does not exist in this project.")
        reviews_by_verse: dict[str, list[dict[str, Any]]] = {}
        states: dict[str, str] = {}
        for verse in self.project.verses(chapter):
            if verse == "front":
                continue
            state = self.project.ai_review_cache_status(chapter, verse)
            states[str(verse)] = state
            if state != "current":
                continue
            saved = self.project.load_ai_review_result(chapter, verse) or {}
            reviews_by_verse[str(verse)] = [
                self._compact_ai_review(item)
                for item in list(saved.get("checkReviews") or []) if isinstance(item, dict)
            ]
        return {
            "chapter": str(chapter),
            "reviewsByVerse": reviews_by_verse,
            "states": states,
            "current": sum(1 for state in states.values() if state == "current"),
            "stale": sum(1 for state in states.values() if state == "stale"),
            "missing": sum(1 for state in states.values() if state == "missing"),
        }

    # -- passage-semantic runtime foundation -----------------------------

    def passage_semantic_status(self) -> dict[str, Any]:
        # Never waits: while the build is in flight this reports BUILDING, so
        # a poll stays interactive (#112 step two).
        if self.semantic_runtime_pending() or self._passage_semantic_runtime_value is None:
            return dict(self._passage_semantic_status)
        self._passage_semantic_status = {
            "state": "READY", **self._passage_semantic_runtime_value.status(),
        }
        return dict(self._passage_semantic_status)

    def _require_passage_semantic_runtime(self) -> PassageSemanticRuntime:
        self._require_project()
        if self.passage_semantic_runtime is None:
            error = str(self._passage_semantic_status.get("error") or "")
            raise ProjectError(
                "Passage-semantic companion storage is unavailable."
                + (f" Recovery detail: {error}" if error else "")
            )
        return self.passage_semantic_runtime

    def passage_semantic_project_metadata(self) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().project_metadata()

    def passage_semantic_current_passage(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().get_current_passage(
            chapter, verse, end_chapter, end_verse,
        )

    def passage_semantic_stale_summary(self) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().stale_summary()

    def passage_semantic_migration_report(self) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().migration_report()

    def passage_semantic_rebuild_passage(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
        tokenizer_profile: str = "bridge-unicode-word-v1",
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().rebuild_current_passage(
            chapter, verse, end_chapter, end_verse, tokenizer_profile,
        )

    def source_semantic_build_range(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().build_source_semantic_range(
            chapter, verse, end_chapter, end_verse,
        )

    def source_semantic_get_range(self, inventory_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().source_semantic_range(inventory_id)

    def source_semantic_get_unit(self, unit_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().source_semantic_unit(unit_id)

    def source_semantic_get_coverage_accounts(self, inventory_id: str) -> list[dict[str, Any]]:
        return self._require_passage_semantic_runtime().source_semantic_coverage_accounts(inventory_id)

    def source_semantic_get_diagnostics(self, inventory_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().source_semantic_diagnostics(inventory_id)

    def target_semantic_build_range(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().build_target_semantic_range(
            chapter, verse, end_chapter, end_verse,
        )

    def target_semantic_get_range(self, inventory_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().target_semantic_range(inventory_id)

    def target_semantic_get_unit(self, unit_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().target_semantic_unit(unit_id)

    def target_semantic_get_diagnostics(self, inventory_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().target_semantic_diagnostics(inventory_id)

    def target_semantic_get_search_spans(self, inventory_id: str) -> list[dict[str, Any]]:
        return self._require_passage_semantic_runtime().target_semantic_search_spans(inventory_id)

    def target_semantic_get_capabilities(self, inventory_id: str = "") -> dict[str, Any]:
        return self._require_passage_semantic_runtime().target_semantic_capabilities(inventory_id)

    def semantic_location_run_range(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
        max_candidate_evaluations: int | None = None,
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().run_semantic_location_range(
            chapter, verse, end_chapter, end_verse, max_candidate_evaluations,
        )

    def semantic_location_status(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().semantic_location_status(run_id)

    def semantic_location_get_range(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().semantic_location_range(run_id)

    def semantic_location_get_relationship(self, relationship_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().semantic_location_relationship(relationship_id)

    def semantic_location_get_candidates(
        self, run_id: str, source_owner_unit_id: str = "",
    ) -> list[dict[str, Any]]:
        return self._require_passage_semantic_runtime().semantic_location_candidates(
            run_id, source_owner_unit_id,
        )

    def semantic_location_get_diagnostics(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().semantic_location_diagnostics(run_id)

    def meaning_analysis_run_range(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
        location_run_id: str = "",
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().run_meaning_analysis_range(
            chapter, verse, end_chapter, end_verse, location_run_id,
        )

    def meaning_analysis_status(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().meaning_analysis_status(run_id)

    def meaning_analysis_get_range(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().meaning_analysis_range(run_id)

    def meaning_analysis_get_assessment(self, assessment_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().meaning_assessment(assessment_id)

    def meaning_analysis_get_components(self, assessment_id: str) -> list[dict[str, Any]]:
        return self._require_passage_semantic_runtime().meaning_components(assessment_id)

    def meaning_analysis_get_diagnostics(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().meaning_analysis_diagnostics(run_id)

    def qa_audit_run_range(
        self, chapter: str, verse: str, end_chapter: str = "", end_verse: str = "",
        meaning_run_id: str = "",
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().run_qa_audit_range(
            chapter, verse, end_chapter, end_verse, meaning_run_id,
        )

    def qa_audit_status(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_audit_status(run_id)

    def qa_audit_get_range(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_audit_range(run_id)

    def qa_audit_get_source_coverage(self, run_id: str) -> list[dict[str, Any]]:
        return self._require_passage_semantic_runtime().qa_audit_source_coverage(run_id)

    def qa_audit_get_target_support(self, run_id: str) -> list[dict[str, Any]]:
        return self._require_passage_semantic_runtime().qa_audit_target_support(run_id)

    def qa_audit_get_finding(self, finding_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_audit_finding(finding_id)

    def qa_audit_get_diagnostics(self, run_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_audit_diagnostics(run_id)

    # -- Stage 9A human review --------------------------------------------
    # Deliberately separate from the qaAudit.* analysis methods above: these
    # write human decisions, those only read machine analysis.

    def qa_review_get_queue(self, **filters: Any) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_review_queue(**filters)

    def qa_review_get_finding(self, finding_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_review_finding(finding_id)

    def qa_review_decide_finding(
        self, finding_id: str, disposition: str, **options: Any,
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_review_decide(
            finding_id, disposition, **options)

    def correction_get_eligibility(self, finding_id: str) -> dict[str, Any]:
        """The one authoritative eligibility answer. The UI must call this,
        never re-derive it from a finding's fields."""
        return self._require_passage_semantic_runtime().correction_get_eligibility(finding_id)

    def correction_get_review_context(self, finding_id: str) -> dict[str, Any]:
        """Read-only current text and existing semantic grounding for 9B.2."""
        return self._require_passage_semantic_runtime().correction_get_review_context(finding_id)

    def correction_get_proposal(self, proposal_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().correction_get_proposal(proposal_id)

    def correction_list_for_finding(self, finding_id: str) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().correction_list_for_finding(finding_id)

    def correction_create_proposal(self, **options: Any) -> dict[str, Any]:
        runtime = self._require_passage_semantic_runtime()
        request_suggestion = bool(options.get("request_suggestion"))
        client: OpenAIResponsesClient | None = None
        provider = None
        if request_suggestion and self._ai_ready():
            client = self._ai_client()
            provider = ConfiguredCorrectionSuggestionProvider(
                client, provider_name=self.settings.provider or "openai-compatible",
            )
        result = runtime.correction_create_proposal(provider=provider, **options)
        if client is not None:
            self.settings.record_ai_usage(client.last_usage.total_tokens, client.last_cost_usd)
        return result

    def correction_edit_proposal(self, proposal_id: str, **options: Any) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().correction_edit_proposal(
            proposal_id, **options,
        )

    def correction_reject_proposal(self, proposal_id: str, **options: Any) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().correction_reject_proposal(
            proposal_id, **options,
        )

    def correction_regenerate_proposal(self, proposal_id: str, **options: Any) -> dict[str, Any]:
        client = self._ai_client()
        provider = ConfiguredCorrectionSuggestionProvider(
            client, provider_name=self.settings.provider or "openai-compatible",
        )
        result = self._require_passage_semantic_runtime().correction_regenerate_proposal(
            proposal_id, provider=provider, **options,
        )
        self.settings.record_ai_usage(client.last_usage.total_tokens, client.last_cost_usd)
        return result

    def correction_get_proposal_history(self, proposal_id: str) -> dict[str, Any]:
        runtime = self._require_passage_semantic_runtime()
        return {
            "proposalId": proposal_id,
            "events": runtime.repository.correction_proposal_history(proposal_id),
        }

    def correction_apply_proposal(self, **options: Any) -> dict[str, Any]:
        self._require_passage_semantic_runtime()
        if self._correction_application_service is None:
            raise ProjectError("Correction application service is unavailable")
        return self._correction_application_service.apply(**options)

    def correction_get_application_status(self, application_id: str) -> dict[str, Any]:
        self._require_passage_semantic_runtime()
        if self._correction_application_service is None:
            raise ProjectError("Correction application service is unavailable")
        return self._correction_application_service.get_status(application_id)

    def correction_reanalyze_affected(
        self, application_id: str, requested_by: str, retry: bool = False,
    ) -> dict[str, Any]:
        self._require_passage_semantic_runtime()
        if self._correction_affected_analysis_service is None:
            raise ProjectError("Correction affected analysis service is unavailable")
        return self._correction_affected_analysis_service.start(
            application_id, requested_by=requested_by, retry=retry,
        )

    def _verification_service(self) -> CorrectionVerificationService:
        self._require_passage_semantic_runtime()
        if self._correction_verification_service is None:
            raise ProjectError("Correction verification service is unavailable")
        return self._correction_verification_service

    def correction_verify_application(
        self, application_id: str, requested_by: str,
    ) -> dict[str, Any]:
        """Positively verify an applied correction against current evidence.

        Read-only with respect to Scripture. It never sets CORRECTED and never
        concludes anything from a finding having disappeared.
        """
        return self._verification_service().verify(
            application_id, requested_by=requested_by,
        )

    def correction_get_verification(self, application_id: str) -> dict[str, Any]:
        return self._verification_service().get(application_id)

    def correction_acknowledge_corrected(self, **options: Any) -> dict[str, Any]:
        """The one path to a CORRECTED disposition. Requires explicit human action."""
        return self._verification_service().acknowledge_corrected(**options)

    def qa_review_add_note(
        self, entity_type: str, entity_id: str, note: str,
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().qa_review_add_note(
            entity_type, entity_id, note)

    def semantic_review_decide_location(
        self, relationship_id: str, decision: str, **options: Any,
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().semantic_review_decide_location(
            relationship_id, decision, **options)

    def semantic_review_decide_meaning(
        self, assessment_id: str, meaning_status: str, **options: Any,
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().semantic_review_decide_meaning(
            assessment_id, meaning_status, **options)

    def review_history_get_entity_history(
        self, entity_type: str, entity_id: str,
    ) -> dict[str, Any]:
        return self._require_passage_semantic_runtime().review_history(entity_type, entity_id)

    # -- Stage 9A.4 analysis orchestration --------------------------------

    def analysis_job_start(
        self, requested_scope: dict[str, Any], expected_analysis_fingerprint: str = "",
    ) -> dict[str, Any]:
        if requested_scope.get("_backendCorrectionScope") or requested_scope.get("correctionApplicationId"):
            raise AnalysisJobConflict(
                "Correction affected scopes must be resolved by correction.reanalyzeAffected"
            )
        if not expected_analysis_fingerprint:
            raise AnalysisJobConflict(
                "Resolve the selected scope status before starting analysis"
            )
        return self._analysis_jobs.start(
            self._require_passage_semantic_runtime(), requested_scope=requested_scope,
            expected_analysis_fingerprint=expected_analysis_fingerprint,
        )

    def analysis_job_status(self, job_id: str) -> dict[str, Any]:
        return self._analysis_jobs.status(job_id)

    def analysis_job_cancel(self, job_id: str) -> dict[str, Any]:
        return self._analysis_jobs.cancel(job_id)

    def analysis_job_get_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        return self._analysis_jobs.get_recent(
            self._require_passage_semantic_runtime(), limit=limit,
        )

    def analysis_job_get_scope_status(
        self, requested_scope: dict[str, Any],
    ) -> dict[str, Any]:
        return self._analysis_jobs.get_scope_status(
            self._require_passage_semantic_runtime(), requested_scope,
        )

    # -- live desktop connectors (Paratext/Logos) --------------------------
    #
    # Explicit connector calls remain available for diagnostics and Paratext note
    # handoff. Continuous navigation uses the coordinator below so slow/unavailable
    # desktop applications never block ordinary Bridge requests.

    # -- #356: the Paratext project link. The logic is in paratext_link.py and
    # paratext_session.py; these only pick the session and the project path.

    def _paratext_cache_root(self) -> Path:
        return self.settings.path.parent / "paratext-cache"

    def _attach_paratext(self, project_path: Path) -> None:
        """Resolve the opened book's link; keep the session when the Guid is
        the same (another book of one Paratext project). Never fails an open."""
        try:
            resolution = paratext_link.resolve(project_path)
        except Exception as exc:  # noqa: BLE001 -- a link problem never blocks an open
            _trace(f"paratext link not resolved: {exc}")
            resolution = paratext_link.LinkResolution(paratext_link.NOT_PARATEXT, None)
        session = self._paratext
        if session is not None and resolution.guid and session.guid == resolution.guid:
            session.update(resolution)
        else:
            self._paratext = ParatextSession(resolution, self._paratext_cache_root())
        # #357: the notes index builds on its own daemon thread, never here.
        self._paratext.ensure_notes_index()

    def _expected_paratext_project(self) -> dict[str, str]:
        """#347 (Revant's decision, 2026-10-24): the Paratext project the open
        book was imported from -- its link Guid in ``.bridge/collection.json``
        (#356) -- never the project Paratext has active. {} when no linked
        book is open. Cheap: read from the session, no disk, so the navigation
        probe can ask on every poll."""
        session = self._paratext
        if self.project is None or session is None or not session.guid:
            return {}
        resolution = session.resolution
        settings = resolution.settings
        name = settings.name if settings is not None else str((resolution.link or {}).get("name") or "")
        return {"id": session.guid, "name": name}

    def _paratext_session(self) -> ParatextSession:
        if self._paratext is None:
            return ParatextSession(paratext_link.LinkResolution(paratext_link.NOT_PARATEXT, None),
                                   self._paratext_cache_root())
        return self._paratext

    def paratext_link_status(self) -> dict[str, Any]:
        return self._paratext_session().link_status()

    def paratext_relink(self, folder: str) -> dict[str, Any]:
        self._require_project()
        paratext_link.relink(self.project.path, folder)
        self._paratext_session().update(paratext_link.resolve(self.project.path))
        return self.paratext_link_status()

    def paratext_refresh(self) -> dict[str, Any]:
        session = self._paratext_session()
        if self.project is not None:
            session.refresh(paratext_link.resolve(self.project.path))
        status = session.link_status()
        if self.project is not None and session.index_ready():
            status["closed"] = self._reconcile_paratext_closures()
        return status

    def paratext_book_names(self) -> dict[str, Any]:
        session = self._paratext_session()
        return {"bookNames": session.book_names(), "state": session.resolution.state}

    def _paratext_book(self) -> str:
        self._require_project()
        return str(self.project.book_id or "").upper()

    def paratext_notes_for_chapter(self, chapter: str, include_resolved: bool = False,
                                   kinds: list[str] | None = None) -> dict[str, Any]:
        return self._paratext_session().notes_for_chapter(
            self._paratext_book(), str(chapter), include_resolved=include_resolved, kinds=kinds)

    def paratext_notes_for_verse(self, chapter: str, verse: str) -> dict[str, Any]:
        result = self._paratext_session().notes_for_verse(self._paratext_book(), str(chapter), str(verse))
        # #426: this verse's writes still in the outbox, so the panel never
        # shows a note as made before Paratext's file holds it: a create on
        # this verse that is queued, refused, or sent but not yet read back;
        # a reply or resolve on one of this verse's threads that is not sent.
        threads = result.get("threads") or []
        result["pending"] = self._pending_for_verse(str(chapter), str(verse), {t["id"] for t in threads})
        # #433: which Bridge records each thread is linked to, with their
        # closure, so the panel can say "linked to a finding · resolved in
        # Paratext" wherever the thread is shown.
        try:
            by_thread: dict[str, list[dict[str, Any]]] = {}
            for link in self._outbox().links():
                by_thread.setdefault(str(link.get("threadId") or ""), []).append(
                    {"kind": link.get("kind"), "localId": link.get("localId"), "closure": link.get("closure")})
            for thread in threads:
                thread["links"] = by_thread.get(thread["id"], [])
        except ProjectError:
            pass
        return result

    def _pending_for_verse(self, chapter: str, verse: str, thread_ids: set[str]) -> list[dict[str, Any]]:
        try:
            outbox = self._outbox()
        except ProjectError:
            return []
        pending: list[dict[str, Any]] = []
        for item in outbox.items():
            if item["op"] == outbox_module.OP_CREATE:
                if item["status"] == outbox_module.SENT and item["threadId"]:
                    continue
                reference = str(item.get("reference") or "")
                on_verse = str(item.get("chapter") or "") == chapter and reference.rsplit(":", 1)[-1].strip() == verse
            else:
                on_verse = item["status"] != outbox_module.SENT and item["threadId"] in thread_ids
            if on_verse:
                pending.append({k: item.get(k) for k in (
                    "messageId", "op", "threadId", "status", "attempts", "lastError", "sentAt", "createdAt",
                    "kind", "localId", "reference", "selectedText", "text")})
        return pending

    def paratext_create_note(self, chapter: str, verse: str, text: str, selected_text: str = "") -> dict[str, Any]:
        """#426: a Project Note on this verse from the notes panel, with no
        Bridge record behind it. Same outbox, same footer, same linked-project
        destination and author rules as a resolution's note (#358); the
        selection, when given, must occur once in the verse."""
        self._require_project()
        if not str(text or "").strip():
            raise ProjectError("The note text is empty.")
        chapter, verse = str(chapter), str(verse)
        selected = str(selected_text or "").strip()
        if selected:
            self.project.require_unique_selection(chapter, verse, selected)
        before, after = outbox_module.selection_context(self.project.target_verse_text(chapter, verse), selected)
        message_id = outbox_module.new_message_id()
        try:
            self._outbox().enqueue(
                outbox_module.OP_CREATE, message_id=message_id, kind=outbox_module.KIND_NOTE, local_id=message_id,
                text=self._attributed(text), reference=f"{self._paratext_book()} {chapter}:{verse}",
                selected_text=selected, before_context=before, after_context=after,
                book=str(self.project.book_id or ""), chapter=chapter, bridge_user=self._bridge_user(),
            )
        except OutboxError as exc:
            raise ProjectError(str(exc)) from exc
        self._flush_outbox(only=[message_id])
        return {"item": self._outbox().get(message_id)}

    def paratext_queue_record(self, kind: str, local_id: str, chapter: str, verse: str, text: str,
                              lines: list[str] | None = None, selected_text: str = "") -> dict[str, Any]:
        """#426/#433: a Paratext thread for a finding or a correction proposal
        (the two record kinds that had no card action), through the same
        outbox as an issue resolution's note (#358). `lines` is what the card
        says about the record (check, text, proposal); `text` is the reviewer's
        own note. The link to the thread is made once the notes index shows it,
        and a verified Paratext resolve then closes the record (DECISIONS
        2026-11-02). Queuing the same record with the same note again sends
        nothing: the message id is derived from both."""
        self._require_project()
        if kind not in ("finding", "correction_proposal"):
            raise ProjectError("kind must be finding or correction_proposal.")
        local_id = str(local_id or "").strip()
        if not local_id:
            raise ProjectError("The record id is required.")
        chapter, verse = str(chapter), str(verse)
        body_lines = [str(line) for line in (lines or []) if str(line).strip()]
        note = str(text or "").strip()
        if not body_lines and not note:
            raise ProjectError("The note text is empty.")
        body = "\n\n".join(body_lines + ([f"Reviewer note: {note}"] if note else []))
        selected = str(selected_text or "").strip()
        if selected:
            self.project.require_unique_selection(chapter, verse, selected)
        before, after = outbox_module.selection_context(self.project.target_verse_text(chapter, verse), selected)
        digest = hashlib.sha1(f"{kind}|{local_id}|{body}".encode("utf-8")).hexdigest()[:16]
        message_id = f"bridge-{kind.split('_')[0]}-{digest}"
        outbox = self._outbox()
        existing = outbox.get(message_id)
        if existing is None or existing["status"] != outbox_module.SENT:
            try:
                outbox.enqueue(
                    outbox_module.OP_CREATE, message_id=message_id, kind=kind, local_id=local_id,
                    text=self._attributed(body), reference=f"{self._paratext_book()} {chapter}:{verse}",
                    selected_text=selected, before_context=before, after_context=after,
                    book=str(self.project.book_id or ""), chapter=chapter, bridge_user=self._bridge_user(),
                    record={"chapter": chapter, "verse": verse},
                )
            except OutboxError as exc:
                raise ProjectError(str(exc)) from exc
            self._flush_outbox(only=[message_id])
        return {"item": outbox.get(message_id), **self.paratext_threads_for(kind, local_id)}

    # -- #428/#429/#430/#431/#432/#433/#434: the Paratext QA review queue --------
    # The logic is in tc_ai_bridge/paratext_review.py; these pick the books in
    # scope, the stores and the writers (edit_verse for the verse text, the
    # project's journalled heading writer for headings) and stay thin.

    def _review_store(self) -> paratext_review.ReviewStore:
        self._require_project()
        return paratext_review.ReviewStore(self.project.workbench, self.project.workbench_identity, self.project.book_id)

    def _review_reviewer(self) -> str:
        return self.settings.reviewer_name or "Bridge Reviewer"

    def _review_queue_key(self) -> str:
        """The queue state is kept per linked Paratext project (its Guid), so
        it follows the reviewer across the collection's books (#432)."""
        self._require_project()
        return self._paratext_session().guid or str(self.project.path)

    def _review_state(self) -> dict[str, Any]:
        return paratext_review.normalize_state(self.settings.paratext_review_queues.get(self._review_queue_key()), None)

    def _review_save_state(self, patch: dict[str, Any]) -> dict[str, Any]:
        try:
            state = paratext_review.normalize_state(self._review_state(), patch)
        except paratext_review.ReviewError as exc:
            raise ProjectError(str(exc)) from exc
        queues = self.settings.paratext_review_queues
        queues[self._review_queue_key()] = state
        self.settings.paratext_review_queues = queues
        return state

    def _review_scope_books(self) -> list[dict[str, Any]]:
        """The collection's books the queue can scan (#432): the open book and
        every sibling, lazy ones included -- the notes index is the Paratext
        project's, so scanning never materializes a sibling."""
        self._require_project()
        own = str(self.project.book_id or "").upper()
        books: dict[str, dict[str, Any]] = {own: {"book": own, "bookId": str(self.project.book_id or ""),
                                                  "path": str(self.project.path), "lazy": False, "open": True}}
        try:
            siblings = collection_projects(self.project.path)
        except Exception:  # noqa: BLE001 -- a collection file that cannot be read means a single book
            siblings = []
        for entry in siblings:
            code = str(entry.get("bookId") or "").upper()
            if not code or code in books:
                continue
            books[code] = {"book": code, "bookId": str(entry.get("bookId") or ""), "path": str(entry.get("path") or ""),
                           "lazy": bool(entry.get("lazy")), "open": False}
        return sorted(books.values(), key=lambda b: paratext_review.book_rank(b["book"]))

    def _review_books_in_scope(self, state: dict[str, Any]) -> list[str]:
        known = {b["book"] for b in self._review_scope_books()}
        wanted = [b for b in (state.get("scope") or {}).get("books") or [] if b in known]
        return wanted or [self._paratext_book()]

    def _review_items(self, status: str, state: dict[str, Any] | None = None
                      ) -> tuple[list[dict[str, Any]], str, list[dict[str, Any]]]:
        """Items across the books in scope, in Scripture order from the
        starting book, with per-book scan counts (#432)."""
        state = state or self._review_state()
        session = self._paratext_session()
        threads: list[Any] = []
        scanned: list[dict[str, Any]] = []
        index_state = "unavailable"
        for book in self._review_books_in_scope(state):
            book_threads, index_state = session.book_threads(book)
            threads.extend(book_threads)
            scanned.append({"book": book, "threads": len(book_threads),
                            "unreadable": sum(1 for t in book_threads for p in thread_proposals(t.id, t.comments)
                                              if p.route == "unreadable")})
        try:
            items = paratext_review.queue_items(threads, status=status,
                                                start_book=str((state.get("scope") or {}).get("startBook") or ""))
        except paratext_review.ReviewError as exc:
            raise ProjectError(str(exc)) from exc
        counts_by_book: dict[str, int] = {}
        for item in items:
            counts_by_book[item["book"]] = counts_by_book.get(item["book"], 0) + 1
        for entry in scanned:
            entry["proposals"] = counts_by_book.get(entry["book"], 0)
        return items, index_state, scanned

    def _scripture_status(self, message_id: str) -> dict[str, Any]:
        """What the outbox says about a queued Paratext Scripture write."""
        item = self._outbox().get(message_id) if message_id else None
        if item is None:
            return {"status": "unknown", "messageId": message_id, "lastError": ""}
        result = dict(item.get("result") or {})
        return {"status": item["status"], "messageId": message_id, "lastError": item.get("lastError", ""),
                "attempts": item.get("attempts", 0), "sentAt": item.get("sentAt", ""),
                "verified": bool(result.get("verified")), "author": item.get("author", ""),
                "usfmBefore": result.get("usfmBefore", ""), "usfmAfter": result.get("usfmAfter", "")}

    def _review_decisions_by_book(self, books: Iterable[str]) -> dict[str, dict[str, dict[str, Any]]]:
        """proposalId -> decision per book: the open book's from its store
        (live Paratext status merged in), a sibling's peeked read-only from
        its own workbench, a lazy sibling's none."""
        own = self._paratext_book()
        paths = {b["book"]: b for b in self._review_scope_books()}
        out: dict[str, dict[str, dict[str, Any]]] = {}
        for book in set(books):
            if book == own:
                # A thread resolved in Paratext since the last look closes its
                # link now (idempotent), so the decision shows where it was resolved.
                self._reconcile_paratext_closures()
                decisions = self._review_store().decisions()
                outbox = self._outbox()
                for decision in decisions:
                    message_id = str((decision.get("paratext") or {}).get("messageId") or "")
                    if message_id:
                        decision["paratext"] = self._scripture_status(message_id)
                    reverse = decision.get("paratextReverse") or {}
                    if reverse.get("messageId"):
                        decision["paratextReverse"] = {**reverse, **{"status": self._scripture_status(reverse["messageId"])["status"]}}
                    closure = next((link.get("closure") for link in outbox.links_for("note", str(decision.get("threadId") or ""))
                                    if link.get("closure")), None)
                    if closure:
                        decision["threadClosure"] = closure
            else:
                entry = paths.get(book) or {}
                decisions = peek_review_decisions(entry["path"]) if entry.get("path") and not entry.get("lazy") else []
            out[book] = {d["proposalId"]: d for d in decisions if d.get("proposalId")}
        return out

    def _review_merge(self, items: list[dict[str, Any]], state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        state = state or self._review_state()
        decisions_by_book = self._review_decisions_by_book({item["book"] for item in items})
        drafts = dict(state.get("drafts") or {})
        by_thread: dict[str, list[dict[str, Any]]] = {}
        for item in items:
            by_thread.setdefault(item["threadId"], []).append(item)
        completion = {tid: paratext_review.thread_completion(group, decisions_by_book.get(group[0]["book"], {}))
                      for tid, group in by_thread.items()}
        merged = []
        for item in items:
            decision = decisions_by_book.get(item["book"], {}).get(item["proposalId"])
            merged.append({**item, "decision": decision, "draft": drafts.get(item["proposalId"]),
                           "thread": completion[item["threadId"]], "openBook": item["book"] == self._paratext_book()})
        return merged

    def paratext_review_queue(self, status: str = "", scope: dict[str, Any] | None = None) -> dict[str, Any]:
        """The queue over the books in scope (#432). `scope` (books, startBook)
        changes the scope first; drafts for proposals no longer in the scanned
        notes are dropped and reported, never reused."""
        self._require_project()
        patch: dict[str, Any] = {}
        if scope is not None:
            patch["scope"] = scope
        if status:
            patch["status"] = status
        state = self._review_save_state(patch) if patch else self._review_state()
        status = str(state.get("status") or paratext_review.FILTER_UNRESOLVED)
        items, index_state, scanned = self._review_items(status, state)
        all_items, _, _ = self._review_items(paratext_review.FILTER_ALL, state) if status != paratext_review.FILTER_ALL \
            else (items, index_state, scanned)
        state, dropped = paratext_review.prune_drafts(state, {i["proposalId"] for i in all_items})
        if dropped:
            state = self._review_save_state({"drafts": state["drafts"]})
        merged = self._review_merge(items, state)
        counts = {"total": len(merged), "undecided": 0}
        for name in paratext_review.DECISIONS_ALL:
            counts[name] = 0
        for item in merged:
            decision = item["decision"]
            if decision is None:
                counts["undecided"] += 1
            else:
                counts[str(decision.get("decision"))] = counts.get(str(decision.get("decision")), 0) + 1
        wrapped = [i["book"] for i in merged if i.get("wrapped")]
        books_in_scope = self._review_books_in_scope(state)
        return {"indexState": index_state, "status": status, "book": self._paratext_book(), "items": merged,
                "counts": counts, "state": state, "presets": list(paratext_review.COMMENT_PRESETS),
                "reviewer": self._review_reviewer(), "bridgeUser": self._bridge_user(),
                "books": self._review_scope_books(), "scanned": scanned, "booksInScope": books_in_scope,
                "wraparound": {"occurs": bool(wrapped), "books": sorted(set(wrapped), key=paratext_review.book_rank),
                               "count": len(wrapped)},
                "staleDraftsDropped": dropped,
                "uncertain": [d["proposalId"] for d in paratext_review.uncertain_decisions(
                    self._review_decisions_by_book([self._paratext_book()])[self._paratext_book()].values())],
                "pendingResolves": self._pending_resolves()}

    def _pending_resolves(self) -> list[dict[str, Any]]:
        """Thread resolutions this device has saved but not yet delivered
        (#433): queued or refused `resolve` rows of the outbox. A retry sends
        the resolve only; it never reapplies a correction."""
        outbox = self._outbox()
        return [{k: item.get(k) for k in ("messageId", "threadId", "status", "attempts", "lastError", "createdAt",
                                          "reference", "kind", "localId")}
                for item in outbox.items(outbox_module.QUEUED) + outbox.items(outbox_module.REFUSED)
                if item["op"] == outbox_module.OP_RESOLVE]

    def _review_item(self, proposal_id: str, *, open_book_only: bool = True) -> dict[str, Any]:
        items, _, _ = self._review_items(paratext_review.FILTER_ALL)
        for item in items:
            if item["proposalId"] == proposal_id:
                if open_book_only and item["book"] != self._paratext_book():
                    raise ProjectError(f"OPEN_BOOK:{item['book']}: open {item['book']} to work on this proposal "
                                       "(Go to verse opens it); the queue keeps its place.")
                return item
        raise ProjectError("That proposal is not in the Paratext notes Bridge has read; refresh the notes and try again.")

    def _verse_headings(self, chapter: str, verse: str) -> list[dict[str, Any]]:
        return [dict(h) for h in (self.project.chapter_headings(chapter).get(str(verse)) or [])]

    def paratext_review_preview(self, proposal_id: str, replacement: str | None = None) -> dict[str, Any]:
        """Where the Original is in the current text of its region and what
        it would read after the replacement. Reads only."""
        item = self._review_item(proposal_id)
        proposal = item["proposal"]
        region = str(proposal.get("region") or REGION_BODY)
        text = str(proposal.get("suggested") or "") if replacement is None else str(replacement)
        base = {"proposalId": proposal_id, "region": region, "found": 0, "ok": False, "reason": "", "after": "",
                "plain": "", "span": None, "matches": [], "paratextOnly": False}
        if region == REGION_STRUCTURE:
            try:
                rename = paratext_review.marker_rename(proposal)
            except paratext_review.ReviewError as exc:
                return {**base, "reason": str(exc)}
            headings = self._verse_headings(item["chapter"], item["verse"])
            index = next((i for i, h in enumerate(headings)
                          if str(h.get("tag") or "") == rename["fromMarker"] and str(h.get("text") or "").strip() == rename["label"]), -1)
            return {**base, "ok": True, "paratextOnly": True, "rename": rename,
                    "plain": f"\\{rename['fromMarker']} {rename['label']}", "after": f"\\{rename['toMarker']} {rename['label']}",
                    "bridgeHeadingIndex": index,
                    "reason": "" if index >= 0 else "Bridge's copy has no such heading at this verse; only Paratext will be changed."}
        if region == REGION_INTRODUCTION:
            return {**base, "paratextOnly": True,
                    "reason": "Bridge keeps no copy of the book introduction; tick \"Also write to Paratext\" to apply "
                              "this correction there, where the connector locates the exact text.",
                    "plain": str(proposal.get("original") or ""), "after": text}
        if region == REGION_HEADING:
            location = paratext_review.locate_heading(self._verse_headings(item["chapter"], item["verse"]),
                                                      str(proposal.get("original") or ""))
        else:
            raw = self.project.target_verse_text(item["chapter"], item["verse"])
            location = paratext_review.locate(raw, str(proposal.get("original") or ""), region=region,
                                              context_before=item.get("contextBefore", ""),
                                              context_after=item.get("contextAfter", ""))
            if not location.text:
                location.text = lift_verse(raw).plain
        after = ""
        if location.ok and location.chosen is not None:
            m = location.chosen
            if text == "":     # #442: the deletion takes one of the two spaces around it, as the apply does
                m = paratext_review.widen_deletion(location.text, None if region == REGION_HEADING else raw, m)
                location.chosen = m
            after = location.text[:m.start] + text + location.text[m.end:]
        return {
            **base, "plain": location.text, "found": len(location.found), "ok": location.ok, "reason": location.reason,
            "after": after,
            "span": ({"plainStart": location.chosen.start, "plainEnd": location.chosen.end} if location.chosen else None),
            "matches": [{"plainStart": m.start, "plainEnd": m.end, "wholeWord": m.whole_word} for m in location.found],
        }

    def _review_require_reconciled(self, item: dict[str, Any]) -> None:
        """#431: an unreconciled interrupted apply on this verse blocks a new
        apply there; the reviewer classifies it first."""
        for decision in paratext_review.uncertain_decisions(self._review_store().decisions()):
            if decision.get("chapter") == item["chapter"] and decision.get("verse") == item["verse"] \
                    and not decision.get("verified") and decision.get("proposalId") != item["proposalId"]:
                raise ProjectError(f"An earlier correction on {item['verseRef']} ({decision['proposalId']}) was applied "
                                   "but not verified; reconcile it on the Reports / recovery tab before applying again.")

    def _enqueue_scripture_write(self, *, op: str, message_id: str, proposal_id: str, item: dict[str, Any],
                                 scripture: dict[str, Any], raw: str, original: str,
                                 contexts: tuple[str, str] | None = None) -> dict[str, Any]:
        before_ctx, after_ctx = contexts if contexts else (
            outbox_module.selection_context(raw, original) if original else ("", ""))
        try:
            self._outbox().enqueue(
                op, message_id=message_id, kind=outbox_module.KIND_NOTE, local_id=proposal_id,
                reference=item["verseRef"], before_context=before_ctx, after_context=after_ctx,
                book=str(self.project.book_id or ""), chapter=item["chapter"], scripture=scripture,
                bridge_user=self._bridge_user(), record={"proposalId": proposal_id, "threadId": item["threadId"]},
            )
        except OutboxError as exc:
            raise ProjectError(str(exc)) from exc
        self._flush_outbox(only=[message_id])
        return self._scripture_status(message_id)

    def paratext_review_decide(self, proposal_id: str, decision: str, comment: str = "",
                               replacement: str | None = None, confirm_delete: bool = False,
                               write_paratext: bool = False) -> dict[str, Any]:
        """One decision on one proposal. An `applied` decision edits Bridge's
        copy -- the verse through edit_verse for body, footnote and
        cross-reference text, the heading file through the project's heading
        writer -- and is verified by read-back; with `write_paratext`
        (DECISIONS 2026-11-02, Benz) the same exact replacement is then queued
        for the linked Paratext project through the outbox (connector
        put_verse_text with the region) -- after, never instead of, the
        verified Bridge apply -- and its status rides on the decision. An
        introduction correction and a heading-marker rename (#430) exist only
        in Paratext: they require `write_paratext` and are verified by its
        read-back alone, with Bridge's heading tag kept in step for a rename."""
        if decision not in (paratext_review.APPLIED, paratext_review.REJECTED, paratext_review.MANUAL,
                            paratext_review.DEFERRED):
            raise ProjectError("decision must be applied, rejected, manual or deferred.")
        store = self._review_store()
        item = self._review_item(proposal_id)
        proposal = item["proposal"]
        region = str(proposal.get("region") or REGION_BODY)
        comment = str(comment or "").strip()
        if decision in (paratext_review.REJECTED, paratext_review.MANUAL) and not comment:
            raise ProjectError("A rejection or a manual completion needs a comment saying why.")
        existing = store.decision(proposal_id)
        if existing and existing.get("decision") == paratext_review.APPLIED and existing.get("verified") \
                and decision == paratext_review.APPLIED:
            raise ProjectError("This proposal was already applied and verified; revert it first to apply again.")
        now = paratext_review._now()
        payload: dict[str, Any] = {
            "proposalId": proposal_id, "threadId": item["threadId"], "book": item["book"],
            "chapter": item["chapter"], "verse": item["verse"], "verseRef": item["verseRef"],
            "pass": proposal.get("pass", ""), "category": proposal.get("category", ""),
            "route": proposal.get("route", ""), "operation": proposal.get("operation", ""), "region": region,
            "decision": decision, "comment": comment, "reviewer": self._review_reviewer(), "decidedAt": now,
            "threadResolved": bool(item.get("threadResolved")),
            "original": str(proposal.get("original") or ""),
            "replacement": str(proposal.get("suggested") or "") if replacement is None else str(replacement),
            "bridgeUser": self._bridge_user(),
        }
        with self._checker_lock:
            raw = self.project.target_verse_text(item["chapter"], item["verse"])
            if decision == paratext_review.APPLIED:
                self._review_require_reconciled(item)
                try:
                    if region == REGION_HEADING:
                        applied = paratext_review.apply_heading_proposal(
                            item=item, replacement=payload["replacement"],
                            headings=self._verse_headings(item["chapter"], item["verse"]),
                            edit_heading=lambda ch, v, i, new, old: self.project.apply_heading_edit(
                                ch, v, i, new, expected_old_text=old, username=self._review_reviewer()),
                            read_headings=self._verse_headings, confirm_delete=bool(confirm_delete))
                    elif region == REGION_INTRODUCTION:
                        if not write_paratext:
                            raise paratext_review.ReviewError(
                                "Bridge keeps no copy of the book introduction; tick \"Also write to Paratext\" to "
                                "apply this correction there.")
                        if proposal.get("operation") not in ("replace", "alternatives", "delete"):
                            raise paratext_review.ReviewError("This introduction proposal needs its text chosen by the reviewer.")
                        paratext_review.check_replacement(payload["replacement"])
                        if payload["replacement"] == "" and not confirm_delete:
                            raise paratext_review.ReviewError("This apply deletes text; confirm the deletion first.")
                        applied = {"original": payload["original"], "replacement": payload["replacement"], "region": region,
                                   "bridgeCopy": "none", "verified": False, "journalTransactionId": "",
                                   "unverifiedReason": "Written in Paratext only; verified by its read-back."}
                    elif region == REGION_STRUCTURE:
                        rename = paratext_review.marker_rename(proposal)
                        if not write_paratext:
                            raise paratext_review.ReviewError(
                                "A heading-marker rename is made in Paratext; tick \"Also write to Paratext\" to apply it.")
                        applied = {"original": f"\\{rename['fromMarker']} {rename['label']}",
                                   "replacement": f"\\{rename['toMarker']} {rename['label']}", "region": region,
                                   "rename": rename, "bridgeCopy": "none", "verified": False, "journalTransactionId": "",
                                   "unverifiedReason": "Written in Paratext only; verified by its read-back."}
                        headings = self._verse_headings(item["chapter"], item["verse"])
                        index = next((i for i, h in enumerate(headings)
                                      if str(h.get("tag") or "") == rename["fromMarker"]
                                      and str(h.get("text") or "").strip() == rename["label"]), -1)
                        if index >= 0:
                            result = self.project.apply_heading_edit(
                                item["chapter"], item["verse"], index, str(headings[index].get("text") or ""),
                                expected_old_text=str(headings[index].get("text") or ""), new_tag=rename["toMarker"],
                                username=self._review_reviewer())
                            saved = self._verse_headings(item["chapter"], item["verse"])
                            applied["bridgeCopy"] = "heading"
                            applied["journalTransactionId"] = str(result.get("journalTransactionId") or "")
                            applied["before"] = {"raw": rename["fromMarker"], "plain": f"\\{rename['fromMarker']} {rename['label']}"}
                            applied["after"] = {"raw": str(saved[index].get("tag") or ""),
                                                "plain": f"\\{saved[index].get('tag')} {saved[index].get('text')}"}
                            applied["span"] = {"plainStart": 0, "plainEnd": 0, "rawStart": 0, "rawEnd": 0, "index": index}
                    else:
                        applied = paratext_review.apply_proposal(
                            item=item, replacement=payload["replacement"], raw_verse=raw,
                            edit=lambda ch, v, new, old: self.edit_verse(ch, v, new, expected_old_text=old),
                            read_back=lambda ch, v: self.project.target_verse_text(ch, v),
                            confirm_delete=bool(confirm_delete),
                        )
                except paratext_review.ReviewError as exc:
                    raise ProjectError(str(exc)) from exc
                payload.update(applied)
                if write_paratext:
                    paratext_only = applied.get("bridgeCopy") in ("none", "heading")
                    if not applied.get("verified") and not paratext_only:
                        payload["paratext"] = {"status": "not_sent", "messageId": "",
                                               "lastError": "Not sent to Paratext: the Bridge apply did not verify."}
                    elif region == REGION_STRUCTURE:
                        rename = applied["rename"]
                        message_id = f"bridge-ptmk-{proposal_id}-{hashlib.sha1(json.dumps(rename, sort_keys=True).encode()).hexdigest()[:12]}"
                        payload["paratext"] = self._enqueue_scripture_write(
                            op=outbox_module.OP_RENAME_MARKER, message_id=message_id, proposal_id=proposal_id, item=item,
                            scripture={"verse": item["verse"], **rename, "region": region}, raw="", original="")
                        payload["verified"] = bool(payload["paratext"].get("verified"))
                    else:
                        tx = applied.get("journalTransactionId") or hashlib.sha1(
                            f"{proposal_id}|{payload['replacement']}".encode("utf-8")).hexdigest()
                        message_id = f"bridge-pt-{proposal_id}-{tx[:12]}"
                        payload["paratext"] = self._enqueue_scripture_write(
                            op=outbox_module.OP_PUT_TEXT, message_id=message_id, proposal_id=proposal_id, item=item,
                            scripture={"verse": item["verse"], "original": payload["original"],
                                       "replacement": payload["replacement"], "region": region,
                                       "allowDelete": payload["replacement"] == "",
                                       "expectedAfter": str((applied.get("after") or {}).get("plain") or "")},
                            raw=raw if region == REGION_BODY else "", original=payload["original"])
                        if paratext_only:
                            payload["verified"] = bool(payload["paratext"].get("verified"))
                            payload["unverifiedReason"] = "" if payload["verified"] else \
                                f"Paratext: {payload['paratext'].get('status')} {payload['paratext'].get('lastError') or ''}".strip()
                elif applied.get("bridgeCopy") == "none":
                    raise ProjectError("This correction exists only in Paratext; tick \"Also write to Paratext\" to apply it.")
            else:
                payload["observed"] = {"raw": raw, "plain": lift_verse(raw).plain}
                payload["verified"] = False
            saved = store.write_decision(payload)
            # The draft is spent.
            state = self._review_state()
            drafts = dict(state.get("drafts") or {})
            if proposal_id in drafts:
                drafts.pop(proposal_id)
                self._review_save_state({"drafts": drafts})
        # Completion is a property of the whole thread, so merge its siblings too.
        all_items, _, _ = self._review_items(paratext_review.FILTER_ALL)
        group = self._review_merge([i for i in all_items if i["threadId"] == item["threadId"]])
        merged = next(i for i in group if i["proposalId"] == proposal_id)
        return {"decision": saved, "item": merged}

    def paratext_review_reconcile(self, proposal_id: str, outcome: str, note: str = "") -> dict[str, Any]:
        """#431: the reviewer's explicit classification of an interrupted
        apply, against the text as it reads now."""
        store = self._review_store()
        decision = store.decision(proposal_id)
        if decision is None:
            raise ProjectError("There is no decision on that proposal to reconcile.")
        with self._checker_lock:
            if str(decision.get("region") or REGION_BODY) == REGION_HEADING:
                index = int((decision.get("span") or {}).get("index") or 0)
                headings = self._verse_headings(decision["chapter"], decision["verse"])
                observed = str(headings[index].get("text") or "") if 0 <= index < len(headings) else ""
            else:
                observed = self.project.target_verse_text(decision["chapter"], decision["verse"])
            try:
                updated = paratext_review.reconcile(store, decision, outcome, observed=observed,
                                                    username=self._review_reviewer(), note=note)
            except paratext_review.ReviewError as exc:
                raise ProjectError(str(exc)) from exc
        return {"decision": updated, "classified": paratext_review.classify_apply(decision, observed)}

    def paratext_review_uncertain(self) -> dict[str, Any]:
        """Every applied decision of this book that needs reconciliation, each
        with its current classification (#431)."""
        store = self._review_store()
        out = []
        for decision in paratext_review.uncertain_decisions(store.decisions()):
            if str(decision.get("region") or REGION_BODY) == REGION_HEADING:
                index = int((decision.get("span") or {}).get("index") or 0)
                headings = self._verse_headings(decision["chapter"], decision["verse"])
                observed = str(headings[index].get("text") or "") if 0 <= index < len(headings) else ""
            else:
                observed = self.project.target_verse_text(decision["chapter"], decision["verse"])
            message_id = str((decision.get("paratext") or {}).get("messageId") or "")
            if message_id:
                decision["paratext"] = self._scripture_status(message_id)
            out.append({"decision": decision, "classified": paratext_review.classify_apply(decision, observed),
                        "observed": observed, "paratextPending": paratext_review.paratext_pending(decision)})
        return {"items": out}

    def paratext_review_save_state(self, patch: dict[str, Any]) -> dict[str, Any]:
        self._require_project()
        clean = {k: v for k, v in dict(patch or {}).items() if k in ("status", "scope", "position", "drafts", "sessionStartedAt")}
        return {"state": self._review_save_state(clean)}

    def paratext_review_revert_latest(self) -> dict[str, Any]:
        """#431: revert the latest verified apply in Bridge, and -- when it was
        written into Paratext -- queue the exact reverse write there and say
        so on the thread. Each side is verified on its own; neither is
        guessed from the other."""
        store = self._review_store()
        with self._checker_lock:
            try:
                reverted = paratext_review.revert_latest(
                    store, read_back=lambda ch, v: self.project.target_verse_text(ch, v),
                    edit=lambda ch, v, new, old: self.edit_verse(ch, v, new, expected_old_text=old),
                    username=self._review_reviewer(), read_headings=self._verse_headings,
                    edit_heading=lambda ch, v, i, new, old: self.project.apply_heading_edit(
                        ch, v, i, new, expected_old_text=old, username=self._review_reviewer()))
            except paratext_review.ReviewError as exc:
                raise ProjectError(str(exc)) from exc
            reverse = reverted.get("paratextReverse") or {}
            request = reverse.get("request")
            if request:
                item = {"verseRef": reverted["verseRef"], "chapter": reverted["chapter"], "verse": reverted["verse"],
                        "threadId": reverted["threadId"]}
                message_id = f"bridge-ptrev-{reverted['proposalId']}-{str(reverted.get('revertJournalTransactionId') or '')[:12]}"
                status = self._enqueue_scripture_write(
                    op=outbox_module.OP_PUT_TEXT, message_id=message_id, proposal_id=reverted["proposalId"], item=item,
                    scripture={"verse": reverted["verse"], "original": request["original"],
                               "replacement": request["replacement"], "region": request["region"],
                               "allowDelete": False, "expectedAfter": ""}, raw="", original="",
                    contexts=(request["beforeContext"], request["afterContext"]))
                reverse = {**reverse, "messageId": message_id, "status": status["status"],
                           "verified": bool(status.get("verified")), "lastError": status.get("lastError", "")}
                reverted = store.write_decision({**reverted, "paratextReverse": reverse})
            # Tell the thread (the approved policy records a revert; it does not reopen).
            try:
                where = self._thread_key(reverted["threadId"])
                note_id = outbox_module.new_message_id()
                self._outbox().enqueue(
                    outbox_module.OP_COMMENT, message_id=note_id, kind=outbox_module.KIND_NOTE,
                    local_id=reverted["threadId"], thread_id=reverted["threadId"], key=where["key"],
                    book=where["book"], chapter=where["chapter"], bridge_user=self._bridge_user(),
                    text=self._attributed(f"Correction at {reverted['verseRef']} reverted in Bridge: "
                                          f"“{reverted.get('replacement', '')}” back to “{reverted.get('original', '')}”."
                                          + ("" if request else " Restore the text in Paratext by hand." if reverse.get("status") == "manual" else "")),
                )
                self._flush_outbox(only=[note_id])
                reverted = store.write_decision({**reverted, "revertNoteMessageId": note_id})
            except (ProjectError, OutboxError):
                pass
        return {"decision": reverted}

    def paratext_review_export_csv(self, output_path: str) -> dict[str, Any]:
        if not str(output_path or "").strip():
            raise ProjectError("Choose where to save the CSV.")
        decisions = list(self._review_decisions_by_book([self._paratext_book()])[self._paratext_book()].values())
        try:
            return paratext_review.write_csv(output_path, decisions)
        except OSError as exc:
            raise ProjectError(f"The CSV could not be written: {exc}") from exc

    def _review_report_folder(self) -> Path:
        return Path(self.project.path) / ".apps" / "translationCoreAI" / "paratext-review"

    def paratext_review_report(self, since: str = "", output_path: str = "", cumulative: bool = False) -> dict[str, Any]:
        """Write the HTML report -- this session's decisions, or every
        decision with `cumulative` -- into the project's own folder
        (identity-checked by being the open project), or to `output_path`
        when the reviewer chose one, and return it. A write error is
        reported as such, never as a missing report (#434)."""
        state = self._review_state()
        since = "" if cumulative else (since or str(state.get("sessionStartedAt") or ""))
        decisions = [d for d in self._review_decisions_by_book([self._paratext_book()])[self._paratext_book()].values()
                     if not since or str(d.get("decidedAt") or "") >= since]
        if not decisions:
            return {"written": False, "path": "", "html": "", "count": 0,
                    "reason": "No decisions in this session; no report was written." if since else
                              "No decisions in this book; no report was written."}
        generated = paratext_review._now()
        text = paratext_review.session_report_html(
            project_name=str(getattr(self.project.summary, "name", "") or self.project.book_id or ""),
            book=self._paratext_book(), reviewer=self._review_reviewer(), decisions=decisions,
            since=since, generated_at=generated, bridge_user=self._bridge_user())
        try:
            if str(output_path or "").strip():
                target = Path(output_path)
                path = paratext_review.write_session_report(target.parent, text, name=target.name)
            else:
                path = paratext_review.write_session_report(self._review_report_folder(), text)
        except OSError as exc:
            raise ProjectError(f"The report could not be written: {exc}. Choose another destination with Save report as….") from exc
        return {"written": True, "path": str(path), "html": text, "count": len(decisions), "cumulative": not since}

    def paratext_review_reports(self) -> dict[str, Any]:
        """The saved reports of this book, interrupted generations cleared,
        and what the recovery tab needs beside them (#434)."""
        self._require_project()
        listed = paratext_review.list_reports(self._review_report_folder())
        return {**listed, "folder": str(self._review_report_folder()), "pendingResolves": self._pending_resolves(),
                "uncertain": self.paratext_review_uncertain()["items"]}

    def paratext_review_latest_report(self, path: str = "") -> dict[str, Any]:
        self._require_project()
        folder = self._review_report_folder()
        if str(path or "").strip():
            chosen = Path(path)
            try:
                inside = chosen.resolve().parent == folder.resolve()
            except OSError:
                inside = False
            if not inside or not chosen.name.startswith("report-") or chosen.suffix != ".html":
                raise ProjectError("Only this book's saved reports can be opened here.")
        else:
            found = paratext_review.latest_report(folder)
            if found is None:
                return {"path": "", "html": ""}
            chosen = found
        try:
            return {"path": str(chosen), "html": chosen.read_text(encoding="utf-8")}
        except OSError as exc:
            raise ProjectError(f"The report could not be read: {exc}") from exc

    def paratext_note_thread(self, thread_id: str) -> dict[str, Any]:
        return self._paratext_session().note_thread(str(thread_id))

    def paratext_get_state(self) -> dict[str, Any]:
        state = ParatextConnectorClient().get_state()
        return asdict(state)

    def paratext_set_reference(self, reference: str, origin_id: str = "") -> dict[str, Any]:
        return ParatextConnectorClient().set_reference(reference, origin_id)

    # -- issue resolution + explicit Paratext handoff --------------------

    def list_issue_resolutions(self, chapter: str, verse: str) -> dict[str, Any]:
        self._require_project()
        items = self.project.list_issue_resolutions(chapter, verse)
        return {
            "chapter": str(chapter), "verse": str(verse), "items": items,
            "queued": sum(1 for item in items if (item.get("paratext") or {}).get("status") == "queued"),
            "sent": sum(1 for item in items if (item.get("paratext") or {}).get("status") == "sent"),
            "resolved": sum(1 for item in items if item.get("status") == "resolved"),
            "reflagged": sum(1 for item in items if item.get("status") == "reflagged"),
        }

    def save_issue_resolution(
        self, chapter: str, verse: str, tool: str, group_id: str, check_id: str,
        expected_fingerprint: str, selected_text: str = "", issue_summary: str = "",
        reviewer_note: str = "", proposed_correction: str = "",
        evidence: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        self._require_project()
        with self._checker_lock:
            return self.project.save_issue_resolution(
                chapter, verse, tool, group_id, check_id, expected_fingerprint,
                selected_text=selected_text, issue_summary=issue_summary,
                reviewer_note=reviewer_note, proposed_correction=proposed_correction,
                evidence=evidence or [],
                username=self.settings.reviewer_name or "Bridge Reviewer",
            )

    @staticmethod
    def _issue_handoff_comment(record: dict[str, Any], include_proposal: bool = False) -> str:
        """The note Bridge writes into Paratext for an issue resolution: the
        issue and the reviewer's own note. The proposed correction and the
        evidence (AI-derived) go in only when the reviewer ticks to include
        them (decision 2 on #358). The "[Bridge ref ...]" footer is added by
        the outbox."""
        check = record.get("check") if isinstance(record.get("check"), dict) else {}
        tool = "Translation Note" if check.get("tool") == "translationNotes" else "Translation Word"
        parts = [
            f"Bridge {tool} review for {record.get('reference', '')}",
            f"Issue: {record.get('issueSummary', '')}",
        ]
        if include_proposal:
            correction = str(record.get("proposedCorrection") or "").strip()
            if correction:
                parts.append(f"Proposed correction: {correction}")
            evidence = list(record.get("evidence") or [])
            if evidence:
                labels = []
                for item in evidence[:10]:
                    if isinstance(item, dict):
                        labels.append(str(item.get("title") or item.get("identifier") or item.get("kind") or "Evidence"))
                    else:
                        labels.append(str(item))
                parts.append("Evidence: " + "; ".join(x for x in labels if x))
        parts.append(f"Reviewer note: {record.get('reviewerNote', '')}")
        return "\n\n".join(parts)

    # -- #358: the outbox ------------------------------------------------------

    def _outbox(self) -> ParatextOutbox:
        self._require_project()
        return ParatextOutbox(self.project.workbench, self.project.workbench_identity, self.project.book_id)

    def _bridge_user(self) -> dict[str, str]:
        """The authenticated Bridge user behind a write (DECISIONS 2026-11-02,
        Benz): id and display name, recorded on the outbox item and named on
        the note's first line. Never Paratext's author."""
        try:
            user = self.local_user()
        except Exception:  # noqa: BLE001 -- no workspace yet: attribute by the chosen name only
            user = {}
        return {"userId": str(user.get("userId") or self.settings.current_user_id or ""),
                "displayName": str(user.get("displayName") or self.settings.reviewer_name or "Bridge Reviewer")}

    def _attributed(self, text: str) -> str:
        user = self._bridge_user()
        return outbox_module.attributed(text, user["displayName"], user["userId"])

    # -- #425 / #433 (DECISIONS 2026-11-02): closure on a verified Paratext resolve ----

    def _reconcile_paratext_closures(self) -> list[dict[str, Any]]:
        """Every linked thread the notes index now shows resolved in Paratext
        closes its Bridge record: an issue resolution becomes `resolved` with a
        `resolved_from_paratext` event naming the external actor; a finding or
        correction proposal gets the closure on its link ("resolved in
        Paratext") and nothing else -- no Apply/Reject decision is invented and
        CORRECTED is never set. One closure per link, idempotent; a thread
        Bridge has not read is left alone; a resolve Bridge itself sent is
        recorded as Bridge-origin. Never raises: a record that cannot be
        closed is skipped and reported."""
        if self.project is None:
            return []
        try:
            outbox = self._outbox()
        except ProjectError:
            return []
        session = self._paratext_session()
        if not session.linked:
            return []
        closed: list[dict[str, Any]] = []
        sent_resolves = {i["threadId"] for i in outbox.items(outbox_module.SENT) if i["op"] == outbox_module.OP_RESOLVE}
        for link in outbox.links():
            if link.get("closure") or not link.get("threadId"):
                continue
            thread = session.note_thread(link["threadId"]).get("thread")
            if not thread or not thread.get("resolved"):
                continue
            done = next((c for c in reversed(thread.get("comments") or []) if c.get("status") in ("done", "deleted")), {})
            origin = "bridge" if link["threadId"] in sent_resolves else "paratext"
            closure = {
                "origin": origin, "actor": str(done.get("user") or ""), "resolvedAt": str(done.get("date") or ""),
                "seenAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "evidence": {"threadId": link["threadId"], "verseRef": thread.get("verseRef", ""),
                             "commentCount": len(thread.get("comments") or [])},
            }
            if origin == "bridge":
                closure["status"] = "resolved in Bridge"
            try:
                if link["kind"] == "issue_resolution":
                    record = self._issue_resolution_by_id(link["localId"])
                    if record is not None and str(record.get("status") or "") != "resolved":
                        with self._checker_lock:
                            self.project.resolve_issue_resolution_from_paratext(
                                record["chapter"], record["verse"], link["localId"], thread_id=link["threadId"],
                                done_by=str(done.get("user") or ""), done_at=str(done.get("date") or ""),
                                username=f"{done.get('user') or 'Paratext'} (resolved in Paratext)"
                                if origin == "paratext" else self._review_reviewer(),
                            )
                updated = outbox.close_link(link["kind"], link["localId"], link["threadId"], closure)
                if updated is not None:
                    closed.append(updated)
            except Exception as exc:  # noqa: BLE001 -- one record's failure never stops the others
                _trace(f"paratext closure: {link['kind']} {link['localId']} not closed: {exc}")
        return closed

    def _issue_resolution_by_id(self, resolution_id: str) -> dict[str, Any] | None:
        for row in self.project.workbench.rows("issue_resolutions", project_id=self.project.workbench_identity.project_id,
                                               book_id=self.project.book_id):
            payload = json.loads(row.get("payload_json") or "{}")
            if str(payload.get("resolutionId") or "") == resolution_id:
                return payload
        return None

    @staticmethod
    def _handoff_from(item: dict[str, Any], record: dict[str, Any] | None = None) -> dict[str, Any]:
        signature = str(((record or {}).get("paratext") or {}).get("contentSignature")
                        or (item.get("record") or {}).get("contentSignature") or "")
        return {
            "status": item["status"], "messageId": item["messageId"], "attempts": item["attempts"],
            "lastError": item.get("lastError", ""), "sentAt": item.get("sentAt", ""),
            "remoteId": item.get("threadId", ""), "contentSignature": signature,
            "expectedProjectId": str(item.get("expectedProjectId") or ""),
        }

    def _outbox_changed(self, item: dict[str, Any]) -> None:
        """Mirror a create_thread item for an issue resolution onto the record,
        which is what the review panel shows (status, error, thread)."""
        record = item.get("record") or {}
        if item.get("kind") != "issue_resolution" or item.get("op") != outbox_module.OP_CREATE or not record:
            return
        handoff = self._handoff_from(item)
        handoff["expectedProjectId"] = str(self._expected_paratext_project().get("id") or "")
        try:
            self.project.update_issue_resolution_paratext(
                record["chapter"], record["verse"], record["resolutionId"], handoff,
                {outbox_module.SENT: "paratext_sent", outbox_module.REFUSED: "paratext_refused"}.get(
                    item["status"], "paratext_queued"),
            )
        except (ProjectError, KeyError) as exc:
            _trace(f"paratext outbox: could not mirror {item['messageId']} onto its record: {exc}")

    def _note_outbox_work(self) -> None:
        """Whether a queued write or a sent thread still to find is waiting."""
        try:
            outbox = self._outbox()
            self._outbox_work = bool(outbox.items(outbox_module.QUEUED)) or any(
                i["op"] == outbox_module.OP_CREATE and not i["threadId"] for i in outbox.items(outbox_module.SENT))
        except Exception:  # noqa: BLE001 -- no project, or a store that cannot be read: nothing to flush
            self._outbox_work = False

    def _flush_outbox(self, only: list[str] | None = None) -> list[dict[str, Any]]:
        try:
            return self._flush_outbox_now(only)
        finally:
            self._note_outbox_work()

    def _flush_outbox_now(self, only: list[str] | None = None) -> list[dict[str, Any]]:
        session = self._paratext_session()
        return self._outbox().flush(
            client_factory=ParatextConnectorClient,
            expected=self._expected_paratext_project(),
            find_ref=session.find_bridge_ref,
            index_ready=session.index_ready,
            waiting_reason=lambda: "" if session.linked else (
                f"The Paratext project folder for this book is not available ({session.resolution.state}); "
                "relink it on Project Home. The note stays queued."),
            only=only,
            on_change=self._outbox_changed,
        )

    def _background_outbox_flush(self) -> None:
        """Called on the navigation probe's thread after Paratext answered
        (and is showing the linked project, or no check applies). Throttled,
        never blocks a request: if the dispatcher holds the project lock the
        flush waits for the next probe."""
        now = time.monotonic()
        if not self._outbox_work or now - self._outbox_flushed_at < 5.0 or self.project is None:
            return
        self._outbox_flushed_at = now
        if not self._checker_lock.acquire(blocking=False):
            return
        project = self.project
        try:
            self._flush_outbox()
        except Exception as exc:  # noqa: BLE001 -- a background pass never takes the probe down
            _trace(f"paratext outbox background flush failed: {exc}")
        finally:
            self._checker_lock.release()
            try:
                if project is not None:
                    project.release_thread_db_handles()
            except Exception:  # noqa: BLE001
                pass

    def queue_issue_resolution_for_paratext(
        self, chapter: str, verse: str, resolution_id: str, include_proposal: bool = False,
    ) -> dict[str, Any]:
        """Queue the resolution's note for the linked Paratext project and try
        to send it now. The destination is the book's link (#347), the author
        is whoever is logged in to Paratext, and the note ends with its
        "[Bridge ref ...]" footer (decisions 1 and 2 on #358)."""
        self._require_project()
        record = self.project.load_issue_resolution(chapter, verse, resolution_id)
        comment = self._attributed(self._issue_handoff_comment(record, include_proposal))
        signature = str((record.get("paratext") or {}).get("contentSignature") or "")
        message_id = f"bridge-{resolution_id}-{signature[:12]}"
        outbox = self._outbox()
        existing = outbox.get(message_id)
        if existing is not None and existing["status"] == outbox_module.SENT:
            return {"record": record, "handoff": self._handoff_from(existing, record)}
        selected = str(record.get("selectedText") or "")
        if selected:
            self.project.require_unique_selection(chapter, verse, selected)
        before, after = outbox_module.selection_context(self.project.target_verse_text(chapter, verse), selected)
        item = outbox.enqueue(
            outbox_module.OP_CREATE, message_id=message_id, kind="issue_resolution", local_id=resolution_id,
            text=comment, reference=str(record.get("reference") or ""),
            selected_text=selected, before_context=before, after_context=after,
            book=str(self.project.book_id or ""), chapter=str(chapter),
            record={"chapter": str(chapter), "verse": str(verse), "resolutionId": resolution_id,
                    "contentSignature": signature},
            bridge_user=self._bridge_user(),
        )
        self._outbox_changed(item)
        self._flush_outbox(only=[message_id])
        return self._issue_handoff_result(chapter, verse, resolution_id, message_id)

    def _issue_handoff_result(self, chapter: str, verse: str, resolution_id: str, message_id: str) -> dict[str, Any]:
        record = self.project.load_issue_resolution(chapter, verse, resolution_id)
        item = self._outbox().get(message_id)
        handoff = self._handoff_from(item, record) if item else dict(record.get("paratext") or {})
        handoff["expectedProjectId"] = str(self._expected_paratext_project().get("id") or "")
        return {"record": record, "handoff": handoff}

    def retry_issue_resolution_paratext(
        self, chapter: str, verse: str, resolution_id: str,
    ) -> dict[str, Any]:
        self._require_project()
        record = self.project.load_issue_resolution(chapter, verse, resolution_id)
        message_id = str((record.get("paratext") or {}).get("messageId") or "")
        item = self._outbox().get(message_id) if message_id else None
        if item is None:
            raise ProjectError('This issue has not been queued for Paratext yet.')
        if item["status"] != outbox_module.SENT:
            self._flush_outbox(only=[message_id])
        return self._issue_handoff_result(chapter, verse, resolution_id, message_id)

    def resolve_issue_resolution_from_paratext(
        self, chapter: str, verse: str, resolution_id: str, thread_id: str,
    ) -> dict[str, Any]:
        """Decision 3's one click: the thread must be linked to this resolution
        and resolved in Paratext as Bridge last read it. Never called by the
        engine itself; the card offers it and the reviewer clicks."""
        self._require_project()
        thread_id = str(thread_id or "")
        linked = {link["threadId"] for link in self._outbox().links_for("issue_resolution", resolution_id)}
        if thread_id not in linked:
            raise ProjectError("That Paratext thread is not linked to this issue.")
        thread = self._paratext_session().note_thread(thread_id).get("thread")
        if not thread or not thread.get("resolved"):
            raise ProjectError("Paratext does not show that thread as resolved; refresh the Paratext notes and try again.")
        done = next((c for c in reversed(thread.get("comments") or []) if c.get("status") in ("done", "deleted")), {})
        with self._checker_lock:
            record = self.project.resolve_issue_resolution_from_paratext(
                chapter, verse, resolution_id, thread_id=thread_id,
                done_by=str(done.get("user") or ""), done_at=str(done.get("date") or ""),
                username=self.settings.reviewer_name or "Bridge Reviewer",
            )
        return {"record": record}

    # -- #358: reply, resolve, link, and the outbox itself -----------------------

    def paratext_outbox(self) -> dict[str, Any]:
        outbox = self._outbox()
        return {"items": outbox.items(), "links": outbox.links(),
                "expectedProjectId": str(self._expected_paratext_project().get("id") or "")}

    def paratext_threads_for(self, kind: str, local_id: str) -> dict[str, Any]:
        """What a finding or resolution card shows (#358 e): each Paratext thread
        linked to the record, as the notes index has it (replies, `done`), and
        the record's writes still in the outbox. Read-only: a Paratext reply or
        `done` is shown here and never applied to the record (decision 3)."""
        outbox = self._outbox()
        session = self._paratext_session()
        status = session.notes_index_status()
        # DECISIONS 2026-11-02: a thread resolved in Paratext closes its record
        # here, as it is read, with no second click.
        self._reconcile_paratext_closures()
        links = []
        for link in outbox.links_for(kind, local_id):
            found = session.note_thread(link["threadId"]).get("thread")
            links.append({**{k: v for k, v in link.items() if k != "createdAt"}, "thread": found})
        pending = [item for item in outbox.items(outbox_module.QUEUED) + outbox.items(outbox_module.REFUSED)
                   if item.get("kind") == kind and item.get("localId") == local_id]
        # A create_thread already sent but whose thread the index has not shown
        # yet is a link-to-be: show it as one, with no thread.
        known = {link["messageId"] for link in links}
        for item in outbox.items(outbox_module.SENT):
            if (item.get("kind") == kind and item.get("localId") == local_id and item["op"] == outbox_module.OP_CREATE
                    and not item["threadId"] and item["messageId"] not in known):
                links.append({"kind": kind, "localId": local_id, "threadId": "", "messageId": item["messageId"],
                              "direction": outbox_module.TO_PARATEXT, "thread": None})
        return {"state": status["state"], "links": links, "pending": pending}

    def paratext_flush_outbox(self) -> dict[str, Any]:
        touched = self._flush_outbox()
        closed = self._reconcile_paratext_closures()
        return {"touched": touched, "closed": closed, **self.paratext_outbox()}

    def _thread_key(self, thread_id: str) -> dict[str, Any]:
        found = self._paratext_session().thread_key(str(thread_id or ""))
        if found is None:
            raise ProjectError("Bridge has not read that Paratext thread; refresh the Paratext notes and try again.")
        return found

    def paratext_reply_thread(self, thread_id: str, text: str, kind: str, local_id: str) -> dict[str, Any]:
        where = self._thread_key(thread_id)
        message_id = outbox_module.new_message_id()
        try:
            self._outbox().enqueue(
                outbox_module.OP_COMMENT, message_id=message_id, kind=kind, local_id=local_id,
                text=self._attributed(text), thread_id=thread_id, key=where["key"], book=where["book"],
                chapter=where["chapter"], bridge_user=self._bridge_user(),
            )
        except OutboxError as exc:
            raise ProjectError(str(exc)) from exc
        self._flush_outbox(only=[message_id])
        return {"item": self._outbox().get(message_id)}

    def _review_completion_gate(self, thread_id: str) -> None:
        """#433: a thread carrying QA proposals is resolved from Bridge only
        when every current proposal has a terminal decision -- reloaded from
        the notes as they are now, so a new comment or proposal since the
        last look blocks it. Nothing here writes."""
        if self.project is None:
            return
        try:
            all_items, _, _ = self._review_items(paratext_review.FILTER_ALL)
        except ProjectError:
            return
        group = [i for i in all_items if i["threadId"] == thread_id and i["book"] == self._paratext_book()]
        if not group:
            return
        completion = self._review_merge(group)[0]["thread"]
        if not completion["complete"]:
            raise ProjectError("This thread still has QA proposals without a terminal decision; it is not resolved: "
                               + "; ".join(completion["blocking"]))

    def paratext_resolve_thread(self, thread_id: str, kind: str, local_id: str) -> dict[str, Any]:
        """Resolve the thread in Paratext. A Bridge-origin completion is
        recorded as "resolved in Bridge" (DECISIONS 2026-11-02): a comment
        naming the Bridge user goes first, then the resolve. A thread with
        QA proposals passes the completion gate first (#433)."""
        where = self._thread_key(thread_id)
        self._review_completion_gate(thread_id)
        note_id = outbox_module.new_message_id()
        message_id = outbox_module.new_message_id()
        try:
            outbox = self._outbox()
            outbox.enqueue(
                outbox_module.OP_COMMENT, message_id=note_id, kind=kind, local_id=local_id,
                text=self._attributed("Resolved in Bridge."), thread_id=thread_id, key=where["key"],
                book=where["book"], chapter=where["chapter"], bridge_user=self._bridge_user(),
            )
            outbox.enqueue(
                outbox_module.OP_RESOLVE, message_id=message_id, kind=kind, local_id=local_id,
                thread_id=thread_id, key=where["key"], book=where["book"], chapter=where["chapter"],
                bridge_user=self._bridge_user(),
            )
        except OutboxError as exc:
            raise ProjectError(str(exc)) from exc
        # The comment goes first, then the resolve: two flushes, so the order
        # never depends on two rows created in the same second.
        self._flush_outbox(only=[note_id])
        self._flush_outbox(only=[message_id])
        return {"item": self._outbox().get(message_id), "comment": self._outbox().get(note_id)}

    def paratext_link_thread(self, thread_id: str, kind: str, local_id: str) -> dict[str, Any]:
        """Link an existing Paratext thread to a Bridge record ("Link existing
        thread"). Writes only the Bridge-side link; Paratext is not touched."""
        self._thread_key(thread_id)
        try:
            link = self._outbox().link(kind, local_id, thread_id, direction=outbox_module.FROM_PARATEXT)
        except OutboxError as exc:
            raise ProjectError(str(exc)) from exc
        return {"link": link}

    def _logos_client_instance(self) -> LogosConnectorClient:
        if self._logos_client is None:
            self._logos_client = LogosConnectorClient()
            # Best-effort clean shutdown of the persistent PowerShell helper on a
            # normal interpreter exit. atexit does not run on a hard kill (e.g. Tauri
            # force-terminating the sidecar) — a known, documented limitation, not
            # silently unaddressed; see logos_connector/README.md.
            atexit.register(self._logos_client.close)
        return self._logos_client

    def logos_get_state(self) -> dict[str, Any]:
        state = self._logos_client_instance().get_state()
        return asdict(state)

    def logos_set_reference(self, reference: str, origin_id: str = "") -> dict[str, Any]:
        state = self._logos_client_instance().set_reference(reference, origin_id=origin_id)
        return asdict(state)

    def navigation_status(self, context: str = "") -> dict[str, Any]:
        return self._navigation.snapshot(context=context)

    def navigation_bridge_changed(self, reference: str) -> dict[str, Any]:
        return self._navigation.bridge_changed(reference)

    def navigation_resolve(
        self, request_id: str, accepted: bool, bridge_reference: str = "", context: str = "",
    ) -> dict[str, Any]:
        return self._navigation.resolve(
            request_id,
            accepted=accepted,
            bridge_reference=bridge_reference,
            context=context,
        )

    def _forget_greek_room_book_caches(self, project: TranslationCoreProject) -> None:
        """Drop the book's in-memory USFM and names results, and a remembered
        checker failure, before a chapter or book Greek Room job (#252). Both
        are otherwise kept until the book is reopened, so findings an edit made
        stale came back from memory. The persisted sections are keyed on a
        content hash and refresh themselves. Only ever from a job start: the
        rescan then runs in the job's preflight, never on the dispatcher."""
        book_key = str(project.path)
        for cache in (self._usfm_findings_by_book, self._usfm_errors_by_book,
                      self._names_findings_by_book, self._names_errors_by_book):
            cache.pop(book_key, None)

    def _usfm_findings_for_book(
        self, project: Optional[TranslationCoreProject] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> list[QaFinding]:
        """Lazily compute + cache whole-book USFM structural findings.

        Not invalidated by verse.edit: re-running the real checker (a
        subprocess loading a full tag database) after every keystroke-level
        edit would be far too slow, and a single verse edit essentially
        never changes book-wide structure (duplicate/missing verse numbers,
        unclosed markers). Accepted as a known limitation, not an oversight —
        re-opening the project re-runs it fresh.
        """
        project = project or self.project
        if project is None:
            raise ProjectError("No project open — call project.open first")
        book_key = str(project.path)
        cached = self._usfm_findings_by_book.get(book_key)
        if cached is not None:
            return cached
        cached_error = self._usfm_errors_by_book.get(book_key)
        if cached_error is not None:
            raise UsfmCheckerError(cached_error)

        usfm_path = project.usfm_path()
        findings: list[QaFinding] = []
        if usfm_path is not None:
            try:
                usfm_text = usfm_path.read_text(encoding="utf-8-sig")
            except OSError:
                usfm_text = ""
            if usfm_text:
                # "|ids-273": sections written before #273 hold ids built from
                # the explanation, which embeds verse text; "-283": and before
                # #283 some check types were verse text; "-303": and before
                # #303 none carried verse_ref. Rebuild them once.
                content_hash = hashlib.sha256((usfm_text + "|ids-273-283-303").encode("utf-8")).hexdigest()
                cached_section = project.load_check_cache().get("usfm") or {}
                if cached_section.get("contentHash") == content_hash:
                    findings = [QaFinding.from_dict(d) for d in cached_section.get("findings", [])]
                    self._usfm_findings_by_book[book_key] = findings
                    return findings
                try:
                    findings = self.greek_room.check_book_usfm(
                        project_id=str(project.summary.path),
                        book_id=project.book_id,
                        usfm_text=usfm_text,
                        cancel_event=cancel_event,
                    )
                except UsfmCheckerCancelled:
                    raise
                except UsfmCheckerError as exc:
                    self._usfm_errors_by_book[book_key] = str(exc)
                    raise
                ordinals: Counter[tuple[str, str, str]] = Counter()
                legacy_ordinals: Counter[tuple[str, str, str]] = Counter()
                for f in findings:
                    # Same stabilization as Greek Room findings (see
                    # run_verse_checks below) — otherwise a fresh subprocess
                    # run after an app restart would hand out new random
                    # uuid4 ids for the same underlying issues, and any
                    # decision recorded on them in a prior session could
                    # never be matched back. Keyed on the finding's order
                    # among its verse's findings of the same type, in the
                    # report's order, not on the explanation: that ends with
                    # an excerpt of the verse, so any edit changed it (#273).
                    slot = (str(f.chapter), str(f.verse), f.check_type)
                    ordinals[slot] += 1
                    f.id = _stable_finding_id(
                        chapter=str(f.chapter), verse=str(f.verse), engine=f.engine,
                        check_type=f.check_type, disambiguator=f"#{ordinals[slot]}",
                    )
                    # Before #283 a few check types were built from verse
                    # text; the id under that check type is the one an
                    # existing decision is keyed by, carried once by #273's
                    # re-key. The old type's ordinals count the same way.
                    legacy_type = getattr(f, "_legacy_check_type", None) or f.check_type
                    legacy_slot = (str(f.chapter), str(f.verse), legacy_type)
                    legacy_ordinals[legacy_slot] += 1
                    if legacy_type != f.check_type:
                        f._legacy_id = _stable_finding_id(  # type: ignore[attr-defined]
                            chapter=str(f.chapter), verse=str(f.verse), engine=f.engine,
                            check_type=legacy_type, disambiguator=f"#{legacy_ordinals[legacy_slot]}",
                        )
                # Persist after id stabilization so a cache hit hands back
                # the same stable ids a fresh run would — required for prior
                # decisions (keyed by finding id) to keep matching.
                project.save_check_cache_section(
                    "usfm", content_hash, [f.to_dict() for f in findings],
                )
        self._usfm_findings_by_book[book_key] = findings
        return findings

    def _names_findings_for_book(
        self, project: Optional[TranslationCoreProject] = None,
    ) -> list[QaFinding]:
        """Lazily compute + cache whole-book names/transliteration spelling
        findings (Uroman romanization + vendored Smart Edit Distance — see
        NamesAdapter's own docstring). Same reason and shape as
        _usfm_findings_for_book: consistency is inherently a corpus-level
        question, so this is computed once per book and not invalidated by
        verse.edit — a single verse edit changing one word's spelling could
        in principle change the answer, but re-running a full whole-book
        vocabulary scan after every keystroke-level edit would be far too
        slow; re-opening the project re-runs it fresh, same tradeoff as USFM.
        """
        project = project or self.project
        if project is None:
            raise ProjectError("No project open — call project.open first")
        book_key = str(project.path)
        cached = self._names_findings_by_book.get(book_key)
        if cached is not None:
            return cached
        cached_error = self._names_errors_by_book.get(book_key)
        if cached_error is not None:
            raise NamesCheckError(cached_error)

        with check_timing.current().step("names.text_map"):
            text_map = self._book_verse_text_map(project)
        # "|spans-v1" forces a one-time cache invalidation for on-disk
        # checkCache.json sections written before findings carried
        # start_offset/end_offset — otherwise a content-hash match on
        # unchanged verse text would keep silently returning the older,
        # offset-less cached findings.
        content_hash = hashlib.sha256(
            ("\n".join(f"{k}={v}" for k, v in sorted(text_map.items())) + "|spans-v1").encode("utf-8")
        ).hexdigest()
        cached_section = project.load_check_cache().get("names") or {}
        if cached_section.get("contentHash") == content_hash:
            findings = [QaFinding.from_dict(d) for d in cached_section.get("findings", [])]
            self._names_findings_by_book[book_key] = findings
            return findings

        token_occurrences: dict[str, list[tuple[str, str]]] = {}
        for ref, text in text_map.items():
            chapter, _, verse = ref.partition(":")
            for token in whitespace_tokens(text):
                token_occurrences.setdefault(token, []).append((chapter, verse))

        target = project.manifest.get("target_language", {})
        lang_code = str(target.get("id") or "") if isinstance(target, dict) else ""

        try:
            findings = self.greek_room.check_book_names(
                project_id=str(project.summary.path),
                book_id=project.book_id,
                lang_code=lang_code,
                token_occurrences=token_occurrences,
            )
        except NamesCheckError as exc:
            self._names_errors_by_book[book_key] = str(exc)
            raise
        finally:
            adapter = self.greek_room._adapters.get("names")
            for name, (seconds, count) in (getattr(adapter, "last_phases", None) or {}).items():
                check_timing.current().add(name, seconds, count)
        for f in findings:
            # Same stabilization reason as USFM findings above: a stable id
            # keyed on the two spellings being compared (sorted, so it
            # doesn't matter which one this run happened to treat as
            # "majority") so a repeat run's random pairing order can't
            # orphan a prior human decision.
            disambiguator = "::".join(sorted([f.original_text, f.suggested_replacement or ""]))
            f.id = _stable_finding_id(
                chapter=str(f.chapter), verse=str(f.verse), engine=f.engine,
                check_type=f.check_type, disambiguator=disambiguator,
            )
            # NamesAdapter deliberately never sees verse text (only
            # token_occurrences), so it can't compute a span itself — do it
            # here, against the exact same raw text_map string the frontend
            # highlights into, not whitespace_tokens' strip_usfm'd copy
            # (which can shift character positions via whitespace collapse).
            verse_text = text_map.get(f"{f.chapter}:{f.verse}")
            if verse_text:
                span = _first_token_span(verse_text, f.original_text)
                if span:
                    f.start_offset, f.end_offset = span
        # Persist after id stabilization (see USFM above — same reasoning).
        # The hash is over current verse text, so an edit_verse call between
        # opens correctly invalidates this on the next reopen, unlike the
        # in-memory cache this replaces which never distinguished the two.
        project.save_check_cache_section(
            "names", content_hash, [f.to_dict() for f in findings],
        )
        self._names_findings_by_book[book_key] = findings
        return findings

    # Heuristic thresholds for _consistency_findings_for_book — unlike the
    # PMI/translation-probability formulas in alignment_statistics.py
    # (which mirror ualign.py's own AlignmentModel.support_probability()),
    # these three numbers have no textbook source; they're a starting,
    # tunable bar for "recurrent enough and fragmented enough to be worth a
    # human's attention", deliberately conservative (low severity, low
    # confidence — see the finding below) so this never claims more
    # certainty than a corpus-frequency heuristic actually has.
    _CONSISTENCY_MIN_OCCURRENCES = 3
    _CONSISTENCY_MIN_RENDERINGS = 3
    _CONSISTENCY_DOMINANCE_THRESHOLD = 0.7

    def _consistency_findings_for_book(
        self, project: Optional[TranslationCoreProject] = None,
    ) -> list[QaFinding]:
        """Whole-book Layer-2 check: a source (original-language) word that
        recurs often across this book's own human-completed alignments but
        maps to many different target renderings with no dominant one is
        flagged as a possible inconsistent-translation signal — using
        alignment_statistics.py's existing corpus co-occurrence table
        exactly as that module's own docstring anticipated ("a future
        phase can layer findings on top of this data without recomputing
        it"). This is corpus-wide, not tied to any one occurrence's
        chapter:verse — CorpusStatsTable aggregates counts only, it does
        not retain which verse produced which pairing (see its own
        docstring) — so, like a whole-book USFM finding with no matching
        verse slot, this surfaces on the book's first chapter at verse 0
        rather than a fabricated precise location. An honest book-level
        flag, not a claim about any specific occurrence.

        A blunt statistical signal, not a semantic judgment: some of what
        this flags will be legitimate contextual variation, not a real
        error — see the roadmap's own caution about distinguishing the
        two. That distinction needs real semantic evaluation (issue #16),
        not corpus frequency alone, hence the low severity/confidence.
        """
        project = project or self.project
        if project is None:
            raise ProjectError("No project open — call project.open first")
        book_key = str(project.path)
        cached = self._consistency_findings_by_book.get(book_key)
        if cached is not None:
            return cached

        table = self._corpus_stats(project)

        renderings: dict[str, Counter] = {}
        for (source_word, target_word), count in table.pair_counts.items():
            renderings.setdefault(source_word, Counter())[target_word] += count

        chapters = project.chapters()
        first_chapter = chapters[0] if chapters else "1"
        findings: list[QaFinding] = []
        for source_word, counts in renderings.items():
            total = sum(counts.values())
            if total < self._CONSISTENCY_MIN_OCCURRENCES or len(counts) < self._CONSISTENCY_MIN_RENDERINGS:
                continue
            top_word, top_count = counts.most_common(1)[0]
            if top_count / total >= self._CONSISTENCY_DOMINANCE_THRESHOLD:
                continue  # one rendering clearly dominates — not flagged
            evidence = [
                EvidenceItem(label=f'"{word}"', value=f"{n} of {total} occurrence(s)")
                for word, n in counts.most_common()
            ]
            findings.append(QaFinding(
                id=_stable_finding_id(
                    chapter=str(first_chapter), verse="0", engine="alignment-corpus",
                    check_type="alignment.inconsistent_rendering", disambiguator=source_word,
                ),
                project_id=str(project.summary.path), book=project.book_id,
                chapter=int(next(iter(re.findall(r"\d+", str(first_chapter))), "0")), verse=0,
                engine="alignment-corpus", check_type="alignment.inconsistent_rendering",
                category=FindingCategory.CONSISTENCY, severity=Severity.LOW, confidence=0.4,
                original_text=source_word,
                explanation=(
                    f'"{source_word}" occurs {total} times in completed alignments across this '
                    f"book with {len(counts)} different target renderings and no single dominant "
                    f'one (most common: "{top_word}", {top_count}/{total}).'
                ),
                evidence=evidence,
                engine_version=BRIDGE_VERSION,
            ))

        self._consistency_findings_by_book[book_key] = findings
        return findings

    def run_verse_checks(self, chapter: str, verse: str,
                          checks: list[str]) -> list[QaFinding]:
        """The unified check entrypoint: local QA (tN/tW/alignment) +
        Greek Room, merged into one QaFinding list — this IS the
        background chapter/book-wise automation the UI's status bar
        reflects, called once per verse during that pass.

        Findings get STABLE ids (see _stable_finding_id) and any prior
        human decision recorded via decide_verse is re-applied here, so
        reopening a project or re-running checks doesn't reset a verse
        you already reviewed back to "open"."""
        self._require_project()
        project = self.project
        # ReviewPanel asks for a Greek-Room-only live check as soon as a verse
        # is selected.  First-time tN/tW/USFM/names preparation can hold the
        # checker lock for much longer than the desktop's interactive timeout.
        # Waiting here would block the synchronous stdio dispatcher itself, so
        # checks.status and check.listForVerse queued behind this request would
        # time out too.  Greek Room reads only the captured project/verse and
        # its own adapter; it does not touch tC selection/index state and does
        # not need the checker lock.
        groups = expand_checks(checks)
        # A verse's Greek Room run (#252) takes the book USFM and names results
        # from memory only, never scanning: this runs on the dispatcher, and a
        # scan is the checker subprocess plus a whole-book names pass (see
        # edit_verse), behind _checker_lock that a preparing job may hold. The
        # chapter and book Greek Room runs scan, in the job, from fresh caches.
        cached_book_scans = GREEK_ROOM_CHECK in checks
        locked_groups = groups - ({"wildebeest", "usfm", "names"} if cached_book_scans else {"wildebeest"})
        timings = check_timing.Timings()
        with check_timing.activate(timings):
            if not locked_groups:
                findings = self._run_verse_checks_for_project(
                    project, chapter, verse, checks, cached_book_scans=cached_book_scans)
            else:
                with self._checker_lock:
                    if groups & {"tN", "tW"}:
                        with timings.step("preflight.resource_indexes"):
                            self._ensure_resource_indexes(project)
                    findings = self._run_verse_checks_for_project(
                        project, chapter, verse, checks, cached_book_scans=cached_book_scans)
        # Every verse selection runs this: trace only a slow one, as for RPCs,
        # so the diagnostics log is not one line per click.
        if timings.elapsed() >= 0.1:
            check_timing.trace(f"verse.runChecks {chapter}:{verse} {list(checks)}", timings)
        return findings

    def _run_verse_checks_for_project(
        self,
        project: TranslationCoreProject,
        chapter: str,
        verse: str,
        checks: list[str],
        reads: Optional[dict[str, Any]] = None,
        job_reads: Optional[dict[str, Any]] = None,
        cached_book_scans: bool = False,
    ) -> list[QaFinding]:
        """`reads`: a check job's memo for this one verse, shared by its
        stages so the verse's text and decisions are read once, not once per
        stage (#231). Each read costs a workbench connection.
        `cached_book_scans`: the book USFM and names findings come from memory
        or not at all, never from a scan (a verse's Greek Room run, #252)."""
        findings: list[QaFinding] = []
        project_id = str(project.summary.path)
        book = project.summary.book_id
        timings = check_timing.current()
        reads = {} if reads is None else reads

        if "text" not in reads:
            with timings.step("verse.read_text"):
                reads["text"] = project.target_verse_text(chapter, verse)
        target_text = reads["text"]

        groups = expand_checks(checks)
        local_groups = groups.intersection(LOCAL_GROUPS)
        if local_groups:
            with timings.step("local.alignment_load"):
                alignment = project.load_verse_alignment(chapter, verse)
            issues = run_local_qa(project, chapter, verse, alignment, local_groups)
            if "alignment" in groups:
                # #220: what the automatic pass could not place, as findings the
                # editor shows. Quiet on a verse no pass has run on; a live gap
                # only, so a reviewer's link or decision silences it at once.
                try:
                    with timings.step("local.alignment_gap"):
                        issues = [*issues, *alignment_gap_checks.gap_issues(
                            project, chapter, verse, alignment, target_text,
                            reads=alignment_gap_checks.prefetch(project, job_reads),
                        )]
                except Exception:
                    # Optional evidence: a problem here must never sink the
                    # verse's ordinary checks.
                    pass
            resource_versions = self._pinned_resource_versions(project)
            for issue in issues:
                findings.append(_qaissue_to_finding(
                    issue, project_id=project_id, book=book,
                    chapter=chapter, verse=verse,
                    resource_versions=resource_versions,
                ))

        if "usfm" in groups:
            # Whole-book findings that fall on this chapter; a finding with
            # no existing verse slot (e.g. "chapter is missing verse 4")
            # surfaces on the chapter's first verse rather than nowhere,
            # since the UI can only request verses that actually exist.
            book_verses = project.verses(chapter) if chapter in project.chapters() else []
            with timings.step("usfm.book"):
                usfm_findings = (self._usfm_findings_by_book.get(str(project.path), [])
                                 if cached_book_scans else self._usfm_findings_for_book(project))
            for f in usfm_findings:
                if str(f.chapter) != str(chapter):
                    continue
                if _usfm_anchor_verse(f, book_verses) == str(verse):
                    findings.append(f)

        if "names" in groups:
            # Unlike USFM findings, every names/spelling finding is anchored
            # at a real occurrence's own verse (the minority spelling's
            # first location — see NamesAdapter._build_finding), never a
            # placeholder chapter-level slot, so no first-verse fallback is
            # needed here.
            with timings.step("names.book"):
                names_findings = (self._names_findings_by_book.get(str(project.path), [])
                                  if cached_book_scans else self._names_findings_for_book(project))
            for f in names_findings:
                if str(f.chapter) == str(chapter) and str(f.verse) == str(verse):
                    findings.append(f)

        if "consistency" in groups:
            # Opt-in, not bundled into "local" — a corpus-frequency
            # heuristic (see _consistency_findings_for_book) that would
            # otherwise silently change the finding volume for every
            # existing "local" caller. Same book-level chapter-0/verse-0
            # placeholder fallback as the USFM block above, since these
            # findings aren't anchored to one specific occurrence either.
            book_verses = project.verses(chapter) if chapter in project.chapters() else []
            existing_verses = {str(value) for value in book_verses}
            first_verse = book_verses[0] if book_verses else None
            with timings.step("consistency.book"):
                consistency_findings = self._consistency_findings_for_book(project)
            for f in consistency_findings:
                if str(f.chapter) != str(chapter):
                    continue
                if str(f.verse) == str(verse):
                    findings.append(f)
                elif (
                    first_verse is not None
                    and str(verse) == str(first_verse)
                    and (f.verse == 0 or str(f.verse) not in existing_verses)
                ):
                    findings.append(f)

        if "wildebeest" in groups:
            target_language = project.manifest.get("target_language", {})
            language_id = str(target_language.get("id") or "") if isinstance(target_language, dict) else ""
            with timings.step("greekroom.wildebeest"):
                gr_findings = self.greek_room.check_verse(
                    project_id=project_id,
                    lang_code=language_id,
                    ref=f"{book} {chapter}:{verse}",
                    text=target_text,
                    checks=["wildebeest"],
                )
            occurrences: Counter[tuple[str, str]] = Counter()
            for f in sorted(gr_findings, key=lambda g: (g.start_offset or 0, g.end_offset or 0)):
                # Greek Room findings default to a random uuid4 id from
                # QaFinding's dataclass default — override with a stable
                # one keyed on the flagged text and its occurrence among
                # the verse's findings of the same type, so the same flagged
                # text gets the same id across runs. Not on the offsets: an
                # edit earlier in the verse shifts them (#273).
                occurrences[(f.check_type, f.original_text)] += 1
                # The adapter knows only the reference string; anchor the
                # finding to its verse as _qaissue_to_finding does, or every
                # stored Wildebeest finding said chapter 0, verse 0 (#275).
                f.chapter = int(next(iter(re.findall(r"\d+", str(chapter))), "0"))
                f.verse = int(next(iter(re.findall(r"\d+", str(verse))), "0"))
                f.id = _stable_finding_id(
                    chapter=chapter, verse=verse, engine=f.engine, check_type=f.check_type,
                    disambiguator=f"{f.original_text}#{occurrences[(f.check_type, f.original_text)]}",
                )
                f._legacy_id = _stable_finding_id(  # type: ignore[attr-defined]
                    chapter=chapter, verse=verse, engine=f.engine, check_type=f.check_type,
                    disambiguator=f"{f.start_offset}:{f.end_offset}:{f.original_text}",
                )
            findings.extend(gr_findings)

        # Re-apply any prior human decision so re-running checks (or
        # reopening the project) doesn't silently forget review state.
        if "decisions" not in reads:
            with timings.step("decisions.reapply"):
                reads["decisions"] = project.qa_decisions_for_verse(chapter, verse)
        prior_decisions = reads["decisions"]
        legacy_ids = {id(finding): _legacy_finding_id(finding) for finding in findings}
        legacy_counts = Counter(legacy for legacy in legacy_ids.values() if legacy)
        for finding in findings:
            # #251: which elective check this came from. Set on every run, on
            # cached book findings too (the same value each time).
            finding.check = finding_check(finding.engine, finding.category, finding.check_type)
            finding.unmatched_decision = None
            record = prior_decisions.get(finding.id)
            if not record:
                record = self._carry_legacy_decision(
                    project, chapter, verse, finding, legacy_ids[id(finding)], legacy_counts, prior_decisions)
            if record:
                try:
                    finding.status = FindingStatus(record.get("decision", "open"))
                except ValueError:
                    pass
                finding.human_comment = record.get("note") or None

        return findings

    @staticmethod
    def _carry_legacy_decision(
        project: TranslationCoreProject, chapter: str, verse: str, finding: QaFinding,
        legacy: Optional[str], legacy_counts: Counter[str], prior_decisions: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """A decision recorded under this finding's pre-#273 id (#273). Moved
        to the new id once, as an ordinary journalled decision carrying
        `rekeyedFrom`, only when exactly one finding of the verse had that old
        id; otherwise left where it is and shown on the finding as
        `unmatched_decision`, never applied. Returns the record to apply."""
        if not legacy or legacy == finding.id:
            return None
        old = prior_decisions.get(legacy)
        if not old:
            return None
        if not (getattr(finding, "_legacy_movable", True) and legacy_counts[legacy] == 1):
            finding.unmatched_decision = {
                "decision": str(old.get("decision") or ""), "note": str(old.get("note") or ""),
                "decidedAt": old.get("modifiedTimestamp"), "findingId": legacy,
            }
            return None
        issue = dict(old.get("issue") or {})
        issue["rekeyedFrom"] = legacy
        project.record_qa_decision(chapter, verse, finding.id, str(old.get("decision") or "open"),
                                   str(old.get("note") or ""), issue)
        moved = {**old, "issueKey": finding.id, "issue": issue}
        prior_decisions[finding.id] = moved
        return moved

    # -- background checking jobs -----------------------------------------

    def start_check_job(
        self,
        *,
        scope: str = "chapter",
        chapters: Optional[list[str]] = None,
        checks: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        self._require_project()
        project = self.project
        available = project.chapters()
        requested = [str(ch) for ch in (chapters or ([] if scope == "book" else available[:1]))]
        if scope == "book" and not requested:
            requested = list(available)
        if scope not in {"chapter", "book"}:
            raise CheckJobError("Check scope must be 'chapter' or 'book'.")
        if not requested:
            raise CheckJobError("At least one chapter is required.")
        unknown = [ch for ch in requested if ch not in available]
        if unknown:
            raise CheckJobError(f"Unknown chapter(s): {', '.join(unknown)}")

        selected_checks = tuple(dict.fromkeys(checks or ["local", "greekroom"]))
        invalid = [name for name in selected_checks if name not in CHECK_NAMES | {LANGUAGE_QA_CHECK}]
        if invalid:
            raise CheckJobError(f"Unknown check type(s): {', '.join(invalid)}")

        spec = CheckJobSpec(
            scope=scope,
            project_path=str(project.path),
            chapters=tuple(requested),
            chapter_verses={ch: list(project.verses(ch)) for ch in requested},
            checks=selected_checks,
        )
        return self._start_check_job_from_spec(spec, project)

    def _start_check_job_from_spec(
        self, spec: CheckJobSpec, project: TranslationCoreProject, *,
        language_qa: Optional[LanguageQaManager] = None,
        check_jobs: Optional[CheckJobManager] = None,
    ) -> dict[str, Any]:
        """`language_qa`/`check_jobs` default to the open project's own. The
        collection runner (Phase 4.4) passes its own for a book that is not the
        open one, so the editor's Language QA and check job are never touched."""
        language_qa = language_qa or self._language_qa
        check_jobs = check_jobs or self._check_jobs

        # One verse's text and decisions, read by its first stage and reused by
        # the next (#231). Only ever the current verse: a decision recorded on a
        # later verse while the job runs is read when the job gets there.
        verse_reads: dict[str, Any] = {}
        # Reads kept for the whole job, each guarded by its own validity check
        # (the gap prefetch by the workbench write generation, #241).
        job_reads: dict[str, Any] = {}

        def run_stage(chapter: str, verse: str, stage_checks: list[str]) -> Any:
            if stage_checks == [LANGUAGE_QA_CHECK]:
                # The book pass ran in the preflight; this verse's share of it.
                return language_qa.verse_results(chapter, verse)
            if verse_reads.get("key") != (chapter, verse):
                verse_reads.clear()
                verse_reads["key"] = (chapter, verse)
            with self._checker_lock:
                return [
                    finding.to_dict()
                    for finding in self._run_verse_checks_for_project(
                        project, chapter, verse, stage_checks, reads=verse_reads, job_reads=job_reads,
                    )
                ]

        groups = expand_checks(spec.checks)
        if GREEK_ROOM_CHECK in spec.checks:
            # An explicit Greek Room run (#252): the book's USFM and names scans
            # start fresh, so findings made stale by an edit since the book was
            # opened are not handed back from memory.
            self._forget_greek_room_book_caches(project)

        preflight = None
        if groups & {"tN", "tW", "usfm", "names", LANGUAGE_QA_CHECK}:
            def run_preflight(cancel_event: threading.Event) -> None:
                if LANGUAGE_QA_CHECK in spec.checks:
                    # The authoritative Language QA pass: the same scan and cache
                    # as live editing, on this job's thread. The wordlist audit
                    # needs the whole book, so even a chapter job scans the book;
                    # unchanged verses come from the persisted cache. Serialised
                    # with the background worker by Language QA's own pass lock,
                    # not _checker_lock: the dispatcher takes _checker_lock for
                    # verse.runChecks, and must not wait on a book pass.
                    with check_timing.current().step("preflight.language_qa"):
                        passed = language_qa.run_pass(cancel_event)
                    if passed is None and not cancel_event.is_set():
                        raise CheckJobError("Language QA could not check this book.")
                    if cancel_event.is_set():
                        return
                with self._checker_lock:
                    if groups & {"tN", "tW"}:
                        with check_timing.current().step("preflight.resource_indexes"):
                            self._ensure_resource_indexes(project)
                    if cancel_event.is_set():
                        return
                    if "usfm" in groups:
                        with check_timing.current().step("preflight.usfm"):
                            self._usfm_findings_for_book(project, cancel_event=cancel_event)
                    if cancel_event.is_set():
                        return
                    if "names" in groups:
                        # Unlike USFM's subprocess, this is in-process pure
                        # Python with no mid-flight cancellation support yet
                        # — it either hasn't started (skipped by the check
                        # above) or runs to completion. Acceptable for now;
                        # revisit if real book-sized timing (see
                        # docs/BUILD_LOG.md's Phase 5 section) shows
                        # this needs the same cooperative-cancel treatment
                        # USFM's subprocess has.
                        with check_timing.current().step("preflight.names"):
                            self._names_findings_for_book(project)
            preflight = run_preflight

        return check_jobs.start(
            spec, run_stage=run_stage, preflight=preflight,
            on_complete=lambda job: self._on_check_job_complete(project, job),
        )

    # -- collection-level QA runs (layered-rules Phase 4.4) -------------------

    def start_collection_checks(self, *, checks: Optional[list[str]] = None, force: bool = False) -> dict[str, Any]:
        """collection.runChecks: every book of the open collection, in
        `.bridge/collection.json` order, each through the same check job a
        "Run whole book" starts. Books whose recorded run still matches their
        chapter files are skipped (resumable), unless `force`."""
        self._require_project()
        if self._check_jobs.active():
            raise CheckJobConflict("Wait for the running check to finish.")
        if self._proofreading.jobs.active():
            raise CheckJobConflict("A proofreading run is in progress; wait for it or cancel it.")
        selected = tuple(dict.fromkeys(checks or ["local", "greekroom", LANGUAGE_QA_CHECK]))
        invalid = [name for name in selected if name not in CHECK_NAMES | {LANGUAGE_QA_CHECK}]
        if invalid:
            raise CheckJobError(f"Unknown check type(s): {', '.join(invalid)}")
        collection_path = str(self.project.path)
        siblings = collection_projects(collection_path) or [{
            "path": collection_path, "bookId": self.project.book_id,
            "bookName": self.project.summary.book_name, "lazy": False,
        }]
        books = tuple(
            {"path": str(entry.get("path") or ""), "bookId": str(entry.get("bookId") or ""),
             "bookName": str(entry.get("bookName") or "")}
            for entry in siblings if Path(str(entry.get("path") or "")).is_dir()
        )
        spec = CollectionJobSpec(
            collection_path=collection_path, books=books, checks=selected,
            previous_runs=collection_qa_runs(collection_path), force=bool(force),
        )
        return self._collection_jobs.start(
            spec,
            run_book=lambda book, cancel: self._run_collection_book(book, selected, cancel),
            record_run=lambda entry: record_collection_qa_run(collection_path, entry),
            final_stage=lambda done, cancel: self._collection_final_stage(collection_path, done, cancel),
            book_hash=self._quotation_book_hash,
        )

    def _run_collection_book(self, book: dict[str, Any], checks: tuple[str, ...],
                             cancel_event: threading.Event) -> dict[str, Any]:
        """One book, end to end, on the collection runner's thread: materialize
        a lazy sibling, run the whole-book check job, persist (the job's own
        completion hook writes the rollup and snapshots), then let go of it."""
        path = str(book["path"])
        materialize_lazy_project(path)
        project = TranslationCoreProject(Path(path), workspace=self.workspace)
        chapters = project.chapters()
        spec = CheckJobSpec(scope="book", project_path=path, chapters=tuple(chapters),
                            chapter_verses={ch: list(project.verses(ch)) for ch in chapters}, checks=checks)
        language_qa = LanguageQaManager(debounce=0, yield_seconds=0) if LANGUAGE_QA_CHECK in checks else None
        manager = CheckJobManager()
        try:
            if language_qa is not None:
                language_qa.bind(project, autostart=False, reference_provider=self._quotation_reference_provider())
            snapshot = self._start_check_job_from_spec(spec, project, language_qa=language_qa, check_jobs=manager)
            # Progress polls ask for no results at all (a cursor past every
            # verse); the full set is read once, after the job ends (#229).
            unbounded = sum(len(v) for v in spec.chapter_verses.values())
            while snapshot["state"] not in {"succeeded", "failed", "cancelled"}:
                if cancel_event.is_set():
                    manager.cancel(snapshot["jobId"])
                time.sleep(0.2)
                snapshot = manager.status(snapshot["jobId"], since=unbounded)
            snapshot = manager.status(snapshot["jobId"])
        finally:
            if language_qa is not None:
                language_qa.unbind()
        by_category: dict[str, int] = {}
        for result in snapshot["results"].values():
            for finding in result.get("findings") or []:
                if finding.get("status") == "open":
                    category = str(finding.get("category") or "other")
                    by_category[category] = by_category.get(category, 0) + 1
            open_lqa = len((result.get("languageQa") or {}).get("findings") or [])
            if open_lqa:
                by_category["languageQa"] = by_category.get("languageQa", 0) + open_lqa
        return {"state": snapshot["state"], "jobId": snapshot["jobId"], "error": snapshot.get("error"),
                "findingsByCategory": by_category, "checkedVerses": snapshot.get("completedVerses", 0)}

    def _collection_final_stage(self, collection_path: str, books: list[dict[str, Any]],
                                cancel_event: threading.Event) -> dict[str, Any]:
        """The passes that only make sense across the whole collection, run
        once after every book: a termbase coverage report and cross-book name
        consistency. Reports only; nothing here writes Scripture."""
        stage: dict[str, Any] = {"completedAt": None, "termbaseCoverage": [], "crossBookNames": None,
                                 "houseStylePropagation": None}
        texts: dict[str, dict[str, str]] = {}
        styles: list[tuple[str, list[dict[str, Any]], list[dict[str, Any]]]] = []
        for book in books:
            if cancel_event.is_set():
                return {**stage, "cancelled": True}
            project = TranslationCoreProject(Path(book["path"]), workspace=self.workspace)
            texts[book["bookId"]] = self._book_verse_text_map(project)
            stage["termbaseCoverage"].append(_termbase_coverage(book["bookId"], project.terminology_rules(),
                                                                texts[book["bookId"]]))
            styles.append((book["bookId"], project.housestyle_entries(), project.project_qa_decisions()))
        # House-style propagation (6.4): proposals only, never applied here.
        proposals = project_proposals(styles)
        stage["houseStylePropagation"] = {
            "available": True, "proposals": proposals,
            "reason": f"{len(proposals)} proposal(s); accept or dismiss them in Settings → Terminology → House style."}
        if not cancel_event.is_set() and len(texts) > 1:
            stage["crossBookNames"] = self._cross_book_names(texts)
        stage["completedAt"] = datetime.now(timezone.utc).isoformat()
        try:
            # The whole stage, as the panel reads it, so it shows after a
            # restart (#274); proposals are capped as the names rows are.
            record_collection_qa_run(collection_path, {}, final_stage={
                **stage, "houseStylePropagation": {**stage["houseStylePropagation"],
                                                   "proposals": proposals[:FINAL_STAGE_ROWS]}})
        except Exception as exc:
            stage["recordError"] = str(exc)
        return stage

    def _cross_book_names(self, texts: dict[str, dict[str, str]]) -> dict[str, Any]:
        """The names adapter over the union of every book's tokens: a spelling
        that is the minority form across books, which no single book shows."""
        occurrences: dict[str, list[tuple[str, str]]] = {}
        for book_id, text_map in texts.items():
            for ref, text in text_map.items():
                chapter, _, verse = ref.partition(":")
                for token in whitespace_tokens(text):
                    occurrences.setdefault(token, []).append((f"{book_id.upper()} {chapter}", verse))
        target = self.project.manifest.get("target_language", {}) if self.project else {}
        lang_code = str(target.get("id") or "") if isinstance(target, dict) else ""
        try:
            findings = self.greek_room.check_book_names(
                project_id="collection", book_id="collection", lang_code=lang_code,
                token_occurrences=occurrences)
        except Exception as exc:
            return {"available": False, "error": str(exc), "summary": {"available": False}}
        rows = [{"explanation": f.explanation, "originalText": f.original_text,
                 "suggestedReplacement": f.suggested_replacement,
                 "evidence": [{"label": e.label, "value": e.value} for e in f.evidence][:6]}
                for f in findings[:FINAL_STAGE_ROWS]]
        return {"available": True, "findings": rows,
                "summary": {"available": True, "count": len(findings)}}

    def collection_check_status(self, job_id: str = "") -> dict[str, Any]:
        """The run's snapshot; with no run in this session, an idle one built
        from the recorded `qaRuns[]` and `qaFinalStage`, so the Collection QA
        screen shows each book's last run and the last whole-collection stage
        after a restart (#274)."""
        try:
            return self._collection_jobs.status(job_id)
        except CollectionJobError:
            if job_id:
                raise
        self._require_project()
        collection_path = str(self.project.path)
        runs = collection_qa_runs(collection_path)
        siblings = collection_projects(collection_path) or [{
            "path": collection_path, "bookId": self.project.book_id,
            "bookName": self.project.summary.book_name}]
        books = []
        for entry in siblings:
            run = runs.get(str(entry.get("bookId") or "")) or {}
            books.append({
                "bookId": str(entry.get("bookId") or ""), "bookName": str(entry.get("bookName") or ""),
                "path": str(entry.get("path") or ""),
                "state": run.get("state") or "pending", "elapsedSeconds": run.get("elapsedSeconds"),
                "jobId": run.get("jobId"), "findingsByCategory": run.get("findingsByCategory") or {},
                "checkedVerses": int(run.get("checkedVerses") or 0), "error": None,
                "completedAt": run.get("completedAt"),
            })
        return {"jobId": "", "state": "idle", "paused": False, "collectionPath": collection_path,
                "checks": [], "totalBooks": len(books),
                "completedBooks": sum(1 for b in books if b["state"] == "done"),
                "percent": 0, "currentBook": None, "books": books,
                "finalStage": collection_final_stage(collection_path),
                "elapsedSeconds": 0, "estimatedRemainingSeconds": None, "error": None,
                "createdAt": None, "finishedAt": None}

    @staticmethod
    def _chapter_inputs_fingerprint(project: TranslationCoreProject, chapter: str, groups: frozenset[str],
                                    memo: Optional[dict[str, list[str]]] = None) -> str:
        """What a chapter's stored findings were computed from (#272): its text
        and alignment files, its tC check state and Word Alignment marks, the
        book's tN/tW index, and the workbench rows the alignment gap check reads;
        for Greek Room's book scans also the book's .usfm and every chapter's
        text (names compares spellings across the book). File signatures, not
        contents: an atomic write changes the file id. A finding's decision is
        not an input; it is applied when the findings are read. `memo` keeps
        the book-wide parts for one caller that fingerprints many chapters."""
        root = Path(project.path)
        memo = {} if memo is None else memo

        def signed(path: Path) -> str:
            try:
                name = str(path.relative_to(root))
            except ValueError:
                name = str(path)
            return f"{name}={project._file_signature(path)}"

        def tree(folder: Path) -> list[str]:
            return [signed(path) for path in sorted(folder.rglob("*.json"))] if folder.is_dir() else []

        chapter = str(chapter)
        parts = [signed(project.book_dir / f"{chapter}.json"), signed(project.chapter_path(chapter))]
        for kind in ("selections", "invalidated", "comments", "verseEdits"):
            parts += tree(project.check_dir / kind / project.book_id / chapter)
        for state in ("completed", "invalid"):
            parts += tree(project.tc_dir / "tools" / "wordAlignment" / state / chapter)
        if "book" not in memo:
            project_id = project.workbench_identity.project_id
            memo["book"] = [
                *tree(project.index_dir / "translationNotes" / project.book_id),
                *tree(project.index_dir / "translationWords" / project.book_id),
                *(f"{table}={project.workbench.max_seq(project_id=project_id, table=table)}"
                  for table in ("alignment_cross_verse_links", "alignment_null_decisions", "alignment_verdicts")),
            ]
        parts += memo["book"]
        if "usfm" in groups:
            if "usfm" not in memo:
                usfm = project.usfm_path()
                memo["usfm"] = [signed(usfm)] if usfm is not None else []
            parts += memo["usfm"]
        if "names" in groups:
            if "texts" not in memo:
                memo["texts"] = [signed(project.book_dir / f"{other}.json") for other in project.chapters()]
            parts += memo["texts"]
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()

    def load_chapter_findings(self, chapter: str) -> dict[str, Any]:
        """check.loadChapterFindings (#272): the chapter's stored findings,
        with today's decisions applied, when the snapshot still describes the
        chapter; `current: false` otherwise, and the caller runs the job.
        `checkGroups` says which checks the findings cover."""
        self._require_project()
        project = self.project
        chapter = str(chapter)
        payload = project.load_check_findings_payload(chapter)
        groups = frozenset(payload.get("checkGroups") or [])
        fingerprint = payload.get("inputsFingerprint")
        stored = payload.get("verses")
        if not fingerprint or not isinstance(stored, dict) or \
                fingerprint != self._chapter_inputs_fingerprint(project, chapter, groups):
            return {"chapter": chapter, "current": False, "checkGroups": [], "verses": {}}
        verses: dict[str, list[dict[str, Any]]] = {}
        for verse in project.verses(chapter):
            verse = str(verse)
            decisions = project.qa_decisions_for_verse(chapter, verse)
            findings = []
            for item in stored.get(verse) or []:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                finding = QaFinding.from_dict(item)
                record = decisions.get(finding.id)
                if record:
                    try:
                        finding.status = FindingStatus(record.get("decision", "open"))
                    except ValueError:
                        pass
                    finding.human_comment = record.get("note") or None
                findings.append(finding.to_dict())
            verses[verse] = findings
        return {"chapter": chapter, "current": True, "checkGroups": sorted(groups), "verses": verses}

    def _on_check_job_complete(self, project: TranslationCoreProject, job: Any) -> None:
        """Rebuilds the progress rollup's entries for exactly the chapters
        this job covered — chapters it didn't touch are left alone. Only a
        succeeded job (no failed verses) updates anything; a failed/cancelled
        job must not claim a chapter is AI-checked when it isn't. Best-effort,
        same reasoning as _apply_decision_to_progress: never let this surface
        as a check-job failure to the UI. Runs while the job is "finalizing";
        `job.outcome` is how it ended (#235)."""
        if (getattr(job, "outcome", None) or job.state) != "succeeded":
            return
        try:
            ran_language_qa = LANGUAGE_QA_CHECK in job.spec.checks
            # #251: a job runs some checks. Each verse keeps its stored findings
            # of the others (with their status now) and of a skipped Language QA
            # stage; only what ran is replaced.
            ran = groups_ran(job.spec.checks)
            partial = not ran.issuperset(FINDING_GROUPS) or not ran_language_qa
            prior_rollup = project.load_progress_rollup().get("chapters", {}) if partial else {}
            # #272: a chapter's stored snapshot, and whether it still describes
            # the chapter as it is now. Only a current one's findings carry.
            prior_snapshots: dict[str, dict[str, Any]] = {}
            fingerprint_memo: dict[str, list[str]] = {}

            def prior(chapter: str) -> dict[str, Any]:
                if chapter not in prior_snapshots:
                    payload = project.load_check_findings_payload(chapter)
                    groups = frozenset(payload.get("checkGroups") or [])
                    current = bool(payload.get("inputsFingerprint")) and payload.get("inputsFingerprint") == \
                        self._chapter_inputs_fingerprint(project, chapter, groups, fingerprint_memo)
                    prior_snapshots[chapter] = {
                        "verses": payload.get("verses") if current and isinstance(payload.get("verses"), dict) else {},
                        "groups": groups if current else frozenset(), "current": current,
                    }
                return prior_snapshots[chapter]

            def carried(chapter: str, verse: str) -> tuple[list[dict[str, Any]], dict[str, str], Optional[list[str]]]:
                """The verse's stored findings of checks this job did not run,
                its stored Language QA statuses, and its Language QA ids, from a
                snapshot that is still current (#272); none from a stale one."""
                if not partial or not prior(chapter)["current"]:
                    return [], {}, None
                verse_entry = (prior_rollup.get(chapter) or {}).get("verses", {}).get(verse) or {}
                statuses = verse_entry.get("findings") or {}
                kept = []
                for finding in prior(chapter)["verses"].get(verse, []):
                    if not finding.get("id") or finding_dict_check(finding) in ran:
                        continue
                    finding = dict(finding)
                    if statuses.get(str(finding["id"])):
                        finding["status"] = statuses[str(finding["id"])]
                    kept.append(finding)
                if ran_language_qa:
                    return kept, {}, None
                lqa_ids = verse_entry.get("languageQaFindingIds")
                lqa_ids = [str(i) for i in lqa_ids] if isinstance(lqa_ids, list) else None
                lqa_statuses = {i: str(statuses[i]) for i in lqa_ids or [] if i in statuses}
                return kept, lqa_statuses, lqa_ids

            by_chapter: dict[str, dict[str, dict[str, str]]] = {}
            # Language QA ids per verse kept from the last run that had the stage.
            kept_lqa_ids: dict[str, dict[str, list[str]]] = {}
            # The same findings twice over: id -> status for the rollup the
            # dashboard reads, and the findings themselves for the project QA
            # report (qa_report.py), which has nothing else to read them from.
            snapshot_by_chapter: dict[str, dict[str, list[dict[str, Any]]]] = {}
            # The Language QA stage's findings, open and decided, for the
            # reports (qa_report, reporting, the exception queue).
            language_qa_by_chapter: dict[str, dict[str, list[dict[str, Any]]]] = {}
            for result in job.results.values():
                chapter = result.get("chapter")
                verse = result.get("verse")
                if chapter is None or verse is None or chapter not in job.spec.chapters:
                    continue
                findings = [
                    f for f in (result.get("findings") or []) if isinstance(f, dict) and f.get("id")
                ]
                kept, kept_lqa_statuses, lqa_ids = carried(str(chapter), str(verse))
                if kept:
                    fresh = {str(f["id"]) for f in findings}
                    findings = [*(f for f in kept if str(f["id"]) not in fresh), *findings]
                if lqa_ids is not None:
                    kept_lqa_ids.setdefault(str(chapter), {})[str(verse)] = lqa_ids
                statuses = {
                    str(f["id"]): str(f.get("status", FindingStatus.OPEN.value)) for f in findings
                }
                statuses.update(kept_lqa_statuses)
                # Language QA (Phase 4.1): an open finding counts as open; one a
                # decision hides counts with that decision, so ignoring it moves
                # the verse's open count down like any other decision.
                language_qa = result.get("languageQa") or {}
                for finding in language_qa.get("findings") or []:
                    if isinstance(finding, dict) and finding.get("id"):
                        statuses[str(finding["id"])] = FindingStatus.OPEN.value
                for finding_id, decision in (language_qa.get("decided") or {}).items():
                    statuses[str(finding_id)] = str(decision)
                by_chapter.setdefault(str(chapter), {})[str(verse)] = statuses
                snapshot_by_chapter.setdefault(str(chapter), {})[str(verse)] = findings
                if LANGUAGE_QA_CHECK in job.spec.checks:
                    language_qa_by_chapter.setdefault(str(chapter), {})[str(verse)] = [
                        *(language_qa.get("findings") or []), *(language_qa.get("hidden") or [])]

            now = project.timestamp_iso()
            project.replace_progress_chapters({
                chapter: {
                    "verseCount": len(project.verses(chapter)),
                    "aiChecked": True,
                    "aiCheckedAt": now,
                    # #239: the chapter's aligned verses now, and each verse's
                    # Language QA finding ids when that stage ran (an empty
                    # list is a verse the stage found clean; no key means the
                    # stage did not run, so nothing is claimed).
                    "alignedVerseCount": self._aligned_verse_count(project, chapter),
                    "verses": {
                        v: {
                            "findings": f,
                            **({"languageQaFindingIds": [
                                str(item["id"]) for item in language_qa_by_chapter.get(chapter, {}).get(v, [])
                                if isinstance(item, dict) and item.get("id")
                            ]} if ran_language_qa else (
                                {"languageQaFindingIds": kept_lqa_ids[chapter][v]}
                                if v in kept_lqa_ids.get(chapter, {}) else {})),
                        }
                        for v, f in verses_map.items()
                    },
                }
                for chapter, verses_map in by_chapter.items()
            })
            rollup = project.load_progress_rollup()
            self._recompute_progress_totals(project, rollup)
            project.save_progress_totals(rollup["totals"])
            # Written after the rollup so a crash between the two leaves the
            # rollup -- what the dashboard reads -- intact.
            for chapter, verses_map in snapshot_by_chapter.items():
                # #272: the checks the snapshot now covers (this job's, plus a
                # current snapshot's others), and what they were computed from.
                covered = ran | (prior(chapter)["groups"] if partial else frozenset())
                project.save_check_findings_snapshot(
                    chapter, verses_map,
                    language_qa=language_qa_by_chapter.get(chapter, {}) if LANGUAGE_QA_CHECK in job.spec.checks else None,
                    check_groups=sorted(covered),
                    inputs_fingerprint=self._chapter_inputs_fingerprint(project, chapter, covered, fingerprint_memo))
        except Exception:
            pass

    def check_job_status(self, job_id: str = "", since: Optional[int] = None) -> dict[str, Any]:
        """checks.status. `since`: only the verses finished after that many
        (the previous snapshot's `resultsCursor`); omitted, every verse (#229)."""
        snapshot = self._check_jobs.status(job_id, since)
        if LANGUAGE_QA_CHECK in snapshot.get("checks", []):
            # The main progress bar's view of the Language QA stage; the panel
            # keeps languageQa.status for its book-level lists.
            summary = self._language_qa.status(limit=0)
            snapshot["languageQa"] = {
                "state": summary.get("state"),
                "completedChapters": summary.get("completedChapters", 0),
                "totalChapters": summary.get("totalChapters", 0),
                "findings": summary.get("totalFindings", 0),
                "limitations": list(summary.get("limitations") or [])[:20],
            }
        return snapshot

    def cancel_check_job(self, job_id: str = "") -> dict[str, Any]:
        return self._check_jobs.cancel(job_id)

    def retry_check_job(self, job_id: str) -> dict[str, Any]:
        self._require_project()
        spec = self._check_jobs.spec_for_retry(job_id)
        if str(self.project.path) != spec.project_path:
            raise CheckJobConflict("The project changed; start a new check job instead.")
        return self._start_check_job_from_spec(spec, self.project)

    def decide_verse(self, chapter: str, verse: str, finding_id: str,
                      status: str, comment: str = "",
                      issue: dict[str, Any] | None = None) -> dict[str, Any]:
        """Records a human decision (accept/reject/ignore/needs_discussion)
        on a specific finding. Uses tc_ai_bridge's existing QA-decision
        store (companion_dir()/qaDecisions/...) rather than reinventing
        persistence — this already exists, is atomic, and is audited.

        `issue` is what the caller knows about the finding, stored as the
        decision's payload. A Language QA finding (`issue.source ==
        "languageQa"`) counts in the review-progress rollup once a check job
        has put it there (the Language QA stage, Phase 4.1), exactly like a
        Greek Room finding. Until then its decision is recorded and audited
        but not counted: a decision alone must not add a finding row, or a
        verse whose Language QA findings were never checked could look
        reviewed. The origin comes only from `issue`, never from the finding
        id."""
        self._require_project()
        # A caller that names no source gets "unspecified": that records that
        # nobody said, and it is what lets Language QA tell a new non-Language-QA
        # decision from a legacy row with no source key at all
        # (language_qa_jobs._may_concern_language_qa).
        issue = {"source": UNSPECIFIED_DECISION_SOURCE, **(issue or {})}
        path = self.project.record_qa_decision(
            chapter, verse, issue_key=finding_id, decision=status, note=comment, issue=issue,
        )
        if issue["source"] != LANGUAGE_QA_SOURCE or self._rollup_has_finding(chapter, verse, finding_id):
            self._apply_decision_to_progress(self.project, chapter, verse, finding_id, status)
        # Language QA reads this same decision store back inside its own scan
        # loop (language_qa_jobs.py) to suppress a decided terminology
        # finding, but nothing else about recording a decision touches its
        # in-memory summary -- unlike an edit, there is no text change for it
        # to notice on its own. Without this, an "ignored" decision on a
        # Language QA finding would never actually take visible effect until
        # some unrelated trigger (an edit elsewhere, a reopen) happened to
        # force a rescan. Cheap and safe to call unconditionally, same as
        # edit_verse already does below -- invalidate() is a no-op if
        # Language QA isn't bound to a project, and debounces if several
        # decisions land in a burst.
        learned = self._learn_house_style(chapter, verse, finding_id, status, issue)
        self._language_qa.invalidate(chapter)
        result = {"chapter": chapter, "verse": verse, "findingId": finding_id,
                  "status": status, "recordedAt": str(path)}
        if learned is not None:
            result["houseStyle"] = {"learned": learned}
        return result

    # -- house style (layered-rules 6.2-6.4) ---------------------------------

    def _learn_house_style(self, chapter: str, verse: str, finding_id: str, status: str,
                           issue: dict[str, Any]) -> Optional[dict[str, Any]]:
        """The learner's one incremental step (HouseStyleLearner.observe):
        only the (rule, word) pair this decision touched is recomputed. A
        pair that reaches the threshold becomes a learned word-in-book entry
        at once, reported back so the UI can offer Undo. Best-effort: a
        learning failure never fails the decision itself."""
        if issue.get("source") != LANGUAGE_QA_SOURCE:
            return None
        try:
            row = {"chapter": str(chapter), "verse": str(verse), "issueKey": finding_id, "decision": status,
                   "issue": issue, "modifiedTimestamp": datetime.now(timezone.utc).isoformat()}
            entry = self._housestyle_learner.observe(
                str(self.project.path), self.project.project_qa_decisions, row, self.project.housestyle_entries())
            if entry is None:
                return None
            return self.project.record_housestyle_entry(
                entry, username=self.settings.reviewer_name or "Bridge Reviewer")
        except Exception:
            return None

    def language_qa_checker_settings(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        """languageQa.checkerSettings.get | .set: the indic-qa checker's own
        settings (the web app's Settings dialog), per collection
        (language_qa_checker_settings.py, DECISIONS 2026-10-08). A save is
        written into every materialized book's overrides file, then the open
        book is rebound so a pass runs with them."""
        self._require_project()
        name = project_pack_name(self.project, self._language_qa)
        pack, _notes = project_rule_pack(self.project.path, name) if name else (None, [])
        if pack is None or indic_qa_adapter.indic_config(pack.meta) is None:
            return {"pack": None, "available": False, "reason": "This project's language has no indic-qa checker."}
        books = sorted({self.project.book_id, *(book for book, _path in self.project.collection_sibling_paths())})
        if action == "set":
            patch = {key: params[key] for key in params if key != "projectPath"}
            try:
                checker_settings_rpc.save(pack, patch, [Path(self.project.path), *(
                    path for _book, path in self.project.collection_sibling_paths())])
            except checker_settings_rpc.CheckerSettingsError as exc:
                raise ProjectError(str(exc)) from exc
            # #277: the same document as a project_state row, so it syncs.
            for project in self._collection_book_projects():
                self._mirror_language_qa_overrides(project)
            self._bind_language_qa(self.project)
            pack, _notes = project_rule_pack(self.project.path, name)
        counts = self._language_qa.rule_counts()
        try:
            _rules, delegate_quotations = quotation_rules.load_policy(self.project.path)
        except (OSError, ValueError):
            delegate_quotations = True  # matches the scan's invalid-policy handling
        return checker_settings_rpc.describe(pack, counts=counts, books=books,
                                             delegate_quotations=delegate_quotations)

    def _collection_book_projects(self) -> list[TranslationCoreProject]:
        """The open book and every materialized sibling (a lazy one has no
        workbench yet). A project-scope house-style entry is written to each."""
        self._require_project()
        projects = [self.project]
        for entry in collection_projects(str(self.project.path)):
            path = Path(str(entry.get("path") or ""))
            if entry.get("lazy") or not path.is_dir() or path.resolve() == Path(self.project.path).resolve():
                continue
            try:
                projects.append(TranslationCoreProject(path, workspace=self.workspace))
            except Exception:
                continue
        return projects

    def housestyle_list(self) -> dict[str, Any]:
        self._require_project()
        books = []
        for project in self._collection_book_projects():
            try:
                books.append((project.book_id, project.housestyle_entries(), project.project_qa_decisions()))
            except Exception:
                continue
        own = self.project.housestyle_entries()
        own_keys = {entry.get("key") for entry in own}
        pack = project_pack_name(self.project, self._language_qa)
        return {"entries": own, "proposals": project_proposals(books),
                # The project pack's bundled seed, read-only; an own entry with its key replaces it.
                "seed": [entry for entry in (bundled_seed(pack) if pack else []) if entry["key"] not in own_keys],
                "thresholds": {"learnIgnores": LEARN_IGNORES, "proposeProjectBooks": PROPOSE_PROJECT_BOOKS,
                               "proposeRuleDecisions": PROPOSE_RULE_DECISIONS,
                               "proposeRuleIgnoreRate": PROPOSE_RULE_IGNORE_RATE, "preferUses": PREFER_USES}}

    def housestyle_name_suggestions(self) -> dict[str, Any]:
        """Candidates for the approved proper-noun list: the names check's
        cached majority spellings (it is not run here), minus those approved."""
        self._require_project()
        approved = frozenset(e.get("word") for e in self.project.housestyle_entries()
                             if e.get("list") == "properNouns" and e.get("state") == "active")
        cached = (self.project.load_check_cache().get("names") or {}).get("findings") or []
        return {"suggestions": name_suggestions(cached, approved), "checked": bool(cached)}

    def housestyle_record(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Record an entry: explicit (a scoped Ignore), curated (Settings), or
        an accepted/dismissed proposal. A project scope is written to every
        materialized book of the collection."""
        self._require_project()
        username = self.settings.reviewer_name or "Bridge Reviewer"
        targets = (self._collection_book_projects() if str(entry.get("scope", "")).endswith("project")
                   else [self.project])
        recorded = [project.record_housestyle_entry(entry, username=username) for project in targets]
        self._language_qa.invalidate_all()
        return {"entry": recorded[0], "books": [p.book_id for p in targets], **self.housestyle_list()}

    def housestyle_set_state(self, key: str, state: str) -> dict[str, Any]:
        """Remove, Undo, or confirm (an imported entry): a new state on the
        same row, never a delete."""
        self._require_project()
        current = next((e for e in self.project.housestyle_entries() if e.get("key") == key), None)
        if current is None:
            raise ProjectError(f"No house-style entry {key!r}.")
        entry = {**current, "state": state}
        if state == "active":
            entry["imported"] = False  # a local decision confirms an imported entry
        return self.housestyle_record(entry)

    def housestyle_export(self, output_path: str) -> dict[str, Any]:
        self._require_project()
        entries = [e for e in self.project.housestyle_entries() if e.get("state") == "active"]
        Path(output_path).write_text(json.dumps({"schemaVersion": 1, "bookId": self.project.book_id,
                                                 "entries": entries}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
        return {"written": True, "path": output_path, "count": len(entries)}

    def housestyle_import(self, input_path: str) -> dict[str, Any]:
        """Carry a book's learned style into this one. Imported entries keep
        their provenance and evidence, and show as imported until confirmed."""
        self._require_project()
        try:
            data = json.loads(Path(input_path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise ProjectError(f"Cannot read house style from {input_path}: {exc}") from exc
        count = 0
        username = self.settings.reviewer_name or "Bridge Reviewer"
        existing = {e.get("key") for e in self.project.housestyle_entries()}
        for entry in data.get("entries") or []:
            if not isinstance(entry, dict) or entry.get("key") in existing:
                continue
            self.project.record_housestyle_entry({**entry, "imported": True, "state": "active"}, username=username)
            count += 1
        self._language_qa.invalidate_all()
        return {"imported": count, **self.housestyle_list()}

    def _rollup_has_finding(self, chapter: str, verse: str, finding_id: str) -> bool:
        try:
            return self.project.progress_finding_status(chapter, verse, finding_id) is not None
        except Exception:
            return False

    def _apply_decision_to_progress(
        self, project: TranslationCoreProject, chapter: str, verse: str,
        finding_id: str, status: str,
    ) -> None:
        """Incrementally updates the book's progress rollup for one decision
        — one finding row and the totals row, never a rescan of the decision
        store. Best-effort: a rollup bookkeeping failure must never surface as
        a decide_verse failure, since the actual decision is already safely
        recorded via record_qa_decision above."""
        try:
            chapter_key = str(chapter)
            project.record_progress_decision(
                chapter_key, verse, finding_id, status,
                verse_count=len(project.verses(chapter_key)) if chapter_key in project.chapters() else 0,
            )
            rollup = project.load_progress_rollup()
            self._recompute_progress_totals(project, rollup)
            project.save_progress_totals(rollup["totals"])
        except Exception:
            pass

    @staticmethod
    def _recompute_progress_totals(project: TranslationCoreProject, rollup: dict[str, Any]) -> None:
        chapters_dict = rollup.get("chapters", {})
        all_chapters = project.chapters()
        checked_chapter_count = 0
        checked_verse_count = 0
        reviewed_verse_count = 0
        finding_count = 0
        approved_finding_count = 0
        for chapter_entry in chapters_dict.values():
            if chapter_entry.get("aiChecked"):
                checked_chapter_count += 1
                checked_verse_count += int(chapter_entry.get("verseCount") or 0)
            for verse_entry in chapter_entry.get("verses", {}).values():
                findings = verse_entry.get("findings", {})
                finding_count += len(findings)
                verse_reviewed = bool(findings)
                for status in findings.values():
                    if status == FindingStatus.OPEN.value:
                        verse_reviewed = False
                    else:
                        approved_finding_count += 1
                if verse_reviewed:
                    reviewed_verse_count += 1
        # #239: two more dimensions, both from the chapter rows alone so a
        # decision's recompute stays a dict walk. Aligned: the count each
        # alignment writer and check job left on its chapter; a chapter no
        # writer has touched contributes nothing and is not "known". Language
        # QA: a verse the stage scanned with no finding still OPEN.
        aligned_verse_count = 0
        aligned_known_verse_count = 0
        lqa_checked_verse_count = 0
        lqa_clean_verse_count = 0
        for chapter_entry in chapters_dict.values():
            aligned = chapter_entry.get("alignedVerseCount")
            if isinstance(aligned, (int, float)):
                aligned_verse_count += int(aligned)
                aligned_known_verse_count += int(chapter_entry.get("verseCount") or 0)
            for verse_entry in chapter_entry.get("verses", {}).values():
                ids = verse_entry.get("languageQaFindingIds")
                if not isinstance(ids, list):
                    continue
                lqa_checked_verse_count += 1
                statuses = verse_entry.get("findings", {})
                if not any(statuses.get(str(i)) == FindingStatus.OPEN.value for i in ids):
                    lqa_clean_verse_count += 1
        rollup["totals"] = {
            "chapterCount": len(all_chapters),
            "checkedChapterCount": checked_chapter_count,
            "verseCount": sum(len(project.verses(ch)) for ch in all_chapters),
            "checkedVerseCount": checked_verse_count,
            "reviewedVerseCount": reviewed_verse_count,
            "findingCount": finding_count,
            "approvedFindingCount": approved_finding_count,
            "alignedVerseCount": aligned_verse_count,
            "alignedKnownVerseCount": aligned_known_verse_count,
            "languageQaCheckedVerseCount": lqa_checked_verse_count,
            "languageQaCleanVerseCount": lqa_clean_verse_count,
        }

    def _aligned_verse_count(self, project: TranslationCoreProject, chapter: str) -> int:
        """#239: how many verses of `chapter` the ✓ would show for: tC-complete,
        or complete through cross-verse links and null decisions (#228)."""
        chapter_key = str(chapter)
        return sum(
            1 for verse in project.verses(chapter_key)
            if str(verse) != "front"
            and self._alignment_verse_status(project, chapter_key, str(verse)) in {"complete", "complete_cross_verse"}
        )

    def _refresh_progress_alignment(
        self, chapter: str, *, chapter_counts: dict[str, int] | None = None,
    ) -> None:
        """#239: an alignment writer (a tC save, auto-align, undo, a cross-verse
        link or null decision, an edit that invalidates) changed what the
        chapter's ✓ count would be. Recount that one chapter, write it to its
        progress row and the totals, which also refreshes the workspace cache
        the dashboard reads. Best-effort, as the decision path is: the
        alignment itself is already written.

        `chapter_counts`, when the caller already holds the chapter's
        `alignment_status(...)["counts"]` for the current state, spares the
        recount: the ✓ count is its complete + complete_cross_verse (#412)."""
        project = self.project
        if project is None:
            return
        try:
            with project.chapter_snapshot():  # #412: one verification per chapter file
                chapter_key = str(chapter)
                if chapter_key not in project.chapters():
                    return
                aligned = (
                    chapter_counts["complete"] + chapter_counts["complete_cross_verse"]
                    if chapter_counts is not None
                    else self._aligned_verse_count(project, chapter_key)
                )
                project.update_progress_chapter_alignment(
                    chapter_key, aligned, verse_count=len(project.verses(chapter_key)),
                )
                rollup = project.load_progress_rollup()
                self._recompute_progress_totals(project, rollup)
                project.save_progress_totals(rollup["totals"])
        except Exception:  # noqa: BLE001 -- bookkeeping never fails the write
            pass

    def _refresh_progress_language_qa(self, project_path: str, by_verse: dict[str, dict[str, Any]]) -> None:
        """#280: a background Language QA pass (after an edit, a decision, a
        scoped Use or an undo) changed which verses are clean, and the
        dashboard's clean count must not wait for the next check job. For each
        verse the rollup already holds Language QA ids for (a check job ran the
        stage there; no key claims nothing), the pass's open and decided
        findings replace them, built as the check job builds them. Only
        changed verses are written, then the totals, which refreshes the
        workspace cache. Runs on the Language QA worker after the pass, so no
        extra pass. Best-effort: bookkeeping never fails the pass."""
        project = self.project
        if project is None or str(project.path) != str(project_path):
            return
        try:
            rollup = project.load_progress_rollup()
            changed: dict[str, dict[str, tuple[list[str], dict[str, str]]]] = {}
            for chapter, chapter_entry in rollup.get("chapters", {}).items():
                for verse, verse_entry in chapter_entry.get("verses", {}).items():
                    old_ids = verse_entry.get("languageQaFindingIds")
                    if not isinstance(old_ids, list):
                        continue
                    slot = by_verse.get(f"{chapter}:{verse}") or {}
                    shown = [f for f in slot.get("findings") or () if isinstance(f, dict) and f.get("id")]
                    hidden = [f for f in slot.get("hidden") or () if isinstance(f, dict) and f.get("id")]
                    ids = [str(f["id"]) for f in (*shown, *hidden)]
                    statuses = {str(f["id"]): FindingStatus.OPEN.value for f in shown}
                    statuses.update({str(i): str(d) for i, d in (slot.get("decided") or {}).items()})
                    current = verse_entry.get("findings") or {}
                    if set(ids) == set(old_ids) and all(current.get(i) == s for i, s in statuses.items())                             and not any(i in current for i in old_ids if i not in statuses):
                        continue
                    changed.setdefault(str(chapter), {})[str(verse)] = (ids, statuses)
            if not changed:
                return
            for chapter, verses in changed.items():
                project.update_progress_language_qa(chapter, verses)
            rollup = project.load_progress_rollup()
            self._recompute_progress_totals(project, rollup)
            project.save_progress_totals(rollup["totals"])
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                project.release_thread_db_handles()
            except Exception:  # noqa: BLE001
                pass

    def edit_verse(self, chapter: str, verse: str, new_text: str, **strict_options: Any) -> dict[str, Any]:
        """Human-authorized scripture edit.

        tc_project.TranslationCoreProject.apply_scripture_edit() already
        implements the real, tC-compatible write: updates the target chapter
        JSON, reconciles alignment (keeps bottomWords tokens that still
        exist in the new text by word/occurrence signature, moves the rest
        to wordBank), marks word alignment invalid (surfaced by local_checks'
        existing WA_INVALID check), flags touched tN/tW index entries
        verseEdits=True, and runs it all through its own TransactionJournal
        transaction with rollback on failure — undoable and crash-safe.
        Nothing here reinvents that; it only calls it.

        Also invalidates the in-memory whole-book consistency cache (see
        _consistency_findings_for_book's own docstring) for THIS book only
        — cheap, in-memory corpus-stats arithmetic, same cost as the
        existing invalidation every alignment mutation already does in
        _finish_alignment_mutation.

        Deliberately does NOT touch the USFM/names caches, even though a
        finding whose text this edit just fixed (e.g. a
        names.spelling_similarity correction) will keep reappearing until
        the project is reopened. Tried clearing them here too and reverted
        it the same session: saveVerseEdit's post-save runVerseChecks
        (then ["local", "greekroom"]) calls straight into
        _usfm_findings_for_book/_names_findings_for_book on every edit
        (see run_verse_checks), and those functions' own docstrings say
        why they're never invalidated by verse.edit — a real rescan means
        the isolated USFM checker subprocess (a 120-second hard timeout on
        its own) and a full whole-book names/vocabulary scan. Popping the
        cache here made that recheck pay for both, synchronously, inside
        the single-threaded stdio dispatcher and while holding
        _checker_lock — so a save could block the sidecar long enough that
        an unrelated project.report queued behind it timed out client-side
        (same failure mode as issue #24, just via a different call path).
        Accepted as a known limitation, same tradeoff as the two functions
        it depends on."""
        self._require_project()
        result = self.project.apply_scripture_edit(
            chapter, verse, new_text,
            username=self.settings.reviewer_name or "Bridge Reviewer",
            **strict_options,
        )
        saved = str(result.get("newText", new_text))
        learned = self._learn_from_edit(chapter, verse, str(result.get("oldText") or ""), saved)
        # #239: the edit may have invalidated the verse's alignment.
        self._refresh_progress_alignment(chapter)
        self._language_qa.invalidate(chapter)
        self._consistency_findings_by_book.pop(str(self.project.path), None)
        resolutions = self.project.list_issue_resolutions(chapter, verse)
        display = verse_display(saved)
        return {
            "committed": True, "chapter": chapter, "verse": verse,
            "issueResolutionsNeedingRecheck": sum(
                1 for item in resolutions
                if str((item.get("recheck") or {}).get("status") or "") == "stale"
            ),
            # The saved text's display payload, so the reader refreshes from
            # the response instead of parsing the new string itself (#91).
            "display": display,
            # Marker problems in the saved text (a raw USFM edit can unbalance
            # them). Never blocking: the save already happened, and Language QA
            # will not scan such a verse until it is fixed.
            "warnings": list(display.get("warnings") or []),
            **({"learned": learned} if learned else {}),
            **result,
        }

    def _learn_from_edit(self, chapter: str, verse: str, old_text: str, new_text: str) -> dict[str, Any] | None:
        """A learned fix from a saved edit that replaced exactly one word
        (language_qa_learned.learned_pair). Typing a learned replacement back to
        the original word retracts that fix instead of learning the reverse.
        Shared across the collection (DECISIONS 2026-10-07): the reverse is
        looked for in every book's fixes, and a retraction counts against the
        collection's total. Never fails the edit, which is already saved."""
        if not self.settings.language_qa_learned_fixes or not old_text:
            return None
        pair = learned_pair(old_text, new_text)
        if pair is None:
            return None
        old, new = pair
        ref = f"{self.project.book_id.upper()} {chapter}:{verse}"
        try:
            reverse = self._collection_learned_fix(new, old)
            if reverse and reverse.get("enabled") and int(reverse.get("count") or 0) > 0:
                self.project.retract_learned_fix(new, old, ref=ref, floor=reverse["own"] - reverse["count"],
                                                 reviewer=self.settings.reviewer_name or "Bridge Reviewer")
                return {"old": new, "new": old, "action": "retracted"}
            fix = self.project.record_learned_fix(old, new, ref=ref, source="edit",
                                                  reviewer=self.settings.reviewer_name or "Bridge Reviewer")
        except Exception as exc:  # the edit is saved; a learning failure is only reported
            return {"old": old, "new": new, "action": "failed", "error": str(exc)}
        return {"old": old, "new": new, "action": "learned", "count": fix["count"], "enabled": fix["enabled"]}

    def _collection_learned_fix(self, old: str, new: str) -> dict[str, Any] | None:
        key = (unicodedata.normalize("NFC", old), unicodedata.normalize("NFC", new))
        return next((f for f in self.project.collection_learned_fixes() if (f["old"], f["new"]) == key), None)

    def language_qa_learned(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        """languageQa.learned.list | .forget | .restore, over the collection's
        fixes (shared, DECISIONS 2026-10-07). Forget and restore re-write the
        row (never delete it) in this book and in every materialized sibling
        that has the fix, so every book agrees; then a pass runs."""
        self._require_project()
        if action == "list":
            return {"fixes": self.project.collection_learned_fixes(),
                    "enabled": self.settings.language_qa_learned_fixes}
        old, new = params.get("old"), params.get("new")
        if not isinstance(old, str) or not isinstance(new, str) or not old or not new:
            raise ProjectError("old and new must be non-empty strings")
        if self._collection_learned_fix(old, new) is None:
            raise ProjectError(f"no learned fix {old} -> {new}")
        enabled = action == "restore"
        key = (unicodedata.normalize("NFC", old), unicodedata.normalize("NFC", new))
        self.project.set_learned_fix_enabled(old, new, enabled, create=True)
        failed: list[str] = []
        for book, path in self.project.collection_sibling_paths():
            if not any((row.get("old"), row.get("new")) == key for row in peek_learned_fixes(path)):
                continue
            try:
                TranslationCoreProject(path, workspace=self.workspace).set_learned_fix_enabled(old, new, enabled)
            except Exception as exc:  # reported: the other books are already written
                failed.append(f"{book.upper()}: {exc}")
        self._language_qa.invalidate_all()
        return {"fix": self._collection_learned_fix(old, new), "failedBooks": failed}

    # -- project words and book words (indic-qa's "Add to dictionary") --------
    #
    # A project word is a house-style list entry (list "projectWords"): it
    # silences spelling-type findings on that word and is never written into a
    # dictionary file (NOTICE contract 2). Book words come from the last pass.

    WORDS_MAX = 500

    def language_qa_words(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        """languageQa.words.add | .list."""
        self._require_project()
        if action == "list":
            entries = [e for e in self.project.housestyle_entries()
                       if e.get("list") == "projectWords" and e.get("state", "active") == "active"]
            return {"added": entries}
        words, scope = params.get("words"), params.get("scope", "book")
        if (not isinstance(words, list) or not words or len(words) > self.WORDS_MAX
                or not all(isinstance(w, str) and w.strip() and not any(c.isspace() for c in w.strip()) for w in words)):
            raise ProjectError(f"words must be a list of 1 to {self.WORDS_MAX} single words")
        if scope not in {"book", "project"}:
            raise ProjectError("scope must be book or project")
        entries = []
        for word in dict.fromkeys(unicodedata.normalize("NFC", w.strip()) for w in words):
            result = self.housestyle_record({"scope": f"word-in-{scope}", "list": "projectWords", "word": word,
                                             "provenance": "explicit"})
            entries.append(result.get("entry"))
        return {"entries": entries, "count": len(entries)}

    def language_qa_book_words(self, params: dict[str, Any]) -> dict[str, Any]:
        min_count, limit = params.get("minCount", 1), params.get("limit", 500)
        if not isinstance(min_count, int) or min_count < 1 or not isinstance(limit, int) or not 1 <= limit <= 5000:
            raise ProjectError("minCount must be a positive integer and limit 1-5000")
        return self._language_qa.book_words(min_count=min_count, limit=limit)

    OCCURRENCE_VERSE_CAP = 5000

    def language_qa_occurrences(self, params: dict[str, Any]) -> dict[str, Any]:
        """Every place a word occurs in this book's verse text (source "irv"),
        with raw offsets and a snippet of the text a reader sees. Same tokenizer
        as Language QA, so "a word" means what it means everywhere else.
        `match: "text"` is the word menu's "Search in this book": any run of
        the visible text equal to `word` (a phrase, part of a word), not only a
        whole word."""
        self._require_project()
        word, source, limit = params.get("word"), params.get("source", "irv"), params.get("limit", 50)
        match = params.get("match", "word")
        if not isinstance(word, str) or not word.strip():
            raise ProjectError("word must be a non-empty string")
        if not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ProjectError("limit must be an integer from 1 to 1000")
        if match not in {"word", "text"}:
            raise ProjectError("match must be word or text")
        if source == "ov" and match == "word":
            return self._reference_occurrences(word, limit)
        if source != "irv":
            raise ProjectError("source must be irv (or ov, for a word)")
        wanted = unicodedata.normalize("NFC", word.strip())
        hits, total, scanned = [], 0, 0
        for chapter in self.project.chapters():
            for verse, raw in (self.project.target_chapter(chapter) or {}).items():
                if not isinstance(raw, str) or verse == "front":
                    continue
                scanned += 1
                if scanned > self.OCCURRENCE_VERSE_CAP:
                    break
                lifted, _ = language_qa_lift(raw)
                if lifted is None:
                    continue
                if match == "text":
                    found, at = [], lifted.visible.find(wanted)
                    while at >= 0:
                        found.append((wanted, at, at + len(wanted)))
                        at = lifted.visible.find(wanted, at + len(wanted))
                else:
                    found = language_qa_word_occurrences(lifted.visible)
                for token, start, end in found:
                    if token != wanted:
                        continue
                    total += 1
                    span = lifted.raw_span(start, end)
                    if len(hits) < limit and span is not None:
                        before = lifted.visible[max(0, start - 40):start]
                        hits.append({"book": self.project.book_id, "chapter": str(chapter), "verse": str(verse),
                                     "start": span[0], "end": span[1],
                                     "snippet": before + lifted.visible[start:end + 40],
                                     "snippetStart": len(before), "snippetEnd": len(before) + end - start})
        return {"word": wanted, "source": "irv", "match": match, "ready": True, "total": total,
                "truncated": total > len(hits), "hits": hits}

    def _reference_occurrences(self, word: str, limit: int) -> dict[str, Any]:
        """The reference text's occurrences of a word (OV occurrences)."""
        holder = self._reference_holder()
        if holder is None:
            raise ProjectError("No reference Bible is chosen for this project (Reference panel > Browse).")
        text, error = holder.state()
        if error:
            raise ProjectError(f"The reference text could not be read: {error}")
        if text is None:
            return {"word": word, "source": "ov", "ready": False, "total": 0, "truncated": False, "hits": []}
        hits, total = text.find(word, limit)
        return {"word": unicodedata.normalize("NFC", word.strip()), "source": "ov", "ready": True, "total": total,
                "truncated": total > len(hits), "hits": hits}

    # -- reference text and related words (indic-qa's OV panel) --------------

    def _reference_choice(self) -> tuple[str, str, str] | None:
        """(folder, label, origin) of the open project's reference Bible (#289):
        the folder chosen for this project (or its collection) on this machine,
        else the bundled one its Language QA pack ships (ta-irv: the 1957 OV),
        else None. A book whose language has no pack may still have one."""
        folder = self.settings.reference_bibles.get(self._reference_key) if self._reference_key else None
        if folder:
            return folder, Path(folder).name or folder, "project"
        pack = project_pack_name(self.project, self._language_qa)
        if pack:
            bundled = packs_dir() / pack / "dictionary"
            if (bundled / "verses.tsv").is_file():
                return str(bundled), "Old Version (bundled)", "bundled"
        return None

    def _reference_holder(self) -> Any:
        """The ReferenceHolder for `_reference_choice`, kept per folder so a
        book switch within a collection reuses the loaded text."""
        choice = self._reference_choice()
        if choice is None:
            return None
        folder, label, origin = choice
        key = str(Path(folder).resolve())
        holder = quotation_rules.reference_holder(folder, label, self.settings.path.parent / "reference-cache")
        self._reference_holders[key] = holder
        holder.origin = origin
        return holder

    def _quotation_reference_provider(self) -> Any:
        # Snapshot the machine-local choice before a worker starts. Bundled
        # fallback resolves after that worker detects its own language pack.
        folder = self.settings.reference_bibles.get(getattr(self, '_reference_key', ''), '')
        cache = self.settings.path.parent / 'reference-cache'

        def provide(pack: str | None, proceed: Any) -> Any:
            selected = folder
            label = Path(folder).name if folder else 'Old Version (bundled)'
            if not selected and pack:
                bundled = packs_dir() / pack / 'dictionary'
                if (bundled / 'verses.tsv').is_file():
                    selected = str(bundled)
            return quotation_rules.reference_source(selected, label, cache, proceed) if selected else (None, '')
        return provide

    def _bind_language_qa(self, project: Any, **kwargs: Any) -> None:
        self._language_qa.bind(project, reference_provider=self._quotation_reference_provider(), **kwargs)

    def _quotation_book_hash(self, book: dict[str, Any]) -> str:
        from collection_jobs import book_content_hash
        from tc_ai_bridge.language_packs.reference_text import detect, fingerprint
        base = book_content_hash(book.get('path', ''), str(book.get('bookId') or ''))
        if not base:
            return ''
        folder = self.settings.reference_bibles.get(getattr(self, '_reference_key', ''), '')
        folders = [Path(folder)] if folder else sorted(packs_dir().glob('*/dictionary'))
        inputs = []
        for path in folders:
            try:
                kind = detect(path)
                inputs.append((str(path), fingerprint(path, kind) if kind else 'unavailable'))
            except OSError:
                inputs.append((str(path), 'unreadable'))
        return hashlib.sha256(json.dumps([base, inputs], ensure_ascii=False).encode('utf-8')).hexdigest()

    def language_qa_quotation_rules(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        self._require_project()
        roots = [Path(self.project.path)]
        roots.extend(Path(e['path']) for e in collection_projects(self.project.path)
                     if e.get('path') and Path(e['path']).is_dir())
        roots = sorted(set(p.resolve() for p in roots))
        if action == 'set':
            if self._collection_jobs.active() or self._check_jobs.active():
                raise ProjectError('Wait for the running check to finish before changing quotation rules.')
            try:
                rules = quotation_rules.validate(params.get('rules'))
                documents = []
                for root in roots:
                    path = root / quotation_rules.RELATIVE_PATH
                    document = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
                    if not isinstance(document, dict):
                        raise ValueError(f'{path}: common overrides must be an object')
                    documents.append((path, {**document, 'quotations': rules}))
                for path, document in documents:
                    checker_settings_rpc._write_atomic(path, document)
                for project in self._collection_book_projects():
                    self._mirror_language_qa_overrides(project)
                self._bind_language_qa(self.project)
            except (OSError, ValueError) as exc:
                raise ProjectError(str(exc)) from exc
        try:
            rules = quotation_rules.load(self.project.path)
        except (OSError, ValueError) as exc:
            raise ProjectError(str(exc)) from exc
        return {'rules': rules, 'defaults': quotation_rules.DEFAULTS,
                'scope': 'collection' if len(roots) > 1 else 'project',
                'books': [p.name for p in roots]}

    def language_qa_set_reference(self, params: dict[str, Any]) -> dict[str, Any]:
        """languageQa.setReference (#289): choose, change or clear the open
        project's reference Bible. A folder that does not exist is refused; one
        that exists but holds no Scripture is kept, and the panel shows why it
        cannot be read, so the reviewer sees what was picked and can change it."""
        self._require_project()
        if not self._reference_key:
            raise ProjectError("This project is not registered, so it cannot keep a reference Bible.")
        folder = params.get("folder")
        if folder is not None and not isinstance(folder, str):
            raise ProjectError("folder must be a path or null")
        folder = (folder or "").strip()
        if folder:
            if not Path(folder).is_dir():
                raise ProjectError(f"{folder}: no such folder on this computer")
            folder = str(Path(folder))
        self.settings.set_reference_bible(self._reference_key, folder or None)
        self._bind_language_qa(self.project)
        choice = self._reference_choice()
        return {"folder": folder, "origin": choice[2] if choice else "none",
                "label": choice[1] if choice else "", "path": choice[0] if choice else ""}

    def _reference_status(self) -> dict[str, str] | None:
        """For Settings: the open project's reference Bible, or None with no project."""
        if self.project is None:
            return None
        choice = self._reference_choice()
        if choice is None:
            return {"path": "", "label": "", "origin": "none"}
        return {"path": choice[0], "label": choice[1], "origin": choice[2]}

    def language_qa_reference(self, params: dict[str, Any]) -> dict[str, Any]:
        """The reference text of one chapter of the open book, for the panel
        beside the text. Never waits: until the folder is read, `ready` is false.
        `source.origin` says whether the folder is this project's choice or the
        pack's bundled text (#289).

        With `folder` (#519) it reads that folder instead, for a Reference tab
        a reviewer added beside the project's own: reading only. Nothing is
        kept (the tab remembers its folder), the project's reference Bible is
        not changed and Language QA is not rebound; `source.origin` is
        "viewer". Refused for a hub request, which would otherwise read a
        folder of the hub's computer named by another device."""
        self._require_project()
        chapter = params.get("chapter")
        if not isinstance(chapter, str) or not chapter:
            raise ProjectError("chapter must be a non-empty string")
        if "folder" in params and params["folder"] is not None:
            folder = params["folder"]
            if getattr(self, "_request_user", None) is not None:
                raise ProjectError("A reference folder can be read only on the computer it is on.")
            if not isinstance(folder, str) or not folder.strip():
                raise ProjectError("folder must be a path")
            folder = str(Path(folder.strip()))
            origin = "viewer"
            if not Path(folder).is_dir():
                return {"ready": False, "configured": True, "verses": [],
                        "source": {"path": folder, "label": Path(folder).name or folder, "origin": origin},
                        "error": f"{folder}: no such folder on this computer"}
            holder = quotation_rules.reference_holder(
                folder, Path(folder).name or folder, self.settings.path.parent / "reference-cache")
        else:
            holder = self._reference_holder()
            if holder is None:
                return {"ready": False, "configured": False, "source": None, "verses": [],
                        "pack": self._language_qa.pack_name()}
            origin = holder.origin
        text, error = holder.state()
        source = {"path": str(holder.folder), "label": holder.label, "origin": origin}
        if error:
            return {"ready": False, "configured": True, "source": source, "verses": [], "error": error}
        if text is None:
            return {"ready": False, "configured": True, "source": source, "verses": []}
        return {"ready": True, "configured": True, "source": {**source, "kind": text.kind},
                "verses": text.chapter(self.project.book_id, chapter)}

    def language_qa_related(self, params: dict[str, Any]) -> dict[str, Any]:
        """Related words for one word (OV/IRV equivalents and same-stem forms),
        from the reference text and the collection's opened books. Built once on a
        background thread; until then `ready` is false."""
        self._require_project()
        word = params.get("word")
        if not isinstance(word, str) or not word.strip():
            raise ProjectError("word must be a non-empty string")
        word = unicodedata.normalize("NFC", word.strip())
        if not self.settings.language_qa_related_words:
            return {"word": word, "ready": False, "off": True, "equivalents": [], "family": []}
        holder = self._reference_holder()
        if holder is None:
            return {"word": word, "ready": False, "configured": False, "equivalents": [], "family": []}
        text, error = holder.state()
        if error or text is None:
            return {"word": word, "ready": False, "error": error, "equivalents": [], "family": []}
        projects = self._collection_book_projects()
        key = (str(holder.folder), tuple(sorted(str(p.path) for p in projects)))
        with self._related_lock:
            entry = self._related.get(key)
            if entry is None:
                entry = {"index": None, "error": ""}
                self._related[key] = entry
                # The projects are opened here, on the request thread; the
                # builder only reads their chapter files.
                threading.Thread(target=self._build_related, args=(entry, text, projects), name="related-words",
                                 daemon=True).start()
        if entry["error"]:
            return {"word": word, "ready": False, "error": entry["error"], "equivalents": [], "family": []}
        if entry["index"] is None:
            return {"word": word, "ready": False, "equivalents": [], "family": []}
        return entry["index"].lookup(word)

    def _build_related(self, entry: dict[str, Any], text: Any, projects: list[Any]) -> None:
        try:
            ov = [(f"{book} {chapter}:{verse}", [t for t, _, _ in language_qa_word_occurrences(t_)])
                  for book, chapter, verse, t_ in text.references()]
            irv = []
            for project in projects:
                book = str(project.book_id).upper()
                for chapter in project.chapters():
                    for verse, raw in (project.target_chapter(chapter) or {}).items():
                        if not isinstance(raw, str) or verse == "front":
                            continue
                        lifted, _ = language_qa_lift(raw)
                        if lifted is not None:
                            irv.append((f"{book} {chapter}:{verse}",
                                        [t for t, _, _ in language_qa_word_occurrences(lifted.visible)]))
            index = RelatedWords.build(ov, irv)
            with self._related_lock:
                entry["index"] = index
        except Exception as exc:  # a failed build is reported, never a failed request
            with self._related_lock:
                entry["error"] = f"{type(exc).__name__}: {exc}"

    # -- flags (indic-qa's reviewer flags) -----------------------------------
    #
    # A reviewer's question on a passage: never a Scripture write, never a
    # finding. Stored in the workbench (v6, language_qa_flags); delete is a
    # status so change_log keeps every image.

    FLAG_TYPES = ("spelling", "grammar", "meaning", "style", "encoding", "font", "other")
    FLAG_STATUSES = ("open", "resolved", "deleted")
    FLAG_NOTE_MAX = 4000

    def language_qa_review_import(self, apply: bool, params: dict[str, Any]) -> dict[str, Any]:
        from tc_ai_bridge import language_qa_review_import as importer
        try:
            packet, digest = importer.read_packet(params.get("filePath"))
            if apply and params.get("expectedSha256") != digest:
                raise ValueError("Review file changed or was not previewed; preview it again before importing")
            summary, ready = importer.plan(self.project, packet)
            if apply:
                for case in ready:
                    flag = self._valid_flag({"chapter": case["chapter"], "verse": case["verse"],
                        "start": case["start"], "end": case["end"], "text": case["originalText"],
                        "type": case["type"], "note": importer.flag_note(packet, case)})
                    flag["aiReview"] = {"packetId": packet["packetId"], "caseId": case["id"],
                        "sourceArchiveSha256": packet["sourceArchiveSha256"], "provenance": importer.PROVENANCE}
                    # Use the existing flag writer, with no suggested field:
                    # unconfirmed AI wording must not train learned fixes.
                    self.project.record_language_qa_flag(flag, reviewer="AI-assisted review (native pending)")
                summary["imported"] = len(ready)
            return {**summary, "sha256": digest}
        except (OSError, ValueError, KeyError) as exc:
            raise ProjectError(f"Cannot import AI review: {exc}") from exc

    def language_qa_flags(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        """languageQa.flags.list | .add | .update | .delete."""
        self._require_project()
        if action == "list":
            chapter, status = params.get("chapter"), params.get("status")
            if chapter is not None and not isinstance(chapter, str):
                raise ProjectError("chapter must be a string when given")
            if status is not None and status not in self.FLAG_STATUSES:
                raise ProjectError(f"status must be one of {list(self.FLAG_STATUSES)} when given")
            return {"flags": self.project.language_qa_flags(chapter=chapter, status=status)}
        if action == "add":
            flag = self._valid_flag(params.get("flag"))
            reviewer = self.settings.reviewer_name or "Bridge Reviewer"
            record = self.project.record_language_qa_flag(flag, reviewer=reviewer)
            learned = None
            suggested = flag.get("suggested")
            if suggested and self.settings.language_qa_learned_fixes:
                one = lambda text: len(language_qa_word_occurrences(text)) == 1  # noqa: E731
                if one(flag["text"]) and one(suggested):
                    old = unicodedata.normalize("NFC", flag["text"].strip())
                    fix = self.project.record_learned_fix(
                        old, suggested.strip(), ref=f"{self.project.book_id.upper()} {flag['chapter']}:{flag['verse']}",
                        reviewer=reviewer, source="flag")
                    learned = {"old": old, "new": suggested.strip(), "count": fix["count"]}
                    self._language_qa.invalidate(flag["chapter"])
            return {"flag": record, **({"learned": learned} if learned else {})}
        flag_id = params.get("flagId")
        if not isinstance(flag_id, str) or not flag_id:
            raise ProjectError("flagId must be a non-empty string")
        if action == "delete":
            patch: dict[str, Any] = {"status": "deleted"}
        else:
            raw_patch = params.get("patch")
            if not isinstance(raw_patch, dict) or not raw_patch:
                raise ProjectError("patch must be a non-empty object")
            allowed = {"status", "note", "type", "suggested"}
            if set(raw_patch) - allowed:
                raise ProjectError(f"patch may change only {sorted(allowed)}")
            patch = dict(raw_patch)
            if "status" in patch and patch["status"] not in self.FLAG_STATUSES:
                raise ProjectError(f"status must be one of {list(self.FLAG_STATUSES)}")
            if "type" in patch and patch["type"] not in self.FLAG_TYPES:
                raise ProjectError(f"type must be one of {list(self.FLAG_TYPES)}")
            if "note" in patch and (not isinstance(patch["note"], str) or len(patch["note"]) > self.FLAG_NOTE_MAX):
                raise ProjectError(f"note must be a string of at most {self.FLAG_NOTE_MAX} characters")
            if "suggested" in patch and patch["suggested"] is not None and not isinstance(patch["suggested"], str):
                raise ProjectError("suggested must be a string or null")
        try:
            record = self.project.update_language_qa_flag(flag_id, patch)
        except KeyError as exc:
            raise ProjectError(f"No flag {flag_id} in this book.") from exc
        return {"flag": record}

    def _valid_flag(self, flag: Any) -> dict[str, Any]:
        """A new flag's fields, checked against the verse as it is now: the
        span must be inside the verse and `text` must be exactly what is there
        (raw code points), so a flag always points at real text."""
        if not isinstance(flag, dict):
            raise ProjectError("flag must be an object")
        chapter, verse = flag.get("chapter"), flag.get("verse")
        if not isinstance(chapter, str) or not isinstance(verse, str) or not chapter or not verse:
            raise ProjectError("flag.chapter and flag.verse must be non-empty strings")
        current = self.project.target_verse_text(chapter, verse)
        if current is None or current == "":
            raise ProjectError(f"There is no verse {chapter}:{verse} in this book.")
        start, end = flag.get("start"), flag.get("end")
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(current):
            raise ProjectError("flag.start and flag.end must mark a non-empty span inside the verse")
        text = flag.get("text")
        if text != current[start:end]:
            raise ProjectError("flag.text is not the verse text at that span; reload the verse and try again")
        flag_type = flag.get("type")
        if flag_type not in self.FLAG_TYPES:
            raise ProjectError(f"flag.type must be one of {list(self.FLAG_TYPES)}")
        note = flag.get("note", "")
        if not isinstance(note, str) or len(note) > self.FLAG_NOTE_MAX:
            raise ProjectError(f"flag.note must be a string of at most {self.FLAG_NOTE_MAX} characters")
        suggested = flag.get("suggested")
        if suggested is not None and (not isinstance(suggested, str) or not suggested.strip()):
            raise ProjectError("flag.suggested must be a non-empty string when given")
        verse_end = flag.get("verseEnd")
        if verse_end is not None and (not isinstance(verse_end, str) or not verse_end):
            raise ProjectError("flag.verseEnd must be a non-empty string when given")
        return {"chapter": chapter, "verse": verse, "verseEnd": verse_end, "start": start, "end": end,
                "text": text, "textHash": language_qa_text_hash(current), "type": flag_type, "note": note,
                "suggested": suggested.strip() if suggested else None,
                "findingId": flag.get("findingId") if isinstance(flag.get("findingId"), str) else None}

    # -- scoped corrections (indic-qa's "Here / Chapter / Book") -------------
    #
    # Scripture is still written only by apply_scripture_edit, once per verse,
    # each an ordinary journalled edit with its own verseEdits record. A batch
    # row (workbench v6) only groups them, so they can be listed and undone
    # together. Never across books: a collection's siblings are other projects.

    def _scoped(self, params: dict[str, Any]) -> tuple[dict[str, Any], list[Any], str, str | None]:
        chapter, verse, finding_id = params.get("chapter"), params.get("verse"), params.get("findingId")
        if not all(isinstance(v, str) and v for v in (chapter, verse, finding_id)):
            raise ProjectError("chapter, verse and findingId must be non-empty strings")
        scope = params.get("scope")
        if scope not in language_qa_scope.SCOPES:
            raise ProjectError(f"scope must be one of {list(language_qa_scope.SCOPES)}")
        suggestion = params.get("suggestion")
        # "" is a real replacement: spacing.extra removes a space at the verse
        # edge, note.space-before-caller removes one before a caller (#403).
        if suggestion is not None and not isinstance(suggestion, str):
            raise ProjectError("suggestion must be a string when given")
        try:
            origin, shown = self._language_qa.scope_findings(chapter, verse, finding_id)
            found = language_qa_scope.occurrences(shown, origin, scope, suggestion)
        except ValueError as exc:
            raise ProjectError(str(exc)) from exc
        wanted = params.get("occurrences")
        if wanted is not None:
            if not isinstance(wanted, list) or not all(isinstance(i, str) for i in wanted):
                raise ProjectError("occurrences must be a list of finding ids when given")
            found = [o for o in found if o.finding_id in set(wanted)]
        return origin, found, scope, suggestion

    def language_qa_scope_find(self, params: dict[str, Any]) -> dict[str, Any]:
        """Where the same finding is, in the verse, chapter or book: what the
        confirmation lists before anything is written."""
        self._require_project()
        origin, found, scope, _suggestion = self._scoped(params)
        return {"chapter": origin["chapter"], "verse": origin["verse"], "findingId": origin["id"], "scope": scope,
                "key": {"ruleId": origin.get("ruleId"), "detailRule": origin.get("detailRule") or "",
                        "originalText": origin.get("originalText"),
                        "kind": "warning" if language_qa_scope.is_warning(origin) else "word"},
                "count": len(found), "verses": len(language_qa_scope.by_verse(found)),
                "occurrences": [o.to_json() for o in found]}

    def _language_qa_issue(self, finding: dict[str, Any], chosen: str | None) -> dict[str, Any]:
        """The decision issue the frontend's languageQaDecisionIssue builds."""
        rank = next((s.get("rank") for s in finding.get("suggestions") or [] if s.get("text") == chosen), None)
        return {"source": LANGUAGE_QA_SOURCE, "rule": finding.get("rule"), "ruleId": finding.get("ruleId"),
                "ruleVersion": finding.get("ruleVersion"), "packVersion": finding.get("packVersion"),
                "ruleRevision": finding.get("ruleRevision"), "layer": finding.get("layer"),
                "category": finding.get("category"), "originalText": finding.get("originalText"),
                "suggestedReplacement": chosen, "chosenSuggestion": chosen, "chosenRank": rank,
                "message": finding.get("message"), "start": finding.get("start"), "end": finding.get("end")}

    def language_qa_scope_apply(self, params: dict[str, Any]) -> dict[str, Any]:
        """Accept (write) or ignore the same finding across the scope.

        accept: per verse, the verse must still be the text the pass saw (its
        hash), else it is skipped and reported; the occurrences are spliced
        right to left and written with one apply_scripture_edit; each finding
        is decided `accepted`. A word replaced by a single word is learned.
        One batch row lists every verse for Undo.
        ignore: each finding is decided `ignored`; at book scope a word is
        recorded as house style (word-in-book), which also covers later text."""
        self._require_project()
        action = params.get("action")
        if action not in {"accept", "ignore"}:
            raise ProjectError("action must be accept or ignore")
        origin, found, scope, suggestion = self._scoped(params)
        if action == "ignore":
            return self._scope_ignore(origin, found, scope)
        writable = [o for o in found if o.new is not None]
        if not writable:
            raise ProjectError("Nothing to change: these findings carry no replacement.")
        batch_id = uuid.uuid4().hex[:16]
        username = self.settings.reviewer_name or "Bridge Reviewer"
        items, changed, skipped, decided_ids = [], [], [], []
        for (chapter, verse), group in language_qa_scope.by_verse(writable).items():
            current = self.project.target_verse_text(chapter, verse) or ""
            if any(o.text_hash != language_qa_text_hash(current) for o in group):
                skipped.append({"chapter": chapter, "verse": verse,
                                "reason": "The verse changed after the check; nothing was written. Run the check again."})
                continue
            try:
                new_text = language_qa_scope.splice(current, group)
            except ValueError as exc:
                skipped.append({"chapter": chapter, "verse": verse, "reason": str(exc)})
                continue
            context = {"reference": {"bookId": self.project.book_id, "chapter": chapter, "verse": verse},
                       "tool": "translationCoreAI", "groupId": "language-qa-scope", "batchId": batch_id}
            result = self.project.apply_scripture_edit(chapter, verse, new_text, username=username,
                                                       tags=["languageQa", "scope"], context_id=context)
            for occurrence in group:
                self.decide_verse(chapter, verse, occurrence.finding_id, "accepted",
                                  issue={**self._language_qa_issue(occurrence.finding, occurrence.new),
                                         "batchId": batch_id})
                decided_ids.append(occurrence.finding_id)
            items.append({"chapter": chapter, "verse": verse, "findingIds": [o.finding_id for o in group],
                          "oldText": current, "newText": new_text,
                          "journalTransactionId": result.get("journalTransactionId")})
            changed.append({"chapter": chapter, "verse": verse, "oldText": current, "newText": new_text,
                            "display": verse_display(new_text), "findingIds": [o.finding_id for o in group]})
        learned = None
        if items and suggestion and not language_qa_scope.is_warning(origin) and self.settings.language_qa_learned_fixes:
            single = lambda text: len(language_qa_word_occurrences(text)) == 1  # noqa: E731
            if single(origin["originalText"]) and single(suggestion):
                old = unicodedata.normalize("NFC", origin["originalText"])
                fix = self.project.record_learned_fix(
                    old, suggestion, ref=f"{self.project.book_id.upper()} {origin['chapter']}:{origin['verse']}",
                    reviewer=username, source="scope", n=len(decided_ids))
                learned = {"old": old, "new": suggestion, "count": fix["count"], "n": len(decided_ids)}
        if items:
            self.project.record_language_qa_batch({
                "batchId": batch_id, "kind": "accept", "state": "applied", "action": "accept", "scope": scope,
                "chapter": origin["chapter"], "verse": origin["verse"], "ruleId": origin.get("ruleId"),
                "detailRule": origin.get("detailRule") or "", "originalText": origin.get("originalText"),
                "suggestion": suggestion, "count": len(decided_ids), "items": items, "learned": learned,
                "username": username, "createdAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds")})
            for chapter in sorted({item["chapter"] for item in items}):
                self._language_qa.invalidate(chapter)
            self._consistency_findings_by_book.pop(str(self.project.path), None)
        return {"batchId": batch_id if items else None, "action": "accept", "scope": scope,
                "count": len(decided_ids), "changed": changed, "skipped": skipped,
                **({"learned": learned} if learned else {})}

    def _scope_ignore(self, origin: dict[str, Any], found: list[Any], scope: str) -> dict[str, Any]:
        decided = []
        for occurrence in found:
            self.decide_verse(occurrence.chapter, occurrence.verse, occurrence.finding_id, "ignored",
                              issue={**self._language_qa_issue(occurrence.finding, None), "scope": scope})
            decided.append(occurrence.finding_id)
        entry = None
        if scope == "book" and not language_qa_scope.is_warning(origin):
            # The book-wide ignore is house style, so later text is covered too.
            entry = self.housestyle_record({
                "scope": "word-in-book", "ruleId": origin.get("ruleId"), "word": origin.get("originalText"),
                "provenance": "explicit",
                "evidence": [{"chapter": origin["chapter"], "verse": origin["verse"], "decisionId": origin["id"]}],
            }).get("entry")
        return {"action": "ignore", "scope": scope, "count": len(decided), "decided": decided,
                **({"houseStyle": entry} if entry else {})}

    def language_qa_batch_undo(self, params: dict[str, Any]) -> dict[str, Any]:
        """Undo a scoped correction: each verse goes back to its text before the
        batch, through apply_scripture_edit, if nobody changed it since (else it
        is reported and left alone). A new `undo` batch is written and the
        original moves to `undone`; neither is deleted. The accepted decisions
        stay; a finding whose text is back simply reappears on the next pass."""
        self._require_project()
        batch_id = params.get("batchId")
        if not isinstance(batch_id, str) or not batch_id:
            raise ProjectError("batchId must be a non-empty string")
        batch = self.project.language_qa_batch(batch_id)
        if batch is None or batch.get("kind") != "accept":
            raise ProjectError(f"No correction batch {batch_id} in this book.")
        if batch.get("state") != "applied":
            raise ProjectError("That batch was already undone.")
        undo_id = uuid.uuid4().hex[:16]
        username = self.settings.reviewer_name or "Bridge Reviewer"
        reverted, conflicts, items = [], [], []
        for item in reversed(batch.get("items") or []):
            chapter, verse = str(item["chapter"]), str(item["verse"])
            current = self.project.target_verse_text(chapter, verse) or ""
            if current != item["newText"]:
                conflicts.append({"chapter": chapter, "verse": verse,
                                  "reason": "Changed after the batch; left as it is."})
                continue
            if str(item["oldText"]).strip() == current:
                # The batch only removed a space at the verse edge (#403). The
                # writer trims every ordinary edit, so that space cannot come
                # back; the verse is already as it was, and there is nothing to
                # write.
                reverted.append({"chapter": chapter, "verse": verse, "newText": current,
                                 "display": verse_display(current),
                                 "note": "Only an edge space was removed; verse edges are always trimmed."})
                continue
            context = {"reference": {"bookId": self.project.book_id, "chapter": chapter, "verse": verse},
                       "tool": "translationCoreAI", "groupId": "language-qa-scope-undo",
                       "batchId": undo_id, "undoes": batch_id}
            result = self.project.apply_scripture_edit(chapter, verse, item["oldText"], username=username,
                                                       tags=["languageQa", "scope", "undo"], context_id=context)
            items.append({"chapter": chapter, "verse": verse, "oldText": current, "newText": item["oldText"],
                          "journalTransactionId": result.get("journalTransactionId")})
            reverted.append({"chapter": chapter, "verse": verse, "newText": item["oldText"],
                             "display": verse_display(item["oldText"])})
        learned = batch.get("learned")
        if learned and reverted:
            shared = self._collection_learned_fix(learned["old"], learned["new"])
            self.project.retract_learned_fix(learned["old"], learned["new"], n=int(learned.get("n") or 1),
                                             floor=(shared["own"] - shared["count"]) if shared else 0)
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        self.project.record_language_qa_batch({
            "batchId": undo_id, "kind": "undo", "state": "applied", "action": "undo", "undoes": batch_id,
            "chapter": batch.get("chapter"), "count": len(reverted), "items": items, "conflicts": conflicts,
            "username": username, "createdAt": now})
        self.project.set_language_qa_batch_state(batch_id, "undone", undoneBy=undo_id)
        for chapter in sorted({r["chapter"] for r in reverted}):
            self._language_qa.invalidate(chapter)
        self._consistency_findings_by_book.pop(str(self.project.path), None)
        return {"batchId": batch_id, "undoBatchId": undo_id, "reverted": reverted, "conflicts": conflicts}

    # -- export -------------------------------------------------------------
    #
    # Raw imports preserve their original USFM alongside the normalized tC
    # project. Use that file as a structural template so headings, poetry,
    # footnotes, custom/ESFM markers, and verse bridges survive export. The
    # normalized target chapter JSON supplies each current verse payload,
    # which also removes imported USFM 3 alignment milestones. Older tC
    # projects without a source USFM still receive an explicit simplified
    # reconstruction rather than failing export altogether.

    def _source_preserving_usfm(
        self, verse_renderer: Optional[Callable[[str, str], str]] = None, project: Any = None,
    ) -> str | None:
        # `project` (#505): another book of the collection than the open one,
        # for the proofreading run, which stages every chosen book's current
        # text. Reading only; the open book is the default, as it always was.
        project = self.project if project is None else project
        # The parser that imported the book decides where each verse's text
        # sits in the preserved source (#91), and only that span is replaced
        # (#190). Everything between verses -- the section headings #180 moved
        # into headings.json, paragraph and poetry markers, blank lines -- is
        # left exactly as written, and a verse whose `\v` does not start its
        # line is written back like any other. The regex this replaced took
        # everything up to the next `\v`, which overwrote those headings, and
        # never matched a mid-line `\v`, which silently dropped its edit.
        source_path = project.usfm_path()
        if source_path is None:
            return None
        try:
            source = read_usfm_text(source_path)
            parsed = parse_usfm(source)
        except (OSError, UsfmParseError):
            return None
        if not parsed.chapters or not parsed.verses:
            return None

        replacements: list[tuple[int, int, str]] = []
        available_chapters = set(project.chapters())
        verse_cache: dict[str, set[str]] = {}
        for entry in parsed.verses:
            if entry.chapter not in available_chapters:
                continue
            chapter_verses = verse_cache.setdefault(
                entry.chapter, set(project.verses(entry.chapter)),
            )
            if entry.verse not in chapter_verses:
                continue
            current_text = (
                verse_renderer(entry.chapter, entry.verse)
                if verse_renderer is not None
                else project.target_verse_text(entry.chapter, entry.verse)
            ).strip()
            if current_text and entry.start > 0 and not source[entry.start - 1].isspace():
                current_text = " " + current_text
            replacements.append((entry.start, entry.head_end, current_text))
            # Scripture that followed a heading inside this verse was folded
            # into its stored text, which is now all written at the head, so
            # the old copies go (with their line break).
            for tail_start, tail_end in entry.tail_spans:
                drop_end = tail_end + 1 if source[tail_end:tail_end + 1] == "\n" else tail_end
                replacements.append((tail_start, drop_end, ""))

        if not replacements:
            return None
        # #507: a heading, a psalm title or an introduction line whose text
        # (or, for a heading, marker) is no longer what the source says is
        # written back in its own place. One that was not changed is not
        # touched, so the rest of the file stays as written.
        replacements.extend(self._changed_heading_blocks(source, parsed, available_chapters, project))
        replacements.extend(self._changed_introduction_blocks(source, parsed, project))
        replacements.sort()
        pieces: list[str] = []
        cursor = 0
        for start, end, replacement in replacements:
            if start < cursor:
                continue  # never write two things over the same source text
            pieces.extend((source[cursor:start], replacement))
            cursor = end
        pieces.append(source[cursor:])
        rendered = "".join(pieces)
        return rendered if rendered.endswith("\n") else rendered + "\n"

    @staticmethod
    def _rewritten_block(source: str, offset: int, end: int, tag: str, text: str) -> tuple[int, int, str]:
        """`\\tag text` over source[offset:end], keeping the blank lines the
        block ended with."""
        block = source[offset:end]
        trailing = block[len(block.rstrip()):] or "\n"
        return (offset, end, f"\\{tag} {text}{trailing}")

    def _changed_heading_blocks(
        self, source: str, parsed: Any, available_chapters: set[str], project: Any = None,
    ) -> list[tuple[int, int, str]]:
        """Replacements for the headings (and psalm titles before verse 1)
        that differ from the preserved source. The stored headings of a verse
        are matched to the source's by order; a verse whose count differs --
        a project imported before #507, when a heading before a `\\c` was filed
        a verse early -- is left exactly as the source has it."""
        in_source: dict[tuple[str, str], list[Any]] = {}
        for heading in parsed.headings:
            in_source.setdefault((heading.chapter, heading.verse), []).append(heading)
        stored_by_chapter: dict[str, dict[str, list[dict[str, str]]]] = {}
        out: list[tuple[int, int, str]] = []
        for (chapter, verse), originals in in_source.items():
            if chapter not in available_chapters:
                continue
            stored = stored_by_chapter.setdefault(
                chapter, (self.project if project is None else project).chapter_headings(chapter))
            current = stored.get(verse) or []
            if len(current) != len(originals):
                continue
            for original, now in zip(originals, current):
                tag = str(now.get("tag") or original.tag)
                text = " ".join(str(now.get("text") or "").split())
                if original.offset < 0 or not text or (tag == original.tag and text == original.text):
                    continue
                if tag != original.tag and text != original.text and len(originals) > 1:
                    # Both differ and there are several: not surely the same heading.
                    continue
                out.append(self._rewritten_block(source, original.offset, original.end, tag, text))
        return out

    def _changed_introduction_blocks(
        self, source: str, parsed: Any, project: Any = None,
    ) -> list[tuple[int, int, str]]:
        """Replacements for the introduction lines that differ from the
        preserved source. `headers.json` is matched to the source's header
        lines by order and marker; if they do not line up, nothing is
        replaced."""
        stored = (self.project if project is None else project).book_headers()
        if stored is None:
            return []
        # A project imported before #507 kept a heading before the first `\c`
        # among its headers; the parser now files it with chapter 1's headings.
        current = [line for line in stored if str(line.get("tag") or "").lower() not in HEADING_MARKERS]
        originals = list(parsed.headers)
        if len(current) != len(originals) or any(
            str(now.get("tag") or "").lower() != original.tag.lower() for original, now in zip(originals, current)
        ):
            return []
        out: list[tuple[int, int, str]] = []
        for original, now in zip(originals, current):
            text = " ".join(str(now.get("content") or "").split())
            if (original.tag.lower() not in INTRODUCTION_MARKERS or original.offset < 0 or original.end < 0
                    or not text or text == original.content):
                continue
            out.append(self._rewritten_block(source, original.offset, original.end, original.tag, text))
        return out

    def _export_gate(self, kind: str, output_path: str, override: bool) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        """(refusal, gate). The one publication gate (reporting.publication_gate,
        layered-rules 4.5) is consulted before any export. With blocking items
        and no override the export is refused with those items, and nothing is
        written. With the override it proceeds, and the override is recorded
        as a decision (kind 'qa', key 'export.override') listing the items
        open at that moment, so it is in change_log for the export ledger."""
        gate = publication_gate(self.project)
        if not gate["blocking"]:
            return None, gate
        if not override:
            return {"written": False, "blocked": True, "path": output_path, "gate": gate}, gate
        self.project.record_qa_decision(
            "", "", issue_key="export.override", decision="accepted",
            note=f"Exported {kind} with {len(gate['items'])} blocking item(s) open.",
            issue={"source": "export", "format": kind, "outputPath": output_path,
                   "openItems": gate["items"][:200], "counts": gate["counts"]},
        )
        return None, gate

    def _write_export_ledger(self, output_path: str) -> str:
        """`<book>.language-qa-changes.csv` beside the export (layered-rules
        6.5): every Scripture change a Language QA Use applied, and every
        export made over the publication gate. UTF-8 with a BOM, like the
        other CSVs, so Excel opens Tamil as text."""
        import csv
        ledger = Path(output_path).with_name(f"{self.project.book_id}.language-qa-changes.csv")
        with ledger.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(TranslationCoreProject.LEDGER_COLUMNS))
            writer.writeheader()
            writer.writerows(self.project.language_qa_change_ledger())
        return str(ledger)

    def export_non_aligned(self, output_path: str, override: bool = False) -> dict[str, Any]:
        """Write current verse text as non-aligned, re-importable USFM."""
        self._require_project()
        refusal, gate = self._export_gate("nonAligned", output_path, override)
        if refusal is not None:
            return refusal
        summary = self.project.summary
        content = self._source_preserving_usfm()
        fidelity = "source-preserving"
        if content is None:
            fidelity = "simplified"
            lines = [f"\\id {summary.book_id.upper()}"]
            for chapter in self.project.chapters():
                lines.append(f"\\c {chapter}")
                for verse in self.project.verses(chapter):
                    if verse == "front":
                        continue
                    text = self.project.target_verse_text(chapter, verse)
                    lines.append(f"\\v {verse} {text}")
            content = "\n".join(lines) + "\n"
        Path(output_path).write_text(content, encoding="utf-8")
        ledger = self._write_export_ledger(output_path)
        return {
            "written": True, "path": output_path,
            "bookId": summary.book_id, "chapters": len(self.project.chapters()),
            "fidelity": fidelity,
            "note": (
                "Original USFM structure preserved with current verse text."
                if fidelity == "source-preserving"
                else "No source USFM was available; generated id/chapter/verse markers only."
            ),
            "gate": gate, "overridden": bool(gate and gate["blocking"]), "ledgerPath": ledger,
        }

    def export_aligned(self, output_path: str, override: bool = False) -> dict[str, Any]:
        """Write interoperable aligned USFM 3.

        A `.json` destination remains supported for backward compatibility
        with the earlier diagnostic export, but the desktop now defaults to
        `.usfm` and emits unfoldingWord-compatible `zaln`/`w` markers.
        """
        self._require_project()
        refusal, gate = self._export_gate("aligned", output_path, override)
        if refusal is not None:
            return refusal
        if Path(output_path).suffix.lower() == ".json":
            result = self._export_alignment_json(output_path)
            return {**result, "gate": gate, "overridden": bool(gate and gate["blocking"]),
                    "ledgerPath": self._write_export_ledger(output_path)}
        summary = self.project.summary
        book = summary.book_id
        # Verses written with no alignment because they have no source tokens
        # (a lettered segment, #307), or because their alignment data cannot
        # be serialized (#339 point 3): reported by reference, never refused.
        # One verse never blocks the book.
        unaligned: list[dict[str, str]] = []

        def render(chapter: str, verse: str) -> str:
            text = self.project.target_verse_text(chapter, verse)
            alignment = self.project.load_verse_alignment(chapter, verse)
            try:
                rendered = render_aligned_verse(text, alignment)
            except AlignedUsfmError as exc:
                unaligned.append({
                    "reference": f"{chapter}:{verse}", "chapter": chapter, "verse": verse,
                    "reason": ALIGNMENT_NOT_SERIALIZABLE,
                    "detail": f"{exc} The verse was written without alignment.",
                })
                return render_unaligned_verse(text)
            reason = unaligned_reason(text, alignment)
            if reason is not None:
                unaligned.append({
                    "reference": f"{chapter}:{verse}", "chapter": chapter, "verse": verse,
                    "reason": reason, "detail": NO_SOURCE_TOKENS_DETAIL,
                })
            return rendered

        content = self._source_preserving_usfm(render)
        fidelity = "source-preserving"
        if content is None:
            unaligned.clear()
            fidelity = "simplified"
            lines = [f"\\id {book.upper()}", "\\usfm 3.0"]
            for chapter in self.project.chapters():
                lines.append(f"\\c {chapter}")
                for verse in self.project.verses(chapter):
                    if verse == "front":
                        continue
                    lines.append(f"\\v {verse} {render(chapter, verse)}")
            content = "\n".join(lines) + "\n"
        # Aligned USFM declares its version. The parser says where the `\usfm`
        # header is, or where the `\id` line ends so one can be inserted (#91).
        headers = {h.tag.lower(): h for h in parse_usfm(content).headers}
        version = headers.get("usfm")
        if version is not None and version.offset >= 0:
            line_end = content.find("\n", version.offset)
            line_end = len(content) if line_end < 0 else line_end
            content = content[:version.offset] + "\\usfm 3.0" + content[line_end:]
        else:
            book_id = headers.get("id")
            insert_at = 0
            if book_id is not None and book_id.offset >= 0:
                line_end = content.find("\n", book_id.offset)
                insert_at = len(content) if line_end < 0 else line_end + 1
            content = content[:insert_at] + "\\usfm 3.0\n" + content[insert_at:]
        Path(output_path).write_text(content, encoding="utf-8")
        ledger = self._write_export_ledger(output_path)
        status = self.alignment_status()
        return {
            "written": True, "path": output_path, "bookId": book,
            "chapters": len(self.project.chapters()), "format": "usfm3-aligned",
            "fidelity": fidelity, "alignmentStatus": status["counts"],
            "unalignedVerses": unaligned,
            "gate": gate, "overridden": bool(gate and gate["blocking"]), "ledgerPath": ledger,
        }

    def _export_alignment_json(self, output_path: str) -> dict[str, Any]:
        summary = self.project.summary
        book = summary.book_id
        out: dict[str, Any] = {
            "bookId": book, "bookName": summary.book_name,
            "targetLanguage": summary.target_language,
            "chapters": {},
        }
        for chapter in self.project.chapters():
            chapter_out: dict[str, Any] = {}
            for verse in self.project.verses(chapter):
                alignment = self.project.load_verse_alignment(chapter, verse)
                chapter_out[verse] = {
                    "text": self.project.target_verse_text(chapter, verse),
                    "alignment": alignment.to_dict(),
                    "decisions": self.project.qa_decisions_for_verse(chapter, verse),
                }
            out["chapters"][chapter] = chapter_out
        Path(output_path).write_text(
            json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return {"written": True, "path": output_path, "bookId": book,
                "chapters": len(self.project.chapters()), "format": "alignment-json"}

    # -- versification ------------------------------------------------------

    def _book_verse_text_map(self, project: TranslationCoreProject) -> dict[str, str]:
        result: dict[str, str] = {}
        for chapter in project.chapters():
            for verse in project.verses(chapter):
                text = project.target_verse_text(chapter, verse)
                if text:
                    result[f"{chapter}:{verse}"] = text
        return result

    # -- settings ---------------------------------------------------------

    def get_settings(self) -> dict[str, Any]:
        return {
            "automaticUpdates": self.settings.automatic_updates,
            "provider": self.settings.provider,
            "apiBaseUrl": self.settings.api_base_url,
            "model": self.settings.model,
            # #473: per-task model and reasoning effort, complete (defaults
            # filled in), with `useOneModel` true meaning every task runs on
            # `model` at medium reasoning.
            "aiTasks": self.settings.ai_tasks,
            # #500: experiments on what the review request carries; every
            # flag false is the default request.
            "aiReview": self.settings.ai_review,
            # #492: the model the one-time upgrade switch replaced, or "".
            "reviewModelSwitchedFrom": self.settings.review_model_switched_from,
            "reviewerName": self.settings.reviewer_name,
            "reviewerNameUpdatedAt": self.settings.reviewer_name_updated_at,
            # The stable id to stamp on a write (#78). The UI used to send the
            # display name as `actorId`, so renaming yourself split your history
            # between two apparent actors. It sends this instead, and the engine
            # falls back to the same value when it is absent.
            "localUserId": self.current_actor_id(),
            "localUserRole": str(self.local_user().get("role") or Role.PROJECT_ADMIN.value),
            "needsUserChoice": self._needs_user_choice(),
            "reviewerMode": self.settings.reviewer_mode,
            "paratextUsername": self.settings.paratext_username,
            "paratextNavigation": self.settings.paratext_navigation,
            "logosNavigation": self.settings.logos_navigation,
            "triageHideThreshold": self.settings.triage_hide_threshold,
            "languageQaInlinePrecision": self.settings.language_qa_inline_precision,
            "languageQaInlineConfidence": self.settings.language_qa_inline_confidence,
            "languageQaLearnedFixes": self.settings.language_qa_learned_fixes,
            "referenceBible": self._reference_status(),
            "languageQaRelatedWords": self.settings.language_qa_related_words,
            "bookmarks": self.settings.bookmarks,
            "recentChapters": self.settings.recent_chapters,
            "hasApiKey": bool(self.settings.get_api_key()),
            # #506: `aiReady` is what a feature asks ("could a request be sent
            # now?"); `hasApiKey` stays the literal fact Settings shows.
            "aiReady": self._ai_ready(),
            "chatgpt": self.chatgpt_session.state(),
            "aiUsage": self.settings.get_ai_usage_totals(),
        }

    def _ai_model_settings_would_change(self, kwargs: dict[str, Any]) -> bool:
        """Whether a `settings.set` names a model or per-task choice different
        from the stored one. The Settings dialog sends its whole form on every
        Save, so presence alone says nothing."""
        if "model" in kwargs:
            wanted = str(kwargs["model"] or "").strip() or DEFAULT_REVIEW_MODEL
            if wanted != self.settings.model:
                return True
        value = kwargs.get("aiTasks")
        if isinstance(value, dict):
            current = self.settings.ai_tasks
            if "useOneModel" in value and value["useOneModel"] != current["useOneModel"]:
                return True
            tasks = value.get("tasks")
            for task, row in (tasks.items() if isinstance(tasks, dict) else ()):
                stored = current["tasks"].get(task)
                if stored is None or not isinstance(row, dict):
                    return True  # the setter refuses it with its own message
                if "model" in row and str(row.get("model") or "").strip() != stored["model"]:
                    return True
                if "reasoningEffort" in row and str(row.get("reasoningEffort") or "").strip().lower() != stored["reasoningEffort"]:
                    return True
        # #500: what the review request carries decides its cost and what the
        # model reads, so it is an admin's choice like the model itself.
        review = kwargs.get("aiReview")
        if isinstance(review, dict):
            current_review = self.settings.ai_review
            if any(key not in current_review or item != current_review[key] for key, item in review.items()):
                return True
        return False

    def set_settings(self, **kwargs) -> dict[str, Any]:
        # #492: the AI model decides what a chapter costs, so only a project
        # admin changes it. Refused before anything else in the call is saved.
        if self._ai_model_settings_would_change(kwargs):
            role = str(self.local_user().get("role") or Role.PROJECT_ADMIN.value)
            if role != Role.PROJECT_ADMIN.value:
                raise AuthorizationError(
                    "Only a project admin can change the AI model or the AI review options. "
                    "Ask an admin, or leave them as they are."
                )
        if "automaticUpdates" in kwargs:
            self.settings.automatic_updates = kwargs["automaticUpdates"]
        if "apiKey" in kwargs:
            self.settings.set_api_key(kwargs["apiKey"])
        if "provider" in kwargs:
            self.settings.provider = kwargs["provider"]
        if "apiBaseUrl" in kwargs:
            self.settings.api_base_url = kwargs["apiBaseUrl"]
        if "model" in kwargs:
            self.settings.model = kwargs["model"]
        if "aiTasks" in kwargs:
            # Validated and merged by the setter; a bad task name or effort
            # raises ValueError, which the dispatcher reports as a failure
            # like an invalid reviewerMode.
            self.settings.ai_tasks = kwargs["aiTasks"]
        if "aiReview" in kwargs:
            self.settings.ai_review = kwargs["aiReview"]
        if kwargs.get("resetAiUsage") is True:
            # #477: Settings > AI provider's Reset for the lifetime counter.
            self.settings.reset_ai_usage()
        if "reviewerName" in kwargs:
            self.settings.reviewer_name = kwargs["reviewerName"]
            # Keep the workspace users row in step immediately rather than at
            # the next project open (#78). The user_id never changes, so the
            # rename reaches every row this person has already written instead
            # of detaching them from their own history.
            self._local_user = None
            self.current_actor_id()
        if "reviewerMode" in kwargs:
            self.settings.reviewer_mode = kwargs["reviewerMode"]
        if "paratextNavigation" in kwargs:
            self.settings.paratext_navigation = bool(kwargs["paratextNavigation"])
        if "logosNavigation" in kwargs:
            self.settings.logos_navigation = bool(kwargs["logosNavigation"])
        if "triageHideThreshold" in kwargs:
            self.settings.triage_hide_threshold = kwargs["triageHideThreshold"]
        if "languageQaInlinePrecision" in kwargs:
            self.settings.language_qa_inline_precision = kwargs["languageQaInlinePrecision"]
        if "languageQaInlineConfidence" in kwargs:
            self.settings.language_qa_inline_confidence = kwargs["languageQaInlineConfidence"]
        if "languageQaLearnedFixes" in kwargs:
            self.settings.language_qa_learned_fixes = bool(kwargs["languageQaLearnedFixes"])
        if "languageQaRelatedWords" in kwargs:
            self.settings.language_qa_related_words = bool(kwargs["languageQaRelatedWords"])
        if "bookmarks" in kwargs:
            self.settings.bookmarks = self._valid_places(kwargs["bookmarks"], "bookmarks", self.BOOKMARKS_MAX, True)
        if "recentChapters" in kwargs:
            self.settings.recent_chapters = self._valid_places(
                kwargs["recentChapters"], "recentChapters", self.RECENT_CHAPTERS_MAX, False)
        self._configure_language_qa()
        self._navigation.configure(
            paratext=self.settings.paratext_navigation,
            logos=self.settings.logos_navigation,
        )
        return self.get_settings()

    BOOKMARKS_MAX = 200
    RECENT_CHAPTERS_MAX = 20
    PLACE_LABEL_MAX = 200

    @classmethod
    def _valid_places(cls, value: Any, name: str, cap: int, with_verse: bool) -> list[dict[str, Any]]:
        """Bookmarks (a verse) or recent chapters, newest first. A place is
        `{collection, book, chapter[, verse], label, ts}`; `collection` is the
        open collection's id (or the project path), so a list can span projects
        and each shows only its own. A repeat keeps its first (newest) entry,
        and the list is cut to `cap`."""
        if not isinstance(value, list):
            raise ProjectError(f"{name} must be a list")
        out: list[dict[str, Any]] = []
        seen: set[tuple[str, ...]] = set()
        for place in value:
            if not isinstance(place, dict):
                raise ProjectError(f"each of {name} must be an object")
            fields = {k: place.get(k) for k in ("collection", "book", "chapter", "verse", "label", "ts")}
            for key in ("collection", "book", "chapter") + (("verse",) if with_verse else ()):
                if not isinstance(fields[key], str) or not fields[key].strip():
                    raise ProjectError(f"each of {name} needs a non-empty {key}")
            label = fields["label"] if isinstance(fields["label"], str) else ""
            clean = {"collection": fields["collection"], "book": fields["book"].lower(),
                     "chapter": fields["chapter"], "label": label[:cls.PLACE_LABEL_MAX],
                     "ts": fields["ts"] if isinstance(fields["ts"], str) else ""}
            if with_verse:
                clean["verse"] = fields["verse"]
            identity = (clean["collection"], clean["book"], clean["chapter"], clean.get("verse", ""))
            if identity in seen:
                continue
            seen.add(identity)
            out.append(clean)
        return out[:cap]

    def _configure_language_qa(self) -> None:
        """Hand the reviewer's Language QA preferences to the manager. The inline
        threshold is read per request, so nothing is rescanned."""
        self._language_qa.configure(inline_precision=self.settings.language_qa_inline_precision,
                                    inline_confidence=self.settings.language_qa_inline_confidence,
                                    learned_fixes=self.settings.language_qa_learned_fixes)

    def _require_project(self) -> None:
        if not self.project:
            raise ProjectError("No project open — call project.open first")

    # -- terminology ----------------------------------------------------

    def terminology_list(self) -> dict[str, Any]:
        self._require_project()
        return {"rules": self.project.terminology_rules()}

    def terminology_record(
        self, concept_id: str, approved_renderings: list[str] | None = None,
        rejected_renderings: list[str] | None = None, overwrite: bool = False, *,
        allowed_alternatives: list[str] | None = None,
        inflected_forms: dict[str, list[str]] | None = None, match_mode: str = "exact",
    ) -> dict[str, Any]:
        """Add a termbase rule from the Settings pane. A rule that already
        exists for this concept is never replaced silently: without
        `overwrite`, nothing is written and the existing rule comes back as
        `conflict`, so the pane can ask first."""
        self._require_project()
        existing = next((rule for rule in self.project.terminology_rules()
                         if str(rule.get("conceptId", "")) == concept_id), None)
        if existing is not None and not overwrite:
            return {"rules": self.project.terminology_rules(), "conflict": existing}
        self.project.record_terminology_rule(
            concept_id, approved_renderings=approved_renderings,
            allowed_alternatives=allowed_alternatives,
            rejected_renderings=rejected_renderings,
            username=self.settings.reviewer_name or "Bridge Reviewer",
            inflected_forms=inflected_forms, match_mode=match_mode,
        )
        # #171 desktop testing: a rule added here has no chapter-file change
        # for Language QA's idle-refresh to notice on its own, unlike an edit
        # or a decision -- without this it would sit invisible until
        # something unrelated triggered a rescan (same bug class as
        # decide_verse not invalidating, fixed 2026-09-23 in 3a095c0).
        self._language_qa.invalidate_all()
        return {"rules": self.project.terminology_rules()}

    # -- protocol dispatch --------------------------------------------------

    # -- project sessions (#79) ---------------------------------------------
    #
    # The per-project state a request runs against. The desktop has one
    # session ("") and never names it; a hub client names its own, so two
    # clients on two projects do not clobber each other's open project. The
    # workspace (settings, registry, users, job managers, the whole-book
    # caches, which are keyed by project path already) is shared. Switching
    # waits for an in-flight semantic build, because the build thread writes
    # into the active session's fields (#112 step two).
    _SESSION_FIELDS = (
        "project", "_passage_semantic_runtime_value", "_semantic_build_done", "_semantic_build_thread",
        "_passage_semantic_status", "_correction_application_service",
        "_correction_affected_analysis_service", "_correction_verification_service",
        "_cross_verse_index_key", "_cross_verse_index",
    )

    def _fresh_session_state(self) -> dict[str, Any]:
        done = threading.Event()
        done.set()
        return {
            "project": None, "_passage_semantic_runtime_value": None, "_semantic_build_done": done,
            "_semantic_build_thread": None,
            "_passage_semantic_status": {"available": False, "readOnly": True, "state": "NO_PROJECT"},
            "_correction_application_service": None, "_correction_affected_analysis_service": None,
            "_correction_verification_service": None, "_cross_verse_index_key": None, "_cross_verse_index": {},
        }

    def _activate_session(self, key: str) -> None:
        active = getattr(self, "_active_session", "")
        if key == active:
            return
        self._await_semantic_runtime()
        sessions = self.__dict__.setdefault("_sessions", {})
        sessions[active] = {name: getattr(self, name) for name in self._SESSION_FIELDS}
        state = sessions.pop(key, None) or self._fresh_session_state()
        for name, value in state.items():
            setattr(self, name, value)
        self._active_session = key
        runtime = self._passage_semantic_runtime_value
        if runtime is not None:
            self._analysis_jobs.bind_runtime(runtime)

    def session_keys(self) -> list[str]:
        """The sessions this engine holds, the active one included."""
        held = set(self.__dict__.get("_sessions", {}))
        held.add(getattr(self, "_active_session", ""))
        return sorted(held)

    # The Language QA scan is one background worker bound to one book, the
    # desktop's (its manager is not per session); a hub session gets a clear
    # refusal rather than another session's findings.
    _DEFAULT_SESSION_ONLY_PREFIXES = ("languageQa.",)

    def handle_request_as(self, request: EngineRequest, user: dict[str, Any] | None) -> EngineResponse:
        """The hub's entry (#80): run one request as `user` (the device token's
        user, with its role), so `authorize()` and every actor stamp see that
        user. `None` is the local user, as over stdio."""
        if user is None:
            return self.handle_request(request)
        self._request_user = {"userId": str(user.get("userId") or ""),
                              "displayName": str(user.get("displayName") or ""),
                              "role": str(user.get("role") or "")}
        try:
            return self.handle_request(request)
        finally:
            self._request_user = None

    def handle_request(self, request: EngineRequest) -> EngineResponse:
        started = time.perf_counter()
        session = str(getattr(request, "session", "") or "")
        if session and request.method.startswith(self._DEFAULT_SESSION_ONLY_PREFIXES):
            return EngineResponse.fail(
                request.id, "session_unsupported",
                f"{request.method} runs only in the desktop session; the Language QA scan is bound to one book.",
            )
        try:
            self._activate_session(session)
        except Exception as exc:  # noqa: BLE001
            return EngineResponse.fail(request.id, "internal_error", f"Could not switch session: {exc}")
        rebind_path = str(getattr(self.project, "path", "") or "")
        if not session and rebind_path and rebind_path in self._language_qa_rebind_paths:
            # #277: a hub pull rewrote this book's overrides file.
            self._language_qa_rebind_paths.discard(rebind_path)
            try:
                self._bind_language_qa(self.project)
            except Exception as exc:  # noqa: BLE001
                _trace(f"language QA rebind after a pull failed: {exc}")
        try:
            # #450: detached review windows share the desktop session. Check on
            # the dispatcher thread, not in a webview before a project.open can
            # overtake the request. This is a precondition, never another writer.
            if "_expectedProjectPath" in request.params:
                expected = request.params["_expectedProjectPath"]
                if (not isinstance(expected, str) or not expected or not self.project
                        or not self._is_open_project_path(expected)):
                    return EngineResponse.fail(
                        request.id, "project_changed",
                        "The open book changed. Reopen this panel before continuing.",
                    )
            return self._handle_request(request)
        finally:
            # One line per RPC that held the dispatcher for 100ms or more, so the
            # engine log says which request made the UI wait (check_timing).
            elapsed = time.perf_counter() - started
            if elapsed >= 0.1:
                _trace(f"rpc {request.method} took {elapsed * 1000:.0f}ms")
            self._release_thread_db_handles()

    def _is_open_project_path(self, requested: str) -> bool:
        """Whether a Language QA request's `projectPath` names the open project,
        compared canonically. Path.resolve() is several filesystem calls, each
        a GIL handover that waits behind a running scan, and every Language QA
        request made two. The same string as the project's own path needs
        none; the project's side is resolved once per project path (`project.open`
        has already resolved it), so a request in another spelling pays one."""
        own = str(self.project.path)
        if requested == own:
            return True
        cached = getattr(self, "_open_project_path_key", None)
        if cached is None or cached[0] != own:
            cached = (own, canonical_path_key(own))
            self._open_project_path_key = cached
        return canonical_path_key(requested) == cached[1]

    def _release_thread_db_handles(self) -> None:
        """#113: the dispatcher's connections are reused within a request and
        released after it, so between requests nothing holds the database
        files -- a backup restore or a project delete can replace them as it
        always could. A job thread's connections are its own."""
        # The non-blocking value: while the build is in flight (#112 step two)
        # this thread holds nothing of the runtime's, and waiting here would
        # make every read wait for the build.
        for holder in (self.project, self._passage_semantic_runtime_value):
            if holder is None:
                continue
            try:
                holder.release_thread_db_handles()
            except Exception:  # noqa: BLE001
                pass

    def _close_project_db_handles(self) -> None:
        """Before the open project is replaced or its files deleted (#113)."""
        for holder in (self.passage_semantic_runtime, self.project):
            if holder is None:
                continue
            try:
                holder.close()
            except Exception:  # noqa: BLE001
                pass

    def _handle_request(self, request: EngineRequest) -> EngineResponse:
        self._language_qa.touch()
        try:
            m, p = request.method, request.params
            self._authorize(m, p)

            if m in {Methods.LANGUAGE_QA_STATUS, Methods.LANGUAGE_QA_PAUSE, Methods.LANGUAGE_QA_INLINE,
                     Methods.LANGUAGE_QA_HISTORY, Methods.LANGUAGE_QA_VERSE, Methods.LANGUAGE_QA_SET_PACK,
                     Methods.LANGUAGE_QA_LEARNED_LIST, Methods.LANGUAGE_QA_LEARNED_FORGET,
                     Methods.LANGUAGE_QA_LEARNED_RESTORE, Methods.LANGUAGE_QA_SCOPE_FIND,
                     Methods.LANGUAGE_QA_SCOPE_APPLY, Methods.LANGUAGE_QA_BATCH_UNDO, Methods.LANGUAGE_QA_BATCHES,
                     Methods.LANGUAGE_QA_FLAGS_LIST, Methods.LANGUAGE_QA_FLAGS_ADD, Methods.LANGUAGE_QA_FLAGS_UPDATE,
                     Methods.LANGUAGE_QA_FLAGS_DELETE, Methods.LANGUAGE_QA_WORDS_ADD, Methods.LANGUAGE_QA_WORDS_LIST,
                     Methods.LANGUAGE_QA_REVIEW_PREVIEW, Methods.LANGUAGE_QA_REVIEW_APPLY,
                     Methods.LANGUAGE_QA_BOOK_WORDS, Methods.LANGUAGE_QA_OCCURRENCES, Methods.LANGUAGE_QA_REFERENCE,
                     Methods.LANGUAGE_QA_SET_REFERENCE,
                     Methods.LANGUAGE_QA_RELATED, Methods.LANGUAGE_QA_CHECKER_SETTINGS_GET,
                     Methods.LANGUAGE_QA_CHECKER_SETTINGS_SET,
                     Methods.LANGUAGE_QA_QUOTATION_RULES_GET, Methods.LANGUAGE_QA_QUOTATION_RULES_SET}:
                self._require_project()
                # Compared canonically, not as strings. `project.open` resolves
                # the path it is given, so a caller echoing back the path *it*
                # used is rejected whenever the two spellings differ: an 8.3
                # short name on Windows (`REVANT~1` vs `Revant C Idikulay`, which
                # is what `tempfile` hands out), a symlinked temp root, or a
                # difference in case. That is what failed the Language QA
                # latency gate in CI while every UI path worked, because the UI
                # only ever echoes a path the engine itself produced.
                if not self._is_open_project_path(str(p.get("projectPath") or "")):
                    raise ProjectError("Language QA request belongs to a different project.")
                if m in {Methods.LANGUAGE_QA_LEARNED_LIST, Methods.LANGUAGE_QA_LEARNED_FORGET,
                         Methods.LANGUAGE_QA_LEARNED_RESTORE}:
                    result = self.language_qa_learned(m.rsplit(".", 1)[1], p)
                elif m in {Methods.LANGUAGE_QA_WORDS_ADD, Methods.LANGUAGE_QA_WORDS_LIST}:
                    result = self.language_qa_words(m.rsplit(".", 1)[1], p)
                elif m == Methods.LANGUAGE_QA_BOOK_WORDS:
                    result = self.language_qa_book_words(p)
                elif m == Methods.LANGUAGE_QA_OCCURRENCES:
                    result = self.language_qa_occurrences(p)
                elif m == Methods.LANGUAGE_QA_REFERENCE:
                    result = self.language_qa_reference(p)
                elif m == Methods.LANGUAGE_QA_SET_REFERENCE:
                    result = self.language_qa_set_reference(p)
                elif m == Methods.LANGUAGE_QA_RELATED:
                    result = self.language_qa_related(p)
                elif m in {Methods.LANGUAGE_QA_QUOTATION_RULES_GET, Methods.LANGUAGE_QA_QUOTATION_RULES_SET}:
                    result = self.language_qa_quotation_rules(m.rsplit('.', 1)[1], p)
                elif m in {Methods.LANGUAGE_QA_FLAGS_LIST, Methods.LANGUAGE_QA_FLAGS_ADD,
                           Methods.LANGUAGE_QA_FLAGS_UPDATE, Methods.LANGUAGE_QA_FLAGS_DELETE}:
                    result = self.language_qa_flags(m.rsplit(".", 1)[1], p)
                elif m in {Methods.LANGUAGE_QA_REVIEW_PREVIEW, Methods.LANGUAGE_QA_REVIEW_APPLY}:
                    result = self.language_qa_review_import(m == Methods.LANGUAGE_QA_REVIEW_APPLY, p)
                elif m == Methods.LANGUAGE_QA_SCOPE_FIND:
                    result = self.language_qa_scope_find(p)
                elif m == Methods.LANGUAGE_QA_SCOPE_APPLY:
                    result = self.language_qa_scope_apply(p)
                elif m == Methods.LANGUAGE_QA_BATCH_UNDO:
                    result = self.language_qa_batch_undo(p)
                elif m == Methods.LANGUAGE_QA_BATCHES:
                    limit = p.get("limit", 50)
                    if not isinstance(limit, int) or limit < 1:
                        raise ProjectError("limit must be a positive integer when given")
                    result = {"batches": self.project.language_qa_batches()[:min(limit, 200)]}
                elif m in {Methods.LANGUAGE_QA_CHECKER_SETTINGS_GET, Methods.LANGUAGE_QA_CHECKER_SETTINGS_SET}:
                    result = self.language_qa_checker_settings(m.rsplit(".", 1)[1], p)
                elif m == Methods.LANGUAGE_QA_SET_PACK:
                    # The project's Language QA setting (Settings > Language QA):
                    # "auto", "off", or a registered pack. Rebinding starts a pass
                    # with the new pack; nothing else about the project changes.
                    pack = p.get("pack")
                    allowed = {"auto", "off"} | {entry["pack"] for entry in available_language_packs()}
                    if not isinstance(pack, str) or pack not in allowed:
                        raise ProjectError(f"pack must be one of {sorted(allowed)}")
                    self.project.set_language_qa_pack(pack)
                    self._bind_language_qa(self.project)
                    result = self._language_qa.status(limit=0)
                elif m == Methods.LANGUAGE_QA_PAUSE:
                    if not isinstance(p.get("paused"), bool):
                        raise ProjectError("paused must be a boolean")
                    result = self._language_qa.pause(p["paused"])
                elif m == Methods.LANGUAGE_QA_INLINE:
                    chapter = p.get("chapter")
                    if chapter is not None and not isinstance(chapter, str):
                        raise ProjectError("chapter must be a string when given")
                    result = self._language_qa.inline(chapter=chapter)
                elif m == Methods.LANGUAGE_QA_VERSE:
                    chapter, verse = p.get("chapter"), p.get("verse")
                    if not isinstance(chapter, str) or not isinstance(verse, str):
                        raise ProjectError("chapter and verse must be strings")
                    result = self._language_qa.verse(chapter, verse)
                elif m == Methods.LANGUAGE_QA_HISTORY:
                    chapter, verse, finding_id = p.get("chapter"), p.get("verse"), p.get("findingId")
                    if not isinstance(chapter, str) or not isinstance(verse, str):
                        raise ProjectError("chapter and verse must be strings")
                    if finding_id is not None and not isinstance(finding_id, str):
                        raise ProjectError("findingId must be a string when given")
                    result = {"chapter": chapter, "verse": verse, "findingId": finding_id,
                              "entries": self.project.language_qa_decision_history(chapter, verse, finding_id)}
                else:
                    view = p.get("view", "findings")
                    if view not in {"findings", "recheck", "falsePositives"}:
                        raise ProjectError("view must be findings, recheck or falsePositives")
                    chapter, categories = p.get("chapter"), p.get("categories")
                    if chapter is not None and not isinstance(chapter, str):
                        raise ProjectError("chapter must be a string when given")
                    if categories is not None and (not isinstance(categories, list)
                                                   or not all(isinstance(c, str) for c in categories)):
                        raise ProjectError("categories must be a list of strings when given")
                    result = self._language_qa.status(offset=p.get("offset", 0), limit=p.get("limit", 0), view=view,
                                                      chapter=chapter, categories=categories)
                return EngineResponse.ok(request.id, result=result)

            if m == Methods.PING:
                return EngineResponse.ok(request.id, result={"pong": True})
            if m == Methods.ENGINE_INFO:
                return EngineResponse.ok(request.id, result=self.info())
            if m == Methods.PROJECT_OPEN:
                return EngineResponse.ok(request.id, result=self.open_project(
                    p["path"], p.get("projectId", ""),
                    await_semantic=bool(p.get("awaitSemantic", False)),
                    prepare_in_background=bool(p.get("prepareInBackground", False)),
                ))
            if m == Methods.PROJECT_LIST:
                return EngineResponse.ok(request.id, result=self.list_projects())
            if m == Methods.PROJECT_LIST_BOOK_PROGRESS:
                return EngineResponse.ok(request.id, result=self.list_book_progress())
            if m == Methods.PROJECT_FORGET:
                return EngineResponse.ok(request.id, result=self.forget_project(p.get("projectId", "")))
            if m == Methods.USERS_LIST:
                return EngineResponse.ok(request.id, result=self.users_list())
            if m == Methods.USERS_CREATE:
                return EngineResponse.ok(request.id, result=self.users_create(
                    str(p.get("displayName") or ""), str(p.get("role") or ""),
                ))
            if m == Methods.USERS_RENAME:
                return EngineResponse.ok(request.id, result=self.users_rename(
                    str(p.get("userId") or ""), str(p.get("displayName") or ""),
                ))
            if m == Methods.USERS_DEACTIVATE:
                return EngineResponse.ok(request.id, result=self.users_deactivate(str(p.get("userId") or "")))
            if m == Methods.USERS_SET_ROLE:
                return EngineResponse.ok(request.id, result=self.users_set_role(
                    str(p.get("userId") or ""), str(p.get("role") or ""),
                ))
            if m == Methods.TEAM_ROLES:
                return EngineResponse.ok(request.id, result=self.team_roles())
            if m == Methods.TEAM_SET_ROLE:
                role = p.get("role")
                if role is not None and not isinstance(role, str):
                    raise ProjectError("role must be a role name or null")
                return EngineResponse.ok(request.id, result=self.team_set_role(
                    str(p.get("userId") or ""), role or None))
            if m == Methods.HUB_STATUS:
                return EngineResponse.ok(request.id, result=self.hub_status())
            if m == Methods.HUB_JOIN:
                return EngineResponse.ok(request.id, result=self.hub_join(
                    str(p.get("url") or ""), str(p.get("joinCode") or ""), str(p.get("displayName") or ""),
                ))
            if m == Methods.HUB_LEAVE:
                return EngineResponse.ok(request.id, result=self.hub_leave())
            if m == Methods.HUB_LINK:
                return EngineResponse.ok(request.id, result=self.hub_link())
            if m == Methods.HUB_SYNC_NOW:
                return EngineResponse.ok(request.id, result=self.hub_sync_now())
            if m == Methods.HUB_CONFLICTS:
                return EngineResponse.ok(request.id, result=self.hub_conflicts())
            if m == Methods.HUB_START:
                return EngineResponse.ok(request.id, result=self.hub_start(
                    str(p.get("host") or "0.0.0.0"), int(p.get("port") or self.HUB_DEFAULT_PORT),
                    str(p.get("dataDir") or ""),
                ))
            if m == Methods.HUB_STOP:
                return EngineResponse.ok(request.id, result=self.hub_stop())
            if m == Methods.HUB_PROBE:
                return EngineResponse.ok(request.id, result=self.hub_probe(str(p.get("url") or "")))
            if m == Methods.HUB_RESOLVE_CONFLICT:
                return EngineResponse.ok(request.id, result=self.hub_resolve_conflict(
                    int(p.get("conflictId") or 0), str(p.get("resolution") or ""),
                ))
            if m == Methods.ASSIGNMENTS_LIST:
                return EngineResponse.ok(request.id, result=self.assignments_list())
            if m == Methods.ASSIGNMENTS_SET:
                return EngineResponse.ok(request.id, result=self.assignments_set(
                    str(p.get("chapter") or ""), str(p.get("userId") or ""),
                ))
            if m == Methods.ASSIGNMENTS_CLEAR:
                return EngineResponse.ok(request.id, result=self.assignments_clear(str(p.get("chapter") or "")))
            if m == Methods.USERS_SET_CURRENT:
                return EngineResponse.ok(request.id, result=self.users_set_current(str(p.get("userId") or "")))
            if m == Methods.PROJECT_RENAME:
                return EngineResponse.ok(request.id, result=self.rename_project(
                    p.get("projectId", ""), str(p.get("name") or ""),
                ))
            if m == Methods.PROJECT_ARCHIVE:
                return EngineResponse.ok(request.id, result=self.set_project_archived(p.get("projectId", ""), True))
            if m == Methods.PROJECT_UNARCHIVE:
                return EngineResponse.ok(request.id, result=self.set_project_archived(p.get("projectId", ""), False))
            if m == Methods.PROJECT_DELETE:
                return EngineResponse.ok(request.id, result=self.delete_project(p.get("projectId", "")))
            if m == Methods.PROJECT_SCAN:
                return EngineResponse.ok(request.id, result=self.scan_project())
            if m == Methods.PROJECT_REPORT:
                return EngineResponse.ok(request.id, result=self.build_project_report())
            if m == Methods.PROJECT_COLLECTION_REPORT:
                return EngineResponse.ok(request.id, result=self.build_collection_report())
            if m == Methods.REPORT_GENERATE:
                return EngineResponse.ok(request.id, result=self.start_qa_report())
            if m == Methods.REPORT_STATUS:
                return EngineResponse.ok(request.id, result=self.qa_report_status(p.get("jobId", "")))
            if m == Methods.REPORT_GET:
                return EngineResponse.ok(request.id, result=self.qa_report_get(p.get("jobId", "")))
            if m == Methods.REPORT_CANCEL:
                return EngineResponse.ok(request.id, result=self.cancel_qa_report(p.get("jobId", "")))
            if m == Methods.REPORT_EXPORT:
                return EngineResponse.ok(request.id, result=self.export_qa_report(
                    p.get("outputPath", ""), p.get("format", "csv"),
                    p.get("rows", []), p.get("columns"),
                ))
            if m == Methods.TRIAGE_RUN:
                return EngineResponse.ok(request.id, result=self.start_triage(
                    p.get("book", ""), bool(p.get("force", False)),
                ))
            if m == Methods.TRIAGE_STATUS:
                return EngineResponse.ok(request.id, result=self.triage_status(p.get("jobId", "")))
            if m == Methods.TRIAGE_CANCEL:
                return EngineResponse.ok(request.id, result=self.cancel_triage(p.get("jobId", "")))
            if m == Methods.TRIAGE_OVERRIDE:
                return EngineResponse.ok(request.id, result=self.override_triage(
                    p.get("book", ""), p.get("hash", ""), p.get("verdict", ""),
                ))
            if m == Methods.TRIAGE_CLEAR:
                return EngineResponse.ok(request.id, result=self.clear_triage(p.get("book", "")))
            if m == Methods.TRIAGE_RESULTS:
                return EngineResponse.ok(request.id, result=self.triage_results(p.get("book", "")))
            if m == Methods.PROJECT_INSPECT_IMPORT:
                return EngineResponse.ok(request.id, result=self.inspect_project_import(
                    p["path"], p.get("metadata"), p.get("selectedBookIds"),
                ))
            if m == Methods.PROJECT_IMPORT:
                return EngineResponse.ok(request.id, result=self.import_project(
                    p["path"], p.get("metadata", {}), p.get("destinationRoot", ""),
                    bool(p.get("allowDuplicate", False)), p.get("selectedBookIds"),
                ))
            if m == Methods.PROJECT_IMPORT_START:
                return EngineResponse.ok(request.id, result=self.start_import(
                    p["path"], p.get("metadata", {}), p.get("destinationRoot", ""),
                    bool(p.get("allowDuplicate", False)), p.get("selectedBookIds"),
                ))
            if m == Methods.PROJECT_INSPECT_ADD_BOOKS:
                return EngineResponse.ok(request.id, result=self.inspect_add_books(
                    str(p.get("projectId") or ""), p.get("paths") or [],
                ))
            if m == Methods.PROJECT_ADD_BOOKS_START:
                return EngineResponse.ok(request.id, result=self.start_add_books(
                    str(p.get("projectId") or ""), p.get("paths") or [], p.get("replaceBookIds"),
                ))
            if m == Methods.PROJECT_IMPORT_STATUS:
                return EngineResponse.ok(request.id, result=self.import_status(p.get("jobId", "")))
            if m == Methods.PROJECT_IMPORT_CANCEL:
                return EngineResponse.ok(request.id, result=self.cancel_import(p.get("jobId", "")))
            if m == Methods.CHAPTER_VERSES:
                return EngineResponse.ok(request.id, result={"verses": self.chapter_verses(p["chapter"])})
            if m == Methods.CHAPTER_VERSE_DATA:
                return EngineResponse.ok(request.id, result=self.get_chapter_verse_data(p["chapter"]))
            if m == Methods.HOUSESTYLE_LIST:
                return EngineResponse.ok(request.id, result=self.housestyle_list())
            if m == Methods.HOUSESTYLE_NAME_SUGGESTIONS:
                return EngineResponse.ok(request.id, result=self.housestyle_name_suggestions())
            if m == Methods.HOUSESTYLE_RECORD:
                if not isinstance(p.get("entry"), dict):
                    raise ProjectError("entry must be an object")
                return EngineResponse.ok(request.id, result=self.housestyle_record(p["entry"]))
            if m == Methods.HOUSESTYLE_SET_STATE:
                return EngineResponse.ok(request.id, result=self.housestyle_set_state(
                    str(p.get("key") or ""), str(p.get("state") or "")))
            if m == Methods.HOUSESTYLE_EXPORT:
                return EngineResponse.ok(request.id, result=self.housestyle_export(str(p["outputPath"])))
            if m == Methods.HOUSESTYLE_IMPORT:
                return EngineResponse.ok(request.id, result=self.housestyle_import(str(p["inputPath"])))
            if m == Methods.COLLECTION_RUN_CHECKS:
                checks = p.get("checks")
                if checks is not None and not (isinstance(checks, list) and all(isinstance(c, str) for c in checks)):
                    raise ProjectError("checks must be a list of check names")
                return EngineResponse.ok(request.id, result=self.start_collection_checks(
                    checks=checks, force=bool(p.get("force", False))))
            if m == Methods.COLLECTION_QA_STATUS:
                return EngineResponse.ok(request.id, result=self.collection_check_status(str(p.get("jobId", ""))))
            if m == Methods.COLLECTION_PAUSE_CHECKS:
                if not isinstance(p.get("paused"), bool):
                    raise ProjectError("paused must be a boolean")
                return EngineResponse.ok(request.id, result=self._collection_jobs.pause(
                    p["paused"], str(p.get("jobId", ""))))
            if m == Methods.COLLECTION_CANCEL_CHECKS:
                return EngineResponse.ok(request.id, result=self._collection_jobs.cancel(str(p.get("jobId", ""))))
            if m == Methods.PROOFREADING_PREFLIGHT:
                return EngineResponse.ok(request.id, result=self._proofreading.preflight())
            if m == Methods.PROOFREADING_SET_REFERENCE:
                return EngineResponse.ok(request.id, result=self._proofreading.set_reference(p.get("folder")))
            if m == Methods.PROOFREADING_START:
                if self._collection_jobs.active() or self._check_jobs.active():
                    raise ProofreadingJobConflict("Wait for the running check to finish.")
                return EngineResponse.ok(request.id, result=self._proofreading.start(
                    p.get("books"), force=bool(p.get("force", False))))
            if m == Methods.PROOFREADING_STATUS:
                return EngineResponse.ok(request.id, result=self._proofreading.status(str(p.get("jobId", ""))))
            if m == Methods.PROOFREADING_PAUSE:
                if not isinstance(p.get("paused"), bool):
                    raise ProjectError("paused must be a boolean")
                return EngineResponse.ok(request.id, result=self._proofreading.pause(
                    p["paused"], str(p.get("jobId", ""))))
            if m == Methods.PROOFREADING_CANCEL:
                return EngineResponse.ok(request.id, result=self._proofreading.cancel(str(p.get("jobId", ""))))
            if m == Methods.PROOFREADING_REPORT:
                return EngineResponse.ok(request.id, result=self._proofreading.report())
            if m == Methods.PROOFREADING_ROWS:
                return EngineResponse.ok(request.id, result=self._proofreading.rows(str(p.get("bookId", ""))))
            if m == Methods.PROOFREADING_EXPORT:
                return EngineResponse.ok(request.id, result=self._proofreading.export(
                    str(p.get("outputPath", "")), str(p.get("format", "csv")), p.get("books")))
            if m == Methods.PROOFREADING_DECIDE:
                return EngineResponse.ok(request.id, result=self._proofreading.decide(
                    p.get("findingId"), p.get("decision")))
            if m == Methods.PRINT_PREVIEW_START:
                return EngineResponse.ok(request.id, result=self._print_preview.start(p))
            if m == Methods.PRINT_PREVIEW_STATUS:
                return EngineResponse.ok(request.id, result=self._print_preview.status(str(p.get("jobId", ""))))
            if m == Methods.PRINT_PREVIEW_CANCEL:
                return EngineResponse.ok(request.id, result=self._print_preview.cancel(str(p.get("jobId", ""))))
            if m == Methods.PRINT_PREVIEW_PAGE:
                return EngineResponse.ok(request.id, result=self._print_preview.page(
                    str(p.get("jobId", "")), p.get("page")))
            if m == Methods.PRINT_PREVIEW_SAVE_PDF:
                return EngineResponse.ok(request.id, result=self._print_preview.save_pdf(
                    str(p.get("jobId", "")), p.get("outputPath")))
            if m == Methods.PRINT_PREVIEW_FONTS:
                return EngineResponse.ok(request.id, result=self._print_preview.fonts())
            if m == Methods.PRINT_PREVIEW_ADD_FONT:
                return EngineResponse.ok(request.id, result=self._print_preview.add_font(p.get("path")))
            if m == Methods.PRINT_PREVIEW_REMOVE_FONT:
                return EngineResponse.ok(request.id, result=self._print_preview.remove_font(p.get("file")))
            if m == Methods.CHECKS_START:
                if self._collection_jobs.active():
                    raise CheckJobConflict("A collection QA run is in progress; wait for it or cancel it.")
                if self._proofreading.jobs.active():
                    raise CheckJobConflict("A proofreading run is in progress; wait for it or cancel it.")
                return EngineResponse.ok(request.id, result=self.start_check_job(
                    scope=p.get("scope", "chapter"),
                    chapters=p.get("chapters"),
                    checks=p.get("checks"),
                ))
            if m == Methods.CHECKS_STATUS:
                since = p.get("since")
                if since is not None and (isinstance(since, bool) or not isinstance(since, int) or since < 0):
                    raise ValueError("since must be a non-negative integer")
                return EngineResponse.ok(
                    request.id, result=self.check_job_status(p.get("jobId", ""), since),
                )
            if m == Methods.CHECKS_CANCEL:
                return EngineResponse.ok(
                    request.id, result=self.cancel_check_job(p.get("jobId", "")),
                )
            if m == Methods.CHECKS_RETRY:
                return EngineResponse.ok(
                    request.id, result=self.retry_check_job(p["jobId"]),
                )
            if m == Methods.VERSE_GET:
                return EngineResponse.ok(request.id, result=self.get_verse(p["chapter"], p["verse"]))
            if m == Methods.VERSE_RUN_CHECKS:
                if GREEK_ROOM_CHECK in (p.get("checks") or []) and self._collection_jobs.active():
                    raise CheckJobConflict("A collection QA run is in progress; wait for it or cancel it.")
                findings = self.run_verse_checks(p["chapter"], p["verse"], p.get("checks", ["local", "greekroom"]))
                return EngineResponse.ok(request.id, findings=findings)
            if m == Methods.VERSE_DECIDE:
                issue = p.get("issue")
                if issue is not None and not isinstance(issue, dict):
                    raise ProjectError("issue must be an object when given")
                result = self.decide_verse(p["chapter"], p["verse"], p["findingId"], p["status"],
                                           p.get("comment", ""), issue)
                return EngineResponse.ok(request.id, result=result)
            if m == Methods.VERSE_EDIT:
                result = self.edit_verse(p["chapter"], p["verse"], p["newText"],
                                         expected_old_text=p.get("expectedOldText"))
                return EngineResponse.ok(request.id, result=result)
            if m == Methods.VERSE_HISTORY:
                return EngineResponse.ok(request.id, result=self.verse_history(p))
            if m == Methods.VERSE_MARKUP:
                return EngineResponse.ok(request.id, result=self.verse_markup(p))
            if m == Methods.HEADING_EDIT:
                return EngineResponse.ok(request.id, result=self.edit_heading(p))
            if m == Methods.BOOK_INTRODUCTION:
                return EngineResponse.ok(request.id, result=self.book_introduction())
            if m == Methods.BOOK_INTRODUCTION_EDIT:
                return EngineResponse.ok(request.id, result=self.edit_introduction(p))
            if m == Methods.CHECK_LOAD_CHAPTER_FINDINGS:
                return EngineResponse.ok(request.id, result=self.load_chapter_findings(str(p["chapter"])))
            if m == Methods.CHECK_LIST_FOR_VERSE:
                return EngineResponse.ok(request.id, result=self.list_checks_for_verse(
                    p["chapter"], p["verse"],
                ))
            if m == Methods.CHECK_VALIDATE_SELECTION:
                return EngineResponse.ok(request.id, result=self.validate_check_selection(
                    p["chapter"], p["verse"], p["tool"], p["groupId"], p["checkId"],
                    p.get("selections", []), p.get("nothingToSelect", False),
                ))
            if m == Methods.CHECK_SAVE_SELECTION:
                return EngineResponse.ok(request.id, result=self.save_check_selection(
                    p["chapter"], p["verse"], p["tool"], p["groupId"], p["checkId"],
                    p.get("selections", []), p.get("nothingToSelect", False),
                    p.get("provenance", "human"), p.get("expectedFingerprint", ""),
                    p.get("metadata"),
                ))
            if m == Methods.CHECK_CLEAR_SELECTION:
                return EngineResponse.ok(request.id, result=self.clear_check_selection(
                    p["chapter"], p["verse"], p["tool"], p["groupId"], p["checkId"],
                    p.get("provenance", "human"), p.get("expectedFingerprint", ""),
                    p.get("metadata"),
                ))
            if m.startswith("alignment.resetChapter."):
                self._require_project()
                action = m.rsplit(".", 1)[-1]
                chapter = str(p.get("chapter", ""))
                if action == "status":
                    result = alignment_reset_jobs.view(alignment_reset_jobs.status(self.project))
                elif action == "preview":
                    result = alignment_reset_jobs.preview(self.project, chapter)
                    result.pop("data", None)
                elif action == "start":
                    try:
                        auto_job = self._auto_align_jobs.status()
                    except auto_align_jobs.AutoAlignJobNotFound:
                        auto_job = None
                    if auto_job and auto_job["state"] not in auto_align_jobs.TERMINAL_STATES:
                        raise AlignmentError("Wait for automatic alignment before resetting a chapter.")
                    if alignment_source_split.pending_split(self.project):
                        raise AlignmentError("Resume the interrupted source separation first.")
                    result = alignment_reset_jobs.start(self.project, chapter, str(p.get("token", "")))
                elif action == "step":
                    result = alignment_reset_jobs.step(self, str(p["jobId"]))
                elif action == "cancel":
                    result = alignment_reset_jobs.cancel(self.project, str(p["jobId"]))
                else:
                    raise AlignmentError("Unknown chapter reset action.")
                return EngineResponse.ok(request.id, result=result)
            if m.startswith("alignment.") and m not in {
                "alignment.get", "alignment.getRange", "alignment.status", "alignment.gapScan", "alignment.resetStatus",
                "alignment.backups", "alignment.autoAlign.status", "alignment.autoAlign.cancel", "alignment.autoAlign.verdict",
            } and self.project is not None and alignment_reset_jobs.status(self.project)["state"] == "running":
                raise AlignmentError("Finish or cancel the chapter reset before changing alignment.")
            if m.startswith("alignment.") and m not in {
                "alignment.get", "alignment.getRange", "alignment.status", "alignment.gapScan", "alignment.resetStatus",
                "alignment.backups", "alignment.autoAlign.status", "alignment.autoAlign.cancel", "alignment.autoAlign.verdict", "alignment.splitSource",
            } and self.project is not None:
                pending_split = alignment_source_split.pending_split(self.project)
                if pending_split:
                    raise AlignmentError(f"Resume source separation at {pending_split['chapter']}:{pending_split['verse']} first.")
            if m in {"alignment.resetVerse", "alignment.restoreReset", "alignment.resetStatus"}:
                self._require_project()
                if m == "alignment.resetStatus":
                    return EngineResponse.ok(request.id, result=alignment_reset.summary(self.project, str(p["chapter"]), str(p["verse"])))
                try:
                    active_job = self._auto_align_jobs.status()
                except auto_align_jobs.AutoAlignJobNotFound:
                    active_job = None
                if active_job and active_job["state"] not in auto_align_jobs.TERMINAL_STATES:
                    raise AlignmentError("Wait for the automatic alignment job to finish before resetting.")
                if m == "alignment.restoreReset":
                    result = alignment_reset.restore(self, str(p["chapter"]), str(p["verse"]))
                else:
                    result = alignment_reset.reset(self, str(p["chapter"]), str(p["verse"]), p["expectedOriginal"], expected_state_token=str(p["expectedStateToken"]))
                return EngineResponse.ok(request.id, result=result)
            if m.startswith("alignment.") and m not in {
                "alignment.get", "alignment.getRange", "alignment.status", "alignment.gapScan",
                "alignment.autoAlign.status", "alignment.autoAlign.cancel", "alignment.autoAlign.verdict",
                "alignment.backups", "alignment.resetVerse", "alignment.restoreReset", "alignment.resetStatus",
            } and self.project is not None:
                recovery = alignment_reset.record(self.project)
                if recovery and recovery["state"] in {"resetting", "restoring"}:
                    raise AlignmentError(f"Resume reset at {recovery['chapter']}:{recovery['verse']} before changing alignment.")
            if m == "alignment.splitSource":
                self._require_project()
                try:
                    active_job = self._auto_align_jobs.status()
                except auto_align_jobs.AutoAlignJobNotFound:
                    active_job = None
                if active_job and active_job["state"] not in auto_align_jobs.TERMINAL_STATES:
                    raise AlignmentError("Wait for automatic alignment before separating words.")
                return EngineResponse.ok(request.id, result=alignment_source_split.split(self,
                    str(p["chapter"]), str(p["verse"]), str(p["topId"]), str(p["direction"]), p["expectedOriginal"], bool(p.get("undo"))))
            if m == Methods.ALIGNMENT_GET:
                return EngineResponse.ok(
                    request.id, result=self.get_alignment(p["chapter"], p["verse"]),
                )
            if m == Methods.ALIGNMENT_GET_RANGE:
                return EngineResponse.ok(
                    request.id, result=self.get_alignment_range(p["chapter"], p.get("verses", [])),
                )
            if m == Methods.ALIGNMENT_GAP_SCAN:
                return EngineResponse.ok(request.id, result=self.gap_scan(p["chapter"]))
            if m == Methods.ALIGNMENT_CROSS_VERSE_PROPOSE:
                return EngineResponse.ok(request.id, result=self.propose_cross_verse(
                    p["chapter"], p.get("verses", []),
                ))
            if m == Methods.ALIGNMENT_CROSS_VERSE_AI_PROPOSE:
                return EngineResponse.ok(request.id, result=self.ai_propose_cross_verse(
                    p["chapter"], p.get("verses", []),
                ))
            if m == Methods.ALIGNMENT_CROSS_VERSE_LINK:
                return EngineResponse.ok(request.id, result=self.link_cross_verse(
                    p.get("source"), p.get("target"), p.get("origin", ""),
                    sources=p.get("sources"), targets=p.get("targets"),
                ))
            if m == Methods.ALIGNMENT_CROSS_VERSE_UNLINK:
                return EngineResponse.ok(request.id, result=self.unlink_cross_verse(
                    str(p.get("linkId") or ""), str(p.get("groupId") or ""),
                ))
            if m == Methods.ALIGNMENT_NULL_SET:
                return EngineResponse.ok(request.id, result=self.set_null_decision(p))
            if m == Methods.ALIGNMENT_NULL_CLEAR:
                return EngineResponse.ok(request.id, result=self.clear_null_decision(
                    str(p.get("decisionId") or ""),
                ))
            if m == Methods.ALIGNMENT_WINDOW_AUTO_ALIGN:
                return EngineResponse.ok(request.id, result=self.auto_align_window(
                    str(p.get("chapter") or ""), p.get("verses"), apply=bool(p.get("apply", True)),
                ))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_REVERT:
                return EngineResponse.ok(request.id, result=self.auto_align_revert(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                ))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_VERDICT:
                return EngineResponse.ok(request.id, result=self.auto_align_verdict(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                ))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_START:
                return EngineResponse.ok(request.id, result=self.start_auto_align_job(
                    str(p.get("scope") or "chapter"), p.get("chapters"), bool(p.get("apply", True)),
                    verses=p.get("verses"),
                ))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_STATUS:
                return EngineResponse.ok(request.id, result=self.auto_align_job_status(str(p.get("jobId") or "")))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_CANCEL:
                return EngineResponse.ok(request.id, result=self.cancel_auto_align_job(str(p.get("jobId") or "")))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_RETRY:
                return EngineResponse.ok(request.id, result=self.retry_auto_align_job(str(p.get("jobId") or "")))
            if m == Methods.ALIGNMENT_AUTO_ALIGN_ESTIMATE:
                return EngineResponse.ok(request.id, result=self.auto_align_estimate(
                    str(p.get("scope") or "chapter"), p.get("chapters"), verses=p.get("verses"),
                ))
            if m == Methods.LEXICON_GET_ENTRY:
                return EngineResponse.ok(
                    request.id, result=self.get_lexicon_entry(p.get("strong", ""), p.get("morph", "")),
                )
            if m == Methods.ALIGNMENT_STATUS:
                return EngineResponse.ok(
                    request.id, result=self.alignment_status(p.get("chapter", "")),
                )
            if m == Methods.ALIGNMENT_REALIGN:
                return EngineResponse.ok(request.id, result=self.realign_words(
                    p["chapter"], p["verse"], p.get("topIds", []), p.get("bottomIds", []),
                    p["expectedOriginal"],
                ))
            if m == Methods.ALIGNMENT_UNALIGN:
                return EngineResponse.ok(request.id, result=self.unalign_words(
                    p["chapter"], p["verse"], p.get("bottomIds", []), p["expectedOriginal"],
                ))
            if m == Methods.ALIGNMENT_SAVE:
                return EngineResponse.ok(request.id, result=self.save_alignment(
                    p["chapter"], p["verse"], p["alignment"], p["expectedOriginal"],
                ))
            if m == Methods.ALIGNMENT_COMPLETE:
                return EngineResponse.ok(
                    request.id, result=self.complete_alignment(p["chapter"], p["verse"]),
                )
            if m == Methods.ALIGNMENT_UNDO:
                return EngineResponse.ok(request.id, result=self.undo_alignment(
                    p["chapter"], p["verse"], p["expectedOriginal"],
                ))
            if m == Methods.ALIGNMENT_BACKUPS:
                context = self.get_alignment(p["chapter"], p["verse"])
                return EngineResponse.ok(request.id, result={"history": context["history"]})
            if m == Methods.ALIGNMENT_RESTORE:
                return EngineResponse.ok(request.id, result=self.undo_alignment(
                    p["chapter"], p["verse"], p["expectedOriginal"], p["historyId"],
                ))
            if m == Methods.SETTINGS_GET:
                return EngineResponse.ok(request.id, result=self.get_settings())
            if m == Methods.SETTINGS_SET:
                return EngineResponse.ok(request.id, result=self.set_settings(**p))
            if m == Methods.AI_CHATGPT_STATUS:
                return EngineResponse.ok(request.id, result=self.chatgpt_session.state())
            if m == Methods.AI_CHATGPT_SIGN_IN:
                return EngineResponse.ok(request.id, result=self.chatgpt_session.start_sign_in())
            if m == Methods.AI_CHATGPT_CANCEL_SIGN_IN:
                return EngineResponse.ok(request.id, result=self.chatgpt_session.cancel_sign_in())
            if m == Methods.AI_CHATGPT_SIGN_OUT:
                return EngineResponse.ok(request.id, result=self.chatgpt_session.sign_out())
            if m == Methods.AI_CHATGPT_MODELS:
                return EngineResponse.ok(request.id, result=self.chatgpt_models(bool(p.get("refresh"))))
            if m == Methods.TERMINOLOGY_LIST:
                return EngineResponse.ok(request.id, result=self.terminology_list())
            if m == Methods.TERMINOLOGY_RECORD:
                overwrite = p.get("overwrite", False)
                if not isinstance(overwrite, bool):
                    raise ProjectError("overwrite must be a boolean")
                inflected = p.get("inflectedForms")
                if inflected is not None and not isinstance(inflected, dict):
                    raise ProjectError("inflectedForms must be an object")
                return EngineResponse.ok(request.id, result=self.terminology_record(
                    p["conceptId"], p.get("approvedRenderings"), p.get("rejectedRenderings"), overwrite,
                    allowed_alternatives=p.get("allowedAlternatives"), inflected_forms=inflected,
                    match_mode=str(p.get("matchMode") or "exact"),
                ))
            if m == Methods.EXPORT_ALIGNED:
                return EngineResponse.ok(request.id, result=self.export_aligned(
                    p["outputPath"], override=p.get("override") is True))
            if m == Methods.EXPORT_NON_ALIGNED:
                return EngineResponse.ok(request.id, result=self.export_non_aligned(
                    p["outputPath"], override=p.get("override") is True))
            if m == Methods.ALIGNMENT_AI_PROPOSE:
                return EngineResponse.ok(request.id, result=self.propose_ai_alignment(
                    p["chapter"], p["verse"], p.get("mode", "gap_fill"),
                ))
            if m == Methods.ALIGNMENT_AI_APPLY_PROPOSAL:
                return EngineResponse.ok(request.id, result=self.apply_ai_alignment_proposal(
                    p["chapter"], p["verse"], p["proposal"], p["expectedOriginal"],
                ))
            if m == Methods.AI_REVIEW_START:
                # #528: books a proofreading run has finished are open for work
                # while it goes on, so this is no longer held by the app being
                # read-only. An AI review beside a run would draw on the same
                # provider and the same plan allowance: one at a time.
                if self._proofreading.jobs.active():
                    raise AIReviewJobConflict("A proofreading run is in progress; wait for it or cancel it.")
                return EngineResponse.ok(request.id, result=self.start_ai_review_job(
                    p.get("scope", "verse"), p.get("chapter", ""), p.get("verse", ""),
                    p.get("mode", ""),
                ))
            if m == Methods.AI_REVIEW_STATUS:
                return EngineResponse.ok(
                    request.id, result=self.ai_review_job_status(p.get("jobId", "")),
                )
            if m == Methods.AI_REVIEW_CANCEL:
                return EngineResponse.ok(
                    request.id, result=self.cancel_ai_review_job(p.get("jobId", "")),
                )
            if m == Methods.AI_REVIEW_RETRY:
                return EngineResponse.ok(
                    request.id, result=self.retry_ai_review_job(p["jobId"]),
                )
            if m == Methods.AI_REVIEW_LIST_CHAPTER:
                return EngineResponse.ok(
                    request.id, result=self.list_ai_reviews_for_chapter(p["chapter"]),
                )
            if m == Methods.PASSAGE_SEMANTIC_STATUS:
                return EngineResponse.ok(request.id, result=self.passage_semantic_status())
            if m == Methods.PASSAGE_SEMANTIC_PROJECT_METADATA:
                return EngineResponse.ok(
                    request.id, result=self.passage_semantic_project_metadata(),
                )
            if m == Methods.PASSAGE_SEMANTIC_CURRENT_PASSAGE:
                return EngineResponse.ok(request.id, result=self.passage_semantic_current_passage(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                ))
            if m == Methods.PASSAGE_SEMANTIC_STALE_SUMMARY:
                return EngineResponse.ok(
                    request.id, result=self.passage_semantic_stale_summary(),
                )
            if m == Methods.PASSAGE_SEMANTIC_MIGRATION_REPORT:
                return EngineResponse.ok(
                    request.id, result=self.passage_semantic_migration_report(),
                )
            if m == Methods.PASSAGE_SEMANTIC_REBUILD_PASSAGE:
                return EngineResponse.ok(request.id, result=self.passage_semantic_rebuild_passage(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                    str(p.get("tokenizerProfile") or "bridge-unicode-word-v1"),
                ))
            if m == Methods.SOURCE_SEMANTIC_BUILD_RANGE:
                return EngineResponse.ok(request.id, result=self.source_semantic_build_range(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                ))
            if m == Methods.SOURCE_SEMANTIC_GET_RANGE:
                return EngineResponse.ok(
                    request.id, result=self.source_semantic_get_range(str(p.get("inventoryId") or "")),
                )
            if m == Methods.SOURCE_SEMANTIC_GET_UNIT:
                return EngineResponse.ok(
                    request.id, result=self.source_semantic_get_unit(str(p.get("unitId") or "")),
                )
            if m == Methods.SOURCE_SEMANTIC_GET_COVERAGE_ACCOUNTS:
                return EngineResponse.ok(request.id, result=self.source_semantic_get_coverage_accounts(
                    str(p.get("inventoryId") or ""),
                ))
            if m == Methods.SOURCE_SEMANTIC_GET_DIAGNOSTICS:
                return EngineResponse.ok(request.id, result=self.source_semantic_get_diagnostics(
                    str(p.get("inventoryId") or ""),
                ))
            if m == Methods.TARGET_SEMANTIC_BUILD_RANGE:
                return EngineResponse.ok(request.id, result=self.target_semantic_build_range(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                ))
            if m == Methods.TARGET_SEMANTIC_GET_RANGE:
                return EngineResponse.ok(request.id, result=self.target_semantic_get_range(
                    str(p.get("inventoryId") or ""),
                ))
            if m == Methods.TARGET_SEMANTIC_GET_UNIT:
                return EngineResponse.ok(request.id, result=self.target_semantic_get_unit(
                    str(p.get("unitId") or ""),
                ))
            if m == Methods.TARGET_SEMANTIC_GET_DIAGNOSTICS:
                return EngineResponse.ok(request.id, result=self.target_semantic_get_diagnostics(
                    str(p.get("inventoryId") or ""),
                ))
            if m == Methods.TARGET_SEMANTIC_GET_SEARCH_SPANS:
                return EngineResponse.ok(request.id, result=self.target_semantic_get_search_spans(
                    str(p.get("inventoryId") or ""),
                ))
            if m == Methods.TARGET_SEMANTIC_GET_CAPABILITIES:
                return EngineResponse.ok(request.id, result=self.target_semantic_get_capabilities(
                    str(p.get("inventoryId") or ""),
                ))
            if m == Methods.SEMANTIC_LOCATION_RUN_RANGE:
                budget = p.get("maxCandidateEvaluations")
                return EngineResponse.ok(request.id, result=self.semantic_location_run_range(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                    int(budget) if budget is not None else None,
                ))
            if m == Methods.SEMANTIC_LOCATION_STATUS:
                return EngineResponse.ok(request.id, result=self.semantic_location_status(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.SEMANTIC_LOCATION_GET_RANGE:
                return EngineResponse.ok(request.id, result=self.semantic_location_get_range(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.SEMANTIC_LOCATION_GET_RELATIONSHIP:
                return EngineResponse.ok(request.id, result=self.semantic_location_get_relationship(
                    str(p.get("relationshipId") or ""),
                ))
            if m == Methods.SEMANTIC_LOCATION_GET_CANDIDATES:
                return EngineResponse.ok(request.id, result=self.semantic_location_get_candidates(
                    str(p.get("runId") or ""), str(p.get("sourceOwnerUnitId") or ""),
                ))
            if m == Methods.SEMANTIC_LOCATION_GET_DIAGNOSTICS:
                return EngineResponse.ok(request.id, result=self.semantic_location_get_diagnostics(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.MEANING_ANALYSIS_RUN_RANGE:
                return EngineResponse.ok(request.id, result=self.meaning_analysis_run_range(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                    str(p.get("locationRunId") or ""),
                ))
            if m == Methods.MEANING_ANALYSIS_STATUS:
                return EngineResponse.ok(request.id, result=self.meaning_analysis_status(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.MEANING_ANALYSIS_GET_RANGE:
                return EngineResponse.ok(request.id, result=self.meaning_analysis_get_range(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.MEANING_ANALYSIS_GET_ASSESSMENT:
                return EngineResponse.ok(request.id, result=self.meaning_analysis_get_assessment(
                    str(p.get("assessmentId") or ""),
                ))
            if m == Methods.MEANING_ANALYSIS_GET_COMPONENTS:
                return EngineResponse.ok(request.id, result=self.meaning_analysis_get_components(
                    str(p.get("assessmentId") or ""),
                ))
            if m == Methods.MEANING_ANALYSIS_GET_DIAGNOSTICS:
                return EngineResponse.ok(request.id, result=self.meaning_analysis_get_diagnostics(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.QA_AUDIT_RUN_RANGE:
                return EngineResponse.ok(request.id, result=self.qa_audit_run_range(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""),
                    str(p.get("endChapter") or ""), str(p.get("endVerse") or ""),
                    str(p.get("meaningRunId") or ""),
                ))
            if m == Methods.QA_AUDIT_STATUS:
                return EngineResponse.ok(request.id, result=self.qa_audit_status(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.QA_AUDIT_GET_RANGE:
                return EngineResponse.ok(request.id, result=self.qa_audit_get_range(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.QA_AUDIT_GET_SOURCE_COVERAGE:
                return EngineResponse.ok(request.id, result=self.qa_audit_get_source_coverage(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.QA_AUDIT_GET_TARGET_SUPPORT:
                return EngineResponse.ok(request.id, result=self.qa_audit_get_target_support(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.QA_AUDIT_GET_FINDING:
                return EngineResponse.ok(request.id, result=self.qa_audit_get_finding(
                    str(p.get("findingId") or ""),
                ))
            if m == Methods.QA_AUDIT_GET_DIAGNOSTICS:
                return EngineResponse.ok(request.id, result=self.qa_audit_get_diagnostics(
                    str(p.get("runId") or ""),
                ))
            if m == Methods.QA_REVIEW_GET_QUEUE:
                return EngineResponse.ok(request.id, result=self.qa_review_get_queue(
                    book=str(p.get("book") or ""),
                    chapter=(int(p["chapter"]) if p.get("chapter") not in (None, "") else None),
                    canonical_references=tuple(p.get("canonicalReferences") or ()),
                    kinds=tuple(p.get("kinds") or ()),
                    severities=tuple(p.get("severities") or ()),
                    coverage_dimensions=tuple(p.get("coverageDimensions") or ()),
                    dispositions=tuple(p.get("dispositions") or ()),
                    review_statuses=tuple(p.get("reviewStatuses") or ()),
                    lifecycle_statuses=tuple(p.get("lifecycleStatuses") or ()),
                    order=str(p.get("order") or "CANONICAL"),
                    limit=int(p.get("limit") or 50), cursor=str(p.get("cursor") or ""),
                ))
            if m == Methods.QA_REVIEW_GET_FINDING:
                return EngineResponse.ok(request.id, result=self.qa_review_get_finding(
                    str(p.get("findingId") or ""),
                ))
            if m == Methods.QA_REVIEW_DECIDE_FINDING:
                return EngineResponse.ok(request.id, result=self.qa_review_decide_finding(
                    str(p.get("findingId") or ""), str(p.get("disposition") or ""),
                    expected_revision=int(p.get("expectedEntityRevision") or 0),
                    expected_target_content_hashes=tuple(p.get("expectedTargetContentHashes") or ()),
                    note=str(p.get("note") or ""), promote=bool(p.get("promote") or False),
                ))
            if m == Methods.QA_REVIEW_ADD_NOTE:
                return EngineResponse.ok(request.id, result=self.qa_review_add_note(
                    str(p.get("entityType") or ""), str(p.get("entityId") or ""),
                    str(p.get("note") or ""),
                ))
            if m == Methods.CORRECTION_GET_ELIGIBILITY:
                return EngineResponse.ok(request.id, result=self.correction_get_eligibility(
                    str(p.get("findingId") or ""),
                ))
            if m == Methods.CORRECTION_GET_PROPOSAL:
                return EngineResponse.ok(request.id, result=self.correction_get_proposal(
                    str(p.get("proposalId") or ""),
                ))
            if m == Methods.CORRECTION_LIST_FOR_FINDING:
                return EngineResponse.ok(request.id, result=self.correction_list_for_finding(
                    str(p.get("findingId") or ""),
                ))
            if m == Methods.CORRECTION_GET_REVIEW_CONTEXT:
                return EngineResponse.ok(request.id, result=self.correction_get_review_context(
                    str(p.get("findingId") or ""),
                ))
            if m == Methods.CORRECTION_CREATE_PROPOSAL:
                return EngineResponse.ok(request.id, result=self.correction_create_proposal(
                    finding_id=str(p.get("findingId") or ""),
                    intent=CorrectionWordingService._intent_from_wire(p.get("intent") or {}),
                    human_proposed_text=str(p.get("humanProposedText") or ""),
                    explanation=str(p.get("explanation") or ""),
                    request_suggestion=bool(p.get("requestSuggestion") or False),
                    actor_id=self.current_actor_id(),
                    supersedes_proposal_id=str(p.get("supersedesProposalId") or ""),
                ))
            if m == Methods.CORRECTION_EDIT_PROPOSAL:
                return EngineResponse.ok(request.id, result=self.correction_edit_proposal(
                    str(p.get("proposalId") or ""),
                    proposed_text=str(p.get("proposedText") or ""),
                    explanation=str(p.get("explanation") or ""),
                    expected_revision=int(p.get("expectedProposalRevision") or 0),
                    actor_id=self.current_actor_id(),
                ))
            if m == Methods.CORRECTION_REJECT_PROPOSAL:
                return EngineResponse.ok(request.id, result=self.correction_reject_proposal(
                    str(p.get("proposalId") or ""),
                    expected_revision=int(p.get("expectedProposalRevision") or 0),
                    actor_id=self.current_actor_id(),
                    reason=str(p.get("reason") or p.get("note") or ""),
                ))
            if m == Methods.CORRECTION_REGENERATE_PROPOSAL:
                return EngineResponse.ok(request.id, result=self.correction_regenerate_proposal(
                    str(p.get("proposalId") or ""),
                    expected_revision=int(p.get("expectedProposalRevision") or 0),
                    actor_id=self.current_actor_id(),
                ))
            if m == Methods.CORRECTION_GET_PROPOSAL_HISTORY:
                return EngineResponse.ok(request.id, result=self.correction_get_proposal_history(
                    str(p.get("proposalId") or ""),
                ))
            if m == Methods.CORRECTION_APPLY_PROPOSAL:
                actor = {"actorType": "HUMAN", "actorId": self.current_actor_id()}
                return EngineResponse.ok(request.id, result=self.correction_apply_proposal(
                    proposal_id=str(p.get("proposalId") or ""),
                    expected_proposal_revision=int(p.get("expectedProposalRevision") or 0),
                    finding_id=str(p.get("findingId") or ""),
                    expected_finding_revision=int(p.get("expectedFindingRevision") or 0),
                    application_id=str(p.get("applicationId") or ""),
                    actor=dict(actor),
                ))
            if m == Methods.CORRECTION_GET_APPLICATION_STATUS:
                return EngineResponse.ok(request.id, result=self.correction_get_application_status(
                    str(p.get("applicationId") or ""),
                ))
            if m == Methods.CORRECTION_REANALYZE_AFFECTED:
                return EngineResponse.ok(request.id, result=self.correction_reanalyze_affected(
                    str(p.get("applicationId") or ""),
                    self.current_actor_id(),
                    bool(p.get("retry") or False),
                ))
            if m == Methods.CORRECTION_VERIFY_APPLICATION:
                return EngineResponse.ok(request.id, result=self.correction_verify_application(
                    str(p.get("applicationId") or ""),
                    self.current_actor_id(),
                ))
            if m == Methods.CORRECTION_GET_VERIFICATION:
                return EngineResponse.ok(request.id, result=self.correction_get_verification(
                    str(p.get("applicationId") or ""),
                ))
            if m == Methods.CORRECTION_ACKNOWLEDGE_CORRECTED:
                actor = {"actorType": "HUMAN", "actorId": self.current_actor_id()}
                return EngineResponse.ok(request.id, result=self.correction_acknowledge_corrected(
                    application_id=str(p.get("applicationId") or ""),
                    verification_id=str(p.get("verificationId") or ""),
                    expected_verification_revision=int(p.get("expectedVerificationRevision") or 0),
                    expected_finding_revision=int(p.get("expectedFindingRevision") or 0),
                    actor=dict(actor), note=str(p.get("note") or ""),
                ))
            if m == Methods.SEMANTIC_REVIEW_DECIDE_LOCATION:
                return EngineResponse.ok(request.id, result=self.semantic_review_decide_location(
                    str(p.get("relationshipId") or ""), str(p.get("decision") or ""),
                    expected_revision=int(p.get("expectedEntityRevision") or 0),
                    note=str(p.get("note") or ""),
                    selected_candidate_id=str(p.get("selectedCandidateId") or ""),
                ))
            if m == Methods.SEMANTIC_REVIEW_DECIDE_MEANING:
                return EngineResponse.ok(request.id, result=self.semantic_review_decide_meaning(
                    str(p.get("assessmentId") or ""), str(p.get("meaningStatus") or ""),
                    expected_revision=int(p.get("expectedEntityRevision") or 0),
                    note=str(p.get("note") or ""),
                ))
            if m == Methods.REVIEW_HISTORY_GET_ENTITY_HISTORY:
                return EngineResponse.ok(request.id, result=self.review_history_get_entity_history(
                    str(p.get("entityType") or ""), str(p.get("entityId") or ""),
                ))
            if m == Methods.ANALYSIS_JOB_START:
                return EngineResponse.ok(request.id, result=self.analysis_job_start(
                    dict(p.get("requestedScope") or {}),
                    str(p.get("expectedAnalysisFingerprint") or ""),
                ))
            if m == Methods.ANALYSIS_JOB_STATUS:
                return EngineResponse.ok(request.id, result=self.analysis_job_status(
                    str(p.get("jobId") or ""),
                ))
            if m == Methods.ANALYSIS_JOB_CANCEL:
                return EngineResponse.ok(request.id, result=self.analysis_job_cancel(
                    str(p.get("jobId") or ""),
                ))
            if m == Methods.ANALYSIS_JOB_GET_RECENT:
                return EngineResponse.ok(request.id, result=self.analysis_job_get_recent(
                    int(p.get("limit") or 20),
                ))
            if m == Methods.ANALYSIS_JOB_GET_SCOPE_STATUS:
                return EngineResponse.ok(request.id, result=self.analysis_job_get_scope_status(
                    dict(p.get("requestedScope") or {}),
                ))
            if m == Methods.ISSUE_RESOLUTION_LIST:
                return EngineResponse.ok(
                    request.id, result=self.list_issue_resolutions(p["chapter"], p["verse"]),
                )
            if m == Methods.ISSUE_RESOLUTION_SAVE:
                return EngineResponse.ok(request.id, result=self.save_issue_resolution(
                    p["chapter"], p["verse"], p["tool"], p["groupId"], p["checkId"],
                    p.get("expectedFingerprint", ""), p.get("selectedText", ""),
                    p.get("issueSummary", ""), p.get("reviewerNote", ""),
                    p.get("proposedCorrection", ""), p.get("evidence", []),
                ))
            if m == Methods.ISSUE_RESOLUTION_QUEUE_PARATEXT:
                return EngineResponse.ok(request.id, result=self.queue_issue_resolution_for_paratext(
                    p["chapter"], p["verse"], p["resolutionId"], bool(p.get("includeProposal", False)),
                ))
            if m == Methods.ISSUE_RESOLUTION_RETRY_PARATEXT:
                return EngineResponse.ok(request.id, result=self.retry_issue_resolution_paratext(
                    p["chapter"], p["verse"], p["resolutionId"],
                ))
            if m == Methods.ISSUE_RESOLUTION_RESOLVE_FROM_PARATEXT:
                return EngineResponse.ok(request.id, result=self.resolve_issue_resolution_from_paratext(
                    p["chapter"], p["verse"], p["resolutionId"], str(p.get("threadId") or ""),
                ))
            if m == Methods.PARATEXT_OUTBOX:
                return EngineResponse.ok(request.id, result=self.paratext_outbox())
            if m == Methods.PARATEXT_THREADS_FOR:
                return EngineResponse.ok(request.id, result=self.paratext_threads_for(
                    str(p.get("kind") or ""), str(p.get("localId") or ""),
                ))
            if m == Methods.PARATEXT_FLUSH_OUTBOX:
                return EngineResponse.ok(request.id, result=self.paratext_flush_outbox())
            if m == Methods.PARATEXT_REPLY_THREAD:
                return EngineResponse.ok(request.id, result=self.paratext_reply_thread(
                    str(p.get("threadId") or ""), str(p.get("text") or ""),
                    str(p.get("kind") or ""), str(p.get("localId") or ""),
                ))
            if m == Methods.PARATEXT_RESOLVE_THREAD:
                return EngineResponse.ok(request.id, result=self.paratext_resolve_thread(
                    str(p.get("threadId") or ""), str(p.get("kind") or ""), str(p.get("localId") or ""),
                ))
            if m == Methods.PARATEXT_LINK_THREAD:
                return EngineResponse.ok(request.id, result=self.paratext_link_thread(
                    str(p.get("threadId") or ""), str(p.get("kind") or ""), str(p.get("localId") or ""),
                ))
            if m == Methods.PARATEXT_CREATE_NOTE:
                return EngineResponse.ok(request.id, result=self.paratext_create_note(
                    str(p.get("chapter") or ""), str(p.get("verse") or ""), str(p.get("text") or ""),
                    str(p.get("selectedText") or ""),
                ))
            if m == Methods.PARATEXT_QUEUE_RECORD:
                return EngineResponse.ok(request.id, result=self.paratext_queue_record(
                    str(p.get("kind") or ""), str(p.get("localId") or ""), str(p.get("chapter") or ""),
                    str(p.get("verse") or ""), str(p.get("text") or ""),
                    [str(x) for x in (p.get("lines") or [])], str(p.get("selectedText") or ""),
                ))
            if m == Methods.PARATEXT_REVIEW_QUEUE:
                return EngineResponse.ok(request.id, result=self.paratext_review_queue(
                    str(p.get("status") or ""), p.get("scope") if isinstance(p.get("scope"), dict) else None))
            if m == Methods.PARATEXT_REVIEW_PREVIEW:
                return EngineResponse.ok(request.id, result=self.paratext_review_preview(
                    str(p.get("proposalId") or ""), p.get("replacement"),
                ))
            if m == Methods.PARATEXT_REVIEW_DECIDE:
                return EngineResponse.ok(request.id, result=self.paratext_review_decide(
                    str(p.get("proposalId") or ""), str(p.get("decision") or ""), str(p.get("comment") or ""),
                    p.get("replacement"), bool(p.get("confirmDelete", False)), bool(p.get("writeParatext", False)),
                ))
            if m == Methods.PARATEXT_REVIEW_SAVE_STATE:
                return EngineResponse.ok(request.id, result=self.paratext_review_save_state(dict(p.get("state") or {})))
            if m == Methods.PARATEXT_REVIEW_REVERT_LATEST:
                return EngineResponse.ok(request.id, result=self.paratext_review_revert_latest())
            if m == Methods.PARATEXT_REVIEW_EXPORT_CSV:
                return EngineResponse.ok(request.id, result=self.paratext_review_export_csv(str(p.get("outputPath") or "")))
            if m == Methods.PARATEXT_REVIEW_REPORT:
                return EngineResponse.ok(request.id, result=self.paratext_review_report(
                    str(p.get("since") or ""), str(p.get("outputPath") or ""), bool(p.get("cumulative", False))))
            if m == Methods.PARATEXT_REVIEW_LATEST_REPORT:
                return EngineResponse.ok(request.id, result=self.paratext_review_latest_report(str(p.get("path") or "")))
            if m == Methods.PARATEXT_REVIEW_RECONCILE:
                return EngineResponse.ok(request.id, result=self.paratext_review_reconcile(
                    str(p.get("proposalId") or ""), str(p.get("outcome") or ""), str(p.get("note") or "")))
            if m == Methods.PARATEXT_REVIEW_UNCERTAIN:
                return EngineResponse.ok(request.id, result=self.paratext_review_uncertain())
            if m == Methods.PARATEXT_REVIEW_REPORTS:
                return EngineResponse.ok(request.id, result=self.paratext_review_reports())
            if m == Methods.PARATEXT_GET_STATE:
                return EngineResponse.ok(request.id, result=self.paratext_get_state())
            if m == Methods.PARATEXT_SET_REFERENCE:
                return EngineResponse.ok(request.id, result=self.paratext_set_reference(
                    p["reference"], p.get("originId", ""),
                ))
            if m == Methods.PARATEXT_CONNECTOR_STATUS:
                return EngineResponse.ok(request.id, result=self._connector_installer.snapshot())
            if m == Methods.PARATEXT_INSTALL_CONNECTOR:
                # Returns at once; the install runs on its own thread (#282).
                return EngineResponse.ok(request.id, result=self._connector_installer.start())
            if m == Methods.PARATEXT_LINK_STATUS:
                return EngineResponse.ok(request.id, result=self.paratext_link_status())
            if m == Methods.PARATEXT_RELINK:
                return EngineResponse.ok(request.id, result=self.paratext_relink(p["folder"]))
            if m == Methods.PARATEXT_REFRESH:
                return EngineResponse.ok(request.id, result=self.paratext_refresh())
            if m == Methods.PARATEXT_BOOK_NAMES:
                return EngineResponse.ok(request.id, result=self.paratext_book_names())
            if m == Methods.PARATEXT_NOTES_FOR_CHAPTER:
                return EngineResponse.ok(request.id, result=self.paratext_notes_for_chapter(
                    p["chapter"], bool(p.get("includeResolved", False)), p.get("kinds"),
                ))
            if m == Methods.PARATEXT_NOTES_FOR_VERSE:
                return EngineResponse.ok(request.id, result=self.paratext_notes_for_verse(p["chapter"], p["verse"]))
            if m == Methods.PARATEXT_NOTE_THREAD:
                return EngineResponse.ok(request.id, result=self.paratext_note_thread(p["threadId"]))
            if m == Methods.LOGOS_GET_STATE:
                return EngineResponse.ok(request.id, result=self.logos_get_state())
            if m == Methods.LOGOS_SET_REFERENCE:
                return EngineResponse.ok(request.id, result=self.logos_set_reference(
                    p["reference"], p.get("originId", ""),
                ))
            if m in (Methods.NAVIGATION_STATUS, Methods.NAVIGATION_POLL):
                return EngineResponse.ok(request.id, result=self.navigation_status(
                    str(p.get("context") or ""),
                ))
            if m == Methods.NAVIGATION_BRIDGE_CHANGED:
                return EngineResponse.ok(request.id, result=self.navigation_bridge_changed(
                    p.get("reference", ""),
                ))
            if m == Methods.NAVIGATION_RESOLVE:
                return EngineResponse.ok(request.id, result=self.navigation_resolve(
                    str(p.get("requestId") or ""), bool(p.get("accepted", False)),
                    str(p.get("bridgeReference") or ""), str(p.get("context") or ""),
                ))

            return EngineResponse.fail(request.id, "unknown_method", f"No handler for '{m}'")
        except AuthorizationError as exc:
            return EngineResponse.fail(request.id, "forbidden", str(exc))
        except WorkspaceError as exc:
            return EngineResponse.fail(request.id, "project_error", str(exc))
        except ProjectError as exc:
            return EngineResponse.fail(request.id, "project_error", str(exc))
        except AlignmentError as exc:
            return EngineResponse.fail(request.id, "alignment_error", str(exc))
        except AIError as exc:
            return EngineResponse.fail(request.id, "ai_error", str(exc))
        except KnowledgeBaseError as exc:
            return EngineResponse.fail(request.id, "knowledge_base_error", str(exc))
        except ParatextConnectorError as exc:
            return EngineResponse.fail(request.id, "paratext_connector_error", str(exc))
        except LogosConnectorError as exc:
            return EngineResponse.fail(request.id, "logos_connector_error", str(exc))
        except UsfmCheckerError as exc:
            return EngineResponse.fail(request.id, "checker_error", str(exc))
        except versification_tool.VersificationUnavailable as exc:
            return EngineResponse.fail(request.id, "versification_unavailable", str(exc))
        except PrintPreviewJobError as exc:
            return EngineResponse.fail(request.id, "job_error", str(exc))
        except ProofreadingJobConflict as exc:
            return EngineResponse.fail(request.id, "job_conflict", str(exc))
        except ProofreadingJobError as exc:
            return EngineResponse.fail(request.id, "job_error", str(exc))
        except CollectionJobConflict as exc:
            return EngineResponse.fail(request.id, "job_conflict", str(exc))
        except CollectionJobError as exc:
            return EngineResponse.fail(request.id, "job_error", str(exc))
        except CheckJobNotFound as exc:
            return EngineResponse.fail(request.id, "job_not_found", str(exc))
        except CheckJobConflict as exc:
            return EngineResponse.fail(request.id, "job_conflict", str(exc))
        except CheckJobError as exc:
            return EngineResponse.fail(request.id, "job_error", str(exc))
        except AIReviewJobNotFound as exc:
            return EngineResponse.fail(request.id, "ai_job_not_found", str(exc))
        except AIReviewJobConflict as exc:
            return EngineResponse.fail(request.id, "ai_job_conflict", str(exc))
        except AIReviewJobError as exc:
            return EngineResponse.fail(request.id, "ai_job_error", str(exc))
        except ImportJobNotFound as exc:
            return EngineResponse.fail(request.id, "import_job_not_found", str(exc))
        except ImportJobConflict as exc:
            return EngineResponse.fail(request.id, "import_job_conflict", str(exc))
        except ImportJobError as exc:
            return EngineResponse.fail(request.id, "import_job_error", str(exc))
        except ReportJobNotFound as exc:
            return EngineResponse.fail(request.id, "report_not_found", str(exc))
        except ReportJobConflict as exc:
            return EngineResponse.fail(request.id, "report_conflict", str(exc))
        except ReportNotReady as exc:
            return EngineResponse.fail(request.id, "report_not_ready", str(exc))
        except ReportJobError as exc:
            return EngineResponse.fail(request.id, "report_error", str(exc))
        except TriageJobNotFound as exc:
            return EngineResponse.fail(request.id, "triage_not_found", str(exc))
        except TriageJobConflict as exc:
            return EngineResponse.fail(request.id, "triage_conflict", str(exc))
        except TriageJobError as exc:
            return EngineResponse.fail(request.id, "triage_error", str(exc))
        except AnalysisJobNotFound as exc:
            return EngineResponse.fail(request.id, "analysis_job_not_found", str(exc))
        except AnalysisJobConflict as exc:
            return EngineResponse.fail(request.id, "analysis_job_conflict", str(exc))
        except AnalysisJobError as exc:
            return EngineResponse.fail(request.id, "analysis_job_error", str(exc))
        except WorkbenchConflict as exc:
            return EngineResponse.fail(request.id, "revision_conflict", str(exc))
        except WorkbenchValidationError as exc:
            return EngineResponse.fail(request.id, "workbench_validation_error", str(exc))
        except FoundationConflict as exc:
            # Optimistic concurrency: a human review decision written against a
            # revision that has since moved is rejected, never merged blindly.
            return EngineResponse.fail(request.id, "revision_conflict", str(exc))
        except FoundationValidationError as exc:
            return EngineResponse.fail(request.id, "semantic_validation_error", str(exc))
        except Exception as exc:  # noqa: BLE001 - protocol boundary must never crash the sidecar
            return EngineResponse.fail(request.id, "internal_error", str(exc))
