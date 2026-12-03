import { reviewProjectPath } from "../reviewProjectGuard";
import type {
  LanguageQaDecisionIssue, LanguageQaHistory, LanguageQaInline, LanguageQaStatus, LanguageQaVerse, LanguageQaView,
  LearnedFix, LearnedFixesResponse, VerseEditLearned,
  BatchUndoResult, LanguageQaScope, ScopeAcceptResult, ScopeFindResult, ScopeIgnoreResult,
  FlagInput, FlagStatus, FlagType, LanguageQaFlag, BookWordsResult, OccurrencesResult, AiReviewImportPreview,
  ReferenceChapter, ReferenceChoice, RelatedWordsResult, CheckerSettings, CheckerSettingsPatch, CheckerSettingsUnavailable,
} from "../types/languageQa";
import type { CollectionQaSnapshot } from "../types/collectionQa";
import type {
  ProofreadingDecision, ProofreadingDecisionResult,
  ProofreadingPreflight, ProofreadingReference, ProofreadingReport, ProofreadingRows, ProofreadingSnapshot,
} from "../types/proofreading";
import type {
  PrintPreviewFontAdded, PrintPreviewFonts, PrintPreviewOptions, PrintPreviewPage, PrintPreviewSaved,
  PrintPreviewSnapshot,
} from "../types/printPreview";
import type {
  ParatextBookNames, ParatextLinkStatus, ParatextNoteKind, ParatextNoteThread, ParatextNotesForChapter,
  ParatextNotesForVerse, ParatextNotesIndexState, ParatextOutboxItem, ParatextThreadLink, ParatextThreadsFor,
  ParatextWriteKind,
  ParatextReviewDecision, ParatextReviewDecisionKind, ParatextReviewFilter, ParatextReviewItem, ParatextReviewPreview,
  ParatextReviewQueue, ParatextReviewReport, ParatextReviewState, ParatextReviewScope, ParatextReconcileOutcome,
  ParatextReviewReports,
} from "../types/paratext";
import type {
  HouseStyleEntry, HouseStyleEntryInput, HouseStyleListResponse,
} from "../types/houseStyle";

/** One thing that blocks an export (reporting.publication_gate, layered-rules 4.5). */
export interface ExportGateItem {
  source: "aiReview" | "languageQa" | "translationHelps" | string;
  reference: string;
  summary: string;
}

export interface ExportResult {
  written: boolean;
  path: string;
  chapters?: number;
  /** True when blocking items are open and no override was given: nothing was written. */
  blocked?: boolean;
  /** True when it was written over blocking items, with the override recorded. */
  overridden?: boolean;
  gate?: { blocking: boolean; items: ExportGateItem[]; counts: Record<string, number> };
  /** Aligned USFM only: verses written with no alignment because they have no
   *  original-language source tokens, e.g. a lettered segment 5a (#307). */
  unalignedVerses?: { reference: string; chapter: string; verse: string; reason: string; detail: string }[];
}
import type {
  AddBooksPreview,
  AIReviewChapterResponse,
  AIReviewJobSnapshot,
  AlignmentAiProposal,
  AlignmentAiProposeResponse,
  AlignmentContext, ChapterResetJob,
  AlignmentRange,
  AlignmentStatusResponse,
  CrossVerseLinkResult,
  CrossVerseAiProposalResult,
  NullDecisionResult,
  NullReason,
  NullSide,
  AutoAlignWindowResult,
  AutoAlignVerdict,
  AutoAlignJobStatus,
  AutoAlignScope,
  AutoAlignEstimate,
  CrossVerseProposalResult,
  BookProgressEntry,
  CheckJobSnapshot,
  StoredChapterFindings,
  DesktopConnectorState,
  ParatextConnectorStatus,
  ImportJobSnapshot,
  ImportMetadata,
  ImportPreview,
  CheckSelectionMutation,
  CheckSelectionValidation,
  CheckTargetSelection,
  LexiconEntryResponse,
  NativeCheckListResponse,
  NativeCheckTool,
  NavigationSyncState,
  ProjectInfo,
  RegisteredProject,
  Assignment,
  AssignmentsList,
  HubConflict,
  HubProbe,
  HubStatus,
  UserRole,
  TeamRoles,
  UsersList,
  WorkspaceUser,
  VerseAlignment,
  IntroEntry,
  VerseData,
  VerseHeading,
  VerseMarkupAction,
  VerseMarkupResult,
  QaFinding,
  SettingsData,
  ChatGptModel,
  ChatGptState,
  TerminologyRule,
  IssueResolutionHandoffResult,
  IssueResolutionListResponse,
  IssueResolutionRecord,
  ProjectReport,
} from "../types/finding";
import type {
  DecideFindingResult,
  QaFindingDetail,
  ReviewEntityType,
  ReviewQueueFilters,
  ReviewQueuePage,
  ReviewRecord,
  ReviewerDecision,
} from "../types/qaReview";
import type {
  TargetSemanticInventory,
  SemanticLocationRun,
} from "../types/passageSemanticV1";
import type {
  AnalysisJobSnapshot,
  AnalysisScope,
  AnalysisScopeStatus,
} from "../types/analysisJob";
import type {
  CorrectionEligibility,
  CorrectionAffectedAnalysisResult,
  CorrectionVerificationState,
  CorrectionApplicationIntent,
  CorrectionIntent,
  CorrectionProposal,
  CorrectionProposalEvent,
  CorrectionReviewContext,
} from "../types/correctionReview";
import type {
  ReportExportColumn,
  ReportExportResult,
  ReportGetResponse,
  ReportJobSnapshot,
  TriageJobSnapshot,
  TriageOverrideResponse,
  TriageResultsResponse,
  TriageRunResponse,
} from "../types/report";
import type {
  TriageOverrideVerdict,
} from "../types/finding";
import type {
  ExportRow,
} from "../utils/reportStats";

/**
 * Thin wrapper around Tauri's invoke(). Every BridgeEngine protocol method
 * (engine/bridge_service.py) goes through the one generic `engine_call`
 * command in src-tauri/src/commands.rs, which forwards the method name and
 * params to the sidecar unchanged (#115); the handful of named commands left
 * are native OS dialogs and the sidecar's own log. This file is the ONLY
 * place that imports @tauri-apps/api — swapping to an HTTP transport for a
 * future web build means rewriting this file only, not any component.
 */

async function invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke: tauriInvoke } = await import("@tauri-apps/api/core");
  return tauriInvoke<T>(cmd, args);
}

export type FileDropPhase = "over" | "drop" | "leave";
/** Where the pointer is during a file drag, in the page's CSS pixels. */
export interface FileDropPoint { x: number; y: number }

/**
 * Native OS drag-and-drop (dropping a file/folder from Explorer onto the window),
 * not the HTML5 drag/drop DOM API — Tauri's webview intercepts that itself. `onDrop`
 * fires with the dropped path(s) once the drop completes; `onPhaseChange` is optional
 * and only useful for "is something being dragged over the window right now" styling.
 * Returns an unlisten function the caller must invoke on unmount.
 */
async function onFileDrop(
  onDrop: (paths: string[], at: FileDropPoint | null) => void,
  onPhaseChange?: (phase: FileDropPhase, at: FileDropPoint | null) => void,
): Promise<() => void> {
  const { getCurrentWebview } = await import("@tauri-apps/api/webview");
  // The shell reports the pointer in physical pixels; the page works in CSS
  // pixels, which differ at a display scale other than 100%.
  const point = (payload: unknown): FileDropPoint | null => {
    const position = (payload as { position?: { x: number; y: number } }).position;
    const scale = window.devicePixelRatio || 1;
    return position && Number.isFinite(position.x) && Number.isFinite(position.y) ? { x: position.x / scale, y: position.y / scale } : null;
  };
  return getCurrentWebview().onDragDropEvent((event) => {
    const payload = event.payload;
    if (payload.type === "drop") {
      onPhaseChange?.("drop", point(payload));
      onDrop(payload.paths, point(payload));
    } else if (payload.type === "over" || (payload as { type: string }).type === "enter") {
      onPhaseChange?.("over", point(payload));
    } else if (payload.type === "leave") {
      onPhaseChange?.("leave", null);
    }
  });
}

export interface EngineLogEntry {
  ts_ms: number;
  level: "info" | "warn" | "error";
  message: string;
}

/** V11-011: what's actually running in this process right now, read from
 * the same constants the rest of the sidecar uses (BRIDGE_VERSION,
 * DATABASE_SCHEMA_VERSION) -- not a separately maintained build stamp. */
export interface EngineInfo {
  bridgeVersion: string;
  companionSchemaVersion: number;
  projectOpen: boolean;
  greekRoom: Record<string, unknown>;
  /** #338: what the workspace database's recovery ladder did at this start;
   *  null or absent after a healthy open. */
  workspaceRecovery?: WorkspaceRecovery | null;
}

/** #338: a damaged workspace.sqlite3 was set aside at startup and the engine
 *  started on what it could keep: the last-good backup, or a fresh file. */
export interface WorkspaceRecovery {
  at: string;
  error: string;
  quarantined: string;
  outcome: "restored" | "rebuilt" | "";
  backup: string;
  backupWrittenAt: string;
  backupError: string;
  backupQuarantined?: string;
  lost: string[];
  rediscoveredManaged?: number;
  registeredProjects?: number;
  registryError?: string;
  hubJoined?: boolean;
  hubRepull?: { state: "pending" | "done" | "failed" | "not-joined"; users?: number; error?: string; detail?: string };
}

/** Live diagnostics entries as sidecar.rs records them (spawn/restart/
 * terminate, request timeouts, relayed stderr). Fires after the initial
 * `engineLogRecent()` fetch, so the panel never needs to poll. */
async function onEngineLog(onEntry: (entry: EngineLogEntry) => void): Promise<() => void> {
  const { listen } = await import("@tauri-apps/api/event");
  return listen<EngineLogEntry>("engine-log", (event) => onEntry(event.payload));
}

/** Fires when sidecar.rs silently respawns bridge-engine.exe mid-session
 * (it crashed, or something else killed it) — the new process has no
 * project open, so anything project-scoped will fail until it's reopened. */
async function onEngineRespawned(onRespawn: () => void): Promise<() => void> {
  const { listen } = await import("@tauri-apps/api/event");
  return listen("engine-respawned", () => onRespawn());
}

/** One startup stage as sidecar.rs records it (#233): the shell's spawn
 * steps, the engine's own `__stage__` lines, the ready handshake, or the
 * failure that ended startup. `seq` is the shell's running number, so a
 * stage received both from `engineStartupState()` and as an event is the
 * same stage. */
export interface EngineStartupStage {
  seq: number;
  stage: string;
  label: string;
  tsMs: number;
}

/** Everything the loading screen needs in one call: the stages that already
 * happened (the sidecar usually spawns before this webview loads, so their
 * events went to nobody), whether the engine is up or failed, the version,
 * and the paths "Copy diagnostics" prints. */
export interface EngineStartupState {
  version: string;
  ready: boolean;
  failed: string | null;
  stages: EngineStartupStage[];
  logPath: string;
  dataDir: string;
  resourceDir: string;
  exePath: string;
}

/** Live startup stages after the `engineStartupState()` catch-up. */
async function onEngineStage(onStage: (stage: EngineStartupStage) => void): Promise<() => void> {
  const { listen } = await import("@tauri-apps/api/event");
  return listen<EngineStartupStage>("engine-stage", (event) => onStage(event.payload));
}

interface EngineEnvelope<T> {
  id: string;
  success: boolean;
  result?: T;
  findings?: QaFinding[];
  error?: { code: string; message: string };
}

/** Every engine protocol method the client can name. Adding a method here
 * and a `bridge.*` wrapper below is the whole client-side cost of a new RPC;
 * the engine's dispatcher and sidecar.rs's timeout table key on the same
 * string. A typo fails to compile instead of failing at runtime. */
export type EngineMethod =
  | "languageQa.status"
  | "languageQa.pause"
  | "languageQa.inline"
  | "languageQa.history"
  | "languageQa.verse"
  | "languageQa.setPack"
  | "languageQa.checkerSettings.get"
  | "languageQa.checkerSettings.set"
  | "languageQa.quotationRules.get"
  | "languageQa.quotationRules.set"
  | "languageQa.learned.list"
  | "languageQa.learned.forget"
  | "languageQa.learned.restore"
  | "languageQa.scopeFind"
  | "languageQa.scopeApply"
  | "languageQa.batchUndo"
  | "languageQa.batches"
  | "languageQa.flags.list"
  | "languageQa.flags.add"
  | "languageQa.flags.update"
  | "languageQa.flags.delete"
  | "languageQa.reviewImport.preview"
  | "languageQa.reviewImport.apply"
  | "languageQa.words.add"
  | "languageQa.words.list"
  | "languageQa.bookWords"
  | "languageQa.occurrences"
  | "languageQa.reference"
  | "languageQa.setReference"
  | "languageQa.related"
  | "housestyle.list"
  | "housestyle.nameSuggestions"
  | "housestyle.record"
  | "housestyle.setState"
  | "housestyle.export"
  | "housestyle.import"
  | "collection.runChecks"
  | "collection.qaStatus"
  | "collection.pauseChecks"
  | "collection.cancelChecks"
  | "proofreading.preflight"
  | "proofreading.setReference"
  | "proofreading.start"
  | "proofreading.status"
  | "proofreading.pause"
  | "proofreading.cancel"
  | "proofreading.report"
  | "proofreading.rows"
  | "proofreading.export"
  | "proofreading.decide"
  | "printPreview.start"
  | "printPreview.status"
  | "printPreview.cancel"
  | "printPreview.page"
  | "printPreview.savePdf"
  | "printPreview.fonts"
  | "printPreview.addFont"
  | "printPreview.removeFont"
  | "ai.review.cancel"
  | "ai.review.listForChapter"
  | "ai.chatgpt.status"
  | "ai.chatgpt.signIn"
  | "ai.chatgpt.cancelSignIn"
  | "ai.chatgpt.signOut"
  | "ai.chatgpt.models"
  | "ai.review.retry"
  | "ai.review.start"
  | "ai.review.status"
  | "alignment.aiApplyProposal"
  | "alignment.aiPropose"
  | "alignment.crossVerse.aiPropose"
  | "alignment.crossVerse.link"
  | "alignment.crossVerse.propose"
  | "alignment.crossVerse.unlink"
  | "alignment.null.set"
  | "alignment.null.clear"
  | "alignment.window.autoAlign"
  | "assignments.clear"
  | "hub.conflicts"
  | "hub.join"
  | "hub.leave"
  | "hub.link"
  | "hub.probe"
  | "hub.resolveConflict"
  | "hub.start"
  | "hub.status"
  | "hub.stop"
  | "hub.syncNow"
  | "assignments.list"
  | "assignments.set"
  | "alignment.autoAlign.revert"
  | "alignment.autoAlign.verdict"
  | "alignment.autoAlign.start"
  | "alignment.autoAlign.status"
  | "alignment.autoAlign.cancel"
  | "alignment.autoAlign.retry"
  | "alignment.autoAlign.estimate"
  | "alignment.gapScan"
  | "alignment.splitSource"
  | "alignment.resetChapter.preview"
  | "alignment.resetChapter.start"
  | "alignment.resetChapter.step"
  | "alignment.resetChapter.status"
  | "alignment.resetChapter.cancel"
  | "alignment.resetVerse"
  | "alignment.restoreReset"
  | "alignment.resetStatus"
  | "alignment.get"
  | "alignment.getRange"
  | "alignment.realign"
  | "alignment.restore"
  | "alignment.status"
  | "alignment.unalign"
  | "alignment.undo"
  | "analysisJob.cancel"
  | "analysisJob.getScopeStatus"
  | "analysisJob.start"
  | "analysisJob.status"
  | "chapter.verseData"
  | "chapter.verses"
  | "check.clearSelection"
  | "check.listForVerse"
  | "check.loadChapterFindings"
  | "check.saveSelection"
  | "check.validateSelection"
  | "checks.cancel"
  | "checks.retry"
  | "checks.start"
  | "checks.status"
  | "correction.acknowledgeCorrected"
  | "correction.applyProposal"
  | "correction.createProposal"
  | "correction.editProposal"
  | "correction.getApplicationStatus"
  | "correction.getEligibility"
  | "correction.getProposal"
  | "correction.getProposalHistory"
  | "correction.getReviewContext"
  | "correction.getVerification"
  | "correction.listForFinding"
  | "correction.reanalyzeAffected"
  | "correction.regenerateProposal"
  | "correction.rejectProposal"
  | "correction.verifyApplication"
  | "engine.info"
  | "export.aligned"
  | "export.nonAligned"
  | "issueResolution.list"
  | "issueResolution.queueParatext"
  | "issueResolution.retryParatext"
  | "issueResolution.resolveFromParatext"
  | "issueResolution.save"
  | "lexicon.getEntry"
  | "navigation.bridgeChanged"
  | "navigation.poll"
  | "navigation.resolve"
  | "navigation.status"
  | "paratext.connectorStatus"
  | "paratext.getState"
  | "paratext.setReference"
  | "paratext.installConnector"
  | "paratext.linkStatus"
  | "paratext.relink"
  | "paratext.refresh"
  | "paratext.bookNames"
  | "paratext.notesForChapter"
  | "paratext.notesForVerse"
  | "paratext.noteThread"
  | "paratext.threadsFor"
  | "paratext.replyThread"
  | "paratext.resolveThread"
  | "paratext.linkThread"
  | "paratext.createNote"
  | "paratext.queueRecord"
  | "paratextReview.queue"
  | "paratextReview.preview"
  | "paratextReview.decide"
  | "paratextReview.saveState"
  | "paratextReview.revertLatest"
  | "paratextReview.exportCsv"
  | "paratextReview.report"
  | "paratextReview.latestReport"
  | "paratextReview.reconcile"
  | "paratextReview.uncertain"
  | "paratextReview.reports"
  | "paratext.outbox"
  | "paratext.flushOutbox"
  | "ping"
  | "project.delete"
  | "project.forget"
  | "project.import"
  | "project.import.cancel"
  | "project.import.start"
  | "project.import.status"
  | "project.rename"
  | "project.archive"
  | "project.unarchive"
  | "project.inspectImport"
  | "project.inspectAddBooks"
  | "project.addBooks.start"
  | "project.list"
  | "project.listBookProgress"
  | "project.open"
  | "project.report"
  | "qaReview.addNote"
  | "qaReview.decideFinding"
  | "qaReview.getFinding"
  | "qaReview.getQueue"
  | "report.cancel"
  | "report.export"
  | "report.generate"
  | "report.get"
  | "report.status"
  | "semanticLocation.getRange"
  | "settings.get"
  | "settings.set"
  | "targetSemantic.getRange"
  | "terminology.list"
  | "terminology.record"
  | "triage.cancel"
  | "users.create"
  | "users.deactivate"
  | "users.list"
  | "users.rename"
  | "users.setCurrent"
  | "users.setRole"
  | "team.roles"
  | "team.setRole"
  | "triage.override"
  | "triage.results"
  | "triage.run"
  | "triage.status"
  | "verse.decide"
  | "verse.edit"
  | "verse.history"
  | "verse.markup"
  | "heading.edit"
  | "book.introduction"
  | "book.introduction.edit"
  | "verse.get"
  | "verse.runChecks";

/** Send one engine request through `engine_call` and unwrap the envelope.
 * Keys with `undefined` values are dropped by JSON serialization, and the
 * engine's dispatcher fills the same defaults the old per-method Rust
 * forwarders did, so callers pass their argument objects straight through. */
let panelMutationObserver: (() => void) | null = null;
export function observePanelMutations(observer: (() => void) | null): void { panelMutationObserver = observer; }
const PANEL_MUTATION = /(?:^|\.)(?:decide|edit|apply|accept|reject|resolve|reopen|ignore|set|add|remove|delete|forget|restore|pause|create|reply|send|undo|cancel|start|run|retract|update|clear|save|import|setStatus|setReference|setPack|setEnabled|setScope|setRole)/;
async function call<T>(method: EngineMethod, params?: Record<string, unknown>): Promise<T> {
  const expectedPath = reviewProjectPath();
  const guardedParams = expectedPath === undefined ? params ?? {} : { ...params, _expectedProjectPath: expectedPath };
  const envelope = await invoke<EngineEnvelope<T>>("engine_call", { method, params: guardedParams });
  if (!envelope.success) {
    throw new Error(envelope.error?.message ?? `${method} failed`);
  }
  if (panelMutationObserver && PANEL_MUTATION.test(method)) panelMutationObserver();
  return (envelope.result ?? (envelope as unknown)) as T;
}

const AUTO_ALIGN_TERMINAL = new Set<AutoAlignJobStatus["state"]>(["succeeded", "failed", "cancelled"]);

/** project.open's answer for a lazy sibling being prepared on a worker (#210). */
interface PreparingResult {
  state: "preparing";
  path: string;
  jobId: string;
  job: ImportJobSnapshot;
}

function isPreparing(value: ProjectInfo | PreparingResult): value is PreparingResult {
  return (value as PreparingResult).state === "preparing" && typeof (value as PreparingResult).jobId === "string";
}

const IMPORT_JOB_TERMINAL = new Set<ImportJobSnapshot["state"]>(["succeeded", "failed", "cancelled"]);
/** Preparing a book is chapters being written; a quarter second keeps the
 *  "chapter x of y" label honest without crowding the dispatcher. */
export const PREPARE_POLL_MS = 250;
/** How often the window job is polled (#242): the engine's pass changes are
 *  tens of seconds apart, so half a second keeps the label honest without
 *  crowding the dispatcher. */
export const AUTO_ALIGN_WINDOW_POLL_MS = 500;

export const bridge = {
  /** One page of one list: every open finding, only those shown again for
   * re-checking, or those marked as false positives. */
  languageQaStatus(
    projectPath: string, offset = 0, limit = 0, view: LanguageQaView = "findings",
    filters: { chapter?: string; categories?: string[] } = {},
  ): Promise<LanguageQaStatus> {
    // Filters are sent only when set: the panel's scope switch and kind legend.
    const params: Record<string, unknown> = { projectPath, offset, limit, view };
    if (filters.chapter !== undefined) params.chapter = filters.chapter;
    if (filters.categories !== undefined) params.categories = filters.categories;
    return call("languageQa.status", params);
  },

  /** How many rows of one list a chapter holds: the same status read with no
   * rows asked for (limit 0), for the count on the panel's scope switch. */
  async languageQaChapterCount(projectPath: string, chapter: string, view: LanguageQaView = "findings"): Promise<number> {
    const status = await call<LanguageQaStatus>("languageQa.status", { projectPath, offset: 0, limit: 0, view, chapter });
    return status.totalFindings;
  },

  /** Every decision recorded on this verse's Language QA findings (or one of
   * them), oldest first. Read-only. */
  languageQaHistory(
    projectPath: string, chapter: string, verse: string, findingId?: string,
  ): Promise<LanguageQaHistory> {
    return call("languageQa.history", { projectPath, chapter, verse, findingId });
  },

  languageQaPause(projectPath: string, paused: boolean): Promise<LanguageQaStatus> {
    return call("languageQa.pause", { projectPath, paused });
  },

  /** The project's Language QA setting (manifest language_qa.pack): "auto",
   * "off" or a registered pack name. The engine rebinds and starts a pass. */
  languageQaSetPack(projectPath: string, pack: string): Promise<LanguageQaStatus> {
    return call("languageQa.setPack", { projectPath, pack });
  },

  /** The collection's learned fixes (a word the reviewer replaced, offered
   * again where it recurs in any book), enabled or not, most used first. */
  languageQaLearnedList(projectPath: string): Promise<LearnedFixesResponse> {
    return call("languageQa.learned.list", { projectPath });
  },

  /** Stop offering a learned fix. The fix is kept and can be restored. */
  languageQaLearnedForget(projectPath: string, old: string, newWord: string): Promise<{ fix: LearnedFix }> {
    return call("languageQa.learned.forget", { projectPath, old, new: newWord });
  },

  languageQaLearnedRestore(projectPath: string, old: string, newWord: string): Promise<{ fix: LearnedFix }> {
    return call("languageQa.learned.restore", { projectPath, old, new: newWord });
  },

  /** Where the same finding is in the verse, chapter or book: read-only, for
   * the confirmation shown before a scoped correction. */
  languageQaScopeFind(
    projectPath: string, chapter: string, verse: string, findingId: string, scope: LanguageQaScope,
    suggestion?: string,
  ): Promise<ScopeFindResult> {
    const params: Record<string, unknown> = { projectPath, chapter, verse, findingId, scope };
    if (suggestion !== undefined) params.suggestion = suggestion;
    return call("languageQa.scopeFind", params);
  },

  /** Accept the suggestion everywhere in the scope: one journalled edit per
   * verse, grouped in one batch for Undo. Verses changed since the check are
   * skipped and reported. */
  languageQaScopeAccept(
    projectPath: string, chapter: string, verse: string, findingId: string, scope: LanguageQaScope,
    suggestion?: string,
  ): Promise<ScopeAcceptResult> {
    const params: Record<string, unknown> = { projectPath, action: "accept", chapter, verse, findingId, scope };
    if (suggestion !== undefined) params.suggestion = suggestion;
    return call("languageQa.scopeApply", params);
  },

  /** Ignore the same finding everywhere in the scope (a book-wide word is
   * also recorded as house style). Never writes Scripture. */
  languageQaScopeIgnore(
    projectPath: string, chapter: string, verse: string, findingId: string, scope: LanguageQaScope,
  ): Promise<ScopeIgnoreResult> {
    return call("languageQa.scopeApply", { projectPath, action: "ignore", chapter, verse, findingId, scope });
  },

  /** Add words to the project word list (house style, list "projectWords"):
   * they stop being reported as spelling problems. Never a dictionary write. */
  languageQaWordsAdd(projectPath: string, words: string[], scope: "book" | "project" = "book"):
    Promise<{ entries: HouseStyleEntry[]; count: number }> {
    return call("languageQa.words.add", { projectPath, words, scope });
  },

  languageQaWordsList(projectPath: string): Promise<{ added: HouseStyleEntry[] }> {
    return call("languageQa.words.list", { projectPath });
  },

  /** The book's words outside the dictionary, most frequent first (last pass). */
  languageQaBookWords(projectPath: string, minCount = 1): Promise<BookWordsResult> {
    return call("languageQa.bookWords", { projectPath, minCount });
  },

  /** Where a word occurs: "irv" in this book's verse text, "ov" in the reference text. */
  /** `match: "text"` is "Search in this book": any run of the text, not only
   * a whole word (the IRV only). */
  languageQaOccurrences(projectPath: string, word: string, source: "irv" | "ov" = "irv", limit = 200,
    match: "word" | "text" = "word"): Promise<OccurrencesResult> {
    return call("languageQa.occurrences", match === "text"
      ? { projectPath, word, source, limit, match } : { projectPath, word, source, limit });
  },

  /** The indic-qa checker's settings for this collection (the web app's Settings dialog). */
  languageQaQuotationRulesGet(projectPath: string): Promise<import("../types/languageQa").QuotationRulesSettings> {
    return call("languageQa.quotationRules.get", { projectPath });
  },

  languageQaQuotationRulesSet(projectPath: string, rules: import("../types/languageQa").QuotationRules): Promise<import("../types/languageQa").QuotationRulesSettings> {
    return call("languageQa.quotationRules.set", { projectPath, rules });
  },

  languageQaCheckerSettingsGet(projectPath: string): Promise<CheckerSettings | CheckerSettingsUnavailable> {
    return call("languageQa.checkerSettings.get", { projectPath });
  },

  /** Save the changed sections to every book of the collection; a pass follows. */
  languageQaCheckerSettingsSet(projectPath: string, patch: CheckerSettingsPatch): Promise<CheckerSettings> {
    return call("languageQa.checkerSettings.set", { projectPath, ...patch });
  },

  /** One chapter of the reference Bible; `ready` is false while it loads.
   *  With `folder` (#519): of that folder instead of the project's own, for a
   *  reference tab a reviewer added. Reading only; nothing is kept or changed. */
  languageQaReference(projectPath: string, chapter: string, folder?: string): Promise<ReferenceChapter> {
    return call("languageQa.reference", folder ? { projectPath, chapter, folder } : { projectPath, chapter });
  },

  /** #289: choose (a folder) or clear (null) the open project's reference
   *  Bible. Kept on this machine, shared by every book of the collection. */
  languageQaSetReference(projectPath: string, folder: string | null): Promise<ReferenceChoice> {
    return call("languageQa.setReference", { projectPath, folder });
  },

  /** OV/IRV equivalents and same-stem forms; `ready` is false while the index builds. */
  languageQaRelated(projectPath: string, word: string): Promise<RelatedWordsResult> {
    return call("languageQa.related", { projectPath, word });
  },

  /** This book's flags (one chapter's when given), in reading order. */
  languageQaFlagsList(projectPath: string, chapter?: string): Promise<{ flags: LanguageQaFlag[] }> {
    const params: Record<string, unknown> = { projectPath };
    if (chapter !== undefined) params.chapter = chapter;
    return call("languageQa.flags.list", params);
  },

  languageQaReviewPreview(projectPath: string, filePath: string): Promise<AiReviewImportPreview> {
    return call("languageQa.reviewImport.preview", { projectPath, filePath });
  },
  languageQaReviewImport(projectPath: string, filePath: string, expectedSha256: string): Promise<AiReviewImportPreview> {
    return call("languageQa.reviewImport.apply", { projectPath, filePath, expectedSha256 });
  },

  languageQaFlagAdd(projectPath: string, flag: FlagInput): Promise<{ flag: LanguageQaFlag; learned?: { old: string; new: string } }> {
    return call("languageQa.flags.add", { projectPath, flag });
  },

  languageQaFlagUpdate(
    projectPath: string, flagId: string,
    patch: { status?: FlagStatus; note?: string; type?: FlagType; suggested?: string | null },
  ): Promise<{ flag: LanguageQaFlag }> {
    return call("languageQa.flags.update", { projectPath, flagId, patch });
  },

  /** Delete is a status: the flag's history is kept. */
  languageQaFlagDelete(projectPath: string, flagId: string): Promise<{ flag: LanguageQaFlag }> {
    return call("languageQa.flags.delete", { projectPath, flagId });
  },

  /** Undo a scoped correction: verses changed since are left and reported. */
  languageQaBatchUndo(projectPath: string, batchId: string): Promise<BatchUndoResult> {
    return call("languageQa.batchUndo", { projectPath, batchId });
  },

  /** Every inline-rule finding for `chapter` (the whole book when omitted),
   * unpaged -- what the verse marks are drawn from. */
  languageQaInline(projectPath: string, chapter?: string): Promise<LanguageQaInline> {
    return call("languageQa.inline", { projectPath, chapter });
  },

  /** Check every book of the open collection in turn (layered-rules 4.4). */
  collectionRunChecks(checks: string[], force = false): Promise<CollectionQaSnapshot> {
    return call("collection.runChecks", { checks, force });
  },

  /** The run's snapshot; with jobId "" and no run, each book's last recorded run. */
  collectionQaStatus(jobId: string): Promise<CollectionQaSnapshot> {
    return call("collection.qaStatus", { jobId });
  },

  collectionPauseChecks(paused: boolean): Promise<CollectionQaSnapshot> {
    return call("collection.pauseChecks", { paused });
  },

  collectionCancelChecks(): Promise<CollectionQaSnapshot> {
    return call("collection.cancelChecks", {});
  },

  // --- The proofreading run (#505, engine/proofreading_service.py) --------
  // The bundled toolkit with Bridge's own AI as its reader. Optional and
  // online-only: nothing is sent until proofreadingStart, and a run's
  // findings are kept per book, so the report reads disk, not a job.

  /** What a run would need and cost, worked out offline: nothing is sent. */
  proofreadingPreflight(): Promise<ProofreadingPreflight> {
    return call("proofreading.preflight", {});
  },

  /** Choose (or, with null, clear) the Bible a run compares the text against.
   *  Kept on this machine, apart from the project's Language QA reference. */
  proofreadingSetReference(folder: string | null): Promise<ProofreadingReference> {
    return call("proofreading.setReference", { folder });
  },

  /** Read the named books (all of them when none are named), one after
   *  another. `force` reads a book again though it is unchanged. */
  proofreadingStart(books: string[] | null = null, force = false): Promise<ProofreadingSnapshot> {
    return call("proofreading.start", { books, force });
  },

  /** The run's snapshot; with jobId "" and no run, each book's last recorded run. */
  proofreadingStatus(jobId: string): Promise<ProofreadingSnapshot> {
    return call("proofreading.status", { jobId });
  },

  proofreadingPause(paused: boolean): Promise<ProofreadingSnapshot> {
    return call("proofreading.pause", { paused });
  },

  proofreadingCancel(): Promise<ProofreadingSnapshot> {
    return call("proofreading.cancel", {});
  },

  /** Each book's last run and the totals. No rows: ask for those a book at a time. */
  proofreadingReport(): Promise<ProofreadingReport> {
    return call("proofreading.report", {});
  },

  proofreadingRows(bookId: string): Promise<ProofreadingRows> {
    return call("proofreading.rows", { bookId });
  },

  /** #528: reject one finding of the open book, or restore it. Kept in that
   *  book's workbench on this computer; writes no Scripture. */
  proofreadingDecide(findingId: string, decision: ProofreadingDecision): Promise<ProofreadingDecisionResult> {
    return call("proofreading.decide", { findingId, decision });
  },

  /** The stored findings of the named books (every book when none are named)
   *  as one CSV or TSV. The engine reads and writes the rows itself. */
  proofreadingExport(
    outputPath: string, format: "csv" | "tsv", books: string[] | null = null,
  ): Promise<ReportExportResult> {
    return call("proofreading.export", { outputPath, format, books });
  },

  // -- print preview (#532) --
  //
  // The open book set as printed pages by the engine's helper. Nothing here
  // writes to the project: a preview lives in a derived folder, the PDF goes
  // where the reviewer says, an added font is kept for this computer.

  /** Set the open book's pages with these options. Replaces a preview in hand. */
  printPreviewStart(options: Partial<PrintPreviewOptions> = {}): Promise<PrintPreviewSnapshot> {
    return call("printPreview.start", { ...options });
  },

  printPreviewStatus(jobId: string): Promise<PrintPreviewSnapshot> {
    return call("printPreview.status", { jobId });
  },

  printPreviewCancel(jobId: string): Promise<PrintPreviewSnapshot> {
    return call("printPreview.cancel", { jobId });
  },

  /** One page of a finished preview, as SVG. */
  printPreviewPage(jobId: string, page: number): Promise<PrintPreviewPage> {
    return call("printPreview.page", { jobId, page });
  },

  /** Save the PDF that was made with the pages of this preview. */
  printPreviewSavePdf(jobId: string, outputPath: string): Promise<PrintPreviewSaved> {
    return call("printPreview.savePdf", { jobId, outputPath });
  },

  /** The fonts a preview can be set in. `loading` until the installed ones are listed. */
  printPreviewFonts(): Promise<PrintPreviewFonts> {
    return call("printPreview.fonts", {});
  },

  /** Keep a font file for this computer. The engine copies it and checks Typst can read it. */
  printPreviewAddFont(path: string): Promise<PrintPreviewFontAdded> {
    return call("printPreview.addFont", { path });
  },

  printPreviewRemoveFont(file: string): Promise<{ removed: boolean; file: string }> {
    return call("printPreview.removeFont", { file });
  },

  /** A .ttf, .otf or .ttc file to add as a print preview font; null when cancelled. */
  async pickFontFile(): Promise<string | null> {
    return invoke<string | null>("pick_font_file");
  },

  /** Every Language QA finding of one verse, inline or not, for the review panel. */
  languageQaVerse(projectPath: string, chapter: string, verse: string): Promise<LanguageQaVerse> {
    return call("languageQa.verse", { projectPath, chapter, verse });
  },

  ping(): Promise<{ pong: boolean }> {
    return call("ping");
  },

  onFileDrop,
  onEngineLog,
  onEngineRespawned,

  engineInfo(): Promise<EngineInfo> {
    return call("engine.info");
  },

  engineLogRecent(limit?: number): Promise<EngineLogEntry[]> {
    return invoke<EngineLogEntry[]>("engine_log_recent", { limit });
  },

  /** One line of the frontend's own into the diagnostics log (#232): the
   *  buffer, the `engine-log` event and engine-events.log, like a sidecar
   *  event. Not an engine method. */
  logFrontend(level: "info" | "warn" | "error", message: string): Promise<void> {
    return invoke<void>("frontend_log", { level, message });
  },

  engineStartupState(): Promise<EngineStartupState> {
    return invoke<EngineStartupState>("engine_startup_state");
  },

  onEngineStage,

  /** #287: show the main window (it starts hidden behind the splash) and
   * close the splash. Called once startup has succeeded or failed; calling it
   * again is harmless. */
  revealMainWindow(): Promise<void> {
    return invoke<void>("reveal_main_window");
  },

  async pickProjectFolder(): Promise<string | null> {
    return invoke<string | null>("pick_project_folder");
  },

  /** Any folder (the same native dialog): a reference Bible's folder. */
  async pickFolder(): Promise<string | null> {
    return invoke<string | null>("pick_project_folder");
  },

  async pickImportFile(): Promise<string | null> {
    return invoke<string | null>("pick_import_file");
  },

  /** Several Scripture files at once (Project Home > Add books); empty when
   *  the dialog was cancelled. */
  async pickImportFiles(): Promise<string[]> {
    return (await invoke<string[] | null>("pick_import_files")) ?? [];
  },

  /** Open a book. A lazy sibling of a collection (never opened since the
   *  import) is prepared first as a background job (#210): the engine answers
   *  `{state: "preparing", jobId}` at once, this polls `project.import.status`
   *  (the same snapshot the import banner draws, so `onProgress` can say
   *  "chapter 12 of 150") and opens again when the job has succeeded. The
   *  request thread stays free meanwhile, so a running check's status polls
   *  keep answering. */
  async openProject(
    path: string, projectId?: string, onProgress?: (snapshot: ImportJobSnapshot) => void,
  ): Promise<ProjectInfo> {
    const first = await call<ProjectInfo | PreparingResult>("project.open", { path, projectId, prepareInBackground: true });
    if (!isPreparing(first)) return first;
    let snapshot = first.job;
    for (;;) {
      onProgress?.(snapshot);
      if (IMPORT_JOB_TERMINAL.has(snapshot.state)) break;
      await new Promise<void>((resolve) => setTimeout(resolve, PREPARE_POLL_MS));
      snapshot = await call<ImportJobSnapshot>("project.import.status", { jobId: first.jobId });
    }
    if (snapshot.state !== "succeeded") {
      throw new Error(snapshot.state === "cancelled"
        ? "Preparing the book was cancelled. Nothing was changed."
        : snapshot.error || "Preparing the book failed.");
    }
    const opened = await call<ProjectInfo | PreparingResult>("project.open", { path, projectId, prepareInBackground: true });
    if (isPreparing(opened)) throw new Error("The book is still being prepared.");
    return opened;
  },

  /** #238: a display name in the registry only; the folder is untouched. An
   *  empty name clears it. */
  renameProject(projectId: string, name: string): Promise<{ projectId: string; displayName: string; books: number }> {
    return call("project.rename", { projectId, name });
  },

  archiveProject(projectId: string): Promise<{ projectId: string; archived: boolean; books: number }> {
    return call("project.archive", { projectId });
  },

  unarchiveProject(projectId: string): Promise<{ projectId: string; archived: boolean; books: number }> {
    return call("project.unarchive", { projectId });
  },

  // -- the team hub (#80). join and link are explicit setup clicks; syncNow
  // only wakes the engine's sync thread and never waits on the network.
  hubStatus(): Promise<HubStatus> {
    return call("hub.status");
  },

  hubJoin(url: string, joinCode: string, displayName: string): Promise<HubStatus> {
    return call("hub.join", { url, joinCode, displayName });
  },

  hubLeave(): Promise<HubStatus> {
    return call("hub.leave");
  },

  hubLink(): Promise<HubStatus & { created: boolean }> {
    return call("hub.link");
  },

  hubSyncNow(): Promise<HubStatus> {
    return call("hub.syncNow");
  },

  hubConflicts(): Promise<{ hubProjectId: string; conflicts: HubConflict[] }> {
    return call("hub.conflicts");
  },

  hubResolveConflict(conflictId: number, resolution: "kept-mine" | "redecided"): Promise<{ hubProjectId: string; conflicts: HubConflict[] }> {
    return call("hub.resolveConflict", { conflictId, resolution });
  },

  // -- a hub hosted on this machine (#46). start returns at once with the
  // server "starting"; hub.status moves it to running or failed. probe is
  // one short GET /health.
  hubStart(options: { host?: string; port?: number; dataDir?: string } = {}): Promise<HubStatus> {
    return call("hub.start", options);
  },

  hubStop(): Promise<HubStatus> {
    return call("hub.stop");
  },

  hubProbe(url: string): Promise<HubProbe> {
    return call("hub.probe", { url });
  },

  // -- assignments (#240): for the open book. set and clear are a
  // project_admin's; "" as the chapter means the whole book.
  assignmentsList(): Promise<AssignmentsList> {
    return call("assignments.list");
  },

  assignmentsSet(chapter: string, userId: string): Promise<AssignmentsList> {
    return call("assignments.set", { chapter, userId });
  },

  assignmentsClear(chapter: string): Promise<AssignmentsList> {
    return call("assignments.clear", { chapter });
  },

  // -- users (#237). list and setCurrent are anyone's; the rest is a
  // project_admin's, refused with "forbidden" otherwise.
  usersList(): Promise<UsersList> {
    return call("users.list");
  },

  usersCreate(displayName: string, role: UserRole): Promise<WorkspaceUser> {
    return call("users.create", { displayName, role });
  },

  usersRename(userId: string, displayName: string): Promise<WorkspaceUser> {
    return call("users.rename", { userId, displayName });
  },

  usersDeactivate(userId: string): Promise<WorkspaceUser> {
    return call("users.deactivate", { userId });
  },

  usersSetRole(userId: string, role: UserRole): Promise<WorkspaceUser> {
    return call("users.setRole", { userId, role });
  },

  /** #279: roles on the open project. */
  teamRoles(): Promise<TeamRoles> {
    return call("team.roles");
  },

  /** #279: a user's role on the open project (and its collection); null
   *  returns them to their installation role. A project_admin's. */
  teamSetRole(userId: string, role: UserRole | null): Promise<TeamRoles> {
    return call("team.setRole", { userId, role });
  },

  usersSetCurrent(userId: string): Promise<{ currentUserId: string; displayName: string; role: UserRole }> {
    return call("users.setCurrent", { userId });
  },

  listProjects(): Promise<{ projects: RegisteredProject[] }> {
    return call("project.list");
  },

  listBookProgress(): Promise<{ books: BookProgressEntry[] }> {
    return call("project.listBookProgress");
  },

  forgetProject(projectId: string): Promise<{ forgotten: boolean }> {
    return call("project.forget", { projectId });
  },

  deleteProject(projectId: string): Promise<{ deleted: boolean; managed: boolean }> {
    return call("project.delete", { projectId });
  },

  projectReport(): Promise<ProjectReport> {
    return call("project.report");
  },

  // --- Whole-collection QA report (engine/tc_ai_bridge/qa_report.py) -------
  // A background build: generate, poll status, fetch once with get. Export
  // writes the rows the report screen has filtered down to.

  reportGenerate(): Promise<ReportJobSnapshot> {
    return call("report.generate");
  },

  reportStatus(jobId: string): Promise<ReportJobSnapshot> {
    return call("report.status", { jobId });
  },

  reportGet(jobId: string): Promise<ReportGetResponse> {
    return call("report.get", { jobId });
  },

  reportCancel(jobId: string): Promise<ReportJobSnapshot> {
    return call("report.cancel", { jobId });
  },

  /** `rows` are the export-shaped rows from reportStats.exportRows, not raw
   * ReportRows: the category is a display label and any triage verdict is
   * flattened on. The engine writes exactly the columns it is given. */
  reportExport(
    outputPath: string, format: "csv" | "tsv", rows: ExportRow[],
    columns: ReportExportColumn[],
  ): Promise<ReportExportResult> {
    return call("report.export", { outputPath, format, rows, columns });
  },

  // --- AI triage (engine/tc_ai_bridge/triage.py) --------------------------
  // Optional and online-only. Verdicts are persisted per book as the run
  // produces them, so triageResults reads disk rather than a job — results
  // survive a restart, and a cancelled run keeps whatever it already paid for.

  triageRun(book = "", force = false): Promise<TriageRunResponse> {
    return call("triage.run", { book, force });
  },

  triageStatus(jobId: string): Promise<TriageJobSnapshot> {
    return call("triage.status", { jobId });
  },

  triageCancel(jobId: string): Promise<TriageJobSnapshot> {
    return call("triage.cancel", { jobId });
  },

  /** An empty verdict clears the override and returns the finding to the model. */
  triageOverride(book: string, hash: string, verdict: TriageOverrideVerdict | ""): Promise<TriageOverrideResponse> {
    return call("triage.override", { book, hash, verdict });
  },

  triageResults(book = ""): Promise<TriageResultsResponse> {
    return call("triage.results", { book });
  },

  inspectImport(path: string, metadata?: ImportMetadata, selectedBookIds?: string[]): Promise<ImportPreview> {
    return call("project.inspectImport", { path, metadata, ...(selectedBookIds ? { selectedBookIds } : {}) });
  },

  importProject(path: string, metadata: ImportMetadata, allowDuplicate = false): Promise<ProjectInfo> {
    return call("project.import", { path, metadata, allowDuplicate });
  },

  /** The same import as a background job (#231): the snapshot comes back at
   * once, `importStatus` is polled, and the caller opens the primary book
   * itself from the result's `primaryProjectPath`. */
  importStart(path: string, metadata: ImportMetadata, allowDuplicate = false, selectedBookIds?: string[]): Promise<ImportJobSnapshot> {
    return call("project.import.start", { path, metadata, allowDuplicate, ...(selectedBookIds ? { selectedBookIds } : {}) });
  },

  importStatus(jobId: string): Promise<ImportJobSnapshot> {
    return call("project.import.status", { jobId });
  },

  /** Project Home > Add books: read-only, the books the chosen files or
   *  folders hold, each flagged when the project already has it. */
  inspectAddBooks(projectId: string, paths: string[]): Promise<AddBooksPreview> {
    return call("project.inspectAddBooks", { projectId, paths });
  },

  /** Adds the books as an import job (the snapshot's `result` is an
   *  AddBooksResult once it has succeeded); polled with `importStatus`. An
   *  existing book is skipped unless it is named in `replaceBookIds`. */
  addBooksStart(projectId: string, paths: string[], replaceBookIds: string[]): Promise<ImportJobSnapshot> {
    return call("project.addBooks.start", { projectId, paths, replaceBookIds });
  },

  importCancel(jobId: string): Promise<ImportJobSnapshot> {
    return call("project.import.cancel", { jobId });
  },

  chapterVerses(chapter: string): Promise<{ verses: string[] }> {
    return call("chapter.verses", { chapter });
  },

  /** `headings` is keyed by the verse each heading INTRODUCES, and rides on this
   *  call rather than an RPC of its own: the editor needs them exactly when it
   *  needs the verses, and this call exists to avoid a second round trip (#180).
   *  Empty for a project imported before #180, or a book with no headings. */
  chapterVerseData(chapter: string): Promise<{
    chapter: string;
    verses: Record<string, VerseData>;
    headings: Record<string, VerseHeading[]>;
    /** verse -> recorded edits (verse.history); absent from an older engine. */
    editCounts?: Record<string, number>;
    /** verse -> the paragraph marker it opens in ("q1", "p" ...), only for the
     *  verses whose neighbours' text cannot say: the chapter's first verse and
     *  each verse a heading introduces (#507). Absent from an older engine. */
    openers?: Record<string, string>;
  }> {
    return call("chapter.verseData", { chapter });
  },

  /** Recorded edits, newest first: of one verse, a chapter, or the open book. */
  verseHistory(params: { chapter?: string; verse?: string; limit?: number } = {}): Promise<
    import("../types/finding").VerseHistory> {
    return call("verse.history", params);
  },

  /** #507: one marker edit on the string the verse editor holds. `style`
   *  switches `\k` or `\qs` on the selection, `level` sets the poetry level of
   *  the cursor's line, `break` starts a line at the cursor, `join` runs the
   *  cursor's line on from the one above. Offsets are code points. Nothing is
   *  written: the answer is the new string, to be saved through editVerse.
   *  The engine does this because the frontend never parses USFM. */
  verseMarkup(params: {
    text: string; action: VerseMarkupAction; start: number; end?: number;
    /** `k` or `qs` for `style`; `q`, `q1`, `q2` or `q3` for `level`. */
    marker?: string;
    /** The level the verse's first line is at, which the string does not hold. */
    opening?: string;
  }): Promise<VerseMarkupResult> {
    return call("verse.markup", params);
  },

  /** #507: the text of one heading a verse introduces -- a section heading
   *  (`\s`), a major one (`\ms`), a reference line (`\r`) or a psalm title
   *  before verse 1 (`\d`). `index` is its place among that verse's headings.
   *  The engine writes nothing unless the heading still reads
   *  `expectedOldText`. The answer is the verse's headings after the save. */
  editHeading(chapter: string, verse: string, index: number, newText: string, expectedOldText: string): Promise<{
    chapter: string; verse: string; index: number;
    headings: VerseHeading[];
    /** Marker problems in the saved text; never blocking (the save happened). */
    warnings: string[];
  }> {
    return call("heading.edit", { chapter, verse, index, newText, expectedOldText });
  },

  /** #507: the open book's introduction, in order. Empty for a book with none. */
  bookIntroduction(): Promise<{ bookId: string; entries: IntroEntry[] }> {
    return call("book.introduction", {});
  },

  /** #507: the text of one introduction line; `index` is the entry's own.
   *  Refused unless the line still reads `expectedOldText`. */
  editIntroduction(index: number, newText: string, expectedOldText: string): Promise<{
    entry: IntroEntry;
    warnings: string[];
  }> {
    return call("book.introduction.edit", { index, newText, expectedOldText });
  },

  getVerse(chapter: string, verse: string): Promise<VerseData> {
    return call("verse.get", { chapter, verse });
  },

  async runVerseChecks(chapter: string, verse: string, checks: string[]): Promise<QaFinding[]> {
    const envelope = await invoke<EngineEnvelope<unknown>>("engine_call", {
      method: "verse.runChecks", params: { chapter, verse, checks },
    });
    if (!envelope.success) throw new Error(envelope.error?.message ?? "verse.runChecks failed");
    return envelope.findings ?? [];
  },

  startChecks(scope: "chapter" | "book", chapters: string[], checks: string[]): Promise<CheckJobSnapshot> {
    return call("checks.start", { scope, chapters, checks });
  },

  /** `since`: the previous snapshot's resultsCursor, to receive only the
   *  verses finished after it (#229). Omitted: every verse. */
  checkStatus(jobId: string, since?: number): Promise<CheckJobSnapshot> {
    return call("checks.status", since === undefined ? { jobId } : { jobId, since });
  },

  cancelChecks(jobId: string): Promise<CheckJobSnapshot> {
    return call("checks.cancel", { jobId });
  },

  retryChecks(jobId: string): Promise<CheckJobSnapshot> {
    return call("checks.retry", { jobId });
  },

  decideVerse(
    chapter: string, verse: string, findingId: string,
    status: string, comment?: string, issue?: LanguageQaDecisionIssue,
  ): Promise<Record<string, unknown>> {
    return call("verse.decide", { chapter, verse, findingId, status, comment, issue });
  },

  /** `expectedOldText` is the verse text the edit started from (#127): when
   *  given and the stored verse no longer equals it, the engine writes nothing
   *  and refuses with a REVISION_CONFLICT message. */
  editVerse(chapter: string, verse: string, newText: string, expectedOldText?: string): Promise<{
    committed: boolean;
    issueResolutionsNeedingRecheck: number;
    /** The text the engine stored (a typed save is trimmed); absent from an older engine. */
    newText?: string;
    /** What the reader shows for the saved text (#91); absent from an older engine. */
    display?: import("../types/finding").VerseDisplay;
    /** Marker problems in the saved text; never blocking (the save happened). */
    warnings?: string[];
    /** Set when the edit replaced exactly one word (a learned fix), or typed a
     * learned replacement back (`action: "retracted"`). */
    learned?: VerseEditLearned;
  }> {
    return call("verse.edit", expectedOldText === undefined
      ? { chapter, verse, newText }
      : { chapter, verse, newText, expectedOldText });
  },

  /** #272: the chapter's stored findings, decisions applied, when they still
   *  describe the chapter (`current`); `checkGroups` says which checks they cover. */
  loadChapterFindings(chapter: string): Promise<StoredChapterFindings> {
    return call("check.loadChapterFindings", { chapter });
  },

  listChecksForVerse(chapter: string, verse: string): Promise<NativeCheckListResponse> {
    return call("check.listForVerse", { chapter, verse });
  },

  validateCheckSelection(
    chapter: string, verse: string, tool: NativeCheckTool, groupId: string, checkId: string,
    selections: CheckTargetSelection[], nothingToSelect: boolean,
  ): Promise<CheckSelectionValidation> {
    return call("check.validateSelection", {
      chapter, verse, tool, groupId, checkId, selections, nothingToSelect,
    });
  },

  saveCheckSelection(
    chapter: string, verse: string, tool: NativeCheckTool, groupId: string, checkId: string,
    selections: CheckTargetSelection[], nothingToSelect: boolean,
    provenance: "human" | "bridge_ai", expectedFingerprint: string,
    metadata: Record<string, unknown> = {},
  ): Promise<CheckSelectionMutation> {
    return call("check.saveSelection", {
      chapter, verse, tool, groupId, checkId, selections, nothingToSelect,
      provenance, expectedFingerprint, metadata,
    });
  },

  clearCheckSelection(
    chapter: string, verse: string, tool: NativeCheckTool, groupId: string, checkId: string,
    provenance: "human" | "bridge_ai", expectedFingerprint: string,
    metadata: Record<string, unknown> = {},
  ): Promise<CheckSelectionMutation> {
    return call("check.clearSelection", {
      chapter, verse, tool, groupId, checkId, provenance, expectedFingerprint, metadata,
    });
  },

  listIssueResolutions(chapter: string, verse: string): Promise<IssueResolutionListResponse> {
    return call("issueResolution.list", { chapter, verse });
  },

  saveIssueResolution(
    chapter: string, verse: string,
    check: { tool: NativeCheckTool; groupId: string; checkId: string; expectedFingerprint: string },
    values: {
      selectedText: string;
      issueSummary: string;
      reviewerNote: string;
      proposedCorrection: string;
      evidence: Array<Record<string, unknown> | string>;
    },
  ): Promise<IssueResolutionRecord> {
    return call("issueResolution.save", {
      chapter, verse, tool: check.tool, groupId: check.groupId, checkId: check.checkId,
      expectedFingerprint: check.expectedFingerprint, ...values,
    });
  },

  /** The engine sends the note to the Paratext project the book was imported
   *  from (#347); the caller names no project. The proposed correction and
   *  evidence go in only with `includeProposal` (#358, decision 2). */
  queueIssueResolutionForParatext(
    chapter: string, verse: string, resolutionId: string, includeProposal = false,
  ): Promise<IssueResolutionHandoffResult> {
    return call("issueResolution.queueParatext", { chapter, verse, resolutionId, includeProposal });
  },

  retryIssueResolutionParatext(
    chapter: string, verse: string, resolutionId: string,
  ): Promise<IssueResolutionHandoffResult> {
    return call("issueResolution.retryParatext", { chapter, verse, resolutionId });
  },

  /** #358 decision 3: the reviewer's one click after a linked thread was
   *  resolved in Paratext. The engine refuses unless Paratext shows it done. */
  resolveIssueResolutionFromParatext(
    chapter: string, verse: string, resolutionId: string, threadId: string,
  ): Promise<{ record: IssueResolutionRecord }> {
    return call("issueResolution.resolveFromParatext", { chapter, verse, resolutionId, threadId });
  },

  splitAlignmentSource(chapter: string, verse: string, topId: string, direction: "left" | "right", expectedOriginal: VerseAlignment, undo = false): Promise<{ contexts: AlignmentContext[] }> {
    return call("alignment.splitSource", { chapter, verse, topId, direction, expectedOriginal, undo });
  },
  previewChapterReset(chapter: string): Promise<{ token: string; verses: string[]; groups: number; links: number; decisions: number }> {
    return call("alignment.resetChapter.preview", { chapter });
  },
  startChapterReset(chapter: string, token: string): Promise<ChapterResetJob> {
    return call("alignment.resetChapter.start", { chapter, token });
  },
  stepChapterReset(jobId: string): Promise<{ job: ChapterResetJob; contexts: AlignmentContext[] }> {
    return call("alignment.resetChapter.step", { jobId });
  },
  chapterResetStatus(): Promise<ChapterResetJob> { return call("alignment.resetChapter.status"); },
  cancelChapterReset(jobId: string): Promise<ChapterResetJob> { return call("alignment.resetChapter.cancel", { jobId }); },
  resetAlignment(chapter: string, verse: string, expectedOriginal: VerseAlignment, expectedStateToken: string): Promise<{ contexts: AlignmentContext[]; changed: boolean }> {
    return call("alignment.resetVerse", { chapter, verse, expectedOriginal, expectedStateToken });
  },
  restoreAlignmentReset(chapter: string, verse: string): Promise<{ contexts: AlignmentContext[]; changed: boolean }> {
    return call("alignment.restoreReset", { chapter, verse });
  },
  alignmentResetStatus(chapter: string, verse: string): Promise<{ pending: boolean; canUndo: boolean; chapter: string; verse: string; state: string; token: string; alignment: VerseAlignment; partners: string[]; groups: number; links: number; decisions: number }> {
    return call("alignment.resetStatus", { chapter, verse });
  },
  getAlignment(chapter: string, verse: string): Promise<AlignmentContext> {
    return call("alignment.get", { chapter, verse });
  },

  /** One context per verse for the Cross-verse alignment page (#116);
   *  `verses` are the opaque strings from verseNums, in the order wanted back. */
  getAlignmentRange(chapter: string, verses: string[]): Promise<AlignmentRange> {
    return call("alignment.getRange", { chapter, verses });
  },

  /** Where each unmatched source token in the range was probably realized
   *  (#138/#139). Read-only: accepting one is a separate crossVerseLink call. */
  crossVersePropose(chapter: string, verses: string[]): Promise<CrossVerseProposalResult> {
    return call("alignment.crossVerse.propose", { chapter, verses });
  },

  /** The same question asked of a model as well (#146). Still read-only: a
   *  proposal marked `autoLinkable` is applied by the caller through the same
   *  crossVerseLink below, so there is only ever one writer. */
  crossVerseAiPropose(chapter: string, verses: string[]): Promise<CrossVerseAiProposalResult> {
    return call("alignment.crossVerse.aiPropose", { chapter, verses });
  },

  /** Bridge-private cross-verse link (#117): nothing in alignmentData changes.
   *  Ids are this load's positional ids; the engine stores signatures.
   *  `origin` records what produced the link on the append-only change_log
   *  event ("ai-auto" for an agreed proposal applied without a click, #146). */
  crossVerseLink(
    source: { chapter: string; verse: string; topId: string },
    target: { chapter: string; verse: string; bottomId: string },
    origin = "",
  ): Promise<CrossVerseLinkResult> {
    return call("alignment.crossVerse.link", { source, target, origin });
  },

  /** #217: one composite group -- 1:N, N:1 or N:M -- between one source verse
   *  and one other verse, written as a unit. */
  crossVerseLinkGroup(
    sources: { chapter: string; verse: string; topId: string }[],
    targets: { chapter: string; verse: string; bottomId: string }[],
    origin = "",
  ): Promise<CrossVerseLinkResult> {
    return call("alignment.crossVerse.link", { sources, targets, origin });
  },

  /** Removes the link's whole group (#217): a composite group is one decision. */
  crossVerseUnlink(linkId: string): Promise<CrossVerseLinkResult> {
    return call("alignment.crossVerse.unlink", { linkId });
  },

  crossVerseUnlinkGroup(groupId: string): Promise<CrossVerseLinkResult> {
    return call("alignment.crossVerse.unlink", { groupId });
  },

  /** #216: record that a word has no counterpart, for a reason. Refused when
   *  the word is already aligned or linked: one token, one home. */
  nullSet(
    chapter: string, verse: string, side: NullSide, id: string, reason: NullReason, note = "",
  ): Promise<NullDecisionResult> {
    return call("alignment.null.set", { chapter, verse, side, id, reason, note });
  },

  nullClear(decisionId: string): Promise<NullDecisionResult> {
    return call("alignment.null.clear", { decisionId });
  },

  /** #219: ask the window twice and write what both passes agree on. Sends the
   *  window's words to the configured provider; returns `unavailable` without
   *  a key. Never called on open, import or check.
   *
   *  Since #242 this is the window-scoped background job, started and polled
   *  here, so the two provider calls run on the engine's worker and every
   *  other request keeps answering. `onProgress` receives each snapshot;
   *  `currentPass.number` is the pass in flight. The sync engine method
   *  (`alignment.window.autoAlign`) still exists for scripts and tests. A
   *  cancelled job rejects; nothing was written in that case. */
  async autoAlignWindow(
    chapter: string, verses: string[], apply = true,
    onProgress?: (snapshot: AutoAlignJobStatus) => void,
  ): Promise<AutoAlignWindowResult> {
    const offline = (unavailable: { reason: string; message: string }): AutoAlignWindowResult =>
      ({ chapter, verses, runId: "", calibrationVersion: "", results: [], unavailable });
    let snapshot = await call<AutoAlignJobStatus & { unavailable?: { reason: string; message: string } | null }>(
      "alignment.autoAlign.start", { scope: "window", chapters: [chapter], verses, apply },
    );
    if (!snapshot.jobId) {
      if (snapshot.unavailable) return offline(snapshot.unavailable);
      throw new Error(snapshot.error || "Automatic alignment did not start.");
    }
    for (;;) {
      onProgress?.(snapshot);
      if (AUTO_ALIGN_TERMINAL.has(snapshot.state)) break;
      await new Promise<void>((resolve) => setTimeout(resolve, AUTO_ALIGN_WINDOW_POLL_MS));
      snapshot = await call("alignment.autoAlign.status", { jobId: snapshot.jobId });
    }
    if (snapshot.state === "succeeded" && snapshot.windowResult) return snapshot.windowResult;
    if (snapshot.unavailable) return offline(snapshot.unavailable);
    if (snapshot.state === "cancelled") {
      throw new Error("Automatic alignment was cancelled. Nothing was written.");
    }
    throw new Error(snapshot.error || "Automatic alignment failed.");
  },

  /** Undo what the last automatic pass wrote in one verse, where it is still
   *  exactly as written; anything a reviewer changed since is `skipped`. */
  autoAlignRevert(chapter: string, verse: string): Promise<{
    chapter: string; verse: string; skipped: string[]; context: AlignmentContext;
  }> {
    return call("alignment.autoAlign.revert", { chapter, verse });
  },

  autoAlignVerdict(chapter: string, verse: string): Promise<{ chapter: string; verse: string; verdict: AutoAlignVerdict | null }> {
    return call("alignment.autoAlign.verdict", { chapter, verse });
  },

  /** #221: what aligning a chapter (or the book) would cost, worked out
   *  offline. Shown before the job is started. */
  autoAlignEstimate(scope: AutoAlignScope, chapters: string[] = [], verses?: string[]): Promise<AutoAlignEstimate> {
    return call("alignment.autoAlign.estimate", { scope, chapters, verses });
  },

  /** Start the background job; returns its first snapshot, or `unavailable`
   *  without a key. */
  autoAlignStart(scope: AutoAlignScope, chapters: string[] = [], apply = true, verses?: string[]): Promise<AutoAlignJobStatus & {
    unavailable?: { reason: string; message: string } | null;
  }> {
    return call("alignment.autoAlign.start", { scope, chapters, apply, verses });
  },

  autoAlignStatus(jobId = ""): Promise<AutoAlignJobStatus> {
    return call("alignment.autoAlign.status", { jobId });
  },

  autoAlignCancel(jobId = ""): Promise<AutoAlignJobStatus> {
    return call("alignment.autoAlign.cancel", { jobId });
  },

  autoAlignRetry(jobId: string): Promise<AutoAlignJobStatus> {
    return call("alignment.autoAlign.retry", { jobId });
  },

  getLexiconEntry(strong: string, morph: string): Promise<LexiconEntryResponse> {
    return call("lexicon.getEntry", { strong, morph });
  },

  alignmentStatus(chapter?: string): Promise<AlignmentStatusResponse> {
    return call("alignment.status", chapter ? { chapter } : {});
  },

  realignWords(
    chapter: string, verse: string, topIds: string[], bottomIds: string[],
    expectedOriginal: VerseAlignment,
  ): Promise<AlignmentContext> {
    return call("alignment.realign", { chapter, verse, topIds, bottomIds, expectedOriginal });
  },

  unalignWords(
    chapter: string, verse: string, bottomIds: string[], expectedOriginal: VerseAlignment,
  ): Promise<AlignmentContext> {
    return call("alignment.unalign", { chapter, verse, bottomIds, expectedOriginal });
  },

  undoAlignment(
    chapter: string, verse: string, expectedOriginal: VerseAlignment,
  ): Promise<AlignmentContext> {
    return call("alignment.undo", { chapter, verse, expectedOriginal });
  },

  restoreAlignment(
    chapter: string, verse: string, historyId: string, expectedOriginal: VerseAlignment,
  ): Promise<AlignmentContext> {
    return call("alignment.restore", { chapter, verse, historyId, expectedOriginal });
  },

  /** Read-only: nothing is written to project files. See aiApplyAlignmentProposal. */
  aiProposeAlignment(chapter: string, verse: string, mode: "gap_fill" | "audit" = "gap_fill"): Promise<AlignmentAiProposeResponse> {
    return call("alignment.aiPropose", { chapter, verse, mode });
  },

  aiApplyAlignmentProposal(
    chapter: string, verse: string, proposal: AlignmentAiProposal, expectedOriginal: VerseAlignment,
  ): Promise<AlignmentContext> {
    return call("alignment.aiApplyProposal", { chapter, verse, proposal, expectedOriginal });
  },

  startAIReview(
    scope: "verse" | "chapter" | "book", chapter: string, verse: string,
    mode: "basic" | "advanced",
  ): Promise<AIReviewJobSnapshot> {
    return call("ai.review.start", { scope, chapter, verse, mode });
  },

  aiReviewStatus(jobId: string): Promise<AIReviewJobSnapshot> {
    return call("ai.review.status", { jobId });
  },

  cancelAIReview(jobId: string): Promise<AIReviewJobSnapshot> {
    return call("ai.review.cancel", { jobId });
  },

  retryAIReview(jobId: string): Promise<AIReviewJobSnapshot> {
    return call("ai.review.retry", { jobId });
  },

  listAIReviewsForChapter(chapter: string): Promise<AIReviewChapterResponse> {
    return call("ai.review.listForChapter", { chapter });
  },

  targetSemanticGetRange(inventoryId: string): Promise<TargetSemanticInventory> {
    return call("targetSemantic.getRange", { inventoryId });
  },

  semanticLocationGetRange(runId: string): Promise<SemanticLocationRun> {
    return call("semanticLocation.getRange", { runId });
  },

  paratextGetState(): Promise<DesktopConnectorState> {
    return call("paratext.getState");
  },

  /** #432: move Paratext's active window (its scroll group A-E) to a
   *  reference; the plugin refuses when the window is in no group. */
  paratextSetReference(reference: string): Promise<unknown> {
    return call("paratext.setReference", { reference });
  },

  /** #433: try every queued Paratext write now (a saved resolve retry). */
  paratextFlushOutbox(): Promise<unknown> {
    return call("paratext.flushOutbox");
  },

  /** #282: whether Bridge's Paratext connector is installed on this PC. */
  paratextConnectorStatus(): Promise<ParatextConnectorStatus> {
    return call("paratext.connectorStatus");
  },

  /** #282: start installing (or updating) the connector; returns at once, and
   *  paratextConnectorStatus().install says how it went. One Windows admin prompt. */
  paratextInstallConnector(): Promise<Pick<ParatextConnectorStatus, "install">> {
    return call("paratext.installConnector");
  },

  /** #356: the open book's link to its Paratext project folder. */
  paratextLinkStatus(): Promise<ParatextLinkStatus> {
    return call("paratext.linkStatus");
  },

  /** #356: point every book of the collection at `folder`; refused unless it
   *  holds the same Paratext project (Guid). */
  paratextRelink(folder: string): Promise<ParatextLinkStatus> {
    return call("paratext.relink", { folder });
  },

  /** #356: re-read the Paratext folder (drops this device's memos). */
  paratextRefresh(): Promise<ParatextLinkStatus> {
    return call("paratext.refresh");
  },

  paratextBookNames(): Promise<ParatextBookNames> {
    return call("paratext.bookNames");
  },

  /** #357: the open book's Paratext notes in one chapter, with per-verse counts.
   *  `state` is "building" until the index is ready. */
  paratextNotesForChapter(
    chapter: string, options: { includeResolved?: boolean; kinds?: ParatextNoteKind[] } = {},
  ): Promise<ParatextNotesForChapter> {
    return call("paratext.notesForChapter", { chapter, ...options });
  },

  /** #357: every Paratext note thread on one verse (a bridge covers each verse in it). */
  paratextNotesForVerse(chapter: string, verse: string): Promise<ParatextNotesForVerse> {
    return call("paratext.notesForVerse", { chapter, verse });
  },

  paratextNoteThread(threadId: string): Promise<{ state: ParatextNotesIndexState; thread: ParatextNoteThread | null }> {
    return call("paratext.noteThread", { threadId });
  },

  // #358: Paratext write-back through the outbox (connector 0.8.0).
  paratextThreadsFor(kind: ParatextWriteKind, localId: string): Promise<ParatextThreadsFor> {
    return call("paratext.threadsFor", { kind, localId });
  },

  paratextReplyThread(threadId: string, text: string, kind: ParatextWriteKind, localId: string):
    Promise<{ item: ParatextOutboxItem | null }> {
    return call("paratext.replyThread", { threadId, text, kind, localId });
  },

  paratextResolveThread(threadId: string, kind: ParatextWriteKind, localId: string):
    Promise<{ item: ParatextOutboxItem | null }> {
    return call("paratext.resolveThread", { threadId, kind, localId });
  },

  paratextLinkThread(threadId: string, kind: ParatextWriteKind, localId: string):
    Promise<{ link: Omit<ParatextThreadLink, "thread"> }> {
    return call("paratext.linkThread", { threadId, kind, localId });
  },

  /** #426: a Project Note on this verse from the notes panel, with no Bridge
   *  record behind it. Queued in the outbox and sent now when Paratext is
   *  available; `selectedText`, when given, must occur once in the verse. */
  paratextCreateNote(chapter: string, verse: string, text: string, selectedText = ""):
    Promise<{ item: ParatextOutboxItem | null }> {
    return call("paratext.createNote", { chapter, verse, text, selectedText });
  },

  /** #426/#433: a Paratext thread for a finding or a correction proposal.
   *  `lines` is what the card says about the record; `text` the reviewer's
   *  own note. Same outbox, footer and linked-project rules as a note; the
   *  link is made once Bridge reads the thread back, and a verified Paratext
   *  resolve then closes the record. Same record + same note sends nothing twice. */
  paratextQueueRecord(
    kind: "finding" | "correction_proposal", localId: string, chapter: string, verse: string,
    text: string, lines: string[] = [], selectedText = "",
  ): Promise<{ item: ParatextOutboxItem | null } & ParatextThreadsFor> {
    return call("paratext.queueRecord", { kind, localId, chapter, verse, text, lines, selectedText });
  },

  // #428-#434: the Paratext QA review queue over the books in scope. An apply
  // edits Bridge's copy through the one Scripture writer (or the heading
  // writer) and is read back; with writeParatext the same exact replacement
  // is then queued for the linked Paratext project.
  paratextReviewQueue(status: ParatextReviewFilter | "" = "", scope: ParatextReviewScope | null = null): Promise<ParatextReviewQueue> {
    return call("paratextReview.queue", scope ? { status, scope } : { status });
  },

  paratextReviewPreview(proposalId: string, replacement: string | null = null): Promise<ParatextReviewPreview> {
    return call("paratextReview.preview", { proposalId, replacement });
  },

  paratextReviewDecide(
    proposalId: string, decision: Exclude<ParatextReviewDecisionKind, "reverted">,
    options: { comment?: string; replacement?: string | null; confirmDelete?: boolean; writeParatext?: boolean } = {},
  ): Promise<{ decision: ParatextReviewDecision; item: ParatextReviewItem }> {
    return call("paratextReview.decide", { proposalId, decision, comment: options.comment ?? "",
      replacement: options.replacement ?? null, confirmDelete: options.confirmDelete ?? false,
      // DECISIONS 2026-11-02: after a verified Bridge apply, the same exact
      // replacement may also be written into the linked Paratext project.
      writeParatext: options.writeParatext ?? false });
  },

  /** #431: the reviewer's classification of an interrupted apply. */
  paratextReviewReconcile(proposalId: string, outcome: ParatextReconcileOutcome, note = ""): Promise<{ decision: ParatextReviewDecision; classified: string }> {
    return call("paratextReview.reconcile", { proposalId, outcome, note });
  },

  paratextReviewSaveState(state: Partial<ParatextReviewState>): Promise<{ state: ParatextReviewState }> {
    return call("paratextReview.saveState", { state });
  },

  paratextReviewRevertLatest(): Promise<{ decision: ParatextReviewDecision }> {
    return call("paratextReview.revertLatest");
  },

  paratextReviewExportCsv(outputPath: string): Promise<{ written: boolean; path: string; count: number }> {
    return call("paratextReview.exportCsv", { outputPath });
  },

  /** `cumulative` reports every decision of the book; otherwise this session's.
   *  `outputPath` writes somewhere other than the project's own folder. */
  paratextReviewReport(options: { since?: string; outputPath?: string; cumulative?: boolean } = {}): Promise<ParatextReviewReport> {
    return call("paratextReview.report", { since: options.since ?? "", outputPath: options.outputPath ?? "",
      cumulative: options.cumulative ?? false });
  },

  /** #434: the book's saved reports (interrupted generations cleared) and
   *  what the recovery tab shows beside them. */
  paratextReviewReports(): Promise<ParatextReviewReports> {
    return call("paratextReview.reports");
  },

  paratextReviewLatestReport(path = ""): Promise<{ path: string; html: string }> {
    return call("paratextReview.latestReport", { path });
  },

  /** #434: open a report Bridge wrote in the default browser (Tauri shell). */
  openPath(path: string): Promise<void> {
    return invoke<void>("open_path", { path });
  },

  navigationStatus(context?: string): Promise<NavigationSyncState> {
    return call("navigation.status", { context });
  },

  navigationPoll(context?: string): Promise<NavigationSyncState> {
    return call("navigation.poll", { context });
  },

  navigationBridgeChanged(reference: string): Promise<NavigationSyncState> {
    return call("navigation.bridgeChanged", { reference });
  },

  navigationResolve(
    requestId: string, accepted: boolean, bridgeReference?: string, context?: string,
  ): Promise<NavigationSyncState> {
    return call("navigation.resolve", { requestId, accepted, bridgeReference, context });
  },

  getSettings(): Promise<SettingsData> {
    return call("settings.get");
  },

  setSettings(params: Record<string, unknown>): Promise<SettingsData> {
    return call("settings.set", params);
  },

  // #506: Sign in with ChatGPT. signIn returns at once (the browser opens and
  // the engine waits on its own thread); poll chatgptStatus until it settles.
  chatgptStatus(): Promise<ChatGptState> {
    return call("ai.chatgpt.status");
  },

  chatgptSignIn(): Promise<ChatGptState> {
    return call("ai.chatgpt.signIn");
  },

  chatgptCancelSignIn(): Promise<ChatGptState> {
    return call("ai.chatgpt.cancelSignIn");
  },

  chatgptSignOut(): Promise<ChatGptState> {
    return call("ai.chatgpt.signOut");
  },

  chatgptModels(refresh = false): Promise<{ models: ChatGptModel[]; error: { code: string; message: string } | null }> {
    return call("ai.chatgpt.models", { refresh });
  },

  terminologyList(): Promise<{ rules: TerminologyRule[] }> {
    return call("terminology.list");
  },

  /** Without `overwrite`, an existing rule for the concept is not replaced:
   * nothing is written and it comes back as `conflict`. */
  terminologyRecord(
    conceptId: string, approvedRenderings: string[], rejectedRenderings: string[], overwrite = false,
    extra: { allowedAlternatives?: string[]; inflectedForms?: Record<string, string[]>; matchMode?: "exact" | "prefix" } = {},
  ): Promise<{ rules: TerminologyRule[]; conflict?: TerminologyRule }> {
    return call("terminology.record", { conceptId, approvedRenderings, rejectedRenderings, overwrite, ...extra });
  },

  async pickJsonFile(): Promise<string | null> {
    return invoke<string | null>("pick_json_file");
  },

  // -- house style (layered-rules 6.3/6.4) --
  housestyleList(): Promise<HouseStyleListResponse> {
    return call("housestyle.list", {});
  },
  housestyleNameSuggestions(): Promise<{ suggestions: Array<{ word: string; count: number; variants: string[] }>; checked: boolean }> {
    return call("housestyle.nameSuggestions", {});
  },
  housestyleRecord(entry: HouseStyleEntryInput): Promise<HouseStyleListResponse & { entry: HouseStyleEntry }> {
    return call("housestyle.record", { entry });
  },
  housestyleSetState(key: string, state: "active" | "removed" | "undone"): Promise<HouseStyleListResponse & { entry: HouseStyleEntry }> {
    return call("housestyle.setState", { key, state });
  },
  housestyleExport(outputPath: string): Promise<{ written: boolean; path: string; count: number }> {
    return call("housestyle.export", { outputPath });
  },
  housestyleImport(inputPath: string): Promise<HouseStyleListResponse & { imported: number }> {
    return call("housestyle.import", { inputPath });
  },

  pickSavePath(defaultName: string): Promise<string | null> {
    return invoke<string | null>("pick_save_path", { defaultName });
  },

  /** With blocking publication-gate items open and no override, nothing is
   * written and the answer is `{written: false, blocked: true, gate}`. */
  exportAligned(outputPath: string, override = false): Promise<ExportResult> {
    return call("export.aligned", { outputPath, override });
  },

  exportNonAligned(outputPath: string, override = false): Promise<ExportResult> {
    return call("export.nonAligned", { outputPath, override });
  },

  // --- Stage 8 QA audit (analysis; read-only) -------------------------------

  // --- Stage 9A human review (decisions only; never edits Scripture) --------

  qaReviewGetQueue(filters: ReviewQueueFilters = {}): Promise<ReviewQueuePage> {
    return call("qaReview.getQueue", {
      book: filters.book,
      chapter: filters.chapter,
      canonicalReferences: filters.canonicalReferences,
      kinds: filters.kinds,
      severities: filters.severities,
      coverageDimensions: filters.coverageDimensions,
      dispositions: filters.dispositions,
      reviewStatuses: filters.reviewStatuses,
      lifecycleStatuses: filters.lifecycleStatuses,
      order: filters.order,
      limit: filters.limit,
      cursor: filters.cursor,
    });
  },

  qaReviewGetFinding(findingId: string): Promise<QaFindingDetail> {
    return call("qaReview.getFinding", { findingId });
  },

  /**
   * Record a reviewer's conclusion. `expectedEntityRevision` and
   * `expectedTargetContentHashes` are what make this safe: the engine rejects
   * the write with a `revision_conflict` error rather than clobbering a
   * decision made elsewhere, or accepting one made against text that has since
   * changed. `promote` is the only route from POSSIBLY_MISSING to MISSING.
   */
  qaReviewDecideFinding(
    findingId: string,
    disposition: ReviewerDecision,
    expectedEntityRevision: number,
    options: {
      note?: string;
      promote?: boolean;
      expectedTargetContentHashes?: string[];
    } = {},
  ): Promise<DecideFindingResult> {
    return call("qaReview.decideFinding", {
      findingId,
      disposition,
      expectedEntityRevision,
      expectedTargetContentHashes: options.expectedTargetContentHashes,
      note: options.note,
      promote: options.promote,
    });
  },

  qaReviewAddNote(
    entityType: ReviewEntityType, entityId: string, note: string,
  ): Promise<{ history: ReviewRecord[] }> {
    return call("qaReview.addNote", { entityType, entityId, note });
  },

  // --- Stage 9B correction proposal review / explicit-human application ----

  correctionGetEligibility(findingId: string): Promise<CorrectionEligibility> {
    return call("correction.getEligibility", { findingId });
  },

  correctionGetReviewContext(findingId: string): Promise<CorrectionReviewContext> {
    return call("correction.getReviewContext", { findingId });
  },

  correctionGetProposal(proposalId: string): Promise<CorrectionProposal> {
    return call("correction.getProposal", { proposalId });
  },

  correctionListForFinding(
    findingId: string,
  ): Promise<{
    findingId: string;
    proposals: CorrectionProposal[];
    applications: CorrectionApplicationIntent[];
    correctionWritesBlocked: boolean;
  }> {
    return call("correction.listForFinding", { findingId });
  },

  correctionCreateProposal(options: {
    findingId: string;
    intent: CorrectionIntent;
    humanProposedText?: string;
    explanation?: string;
    requestSuggestion?: boolean;
    /** #315: the rejected proposal this new one replaces; it stays in history. */
    supersedesProposalId?: string;
  }): Promise<CorrectionProposal> {
    return call("correction.createProposal", options);
  },

  correctionEditProposal(proposalId: string, options: {
    proposedText: string;
    explanation?: string;
    expectedProposalRevision: number;
  }): Promise<CorrectionProposal> {
    return call("correction.editProposal", { proposalId, ...options });
  },

  correctionRejectProposal(proposalId: string, options: {
    expectedProposalRevision: number;
    note?: string;
  }): Promise<CorrectionProposal> {
    return call("correction.rejectProposal", { proposalId, ...options });
  },

  correctionRegenerateProposal(proposalId: string, options: {
    expectedProposalRevision: number;
  }): Promise<CorrectionProposal> {
    return call("correction.regenerateProposal", { proposalId, ...options });
  },

  correctionGetProposalHistory(
    proposalId: string,
  ): Promise<{ proposalId: string; events: CorrectionProposalEvent[] }> {
    return call("correction.getProposalHistory", { proposalId });
  },

  correctionApplyProposal(options: {
    proposalId: string;
    expectedProposalRevision: number;
    findingId: string;
    expectedFindingRevision: number;
    applicationId: string;
  }): Promise<CorrectionApplicationIntent> {
    // The engine attributes the write to the signed-in user (#183); a
    // request naming its actor is refused.
    return call("correction.applyProposal", options);
  },

  correctionGetApplicationStatus(applicationId: string): Promise<CorrectionApplicationIntent> {
    return call("correction.getApplicationStatus", { applicationId });
  },

  correctionReanalyzeAffected(options: {
    applicationId: string;
    retry?: boolean;
  }): Promise<CorrectionAffectedAnalysisResult> {
    return call("correction.reanalyzeAffected", options);
  },

  // Stage 9B.4: verification is decided by the backend. The UI renders the
  // verdict and evidence; it never computes one.
  correctionVerifyApplication(options: {
    applicationId: string;
  }): Promise<CorrectionVerificationState> {
    return call("correction.verifyApplication", options);
  },

  correctionGetVerification(applicationId: string): Promise<CorrectionVerificationState> {
    return call("correction.getVerification", { applicationId });
  },

  correctionAcknowledgeCorrected(options: {
    applicationId: string;
    verificationId: string;
    expectedVerificationRevision: number;
    expectedFindingRevision: number;
    note?: string;
  }): Promise<CorrectionVerificationState> {
    return call("correction.acknowledgeCorrected", options);
  },

  // Stage 9A.4 orchestrates the frozen Stage 5--8 engines. Starting a job is
  // explicit; project open only reports persisted state and never starts one.
  analysisJobStart(
    requestedScope: AnalysisScope,
    expectedAnalysisFingerprint: string,
  ): Promise<AnalysisJobSnapshot> {
    return call("analysisJob.start", { requestedScope, expectedAnalysisFingerprint });
  },

  analysisJobStatus(jobId: string): Promise<AnalysisJobSnapshot> {
    return call("analysisJob.status", { jobId });
  },

  analysisJobCancel(jobId: string): Promise<AnalysisJobSnapshot> {
    return call("analysisJob.cancel", { jobId });
  },

  analysisJobGetScopeStatus(requestedScope: AnalysisScope): Promise<AnalysisScopeStatus> {
    return call("analysisJob.getScopeStatus", { requestedScope });
  },
};
