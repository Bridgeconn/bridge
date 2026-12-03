<script lang="ts">
  import PanelWindowsHost from "./lib/components/PanelWindowsHost.svelte";
  import { setSidePanel } from "./lib/editorPrefs";
  import EditorWorkspace from "./lib/components/EditorWorkspace.svelte";
  import { bindWorkspace, savedWorkspace, savedBookWorkspace, rememberLocation, rememberDashboard, reopensOnDashboard, recordProjectOpen, releaseWorkspace, flushWorkspace } from "./lib/projectWorkspace";
  import { onDestroy, onMount } from "svelte";
  import { bridge } from "./lib/api/bridgeClient";
  import { workspaceRecoverySummary, type RecoverySummary } from "./lib/workspaceRecovery";
  import WorkspaceRecoveryDialog from "./lib/components/WorkspaceRecoveryDialog.svelte";
  import { bridgeReference } from "./lib/navigationReference";
  import {
    formatPerfLine, observeLongTasks, perfAbort, perfBegin, perfEnd, perfInFlight, perfResponded, registerPerfRunner,
    setPerfSink,
  } from "./lib/perf";
  import { BUSY_LABEL, MAX_BUSY_TIMEOUTS, checkFailureMessage, isBusyTimeout } from "./lib/checkMonitor";
  import ImportScreen from "./lib/components/ImportScreen.svelte";
  import TopBar from "./lib/components/TopBar.svelte";
  import VerseList from "./lib/components/VerseList.svelte";
  import ReviewPanel from "./lib/components/ReviewPanel.svelte";
  import ScopeConfirmDialog from "./lib/components/ScopeConfirmDialog.svelte";
  import ConfirmDialog from "./lib/components/ConfirmDialog.svelte";
  import { confirmRequest } from "./lib/confirmAction";
  import ScopeNotice from "./lib/components/ScopeNotice.svelte";
  import { resetScopedApply, scopeDialog } from "./lib/scopedApply";
  import { startFlagLoader } from "./lib/flags";
  import ReferencePanel from "./lib/components/ReferencePanel.svelte";
  import SourceTextPanel from "./lib/components/SourceTextPanel.svelte";
  import ParatextNotesPanel from "./lib/components/ParatextNotesPanel.svelte";
  import ReviewQueueHost from "./lib/components/ReviewQueueHost.svelte";
  import FindingContextMenu from "./lib/components/FindingContextMenu.svelte";
  import { isReferencePanel, sidePanelOrder, sidePanels, toggleSidePanel } from "./lib/editorPrefs";
  import { tabLabels } from "./lib/referenceTabs";
  import { verseMin, versesShown, workAreaEmpty } from "./lib/panelFit";
  import { showTab } from "./lib/editorTabs";
  import SidePanel from "./lib/components/SidePanel.svelte";
  import {
    bookmarks, buildPlacesMenu, collectionOf, recentChapters, recordRecentChapter, setPlaces, toggleBookmark,
  } from "./lib/bookmarks";
  import AlignmentReview from "./lib/components/AlignmentReview.svelte";
  import AlignmentHost from "./lib/components/AlignmentHost.svelte";
  import AlignmentTabPane from "./lib/components/AlignmentTabPane.svelte";
  import AutoAlignDialog from "./lib/components/AutoAlignDialog.svelte";
  import AutoAlignStrip from "./lib/components/AutoAlignStrip.svelte";
  import { attachRun, autoAlignFinished, autoAlignReady, autoAlignRun, refreshAutoAlignReady } from "./lib/autoAlignRun";
  import {
    alignmentOpen, closeCrossVerse, crossVerseAnchor, crossVerseInitialVerses, crossVerseOpen, crossVerseRequest, openAlignment, openCrossVerse, requestCrossVerse, showAlignmentTab,
  } from "./lib/alignmentUi";
  import { resetReviewState } from "./lib/reviewStores";
  import SettingsModal from "./lib/components/SettingsModal.svelte";
  import ExportModal from "./lib/components/ExportModal.svelte";
  import PrintPreviewDialog from "./lib/components/PrintPreviewDialog.svelte";
  import {
    followPrintPreviewWindow, hostPrintPreviewWindow, openPrintPreviewWindow, printPreviewDesktop, printPreviewDetached,
    type PrintPreviewContext,
  } from "./lib/printPreviewWindow";
  import ProjectDashboard from "./lib/components/ProjectDashboard.svelte";
  import StartupScreen from "./lib/components/StartupScreen.svelte";
  import UserPicker from "./lib/components/UserPicker.svelte";
  import AssignmentsDialog from "./lib/components/AssignmentsDialog.svelte";
  import { STARTUP_TIMEOUT_MS, mergeStage } from "./lib/startup";
  import type { EngineStartupStage, EngineStartupState } from "./lib/api/bridgeClient";
  import ProjectReportScreen from "./lib/components/ProjectReportScreen.svelte";
  import type { AiCheckReview, AlignmentWorkStatus, BookProgressEntry, CheckJobSnapshot, ProjectReport, QaFinding, StoredChapterFindings, UserRole, VerseDisplay, VerseHeading, WorkspaceUser } from "./lib/types/finding";
  import type {
    QaReport, ReportJobSnapshot, TriageJobSnapshot, TriageRecord,
  } from "./lib/types/report";
  import { isTriageUnavailable } from "./lib/types/report";
  import type { TriageOverrideVerdict } from "./lib/types/finding";
  import {
    project, currentChapter, chapterVerseNums, verseTexts, verseDisplay, headingsByVerse, paraOpenersByVerse, findingsByVerse, historyCountByVerse,
    checkStatusByVerse, alignmentStatusByVerse, loadedChapters, selectedVerse, selectedVerseSet, checkingProgress, approvedCount, verseNums,
    verseKey, settingsOpen, exportOpen, printPreviewOpen, bookApprovedSummary, resetBookState, reviewerMode,
    aiCheckReviewsByVerse, engineLog, appendEngineLog, navigationStatus,
    bookAssignments, localUserId, checkGroupsByVerse, checkRunRequest, type CheckStatus,
  } from "./lib/stores";
  import { get } from "svelte/store";
  import {
    boxesRan, checkListLabel, coversSelection, editorCheckList, groupsOf, mergeFindings,
    toggleCheck, type CheckBoxId,
  } from "./lib/checkSelection";
  import { editorChecks } from "./lib/editorPrefs";
  import { planChapterEntry, shouldReadStored } from "./lib/chapterEntry";
  import { greekRoomChapterSummary, runVerseGreekRoom } from "./lib/verseChecks";
  import { projectRoles, refreshProjectRoles } from "./lib/projectRole";
  import CheckMenu from "./lib/components/CheckMenu.svelte";
  import ActivityBar from "./lib/components/ActivityBar.svelte";
  import UiIcon from "./lib/components/UiIcon.svelte";
  import { tooltip } from "./lib/tooltip";
  import AlignmentMenu from "./lib/components/AlignmentMenu.svelte";
  import { parseGoTo, resolveVerse, verseMissing } from "./lib/goTo";
  import EditorHeader from "./lib/components/EditorHeader.svelte";
  import { editingChapter, editingVerse, editSaving } from "./lib/verseEditor";
  import { languageQaChannel, nudgeLanguageQa, startLanguageQaInline } from "./lib/languageQaInline";
  import { showLanguageQaTab } from "./lib/languageQaPanelUi";
  import { collectionQa, collectionQaRunning, stopCollectionQa } from "./lib/collectionQa";
  import { isProofreadingLocked, proofreading, proofreadingRunning, stopProofreading } from "./lib/proofreading";
  import { proofreadingTarget, showProofreadingTab } from "./lib/proofreadingPanelUi";
  import { revealProofreadingText } from "./lib/proofreadingReveal";
  import { selectedCollectionChecks } from "./lib/checkSelection";
  import { estimateReportSeconds, recordReportBuild } from "./lib/reportEstimate";
  import { bindCollectionStrip, cancelStripJob, proofreadingStripProgress } from "./lib/collectionStrip";
  import { prepareDetail, prepareProgress } from "./lib/openProgress";
  import { startUpdates, stopUpdates, updateStatus } from "./lib/updates";

  let opened = false;
  let engineStatus: "checking" | "ready" | "error" = "checking";
  let activeJobId = "";
  let monitorGeneration = 0;
  let openingBook = "";
  // #210: while a lazy sibling is prepared on the worker, which chapter it is on.
  let openingDetail = "";
  let bookOpenError = "";
  /** A book switch that was not tried because a run holds the app (#528):
   *  shown as it is, without "Could not open book", which read as a fault. */
  let bookOpenNotice = "";
  let droppedPath = "";
  let dropSequence = 0;
  let draggingOver = false;
  let dropError = "";
  let chapterLoadSequence = 0;
  let showingDashboard = false;
  // Alignment Review is a top-level surface alongside the editor, not a
  // replacement for ReviewPanel's per-verse alignment modal.
  let showingAlignmentReview = false;
  // "Align with AI" (2026-11-24): the run is `autoAlignRun`'s, so it outlives
  // the dialog and the editor screen; this only says whether the dialog shows.
  let autoAlignDialogOpen = false;
  // Settings is where a key is saved or a ChatGPT sign-in made: ask again
  // when it closes, or the entry stays disabled until the app is restarted.
  let autoAlignSettingsWasOpen = false;
  $: {
    if (autoAlignSettingsWasOpen && !$settingsOpen) void refreshAutoAlignReady();
    autoAlignSettingsWasOpen = $settingsOpen;
  }
  // A finished run wrote alignment. The open chapter is read again when the
  // run covered it, and only then: a run over other chapters must not reload
  // the one the reviewer is working in. The selected verse is kept
  // (2026-11-25): with no verse given, the chapter's first verse was selected,
  // and an alignment tab that follows the editor moved to verse 1 with its
  // range, filter and scroll reset. Read with get(), so that a verse change
  // does not run this statement.
  let autoAlignFinishedSeen = 0;
  $: if ($autoAlignFinished && $autoAlignFinished.seq !== autoAlignFinishedSeen) {
    autoAlignFinishedSeen = $autoAlignFinished.seq;
    if ($autoAlignFinished.projectPath === ($project?.path ?? "") && $autoAlignFinished.chapters.includes($currentChapter)) {
      void activateChapter($currentChapter, get(selectedVerse) ?? undefined);
    }
  }
  /** Open review, from the dialog or the strip: the verses may be in another
   *  chapter, so it goes the way a finding's request does (#118). */
  function openAutoAlignReview(chapter: string, verses: string[]): void {
    requestCrossVerse(chapter, verses);
  }
  let bookProgress: BookProgressEntry[] = [];
  let dashboardLoading = false;
  let dashboardError = "";
  // #527: moved on when a project is opened or closed, so a book list asked
  // for before that is dropped. Refreshes within one project all still apply.
  let dashboardEpoch = 0;
  let report: ProjectReport | null = null;
  let reportLoading = false;
  let reportError = "";
  // The dashboard's report per book, for the session: a click on a book
  // whose report was built shows it at once (the build reads every verse,
  // minutes on a long book). An entry goes when a check job, a Collection QA
  // book or a new project touches it; Rebuild on the card always rebuilds.
  const reportCache = new Map<string, { report: ProjectReport; builtAt: string }>();
  let reportBuiltAt = "";
  let lastCollectionTick = "";
  // The build in progress: the engine's open book's verse count gives the
  // card its time estimate; the measured time teaches the next estimate.
  let reportEstimateSeconds = 0;
  // The book whose check job the dashboard's Run QA started: its row spins
  // and the report card shows the job; when it succeeds the report is built
  // and shown. Cleared by the next Run QA, View or project open.
  let dashboardQaPath = "";
  // The book a dashboard icon is opening in the engine (a View or a Run QA):
  // the report card shows "Opening X…" instead of the top strip.
  let dashboardOpeningPath = "";
  // Whole-collection QA report (TopBar "Generate report" on the project
  // screen). Built by a background sidecar job (report.generate) that is
  // polled here; the finished payload is fetched once and kept for the
  // rest of the session so returning to the screen is instant.
  let showingReport = false;
  let qaReport: QaReport | null = null;
  let qaReportJob: ReportJobSnapshot | null = null;
  let qaReportError = "";
  let qaReportPollTimer: ReturnType<typeof setTimeout> | undefined;
  let qaReportPollGeneration = 0;
  // AI triage overlay on that report. Optional and online-only: with no
  // verdicts and no API key the report screen renders exactly as it did
  // before triage existed.
  let triageEntries: Record<string, TriageRecord> = {};
  let triageJob: TriageJobSnapshot | null = null;
  let triageAvailable = false;
  let triageUnavailableReason = "";
  let triageError = "";
  let triageThreshold: number | null = 90;
  let triagePollTimer: ReturnType<typeof setTimeout> | undefined;
  let triagePollGeneration = 0;
  let engineNotice = "";
  let engineNoticeTimer: ReturnType<typeof setTimeout> | undefined;
  // #338: the one-time report that workspace.sqlite3 was damaged at startup
  // and what recovery did. Read once from engine.info after the first ping;
  // shown as a modal (WorkspaceRecoveryDialog) until Continue, then gone for
  // the session.
  let workspaceRecovery: RecoverySummary | null = null;
  let settingsInitialPane: "ai" | "quality" | "connections" | "resources" | "terminology" | "languageQa" | "security" = "ai";
  let navigationPollInFlight = false;
  let handlingNavigationRequest = "";
  let lastNavigationReference = "";
  let navigationReference = "";
  let navigationRetryTimer: ReturnType<typeof setTimeout> | undefined;
  let navigationRetryReference = "";
  let navigationRetries = 0;

  function openSettings(pane: "ai" | "quality" | "connections" | "resources" | "terminology" | "languageQa" | "security" = "ai"): void {
    settingsInitialPane = pane;
    settingsOpen.set(true);
  }

  function currentBridgeReference(): string {
    return bridgeReference($project, $currentChapter, $selectedVerse);
  }

  function navigationContext(): string {
    return [
      $project?.path ?? "no-project",
      currentBridgeReference(),
      $editingChapter ? `editing:${$editingChapter}:${$editingVerse}` : "not-editing",
      $editSaving ? "saving" : "idle",
      screen,
    ].join("|");
  }

  // The ★ Bookmarks menu, anchored under its button.
  let placesMenu: { x: number; y: number } | null = null;
  $: currentPlace = $project && $selectedVerse
    ? { collection: collectionOf($project), book: $project.bookId.toLowerCase(), chapter: $currentChapter, verse: $selectedVerse }
    : null;
  $: placesActions = placesMenu ? buildPlacesMenu($bookmarks, $recentChapters, collectionOf($project), currentPlace) : [];

  // #232: every finished responsiveness sample goes to the diagnostics log
  // through the shell, where scripts/perf_table.py reads it; a logging
  // failure is nobody's problem but the log's.
  const logPerfLine = (line: string) => { void bridge.logFrontend("info", line).catch(() => {}); };
  setPerfSink((sample) => logPerfLine(formatPerfLine(sample)));
  // #260: every task over 250 ms is counted (Engine diagnostics) and written
  // to the same log, so the field laptop's 30-minute recording needs no
  // DevTools. A no-op where WebView2 does not expose the longtask timeline.
  const stopLongTasks = observeLongTasks(logPerfLine);
  // A side-panel toggle (#232, Tier A) is timed at the store: the rail and the
  // toolbar both go through toggleSidePanel, whose update notifies here
  // synchronously inside the click, and the paint after it is the response.
  let sidePanelsSeen = false;
  const unsubscribeSidePanels = sidePanels.subscribe(() => {
    if (!sidePanelsSeen) { sidePanelsSeen = true; return; }
    perfBegin("panel.toggle");
    void perfEnd("panel.toggle");
  });
  onDestroy(() => { unsubscribeSidePanels(); registerPerfRunner(null); setPerfSink(null); stopLongTasks(); });
  // The in-app runner for the measurement day (#232): the actions App.svelte
  // can drive without a mouse, each already instrumented. Registered while a
  // book is open in the editor, cleared otherwise.
  $: registerPerfRunner(opened && $project && !showingDashboard ? {
    navigateVerse: async () => {
      const verses = $chapterVerseNums[$currentChapter] ?? [];
      if (verses.length < 2) return;
      const index = verses.indexOf($selectedVerse ?? "");
      selectedVerse.set(verses[(index + 1) % verses.length]);
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
    },
    openChapter: async () => {
      const chapters = $project?.chapters ?? [];
      if (chapters.length < 2) return;
      const index = chapters.indexOf($currentChapter);
      await activateChapter(chapters[(index + 1) % chapters.length]);
    },
    togglePanel: async () => {
      toggleSidePanel("reference");
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
    },
    switchBook: ($project?.importedProjects?.length ?? 0) > 1 ? async () => {
      const siblings = $project?.importedProjects ?? [];
      const index = siblings.findIndex((book) => book.path === $project?.path);
      await switchBook(siblings[(index + 1) % siblings.length].path);
    } : null,
    openReport: async () => { await loadReport(); },
  } : null);

  function openPlacesMenu(event: MouseEvent): void {
    perfBegin("menu.open", "places");
    const rect = (event.currentTarget as HTMLElement).getBoundingClientRect();
    placesMenu = { x: rect.right + 10, y: rect.top };
    void perfEnd("menu.open");
  }

  async function onPlacesAction(event: CustomEvent<{ id: string }>): Promise<void> {
    placesMenu = null;
    const [kind, index] = event.detail.id.split(":");
    if (kind === "toggle") {
      if (!currentPlace) return;
      const error = await toggleBookmark(currentPlace);
      if (error) showNavigationNotice(error);
      return;
    }
    const place = kind === "bm" ? $bookmarks[Number(index)] : kind === "recent" ? $recentChapters[Number(index)] : undefined;
    if (place) await navigateToReportRow(place.book, place.chapter, place.verse ?? "");
  }

  function showNavigationNotice(message: string): void {
    if (engineNoticeTimer) clearTimeout(engineNoticeTimer);
    engineNotice = message;
    engineNoticeTimer = setTimeout(() => { engineNotice = ""; }, 10000);
  }

  async function rejectNavigation(requestId: string, message: string): Promise<void> {
    navigationStatus.set(await bridge.navigationResolve(
      requestId, false, currentBridgeReference(), navigationContext(),
    ));
    showNavigationNotice(message);
  }

  async function handleNavigationCandidate(
    candidate: { reference: string; origin: "paratext" | "logos"; requestId: string },
  ): Promise<void> {
    if (handlingNavigationRequest === candidate.requestId) return;
    handlingNavigationRequest = candidate.requestId;
    const source = candidate.origin === "paratext" ? "Paratext" : "Logos";
    try {
      if (!opened || !$project) {
        await rejectNavigation(candidate.requestId, `${source} moved to ${candidate.reference}; open a Bridge project to follow it.`);
        return;
      }
      if ($editingChapter || $editSaving) {
        await rejectNavigation(candidate.requestId, `${source} moved to ${candidate.reference}. Save or cancel the verse edit before following external navigation.`);
        return;
      }
      const match = /^([1-4]?[A-Z]{2,4})\s+(\d+):(\d+[a-z]?)$/i.exec(candidate.reference);
      if (!match) {
        await rejectNavigation(candidate.requestId, `${source} reported an unsupported Scripture reference.`);
        return;
      }
      const [, bookId, chapter, verse] = match;
      const original = {
        path: $project.path, chapter: $currentChapter, verse: $selectedVerse,
        dashboard: showingDashboard, review: showingAlignmentReview,
      };
      const destination = $project.bookId.toUpperCase() === bookId.toUpperCase()
        ? { path: $project.path }
        : $project.importedProjects?.find((book) => book.bookId.toUpperCase() === bookId.toUpperCase());
      if (!destination) {
        await rejectNavigation(candidate.requestId, `${source} moved to ${candidate.reference}, but that book is not in the open Bridge collection.`);
        return;
      }
      if (destination.path !== $project.path && !(await switchBook(destination.path, false))) {
        await rejectNavigation(candidate.requestId, `Bridge could not open the book requested by ${source}: ${bookOpenError || bookOpenNotice || candidate.reference}.`);
        return;
      }
      let valid = $project?.chapters.includes(chapter) ?? false;
      if (valid) {
        await ensureChapterData(chapter);
        valid = ($chapterVerseNums[chapter] ?? []).includes(verse);
      }
      if (!valid) {
        if ($project?.path !== original.path) {
          await switchBook(original.path, false);
          if ($project?.chapters.includes(original.chapter) && original.verse) {
            await activateChapter(original.chapter, original.verse);
          }
          showingDashboard = original.dashboard;
          showingAlignmentReview = original.review;
        }
        await rejectNavigation(candidate.requestId, `${source} moved to ${candidate.reference}, which is not present in this Bridge project.`);
        return;
      }
      showingDashboard = false;
      showingAlignmentReview = false;
      await activateChapter(chapter, verse);
      navigationStatus.set(await bridge.navigationResolve(
        candidate.requestId, true, currentBridgeReference(), navigationContext(),
      ));
    } catch (error) {
      try {
        await rejectNavigation(
          candidate.requestId,
          `Could not follow ${source} navigation: ${error instanceof Error ? error.message : String(error)}`,
        );
      } catch (resolveError) {
        console.error("Could not reject external navigation", resolveError);
      }
    } finally {
      handlingNavigationRequest = "";
    }
  }

  // Refresh the navigation store from the engine without polling the
  // connectors. Used once at engine-ready and after a respawn so the poll
  // gate below has a real `enabled` value; SettingsModal does the same after
  // a save, so turning sync on later starts the round-trips on the next tick.
  async function refreshNavigationStatus(): Promise<void> {
    try {
      navigationStatus.set(await bridge.navigationStatus());
    } catch (error) {
      console.error("Could not read desktop navigation status", error);
    }
  }

  async function pollNavigation(): Promise<void> {
    if (navigationPollInFlight || engineStatus !== "ready") return;
    // No connector enabled means the engine's coordinator returns at once
    // (navigation.py's poll guard), so the only thing this tick would do is
    // occupy the single-threaded dispatcher line ~75 times a minute (#110).
    // The timer keeps ticking; it just does no RPC until sync is enabled.
    if (!$navigationStatus.enabled) return;
    navigationPollInFlight = true;
    try {
      const state = await bridge.navigationPoll(navigationContext());
      navigationStatus.set(state);
      if (state.candidate) await handleNavigationCandidate(state.candidate);
    } catch (error) {
      console.error("Could not poll desktop navigation", error);
    } finally {
      navigationPollInFlight = false;
    }
  }

  // Sidecar respawns are silent by design (see sidecar.rs) — the new
  // process has no project open, so anything project-scoped will fail
  // with "No project open" until this reconnects it. This is the recovery
  // path for that, not just a status update.
  async function handleEngineRespawn(): Promise<void> {
    if (engineNoticeTimer) clearTimeout(engineNoticeTimer);
    engineNotice = "Engine restarted — reconnecting…";
    try {
      await bridge.ping();
      engineStatus = "ready";
      await refreshNavigationStatus();
    } catch {
      engineStatus = "error";
    }
    const reopenPath = $project?.path;
    if (reopenPath) {
      try {
        const info = await bridge.openProject(reopenPath, $project?.projectId);
        const siblings = $project?.importedProjects;
        if (!info.importedProjects && siblings) info.importedProjects = siblings;
        project.set(info);
        lastNavigationReference = "";
        engineNotice = "Engine restarted — project reconnected automatically.";
      } catch (error) {
        engineNotice = `Engine restarted, but the project could not be reopened automatically (${error instanceof Error ? error.message : String(error)}). Reopen it from Projects if things look stale.`;
      }
    } else {
      engineNotice = "Engine restarted.";
    }
    engineNoticeTimer = setTimeout(() => { engineNotice = ""; }, 10000);
  }

  // The verse marks' own poll (languageQaInline.ts), on the same lifecycle as
  // LanguageQaPanel below -- running while a book is open, restarted when the
  // book changes -- but independent of the panel, which only pages its list.
  let stopLanguageQaInline: (() => void) | null = null;
  let stopFlagLoader: (() => void) | null = null;
  let languageQaInlinePath = "";
  $: {
    const path = $project && opened ? $project.path : "";
    if (path !== languageQaInlinePath) {
      stopLanguageQaInline?.();
      stopLanguageQaInline = null;
      stopFlagLoader?.();
      stopFlagLoader = null;
      languageQaInlinePath = path;
      // A scoped correction's batch belongs to the book it was made in.
      resetScopedApply();
      if (path) stopLanguageQaInline = startLanguageQaInline(path);
      // Reviewer flags (⚑) of each chapter as it is shown.
      if (path) stopFlagLoader = startFlagLoader(path);
    }
  }
  onDestroy(() => {
    stopLanguageQaInline?.();
    stopFlagLoader?.();
  });

  // Collection QA (layered-rules 4.4): while a run checks every book, the app
  // is read-only. checkingProgress.running is what already holds editing,
  // alignment and AI review; the book switcher checks collectionQaRunning.
  // #399: the strip shows the run's own books, percent and time left, and
  // its Cancel (cancelChecks below) reaches the collection job.
  const unbindCollectionStrip = bindCollectionStrip();
  onDestroy(unbindCollectionStrip);
  $: if (!$project || !opened) stopCollectionQa();
  // #505: a proofreading run holds the app the same way, through the same
  // strip (bindCollectionStrip), and is let go of with the project.
  $: if (!$project || !opened) stopProofreading();
  // #528: the notice of a held book switch goes with the run that held it.
  $: if (bookOpenNotice && !$collectionQaRunning && !$proofreadingRunning) bookOpenNotice = "";
  // #279: the signed-in user's role on the open project, re-read when the
  // project or the user changes (a role set in Settings > Users refreshes it too).
  $: projectRoleKey = $project && opened && engineStatus === "ready" ? `${$project.path}|${$localUserId}` : "";
  $: void refreshProjectRoles(Boolean(projectRoleKey));

  // Startup (#233). The loading screen covers the window until the engine
  // answers its first ping; its status line is the latest stage the shell
  // reported. Listen first, then fetch the stages that accumulated before
  // this webview existed (the sidecar usually spawns before the page loads),
  // merged by sequence number so a stage seen both ways counts once. A
  // failure is shown the moment a "failed" or "exited" stage arrives, or
  // after STARTUP_TIMEOUT_MS with no answer; Retry pings again, which
  // respawns a dead sidecar (sidecar.rs send_request).
  let startupState: EngineStartupState | null = null;
  let startupStages: EngineStartupStage[] = [];
  let startupFailure = "";
  let startupDone = false;
  // #237: several users and none chosen yet: the picker comes before Home.
  let needsUserChoice = false;
  // #240: who is signed in (for "My work") and the assignments dialog.
  let localUserRole: UserRole = "project_admin";
  let assigningPath = "";
  let assigningUsers: WorkspaceUser[] = [];
  let assigningBusy = false;
  let assigningError = "";
  let startupTimer: ReturnType<typeof setTimeout> | undefined;
  let startupAttempt = 0;
  let unlistenFileDrop: (() => void) | null = null;
  let appDisposed = false;

  // #287: the window starts hidden behind a small splash window. Show it the
  // moment startup has an outcome: Home on success, the full loading card's
  // failure view (log, Copy diagnostics, Retry) otherwise. The shell also
  // shows it on its own if this never runs (sidecar.rs has the fallback).
  $: if (startupDone || startupFailure) {
    bridge.revealMainWindow().catch((error) => console.error("Could not show the main window", error));
  }

  function noteStartupStage(stage: EngineStartupStage): void {
    startupStages = mergeStage(startupStages, stage);
    if (startupDone) return;
    if (stage.stage === "spawning") startupFailure = "";
    else if (stage.stage === "failed" || stage.stage === "exited") startupFailure = stage.label;
  }

  function armStartupTimeout(attempt: number): void {
    if (startupTimer) clearTimeout(startupTimer);
    startupTimer = setTimeout(() => {
      if (attempt !== startupAttempt || startupDone || appDisposed) return;
      startupFailure = startupFailure || `The engine did not answer within ${STARTUP_TIMEOUT_MS / 1000} seconds.`;
    }, STARTUP_TIMEOUT_MS);
  }

  async function connectEngine(): Promise<void> {
    const attempt = ++startupAttempt;
    engineStatus = "checking";
    startupFailure = "";
    armStartupTimeout(attempt);
    try {
      await bridge.ping();
      if (appDisposed || attempt !== startupAttempt) return;
      if (startupTimer) clearTimeout(startupTimer);
      engineStatus = "ready";
      startupDone = true;
      try {
        const info = await bridge.engineInfo();
        workspaceRecovery = workspaceRecoverySummary(info.workspaceRecovery);
      } catch (error) {
        console.error("Could not read engine info", error);
      }
      await refreshNavigationStatus();
      try {
        const settings = await bridge.getSettings();
        if (!appDisposed) void startUpdates(settings.automaticUpdates ?? true).catch((error) => console.warn("Could not start updater", error));
        reviewerMode.set(settings.reviewerMode);
        needsUserChoice = Boolean(settings.needsUserChoice);
        localUserId.set(settings.localUserId || "");
        localUserRole = settings.localUserRole ?? "project_admin";
        setPlaces(settings);
        triageThreshold = settings.triageHideThreshold > 0 ? settings.triageHideThreshold : null;
      } catch (error) {
        console.error("Could not load reviewer mode", error);
      }
      if (!unlistenFileDrop) {
        const stopListening = await bridge.onFileDrop(
          (paths, at) => void handleDroppedPaths(paths, onDropBox(at)),
          (phase, at) => { draggingOver = phase === "over"; draggingOnBox = phase === "over" && onDropBox(at); },
        );
        if (appDisposed) stopListening();
        else unlistenFileDrop = stopListening;
      }
    } catch (error) {
      if (attempt !== startupAttempt) return;
      engineStatus = "error";
      // A stage that already named the failure (spawn error, early exit) is
      // the better text; the ping's own error is the fallback.
      startupFailure = startupFailure
        || `The engine did not answer: ${error instanceof Error ? error.message : String(error)}`;
    }
  }

  onMount(() => {
    // Whether an AI request could be sent, and a run the engine may still
    // have from before this page was loaded.
    void refreshAutoAlignReady();
    void attachRun();
    let unlistenLog: (() => void) | null = null;
    let unlistenRespawn: (() => void) | null = null;
    let unlistenStage: (() => void) | null = null;
    const navigationTimer = window.setInterval(() => void pollNavigation(), 800);
    void (async () => {
      try {
        const stopStage = await bridge.onEngineStage(noteStartupStage);
        if (appDisposed) stopStage();
        else unlistenStage = stopStage;
      } catch (error) {
        console.error("Could not subscribe to engine startup stages", error);
      }
      try {
        const state = await bridge.engineStartupState();
        if (!appDisposed) {
          startupState = state;
          for (const stage of state.stages) noteStartupStage(stage);
        }
      } catch (error) {
        console.error("Could not read engine startup state", error);
      }
      try {
        const initialLog = await bridge.engineLogRecent(200);
        if (!appDisposed) engineLog.set(initialLog);
      } catch (error) {
        console.error("Could not load engine diagnostics", error);
      }
      try {
        const stopLog = await bridge.onEngineLog(appendEngineLog);
        if (appDisposed) stopLog();
        else unlistenLog = stopLog;
      } catch (error) {
        // Diagnostics are helpful but must never prevent the engine, settings,
        // file-drop handling, or project editor from finishing startup.
        console.error("Could not subscribe to engine diagnostics", error);
      }
      try {
        const stopRespawn = await bridge.onEngineRespawned(() => void handleEngineRespawn());
        if (appDisposed) stopRespawn();
        else unlistenRespawn = stopRespawn;
      } catch (error) {
        console.error("Could not subscribe to engine restart events", error);
      }
      await connectEngine();
    })();
    return () => {
      appDisposed = true;
      stopUpdates();
      unlistenFileDrop?.();
      unlistenLog?.();
      unlistenRespawn?.();
      unlistenStage?.();
      if (startupTimer) clearTimeout(startupTimer);
      if (engineNoticeTimer) clearTimeout(engineNoticeTimer);
      if (navigationRetryTimer) clearTimeout(navigationRetryTimer);
      window.clearInterval(navigationTimer);
    };
  });

  // 2026-11-16 (Joel): a file or folder is dropped on the Projects page's
  // "Add a project" box, not anywhere in the window. A drop anywhere used to
  // leave whatever was open, the editor included, and start an import.
  let draggingOnBox = false;
  function onDropBox(at: { x: number; y: number } | null): boolean {
    const box = document.querySelector<HTMLElement>("[data-import-drop]");
    if (!box || !at) return false;
    const r = box.getBoundingClientRect();
    return at.x >= r.left && at.x < r.right && at.y >= r.top && at.y < r.bottom;
  }
  async function handleDroppedPaths(paths: string[], onBox: boolean) {
    draggingOver = false;
    draggingOnBox = false;
    dropError = "";
    if (!onBox) {
      dropError = document.querySelector("[data-import-drop]")
        ? "Drop the file or folder inside the “Add a project” box."
        : "To add a project, go to Projects and drop the file or folder on the “Add a project” box.";
      return;
    }
    if (paths.length !== 1) {
      dropError = "Drop exactly one project file or folder at a time.";
      return;
    }
    await showProjectHome();
    droppedPath = paths[0];
    dropSequence += 1;
  }

  async function showProjectHome() {
    releaseWorkspace();
    clearDashboard();
    chapterLoadSequence += 1;
    await stopActiveJob();
    resetBookState();
    resetReviewState();
    project.set(null);
    opened = false;
    showingAlignmentReview = false;
    showingReport = false;
    stopReportPolling();
    qaReport = null;
    qaReportJob = null;
    qaReportError = "";
    openingBook = "";
    bookOpenError = "";
  }

  // #240: the open book's assignments, for the chapter list's marks.
  async function loadAssignments(): Promise<void> {
    try {
      bookAssignments.set((await bridge.assignmentsList()).assignments);
    } catch {
      bookAssignments.set([]);
    }
  }

  async function openAssignments(path: string): Promise<void> {
    assigningError = "";
    if ($project && path !== $project.path && !(await switchBook(path, false))) return;
    try {
      assigningUsers = (await bridge.usersList()).users;
      await loadAssignments();
      assigningPath = path;
    } catch (error) {
      assigningError = error instanceof Error ? error.message : String(error);
    }
  }

  /** One chapter ("" = whole book) set or cleared through the existing
   *  team_assignments calls (#240). #378: the Assign dialog applies a batch
   *  as one call per changed chapter, so the dashboard is refreshed once by
   *  onApplied rather than after each; resolves false when the save failed,
   *  so the dialog stops there. */
  async function assign(chapter: string, userId: string, refresh = true): Promise<boolean> {
    assigningBusy = true;
    assigningError = "";
    try {
      const listed = userId ? await bridge.assignmentsSet(chapter, userId) : await bridge.assignmentsClear(chapter);
      bookAssignments.set(listed.assignments);
      if (refresh) void loadDashboard();
      return true;
    } catch (error) {
      assigningError = error instanceof Error ? error.message : String(error);
      return false;
    } finally {
      assigningBusy = false;
    }
  }

  $: if (opened && $project && !showingDashboard && !showingReport && !openingBook && ($chapterVerseNums[$currentChapter] ?? []).includes($selectedVerse ?? "")) {
    rememberLocation($project, $currentChapter, $selectedVerse, showingAlignmentReview ? "review" : "editor");
  }
  // #525: a project left on its dashboard (the book closed with the × beside
  // its name) opens on the dashboard again, not inside the book that was closed.
  $: if (opened && $project) rememberDashboard($project, showingDashboard);

  async function handleOpened() {
    if (!$project) return;
    const initial = $project;
    clearDashboard();
    const saved = bindWorkspace(initial);
    recordProjectOpen(initial);
    opened = true;
    showingDashboard = reopensOnDashboard(saved);
    if (saved && !showingDashboard) {
      try {
        const sibling = initial.importedProjects?.find(p => p.bookId.toLowerCase() === saved.book.toLowerCase());
        if (sibling && sibling.path !== initial.path) await switchBook(sibling.path, false);
        if (!$project || !opened) return;
        await enterCurrentProject();
        showingAlignmentReview = saved.view === "review";
      } catch (cause) {
        showingDashboard = true;
        showNavigationNotice(`Could not restore the saved location. Open a book to continue: ${String(cause)}`);
      }
    }
    report = null;
    reportError = "";
    reportBuiltAt = "";
    reportCache.clear();
    dashboardQaPath = "";
    void loadAssignments();
    // #232: "open a project" ends when the dashboard it lands on has painted.
    void loadDashboard().then(() => perfEnd("project.open"));
    // The QA report is deliberately NOT built here. Measured on Genesis of a
    // real Hindi IRV import: build_book_report() takes ~130 s (project_scan
    // 78 s + exception_first_queue 44 s), and the sidecar's stdio loop is
    // single-threaded, so every other request queues behind it -- the 30 s
    // client timeout fired and the whole app was unresponsive until Python
    // finished. It is requested explicitly from the dashboard instead.
  }

  // #527: the book list is the open project's, never the last one's. Until the
  // new list arrives the dashboard shows its loading state, and the count the
  // header and the two run bars give is not the previous project's.
  function clearDashboard(): void {
    dashboardEpoch += 1;
    bookProgress = [];
    dashboardLoading = false;
    dashboardError = "";
  }

  async function loadDashboard(): Promise<void> {
    const epoch = dashboardEpoch;
    dashboardLoading = true;
    dashboardError = "";
    try {
      const books = (await bridge.listBookProgress()).books;
      if (epoch === dashboardEpoch) bookProgress = books;
    } catch (error) {
      if (epoch === dashboardEpoch) dashboardError = error instanceof Error ? error.message : String(error);
    } finally {
      if (epoch === dashboardEpoch) dashboardLoading = false;
    }
  }

  async function loadReport(): Promise<void> {
    const path = $project?.path ?? "";
    const verseCount = bookProgress.find((book) => book.path === path)?.progress?.verseCount ?? 0;
    reportEstimateSeconds = estimateReportSeconds(verseCount);
    const started = Date.now();
    perfBegin("book.report", $project?.bookId ?? "");
    reportLoading = true;
    reportError = "";
    perfResponded("book.report");
    try {
      report = await bridge.projectReport();
      reportBuiltAt = new Date().toISOString();
      if (path) reportCache.set(path, { report, builtAt: reportBuiltAt });
      recordReportBuild(verseCount, (Date.now() - started) / 1000);
    } catch (error) {
      reportError = error instanceof Error ? error.message : String(error);
    } finally {
      reportLoading = false;
      void perfEnd("book.report");
    }
  }

  function openDashboard(): void {
    showingAlignmentReview = false;
    showingReport = false;
    showingDashboard = true;
    void loadDashboard();
    // Same reasoning as handleOpened: whichever book is open, the report is
    // minutes of synchronous work that blocks the sidecar, so it is a button.
  }

  // -- whole-collection QA report ---------------------------------------

  const REPORT_TERMINAL = new Set(["succeeded", "failed", "cancelled"]);

  function stopReportPolling(): void {
    qaReportPollGeneration += 1;
    if (qaReportPollTimer) clearTimeout(qaReportPollTimer);
    qaReportPollTimer = undefined;
  }

  function openReportScreen(): void {
    showingAlignmentReview = false;
    showingReport = true;
    if (!qaReport && !qaReportJob) void generateReport();
    // Verdicts live on disk, so a previous session's triage is already
    // available the moment the screen opens — no run required.
    void loadTriageResults();
  }

  async function generateReport(): Promise<void> {
    qaReportError = "";
    stopReportPolling();
    const generation = qaReportPollGeneration;
    try {
      let snapshot: ReportJobSnapshot;
      try {
        snapshot = await bridge.reportGenerate();
      } catch (error) {
        // A build is already running (a double click, or a second window
        // on the same sidecar): follow it rather than fail.
        const message = error instanceof Error ? error.message : String(error);
        if (!/already/i.test(message)) throw error;
        snapshot = await bridge.reportStatus("");
      }
      if (generation !== qaReportPollGeneration) return;
      qaReportJob = snapshot;
      await pollReport(snapshot.jobId, generation);
    } catch (error) {
      if (generation !== qaReportPollGeneration) return;
      qaReportError = error instanceof Error ? error.message : String(error);
      qaReportJob = null;
    }
  }

  async function pollReport(jobId: string, generation: number): Promise<void> {
    while (generation === qaReportPollGeneration) {
      const snapshot = await bridge.reportStatus(jobId);
      if (generation !== qaReportPollGeneration) return;
      qaReportJob = snapshot;
      if (REPORT_TERMINAL.has(snapshot.state)) {
        if (snapshot.ready) {
          const fetched = await bridge.reportGet(jobId);
          if (generation !== qaReportPollGeneration) return;
          qaReport = fetched.report;
          // Some books unreadable: the report still stands, say which part is missing.
          if (snapshot.error) qaReportError = snapshot.error;
        } else {
          qaReportError = snapshot.error
            || (snapshot.state === "cancelled" ? "Report generation was cancelled." : "Report generation failed.");
        }
        return;
      }
      await new Promise<void>((resolve) => { qaReportPollTimer = setTimeout(resolve, 500); });
    }
  }

  async function cancelReport(): Promise<void> {
    if (!qaReportJob) return;
    try {
      qaReportJob = await bridge.reportCancel(qaReportJob.jobId);
    } catch (error) {
      qaReportError = error instanceof Error ? error.message : String(error);
    }
  }

  // -- AI triage overlay -------------------------------------------------
  //
  // Verdicts are persisted per book by the engine, so they are always read
  // from disk (triage.results) rather than from the job — they survive a
  // restart, and a cancelled run keeps whatever it already paid for. The
  // report itself never depends on any of this having happened.

  /**
   * Reads verdicts off disk. With no `book` this replaces the whole map;
   * with one it merges just that book's verdicts in, which is what the
   * mid-run refresh wants — re-reading all 66 books every second to watch
   * one of them change would be pointless file I/O.
   */
  async function loadTriageResults(book = ""): Promise<void> {
    try {
      const results = await bridge.triageResults(book);
      triageEntries = book ? { ...triageEntries, ...results.entries } : results.entries;
      triageAvailable = results.available;
      triageUnavailableReason = results.unavailableReason;
    } catch (error) {
      // A failure here must never break the report: the page simply shows
      // no verdicts and the run button stays disabled.
      triageError = error instanceof Error ? error.message : String(error);
    }
  }

  async function runTriage(): Promise<void> {
    triageError = "";
    stopTriagePolling();
    const generation = triagePollGeneration;
    try {
      const started = await bridge.triageRun();
      if (generation !== triagePollGeneration) return;
      if (isTriageUnavailable(started)) {
        triageError = started.message;
        triageAvailable = false;
        triageUnavailableReason = started.message;
        return;
      }
      triageJob = started;
      await pollTriage(started.jobId, generation);
    } catch (error) {
      if (generation !== triagePollGeneration) return;
      triageError = error instanceof Error ? error.message : String(error);
      triageJob = null;
    }
  }

  async function pollTriage(jobId: string, generation: number): Promise<void> {
    while (generation === triagePollGeneration) {
      const snapshot = await bridge.triageStatus(jobId);
      if (generation !== triagePollGeneration) return;
      triageJob = snapshot;
      if (REPORT_TERMINAL.has(snapshot.state)) {
        // Even a cancelled or partly-failed run leaves verdicts on disk, so
        // this full read is always worth doing.
        await loadTriageResults();
        if (snapshot.error) triageError = snapshot.error;
        return;
      }
      // Refresh mid-run so verdicts appear as they are bought, not only at
      // the end — a whole-Bible run is long and silent otherwise. Scoped to
      // the book in flight: nothing else can have changed.
      if (snapshot.currentBook) await loadTriageResults(snapshot.currentBook);
      await new Promise<void>((resolve) => { triagePollTimer = setTimeout(resolve, 1000); });
    }
  }

  function stopTriagePolling(): void {
    triagePollGeneration += 1;
    if (triagePollTimer) clearTimeout(triagePollTimer);
    triagePollTimer = undefined;
  }

  async function cancelTriage(): Promise<void> {
    if (!triageJob) return;
    try {
      triageJob = await bridge.triageCancel(triageJob.jobId);
    } catch (error) {
      triageError = error instanceof Error ? error.message : String(error);
    }
  }

  async function setTriageThreshold(value: number | null): Promise<void> {
    triageThreshold = value;
    try {
      await bridge.setSettings({ triageHideThreshold: value ?? 0 });
    } catch {
      // A settings write failure must not fight the reviewer's slider: the
      // value stands for this session and simply is not remembered.
    }
  }

  async function overrideTriage(
    book: string, hash: string, verdict: TriageOverrideVerdict | "",
  ): Promise<void> {
    try {
      const result = await bridge.triageOverride(book, hash, verdict);
      triageEntries = { ...triageEntries, [hash]: result.record };
    } catch (error) {
      triageError = error instanceof Error ? error.message : String(error);
    }
  }

  // A row in the report table → that verse in the editor, switching to the
  // row's book first when it isn't the one currently open.
  async function navigateToReportRow(bookId: string, chapter: string, verse: string): Promise<void> {
    if (!$project) return;
    const wanted = bookId.toLowerCase();
    if ($project.bookId.toLowerCase() !== wanted) {
      const path = $project.importedProjects?.find((book) => book.bookId.toLowerCase() === wanted)?.path
        ?? bookProgress.find((book) => book.bookId.toLowerCase() === wanted)?.path;
      if (!path) {
        showNavigationNotice(`${bookId.toUpperCase()} is not in the open collection.`);
        return;
      }
      if (!(await switchBook(path, false))) return;
    }
    await navigateToFinding(chapter, verse);
  }

  async function enterBookFromDashboard(path: string): Promise<void> {
    // switchBook() no-ops when path === $project.path, which is exactly the
    // first-open interstitial case (enterCurrentProject was never called
    // yet) — so the already-open primary book's own row needs this instead.
    if ($project && path === $project.path) {
      showingDashboard = false;
      if (!$loadedChapters[$currentChapter]) await enterCurrentProject();
      return;
    }
    await switchBook(path);
    showingDashboard = false;
  }

  // The row's View QA report shows that book's report in the dashboard's
  // right panel without leaving the dashboard. A report kept from earlier
  // in the session is shown at once, with no engine call: the book is not
  // opened until something needs it open (Rebuild, Run QA again, a verse
  // click), because project.open costs the same every time and the engine
  // holds one book. Without a kept copy the book is opened, then built.
  // Never runs a check.
  async function previewBookOnDashboard(path: string): Promise<void> {
    if (activeJobId) return;
    dashboardQaPath = "";
    const cached = reportCache.get(path);
    if (cached) {
      report = cached.report;
      reportBuiltAt = cached.builtAt;
      reportError = "";
      return;
    }
    if ($project && path === $project.path) {
      if (!reportLoading) { report = null; reportBuiltAt = ""; void loadReport(); }
      return;
    }
    report = null;
    reportBuiltAt = "";
    reportError = "";
    dashboardOpeningPath = path;
    try {
      if (await switchBook(path, false)) void loadReport();
    } finally {
      dashboardOpeningPath = "";
    }
  }

  /** The report card's Rebuild: the shown report's book, opened first when
   *  the engine has another one open (a kept copy was shown without it). */
  async function rebuildDashboardReport(): Promise<void> {
    const path = shownReportPath();
    if (!path || activeJobId) return;
    if (!$project || path !== $project.path) {
      report = null;
      reportBuiltAt = "";
      dashboardOpeningPath = path;
      try {
        if (!(await switchBook(path, false))) return;
      } finally {
        dashboardOpeningPath = "";
      }
    }
    await loadReport();
  }

  /** The report card's close icon (#528): the card goes back to its first
   *  state. Only what is shown is dropped: the copy kept for the session
   *  stays, so the row's View QA report shows it again at once. A job that
   *  ended badly leaves the card too; one still running is not touched. */
  function closeDashboardReport(): void {
    if (reportLoading) return;
    report = null;
    reportBuiltAt = "";
    reportError = "";
    if (!activeJobId) dashboardQaPath = "";
  }

  /** A row of a proofreading report (#528), from the header's report dialog
   *  or the one-book report in the card: its verse in the editor, the book
   *  opened first when it is another one, and the Review panel on its
   *  Proofreading tab, which opens on that chapter's findings. The words the
   *  finding quotes are then lit in the verse, or in the introduction for a
   *  finding that is in it. Nothing is shown when the editor did not get
   *  there (a book that is not in the collection, a switch that was refused). */
  async function navigateToProofreadingRow(bookId: string, chapter: string, verse: string, text = ""): Promise<void> {
    const target = proofreadingTarget({ chapter, verse });
    await navigateToReportRow(bookId, target.chapter, target.verse);
    if (!$project || $project.bookId.toLowerCase() !== bookId.toLowerCase() || showingDashboard) return;
    showProofreadingTab();
    void revealProofreadingText({ chapter, verse, original: text });
  }

  /** The path of the book whose report the dashboard shows, which may not
   *  be the engine's open book. */
  function shownReportPath(): string {
    const wanted = (report?.bookId ?? "").toLowerCase();
    if (!wanted) return $project?.path ?? "";
    return bookProgress.find((book) => (book.bookId ?? "").toLowerCase() === wanted)?.path
      ?? $project?.importedProjects?.find((book) => book.bookId.toLowerCase() === wanted)?.path
      ?? $project?.path ?? "";
  }

  /** A verse row of the dashboard's report: open its book first when the
   *  report shown is a kept copy of another book's. */
  async function navigateFromDashboardReport(chapter: string, verse: string): Promise<void> {
    const bookId = report?.bookId ?? $project?.bookId ?? "";
    await navigateToReportRow(bookId, chapter, verse);
  }

  /** The dashboard row's Run QA: the whole book, with the Collection QA
   *  check selection, as a normal check job shown in the report card (not
   *  the top strip), then that book's report. The book is opened in the
   *  engine without leaving the dashboard; a lazy book is prepared first. */
  async function runBookQaFromDashboard(path: string): Promise<void> {
    if (activeJobId || $collectionQaRunning || $proofreadingRunning || !path) return;
    report = null;
    reportBuiltAt = "";
    reportError = "";
    if (!$project || path !== $project.path) {
      dashboardOpeningPath = path;
      try {
        if (!(await switchBook(path, false))) return;
      } finally {
        dashboardOpeningPath = "";
      }
    }
    reportCache.delete(path);
    dashboardQaPath = path;
    try {
      await beginChecks("book", [], [...$selectedCollectionChecks]);
    } catch (error) {
      dashboardQaPath = "";
      bookOpenError = error instanceof Error ? error.message : String(error);
    }
  }

  async function cancelDashboardQa(): Promise<void> {
    if (!activeJobId) return;
    applyJobSnapshot(await bridge.cancelChecks(activeJobId));
  }

  // A Collection QA run writes a book's progress as it finishes each book:
  // the dashboard's rows re-read it then, and once more when the run ends,
  // and every cached report is let go (its findings changed).
  $: {
    const snapshot = $collectionQa;
    const tick = snapshot ? `${snapshot.jobId}:${snapshot.completedBooks}:${$collectionQaRunning}` : "";
    if (tick !== lastCollectionTick) {
      const wasRun = lastCollectionTick !== "";
      lastCollectionTick = tick;
      if (wasRun && snapshot && opened) {
        reportCache.clear();
        if (showingDashboard) void loadDashboard();
      }
    }
  }

  // Shared by initial open and book switching: land on the first chapter
  // and its first verse once `project` points at the book to display.
  async function enterCurrentProject(): Promise<void> {
    if (!$project) return;
    const saved = savedBookWorkspace($project);
    const chapter = saved?.book.toLowerCase() === $project.bookId.toLowerCase() && $project.chapters.includes(saved.chapter) ? saved.chapter : $project.chapters[0] ?? "1";
    await activateChapter(chapter, saved?.book.toLowerCase() === $project?.bookId.toLowerCase() ? saved?.verse : undefined);
  }

  // Switch to a sibling book from a multi-book import. The sidecar's
  // project.open doesn't echo back importedProjects (only project.import
  // does), so the sibling list is carried forward on the frontend instead
  // of being re-fetched.
  async function switchBook(path: string, enterEditor = true): Promise<boolean> {
    if (!$project || openingBook) return false;
    if (path === $project.path) return true;
    if ($collectionQaRunning) {
      bookOpenError = "";
      bookOpenNotice = "Collection QA is running. Pause or cancel it before switching books.";
      return false;
    }
    const siblings = $project.importedProjects;
    const destination = siblings?.find((book) => book.path === path);
    // #528: a proofreading run holds only the books it has still to read.
    // One it has finished, and one that was never in it, open as usual.
    const wantedId = destination?.bookId ?? bookProgress.find((book) => book.path === path)?.bookId ?? "";
    if (isProofreadingLocked(wantedId)) {
      bookOpenError = "";
      bookOpenNotice = `${destination?.bookName || wantedId.toUpperCase()} is still to be read by the proofreading run. `
        + "It can be opened when its reading ends, or cancel the run. Books already read, and books not in the run, can be opened now.";
      return false;
    }
    perfBegin("book.switch", destination?.bookId ?? "");
    openingBook = destination?.bookName ?? "book";
    openingDetail = "";
    bookOpenError = "";
    bookOpenNotice = "";
    perfResponded("book.switch");
    try {
      await stopActiveJob();
      const info = await bridge.openProject(path, undefined, (snapshot) => { openingDetail = prepareDetail(snapshot); });
      openingDetail = "";
      if (!info.importedProjects && siblings) info.importedProjects = siblings;
      flushWorkspace();
      chapterLoadSequence += 1;
      resetBookState();
      resetReviewState();
      bindWorkspace(info);
      project.set(info);
      recordProjectOpen(info);
      void loadAssignments();
      if (enterEditor) await enterCurrentProject();
      void perfEnd("book.switch");
      return true;
    } catch (error) {
      perfAbort("book.switch");
      bookOpenError = error instanceof Error ? error.message : String(error);
      return false;
    } finally {
      openingBook = "";
    }
  }

  async function ensureChapterData(chapter: string, force = false): Promise<void> {
    const knownVerses = $chapterVerseNums[chapter] ?? [];
    if (
      !force && knownVerses.length > 0 &&
      knownVerses.every((verse) => Object.prototype.hasOwnProperty.call($verseTexts, verseKey(chapter, verse)))
    ) return;
    const expectedPath = $project?.path;
    const { verses, headings, editCounts, openers } = await bridge.chapterVerseData(chapter);
    if (expectedPath !== $project?.path) return;
    const verseIds = Object.keys(verses);
    chapterVerseNums.update((m) => ({ ...m, [chapter]: verseIds }));

    const texts: Record<string, string> = {};
    const displays: Record<string, VerseDisplay> = {};
    const alignmentStatuses: Record<string, AlignmentWorkStatus> = {};
    for (const [v, data] of Object.entries(verses)) {
      texts[verseKey(chapter, v)] = data.text;
      // The engine says what the verse shows (#91); the reader never parses USFM.
      if (data.display) displays[verseKey(chapter, v)] = data.display;
      alignmentStatuses[verseKey(chapter, v)] = data.alignmentStatus;
    }
    // Keyed by verseKey like everything else here: a bare verse number would
    // collide across chapters (gotcha 7).
    const headingRows: Record<string, VerseHeading[]> = {};
    for (const [v, rows] of Object.entries(headings ?? {})) {
      headingRows[verseKey(chapter, v)] = rows;
    }
    // #507: the paragraph a verse opens in, where only the source knows it.
    // The chapter's old entries go first: a reload must not keep one the
    // engine no longer sends.
    const openerRows: Record<string, string> = {};
    for (const [v, marker] of Object.entries(openers ?? {})) openerRows[verseKey(chapter, v)] = marker;
    const chapterKeys = new Set(verseIds.map((v) => verseKey(chapter, v)));
    verseTexts.update((t) => ({ ...t, ...texts }));
    verseDisplay.update((d) => ({ ...d, ...displays }));
    headingsByVerse.update((h) => ({ ...h, ...headingRows }));
    paraOpenersByVerse.update((existing) => ({
      ...Object.fromEntries(Object.entries(existing).filter(([key]) => !chapterKeys.has(key))), ...openerRows,
    }));
    alignmentStatusByVerse.update((existing) => ({ ...existing, ...alignmentStatuses }));
    const counts: Record<string, number> = {};
    for (const [v, n] of Object.entries(editCounts ?? {})) counts[verseKey(chapter, v)] = n;
    historyCountByVerse.update((existing) => ({ ...existing, ...counts }));
  }

  async function hydrateChapterAIReviews(
    chapter: string, expectedProjectPath: string, sequence: number,
  ): Promise<void> {
    try {
      const result = await bridge.listAIReviewsForChapter(chapter);
      if (
        sequence !== chapterLoadSequence || chapter !== $currentChapter
        || ($project?.path ?? "") !== expectedProjectPath
      ) return;
      const updates: Record<string, AiCheckReview[]> = {};
      for (const [verse, reviews] of Object.entries(result.reviewsByVerse)) {
        updates[verseKey(chapter, verse)] = reviews;
      }
      aiCheckReviewsByVerse.update((existing) => ({ ...existing, ...updates }));
    } catch (error) {
      console.error("Could not restore chapter AI reviews", error);
    }
  }

  /** `seen`: every verse status this job has reported so far. monitorJob polls
   *  checks.status with a cursor, so each snapshot carries only the verses
   *  finished since the previous poll (#229) and the end-of-job bookkeeping
   *  below reads the tally instead. A caller holding a full snapshot omits it. */
  function applyJobSnapshot(
    snapshot: CheckJobSnapshot, seen: Record<string, "succeeded" | "failed"> = {},
  ): void {
    chapterVerseNums.update((existing) => ({ ...existing, ...snapshot.chapterVerses }));

    // #251: the job ran some checks. Each verse keeps its findings of the
    // others, remembers what has run, and earns its ✓ only once every check
    // in the reviewer's selection has run on it.
    const groups = snapshot.checkGroups ?? groupsOf(snapshot.checks);
    const selection = editorCheckList();
    const results = Object.entries(snapshot.results);
    for (const [key, result] of results) seen[key] = result.status;
    if (results.length > 0) {
      const ranByVerse = get(checkGroupsByVerse);
      const groupUpdates: Record<string, string[]> = {};
      const statusUpdates: Record<string, CheckStatus> = {};
      for (const [key, result] of results) {
        const ran = result.status === "succeeded"
          ? [...new Set([...(ranByVerse[key] ?? []), ...groups])] : (ranByVerse[key] ?? []);
        groupUpdates[key] = ran;
        statusUpdates[key] = result.status === "failed" ? "failed"
          : coversSelection(ran, selection) ? "succeeded" : "pending";
      }
      findingsByVerse.update((existing) => {
        const next = { ...existing };
        for (const [key, result] of results) next[key] = mergeFindings(existing[key], result.findings, groups);
        return next;
      });
      checkGroupsByVerse.update((existing) => ({ ...existing, ...groupUpdates }));
      checkStatusByVerse.update((existing) => ({ ...existing, ...statusUpdates }));
    }

    const terminal = ["succeeded", "failed", "cancelled"].includes(snapshot.state);
    // The job's Language QA pass published a new generation: redraw the marks
    // now rather than at the channel's next idle tick.
    if (terminal && snapshot.checks.includes("languageQa")) nudgeLanguageQa();
    if (terminal) {
      checkStatusByVerse.update((existing) => {
        const next = { ...existing };
        for (const [chapter, verses] of Object.entries(snapshot.chapterVerses)) {
          for (const verse of verses) {
            const key = verseKey(chapter, verse);
            if (!seen[key]) next[key] = snapshot.state === "cancelled" ? "cancelled" : "failed";
          }
        }
        return next;
      });
      loadedChapters.update((existing) => {
        const next = { ...existing };
        for (const [chapter, verses] of Object.entries(snapshot.chapterVerses)) {
          next[chapter] = verses.length > 0 && verses.every(
            (verse) => seen[verseKey(chapter, verse)] === "succeeded",
          );
        }
        return next;
      });
    }

    const reference = snapshot.currentChapter
      ? ` · ${snapshot.currentChapter}${snapshot.currentVerse ? `:${snapshot.currentVerse}` : ""}`
      : "";
    // The stage names the checks running; at the end, say which ran (#251).
    const label = snapshot.state === "succeeded"
      ? `Checked: ${checkListLabel(snapshot.checks)}`
      : `${snapshot.currentStage}${reference}`;
    checkingProgress.set({
      running: !terminal,
      percent: snapshot.percent,
      label,
      jobId: snapshot.jobId,
      state: snapshot.state,
      error: snapshot.error ?? "",
      scope: snapshot.scope,
    });
  }

  async function monitorJob(initial: CheckJobSnapshot, generation: number): Promise<void> {
    let snapshot = initial;
    const seen: Record<string, "succeeded" | "failed"> = {};
    for (const [key, result] of Object.entries(initial.results)) seen[key] = result.status;
    let cursor = initial.resultsCursor ?? 0;
    let busyTimeouts = 0;
    try {
      while (!["succeeded", "failed", "cancelled"].includes(snapshot.state)) {
        await new Promise((resolve) => setTimeout(resolve, 750));
        if (generation !== monitorGeneration) return;
        try {
          snapshot = await bridge.checkStatus(snapshot.jobId, cursor);
        } catch (error) {
          // A busy sidecar, not a failed check (#210): say so and poll again.
          if (!isBusyTimeout(error) || ++busyTimeouts >= MAX_BUSY_TIMEOUTS) throw error;
          if (generation !== monitorGeneration) return;
          checkingProgress.update((progress) => ({ ...progress, label: BUSY_LABEL }));
          continue;
        }
        busyTimeouts = 0;
        if (generation !== monitorGeneration) return;
        cursor = snapshot.resultsCursor ?? cursor;
        applyJobSnapshot(snapshot, seen);
      }
    } catch (error) {
      if (generation !== monitorGeneration) return;
      checkingProgress.set({
        running: false,
        percent: snapshot.percent,
        label: "Checking failed",
        jobId: snapshot.jobId,
        state: "failed",
        error: checkFailureMessage(error),
        scope: snapshot.scope,
      });
    } finally {
      if (generation === monitorGeneration) {
        activeJobId = "";
        // The book's findings changed: its cached report is stale, and the
        // dashboard's row re-reads its progress.
        if ($project) reportCache.delete($project.path);
        if (showingDashboard) void loadDashboard();
        // A dashboard Run QA ends in that book's report; a failed or
        // cancelled one stays on the card with Run QA again.
        if (dashboardQaPath && $project && dashboardQaPath === $project.path && snapshot.state === "succeeded") {
          dashboardQaPath = "";
          void loadReport();
        }
      }
    }
  }

  function markJobPending(snapshot: CheckJobSnapshot): void {
    checkStatusByVerse.update((existing) => {
      const next = { ...existing };
      for (const [chapter, verses] of Object.entries(snapshot.chapterVerses)) {
        for (const verse of verses) next[verseKey(chapter, verse)] = "pending";
      }
      return next;
    });
  }

  /** `checks`: the reviewer's selection (#251), or ["greekroom"] for Run Greek
   *  Room (#252). Language QA is a stage of the same job (layered-rules Phase
   *  4.1): its pass is the authoritative one and shares the live-edit cache.
   *  Nothing starts while Collection QA runs; the engine would refuse it. */
  async function beginChecks(
    scope: "chapter" | "book", chapters: string[], checks: string[] = editorCheckList(),
  ): Promise<void> {
    if (activeJobId || $collectionQaRunning || $proofreadingRunning) return;
    const snapshot = await bridge.startChecks(scope, chapters, checks);
    activeJobId = snapshot.jobId;
    const generation = ++monitorGeneration;
    markJobPending(snapshot);
    applyJobSnapshot(snapshot);
    void monitorJob(snapshot, generation);
  }

  async function activateChapter(chapter: string, targetVerse?: string): Promise<void> {
    const sequence = ++chapterLoadSequence;
    // #232 (Tier B): the chapter number is the first visible change; the
    // chapter is open once its verses are in the stores and one is selected.
    // A book switch owns the whole span, so its chapter open is not timed.
    const timed = !perfInFlightBookOrProject();
    if (timed) perfBegin("chapter.open", chapter);
    currentChapter.set(chapter);
    selectedVerseSet.set([]); // the multi-selection is chapter-scoped (#118)
    if (timed) perfResponded("chapter.open");
    const chapterPath = $project?.path;
    await ensureChapterData(chapter);
    if (sequence !== chapterLoadSequence || chapter !== $currentChapter || chapterPath !== $project?.path) {
      if (timed) perfAbort("chapter.open");
      return;
    }
    const verses = $chapterVerseNums[chapter] ?? [];
    selectedVerse.set(
      targetVerse && verses.includes(targetVerse) ? targetVerse : (verses.length > 0 ? verses[0] : null),
    );
    if (timed) void perfEnd("chapter.open");
    void hydrateChapterAIReviews(chapter, $project?.path ?? "", sequence);
    if ($project) recordRecentChapter({ collection: collectionOf($project), book: $project.bookId.toLowerCase(), chapter });
    await enterChapterChecks(chapter, sequence);
  }

  /** #272: on first entry, show the chapter's stored findings when they still
   *  describe it, and run only the selected checks they do not cover; with
   *  nothing current stored, run the chapter job as before (#114). */
  async function enterChapterChecks(chapter: string, sequence: number): Promise<void> {
    const state = () => ({
      loaded: Boolean($loadedChapters[chapter]), jobActive: Boolean(activeJobId),
      collectionRunning: $collectionQaRunning || $proofreadingRunning,
    });
    if (!shouldReadStored(state())) return;
    let stored: StoredChapterFindings | null = null;
    try {
      stored = await bridge.loadChapterFindings(chapter);
    } catch (error) {
      console.error("Stored chapter findings could not be read", error);
    }
    if (sequence !== chapterLoadSequence) return;
    const selection = editorCheckList();
    const plan = planChapterEntry(state(), stored, selection);
    if (plan.kind === "stored" && stored) showStoredChapter(chapter, stored, selection, plan.run.length === 0);
    if ((plan.kind === "stored" || plan.kind === "job") && plan.run.length) {
      await beginChecks("chapter", [chapter], plan.run);
    }
  }

  function showStoredChapter(
    chapter: string, stored: StoredChapterFindings, selection: string[], complete: boolean,
  ): void {
    const verses = $chapterVerseNums[chapter] ?? [];
    const covered = coversSelection(stored.checkGroups, selection);
    const findings: Record<string, QaFinding[]> = {};
    const groups: Record<string, string[]> = {};
    const statuses: Record<string, CheckStatus> = {};
    for (const verse of verses) {
      const key = verseKey(chapter, verse);
      findings[key] = stored.verses[verse] ?? [];
      groups[key] = [...stored.checkGroups];
      statuses[key] = covered ? "succeeded" : "pending";
    }
    findingsByVerse.update((existing) => ({ ...existing, ...findings }));
    checkGroupsByVerse.update((existing) => ({ ...existing, ...groups }));
    checkStatusByVerse.update((existing) => ({ ...existing, ...statuses }));
    if (complete) {
      loadedChapters.update((existing) => ({ ...existing, [chapter]: true }));
      checkingProgress.set({
        running: false, percent: 100, jobId: "", state: "succeeded", error: "", scope: "chapter",
        label: `Stored results, text unchanged: ${checkListLabel(boxesRan(stored.checkGroups))}`,
      });
    }
  }

  // Report/dashboard click-through (see ProjectDashboard's exceptionQueue
  // rows): project.report is scoped to whichever book is currently open,
  // so this never needs to switch books — just land on the right
  // chapter:verse and close the dashboard so the editor is visible.
  async function navigateToFinding(chapter: string, verse: string): Promise<void> {
    showingDashboard = false;
    showingAlignmentReview = false;
    showingReport = false;
    await activateChapter(chapter, verse);
    // #528: a report can name a verse by its number where the chapter holds it
    // in a bridge or a lettered segment ("3" in "3-4"). activateChapter takes
    // only the chapter's own id and falls back to the first verse; land on the
    // verse that holds the number instead. An id the chapter has is untouched.
    if (verse && $currentChapter === chapter && $selectedVerse !== verse) {
      const id = resolveVerse(verse, $chapterVerseNums[chapter] ?? []);
      if (id && id !== $selectedVerse) selectedVerse.set(id);
    }
  }

  async function cancelChecks(): Promise<void> {
    // #399: during Collection QA the strip's Cancel stops that run.
    await cancelStripJob(activeJobId, async (jobId) => applyJobSnapshot(await bridge.cancelChecks(jobId)));
  }

  async function stopActiveJob(): Promise<void> {
    const jobId = activeJobId;
    if (!jobId) return;
    await bridge.cancelChecks(jobId);
    // Wait without copying any results (#229), then read them all once.
    let snapshot = await bridge.checkStatus(jobId, Number.MAX_SAFE_INTEGER);
    while (!["succeeded", "failed", "cancelled"].includes(snapshot.state)) {
      await new Promise((resolve) => setTimeout(resolve, 400));
      snapshot = await bridge.checkStatus(jobId, Number.MAX_SAFE_INTEGER);
    }
    snapshot = await bridge.checkStatus(jobId);
    monitorGeneration++;
    activeJobId = "";
    applyJobSnapshot(snapshot);
  }

  async function retryChecks(): Promise<void> {
    const failedJobId = $checkingProgress.jobId;
    if (!failedJobId || activeJobId) return;
    const snapshot = await bridge.retryChecks(failedJobId);
    activeJobId = snapshot.jobId;
    const generation = ++monitorGeneration;
    markJobPending(snapshot);
    applyJobSnapshot(snapshot);
    void monitorJob(snapshot, generation);
  }

  function dismissCheckNotice(): void {
    checkingProgress.set({
      running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter",
    });
  }

  async function switchChapter(chapter: string) {
    await activateChapter(chapter);
  }

  async function runWholeBook() {
    const chapters = $project?.chapters ?? [];
    await beginChecks("book", chapters);
  }

  async function runChapterChecks() {
    await beginChecks("chapter", [$currentChapter]);
  }

  /** #478: a run asked for from inside a panel (the tN/tW tab's "Prepare
   *  now"): the named boxes are ticked first, so the run builds the book's
   *  translationNotes/Words indexes and later runs keep including them. */
  $: if ($checkRunRequest) {
    const request = $checkRunRequest;
    checkRunRequest.set(null);
    for (const id of request.ensure) toggleCheck(editorChecks, id as CheckBoxId, true);
    void beginChecks(request.scope, [$currentChapter]);
  }

  /** Run Greek Room (#252), on demand and last: the verse in place, the
   *  chapter or the book as a job with the usual progress and cancel. */
  async function runGreekRoom(scope: "verse" | "chapter" | "book") {
    if (scope === "verse") {
      if ($selectedVerse) await runVerseGreekRoom($currentChapter, $selectedVerse);
      return;
    }
    await beginChecks(scope, scope === "book" ? ($project?.chapters ?? []) : [$currentChapter], ["greekroom"]);
  }

  // #118: a finding may name verses of another chapter. Switch first (the
  // page is chapter-scoped and follows the editor's chapter), then open.
  $: if ($crossVerseRequest && opened) void resolveCrossVerseRequest($crossVerseRequest);
  async function resolveCrossVerseRequest(request: { chapter: string; verses: string[] }) {
    crossVerseRequest.set(null);
    if (request.chapter !== $currentChapter) await activateChapter(request.chapter, request.verses[0]);
    if ($currentChapter !== request.chapter) return;
    openCrossVerse(request.verses[0], request.verses);
  }

  function perfInFlightBookOrProject(): boolean {
    return perfInFlight("book.switch") || perfInFlight("project.open");
  }

  function selectVerse(v: string) {
    selectedVerse.set(v);
  }

  /** The editor header's Go to box: "" once the editor is there, else the
   *  sentence to show. A verse is checked before the chapter is changed when
   *  that chapter's verses are already known, and after it has loaded when
   *  they are not. */
  async function goTo(typed: string): Promise<string> {
    const target = parseGoTo(typed, $currentChapter, $project?.chapters ?? []);
    if (!target.ok) return target.error;
    const { chapter, verse } = target;
    const known = $chapterVerseNums[chapter];
    if (verse !== null && known && !resolveVerse(verse, known)) return verseMissing(verse, chapter);
    if (chapter !== $currentChapter) {
      await activateChapter(chapter);
      if ($currentChapter !== chapter) return "";
    }
    if (verse === null) return "";
    const id = resolveVerse(verse, $chapterVerseNums[chapter] ?? []);
    if (!id) return verseMissing(verse, chapter);
    selectedVerse.set(id);
    return "";
  }

  // The stores are named here, not read inside a function: Svelte 4 re-runs a
  // `$:` statement only for the names written in it, and the old
  // `currentBridgeReference()` call never re-ran, so Bridge never published a
  // verse change to Paratext or Logos (#110).
  // #347: when Paratext has a different project active, the engine stops
  // following and sending navigation and says so in the status; show that
  // sentence once each time it appears (the top bar keeps it as a tooltip).
  let lastMismatchMessage = "";
  $: {
    const message = $navigationStatus.paratext.mismatchMessage ?? "";
    if (message !== lastMismatchMessage) {
      lastMismatchMessage = message;
      if (message) showNavigationNotice(message);
    }
  }
  $: navigationReference = bridgeReference($project, $currentChapter, $selectedVerse);
  $: if (!navigationReference) {
    lastNavigationReference = "";
  } else if (engineStatus === "ready" && navigationReference !== lastNavigationReference) {
    const publishedReference = navigationReference;
    if (publishedReference !== navigationRetryReference) {
      navigationRetryReference = publishedReference;
      navigationRetries = 0;
    }
    lastNavigationReference = publishedReference;
    void bridge.navigationBridgeChanged(publishedReference)
      .then((state) => {
        navigationStatus.set(state);
        navigationRetries = 0;
      })
      .catch((error) => {
        console.error("Could not publish Bridge navigation", error);
        // Retrying by clearing lastNavigationReference re-enters this block, so
        // the attempts must be bounded: a persistently failing publish would
        // otherwise spin an RPC every 800ms for the rest of the session.
        if (navigationRetries >= 3) return;
        navigationRetries += 1;
        if (navigationRetryTimer) clearTimeout(navigationRetryTimer);
        navigationRetryTimer = setTimeout(() => {
          if (navigationReference === publishedReference && lastNavigationReference === publishedReference) {
            lastNavigationReference = "";
          }
        }, 800);
      });
  }

  // Export is enabled only once every chapter in the whole book has been
  // loaded AND fully approved — not just the currently visible one.
  $: bookSummary = bookApprovedSummary();
  // #533: a preview belongs to the open book; with no project there is none to show.
  $: if ($project === null && $printPreviewOpen) printPreviewOpen.set(false);
  // #533: the preview can be moved to a window of its own. The engine has one
  // preview in hand at a time, so it is in the dialog or in that window, never
  // in both: while it is in the window, the top bar's button brings the window
  // forward, and the window is told when another book is opened or none is.
  onMount(() => {
    if (!printPreviewDesktop()) return;
    let stop: (() => void) | undefined;
    let gone = false;
    void hostPrintPreviewWindow().then((fn) => { if (gone) fn(); else stop = fn; }).catch(console.error);
    return () => { gone = true; stop?.(); };
  });
  let printPreviewWindowError = "";
  function printPreviewContext(open: NonNullable<typeof $project>): PrintPreviewContext {
    return {
      path: open.path, bookId: open.bookId, bookName: open.bookName,
      projectKey: open.collectionId || open.projectId || open.path,
    };
  }
  async function movePrintPreviewToWindow(): Promise<void> {
    if (!$project) return;
    printPreviewWindowError = "";
    try {
      await openPrintPreviewWindow(printPreviewContext($project));
      printPreviewOpen.set(false);
    } catch (e) {
      printPreviewWindowError = e instanceof Error ? e.message : String(e);
    }
  }
  function showPrintPreview(): void {
    printPreviewWindowError = "";
    if ($printPreviewDetached && $project) void movePrintPreviewToWindow();
    else printPreviewOpen.set(true);
  }
  $: if ($printPreviewDetached) void followPrintPreviewWindow($project ? printPreviewContext($project) : null).catch(console.error);
  $: allApproved =
    $project !== null &&
    bookSummary.totalChapters > 0 &&
    bookSummary.approvedChapters === bookSummary.totalChapters;

  // recompute bookSummary reactively when findings/loadedChapters change
  $: void $findingsByVerse, void $checkStatusByVerse, void $loadedChapters, (bookSummary = bookApprovedSummary());

  $: screen = (
    !opened ? "home"
      : showingAlignmentReview ? "review"
      : showingReport ? "report"
      : showingDashboard ? "dashboard"
      : "editor"
  ) as "home" | "dashboard" | "review" | "editor" | "report";
  $: projectName = $project?.projectName || $project?.bibleName || $project?.bookName || "";
  $: dashboardSubtitle = [
    $project?.targetLanguage,
    bookProgress.length > 0 ? `${bookProgress.length} ${bookProgress.length === 1 ? "book" : "books"}` : "",
  ].filter(Boolean).join(" · ");

  $: alignmentChapterSummary = ($chapterVerseNums[$currentChapter] ?? []).reduce(
    (counts, verse) => {
      const status = $alignmentStatusByVerse[verseKey($currentChapter, verse)] ?? "untouched";
      counts[status] += 1;
      return counts;
    },
    { complete: 0, complete_cross_verse: 0, partial: 0, untouched: 0, invalid: 0 },
  );
  // The status bar's chips (2026-11-13). The book and the chapter are not
  // among them: the top bar and the editor's header already say both.
  $: versesTotal = $verseNums.length;
  $: versesDone = versesTotal > 0 && $approvedCount === versesTotal;
  $: chaptersDone = bookSummary.totalChapters > 0 && bookSummary.approvedChapters === bookSummary.totalChapters;
  $: alignmentText = `${alignmentChapterSummary.complete} complete`
    + (alignmentChapterSummary.complete_cross_verse ? ` · ${alignmentChapterSummary.complete_cross_verse} via cross-verse` : "")
    + ` · ${alignmentChapterSummary.partial} partial`
    + (alignmentChapterSummary.invalid ? ` · ${alignmentChapterSummary.invalid} invalid` : "");
  $: greekRoomRun = $greekRoomChapterSummary.checkedVerses > 0;
  $: languageQaText = $languageQaChannel.error ? "unavailable"
    : $languageQaChannel.status
      ? `${$languageQaChannel.status.state}${$languageQaChannel.status.totalFindings ? ` · ${$languageQaChannel.status.totalFindings}` : ""}`
      : "";
</script>

<PanelWindowsHost onNavigate={navigateToReportRow} onSettings={() => openSettings("languageQa")}
  onRefresh={async () => { const path = $project?.path; await ensureChapterData($currentChapter, true); if (path === $project?.path) await activateChapter($currentChapter, $selectedVerse ?? undefined); }} />
<div class="frame print-expand">
  {#if assigningPath && $project}
    <AssignmentsDialog
      bookName={$project.bookName || $project.bookId.toUpperCase()}
      chapters={$project.chapters}
      users={assigningUsers}
      assignments={$bookAssignments}
      busy={assigningBusy}
      error={assigningError}
      onSet={(chapter, userId) => assign(chapter, userId, false)}
      onClear={(chapter) => assign(chapter, "", false)}
      onApplied={() => void loadDashboard()}
      onClose={() => { assigningPath = ""; }}
    />
  {/if}
  {#if startupDone && needsUserChoice}
    <UserPicker onDone={() => { needsUserChoice = false; }} />
  {/if}
  {#if !startupDone}
    <StartupScreen
      version={startupState?.version ?? ""}
      stages={startupStages}
      failure={startupFailure}
      log={$engineLog}
      paths={startupState
        ? { logPath: startupState.logPath, dataDir: startupState.dataDir, resourceDir: startupState.resourceDir, exePath: startupState.exePath }
        : null}
      onRetry={() => void connectEngine()}
    />
  {/if}
  <TopBar
    {screen}
    {projectName}
    onGoHome={showProjectHome}
    onGoToDashboard={openDashboard}
    onOpenSettings={() => openSettings("ai")}
    onExport={() => exportOpen.set(true)} exportDisabled={$project === null}
    onPrintPreview={showPrintPreview} printPreviewDisabled={$project === null}
    onOpenConnections={() => openSettings("connections")}
    bookSwitching={Boolean(openingBook)}
    onBookChange={switchBook}
  />

  {#if (openingBook && !(screen === "dashboard" && dashboardOpeningPath)) || $prepareProgress}
    <!-- The book switch's strip; a Home-screen open that prepares a lazy
         book shows here too (#400), through the prepareProgress store. An
         open started from a dashboard icon shows in the report card instead. -->
    <div class="progress-row checking-row" role="status" aria-label="Opening progress">
      <div class="spin" />
      <span class="progress-label">Opening {openingBook || $prepareProgress?.name}…{openingBook
        ? (openingDetail ? ` ${openingDetail}` : "")
        : ($prepareProgress?.detail ? ` ${$prepareProgress.detail}` : "")}</span>
      <div class="track"><div class="fill indeterminate" /></div>
      <span />
    </div>
  {:else if bookOpenError}
    <div class="progress-row check-notice">
      <span class="check-message">Could not open book: {bookOpenError}</span>
      <span class="grow" />
      <button class="progress-action" on:click={() => (bookOpenError = "")}>Dismiss</button>
    </div>
  {:else if bookOpenNotice}
    <!-- #528: nothing failed. The switch waits for the run that holds the app. -->
    <div class="progress-row check-notice" role="status">
      <span class="check-message">{bookOpenNotice}</span>
      <span class="grow" />
      <button class="progress-action" on:click={() => (bookOpenNotice = "")}>Dismiss</button>
    </div>
  {:else if $proofreadingRunning && $proofreading && !$checkingProgress.running && screen !== "dashboard"}
    <!-- #528: a proofreading run goes on, and the open book is not one it
         still holds (it was finished, or was never in the run). The run is
         shown, with its Cancel, and nothing here is held by it. -->
    {@const run = proofreadingStripProgress($proofreading)}
    <div class="progress-row checking-row" role="status">
      <div class="spin" />
      <span class="progress-label" title={`${run.label}. This book is not waiting for it: it can be edited and aligned.`}>
        {run.label} — {run.percent}% · this book is free to work on
      </span>
      <div class="track"><div class="fill" style="width:{run.percent}%" /></div>
      <button class="progress-action cancel-action" on:click={cancelChecks} disabled={run.state === "cancelling"}>
        {run.state === "cancelling" ? "Cancelling…" : "Cancel"}
      </button>
    </div>
  {:else if $checkingProgress.running && screen !== "dashboard"}
    <!-- The dashboard shows a run in its own cards: Collection QA in the
         header bar, a book's job in the report card. Every other screen
         keeps the strip. -->
    <div class="progress-row checking-row">
      <div class="spin" />
      <span class="progress-label" title={$checkingProgress.label}>
        {$checkingProgress.label} — {$checkingProgress.percent}%
      </span>
      <div class="track"><div class="fill" style="width:{$checkingProgress.percent}%" /></div>
      <button class="progress-action cancel-action" on:click={cancelChecks} disabled={$checkingProgress.state === "cancelling" || $checkingProgress.state === "finalizing"}>
        {$checkingProgress.state === "cancelling" ? "Cancelling…" : "Cancel"}
      </button>
    </div>
  {:else if ($checkingProgress.state === "failed" || $checkingProgress.state === "cancelled") && !(screen === "dashboard" && dashboardQaPath)}
    <div class="progress-row check-notice">
      <span class="check-message" title={$checkingProgress.error}>{$checkingProgress.error || ($checkingProgress.state === "cancelled" ? "Checking was cancelled." : "Checking failed.")}</span>
      <span class="grow" />
      <button class="progress-action" on:click={retryChecks}>Retry</button>
      <button class="progress-action" on:click={dismissCheckNotice}>Dismiss</button>
    </div>
  {/if}

  {#if screen === "home"}
    <ImportScreen onOpened={handleOpened} {droppedPath} {dropSequence} dragging={draggingOver} dragOver={draggingOnBox} />
  {:else if screen === "dashboard"}
    <ProjectDashboard
      {projectName}
      subtitle={dashboardSubtitle}
      books={bookProgress}
      loading={dashboardLoading}
      error={dashboardError}
      onSelectBook={enterBookFromDashboard}
      onPreviewBook={previewBookOnDashboard}
      onRetry={loadDashboard}
      {report}
      reportLoading={reportLoading}
      reportError={reportError}
      openBookName={$project?.bookName || $project?.bookId?.toUpperCase() || ""}
      openBookPath={$project?.path ?? ""}
      {reportBuiltAt}
      {reportEstimateSeconds}
      onLoadReport={() => void rebuildDashboardReport()}
      onCloseReport={closeDashboardReport}
      onRunBookQa={(path) => void runBookQaFromDashboard(path)}
      qaBusy={Boolean(activeJobId) || $collectionQaRunning || $proofreadingRunning || Boolean(openingBook)}
      qaRunningPath={dashboardQaPath}
      openingPath={dashboardOpeningPath}
      openingDetail={dashboardOpeningPath ? openingDetail : ""}
      onCancelQa={() => void cancelDashboardQa()}
      onNavigateToFinding={(chapter, verse) => void navigateFromDashboardReport(chapter, verse)}
      onNavigateToProofreading={(book, chapter, verse, text) => void navigateToProofreadingRow(book, chapter, verse, text)}
      myUserId={$localUserId}
      canAssign={localUserRole === "project_admin"}
      onAssign={(path) => void openAssignments(path)}
      onGenerateReport={openReportScreen}
    />
  {:else if screen === "report"}
    <ProjectReportScreen
      {projectName}
      report={qaReport}
      job={qaReportJob}
      error={qaReportError}
      onGenerate={generateReport}
      onCancel={cancelReport}
      onNavigate={navigateToReportRow}
      triage={triageEntries}
      {triageJob}
      {triageAvailable}
      {triageUnavailableReason}
      {triageError}
      {triageThreshold}
      onRunTriage={runTriage}
      onCancelTriage={cancelTriage}
      onTriageThreshold={setTriageThreshold}
      onTriageOverride={overrideTriage}
    />
  {:else if screen === "review"}
    {#key $project?.path}
      <AlignmentReview
        chapter={$currentChapter}
        verse={$selectedVerse}
        onClose={() => (showingAlignmentReview = false)}
      />
    {/key}
  {:else}
    <div class="body">
      <!-- 2026-11-13: the left rail, in place of the top bar's File, View,
           Check, Bookmarks and Alignment menus. The four panels are
           ActivityBar's own buttons; Close editor and Close project are the
           breadcrumb's, Export and Settings the top bar's. -->
      <ActivityBar>
      <CheckMenu rail
        disabled={Boolean(activeJobId) || $checkingProgress.running || $proofreadingRunning}
        verse={$selectedVerse ? `${$currentChapter}:${$selectedVerse}` : ""}
        chapter={$currentChapter}
        onRunChapter={runChapterChecks}
        onRunBook={runWholeBook}
        onRunGreekRoom={runGreekRoom}
      />
      <button type="button" class="rail-btn" aria-label="Bookmarks" aria-haspopup="menu" aria-expanded={Boolean(placesMenu)}
        use:tooltip={{ text: placesMenu ? "" : "Bookmarks and recent chapters", side: "right" }} on:click={openPlacesMenu}><UiIcon name="bookmark" /></button>
      <!-- "Align with AI" opens AutoAlignDialog; its run is autoAlignRun's
           and shows in AutoAlignStrip (mounted in the editor below). -->
      <!-- 2026-11-16 (Joel): Word alignment is here too. A tab that is open
           already is shown, not opened again; picked verses still open the
           cross-verse page on them. -->
      <AlignmentMenu rail
        onWordAlignment={() => { if ($alignmentOpen) showAlignmentTab("word"); else openAlignment($currentChapter, $selectedVerse ?? ""); }}
        wordDisabled={!$selectedVerse}
        wordOpen={$alignmentOpen}
        crossOpen={$crossVerseOpen}
        onAlignmentReview={() => (showingAlignmentReview = true)}
        onCrossVerse={() => { if ($crossVerseOpen && $selectedVerseSet.length < 2) showAlignmentTab("cross"); else openCrossVerse($selectedVerse ?? "", $selectedVerseSet); }}
        crossVerseDisabled={!$selectedVerse}
        selectedCount={$selectedVerseSet.length}
        onAlignWithAI={() => (autoAlignDialogOpen = true)}
        alignAIRunning={$autoAlignRun.phase === "running"}
        alignAIDisabled={$autoAlignRun.phase === "idle" && (Boolean(activeJobId) || !$autoAlignReady)}
        alignAITitle={$autoAlignRun.phase === "running"
          ? "An automatic alignment is running. Click to see its progress"
          : $autoAlignRun.phase === "finished"
            ? "The last automatic alignment has finished. Click to see what it did"
            : $autoAlignReady === false
              ? "Add an API key or sign in with ChatGPT in Settings to align automatically"
              : "Align one chapter, several, or the whole book automatically. Shows the cost before anything is sent."}
      />
      </ActivityBar>
      <div class="work-col">
        {#if $projectRoles?.effectiveRole === "reporter"}
          <!-- #279: the engine refuses every change; say so before a click finds out. -->
          <p class="role-banner" role="status">You are a reporter on this project: you can read, report and export, and changes are refused.</p>
        {/if}
        <!-- #488: no second bar. Alignment Review, Cross-verse alignment and
             Align with AI are the rail's Alignment menu. This draws nothing
             while idle; the progress and the result of an automatic
             alignment show as one strip. Choosing chapters and the cost are
             the dialog's. -->
        <AutoAlignStrip
          onOpen={() => (autoAlignDialogOpen = true)}
          onOpenReview={openAutoAlignReview}
        />
        <!-- The text, then the side-panel columns (Benz, 2026-10-09): each
             shown from the View menu, resized or closed by dragging its left
             edge; several may be open at once, level with the text. -->
        <div class="work-row">
          {#if $workAreaEmpty}
            <!-- The verse list and every docked panel are hidden. -->
            <div class="work-empty" role="status">
              <span class="work-empty-icon" aria-hidden="true"><UiIcon name="verses" /></span>
              <p class="work-empty-title">Nothing is open</p>
              <p class="work-empty-text">Choose Verses or a panel from the icons on the left.</p>
              <button type="button" class="ui-btn" on:click={() => showTab("editor")}><UiIcon name="verses" />Show verses</button>
            </div>
          {/if}
          <EditorWorkspace let:editorFrame onDetach={id => { if ("__TAURI_INTERNALS__" in window) setSidePanel(id, { detached: true, open: true }); }}>
          <!-- #324: the verse list never goes below this width; the side
               panels shrink and then fold first (panelFit.ts; View brings one back). -->
          <div data-editor-pane="editor" id="editor-verses-pane" class="editor-col" hidden={!$versesShown} style={editorFrame || `min-width:${$verseMin}px`}>
            <!-- #489: book, chapter picker, Go to, Raw toggle and tools, above the scrolling verses. -->
            <EditorHeader onChapterChange={switchChapter} onGoTo={goTo} />
            <VerseList onSelect={selectVerse} onNavigate={navigateToReportRow} />
          </div>
          <!-- #389: the columns run in the reviewer's order (sidePanelOrder,
               ◂ ▸ in each panel's bar). Review stays mounted with no project,
               as before; Language QA is its tab (#487), not a column. -->
          {#each $sidePanelOrder as panelId (panelId)}
            {#if panelId === "review"}
              <SidePanel id="review" label="Review" keepMounted>
                <ReviewPanel onNavigate={navigateToReportRow} />
              </SidePanel>
            {:else if $project}
              {#if panelId === "source"}
                <SidePanel id="source" label="Source text">
                  {#key $project.path}<SourceTextPanel onSelectVerse={selectVerse} />{/key}
                </SidePanel>
              {:else if isReferencePanel(panelId)}
                <!-- #519: the project's reference Bible, and up to three a
                     reviewer added, each reading its own folder. -->
                <SidePanel id={panelId} label={$tabLabels[panelId]}>
                  {#key $project.path}
                    <ReferencePanel id={panelId} folder={$sidePanels[panelId].folder}
                      onChooseFolder={(folder) => setSidePanel(panelId, { folder })}
                      onOpenSettings={() => openSettings("languageQa")} onSelectVerse={selectVerse} onChapterChange={switchChapter} />
                  {/key}
                </SidePanel>
              {:else if panelId === "paratext"}
                <SidePanel id="paratext" label="Paratext notes">
                  {#key $project.path}<ParatextNotesPanel />{/key}
                </SidePanel>
              {/if}
            {/if}
          {/each}
          <!-- 2026-11-15: the alignment editor is a tab while it is open. -->
          <AlignmentTabPane />
          </EditorWorkspace>
        </div>
      </div>
    </div>

    <!-- 2026-11-13: one row of chips, one size. Left: this chapter and this
         book. Right: Language QA (opens its tab), notices, the engine's
         state as a dot. In a narrow window the left group is cut (#324);
         each chip's hint says what it counts. -->
    <div class="statusbar">
      {#if $project}
        <span class="status-facts">
          <span class="ui-chip" class:pass={chaptersDone}
            use:tooltip={`Chapters approved in this book: ${bookSummary.approvedChapters} of ${bookSummary.totalChapters}`}>
            <b>{bookSummary.approvedChapters}/{bookSummary.totalChapters}</b> chapters approved</span>
          <span class="ui-chip" class:pass={versesDone}
            use:tooltip={`Verses approved in chapter ${$currentChapter}: ${$approvedCount} of ${versesTotal}`}>
            <b>{$approvedCount}/{versesTotal}</b> verses approved</span>
          <span class="ui-chip" class:danger={alignmentChapterSummary.invalid > 0}
            use:tooltip={`Word alignment in chapter ${$currentChapter}: ${alignmentText}`}>
            Alignment <b>{alignmentText}</b></span>
          <span class="ui-chip" class:warning={greekRoomRun && $greekRoomChapterSummary.openFindings > 0}
            use:tooltip={greekRoomRun
              ? `Greek Room on chapter ${$currentChapter}: ${$greekRoomChapterSummary.openFindings} open findings; ${$greekRoomChapterSummary.checkedVerses} of ${$greekRoomChapterSummary.totalVerses} verses checked`
              : `Greek Room has not run on chapter ${$currentChapter}`}>
            Greek Room <b>{greekRoomRun ? `${$greekRoomChapterSummary.openFindings} open` : "not run"}</b></span>
        </span>
      {/if}
      <span class="grow" />
      {#if $project && opened}
        <button class="ui-chip status-link" class:danger={Boolean($languageQaChannel.error)} on:click={showLanguageQaTab}
          use:tooltip={"Language QA scan of this book. Click to show Language QA in the Review panel"}>
          Language QA{#if languageQaText}&nbsp;<b>{languageQaText}</b>{/if}
        </button>
      {/if}
      {#if engineNotice}<span class="engine-notice" title={engineNotice}>{engineNotice}</span>{/if}
      {#if $updateStatus.phase === "ready"}<span title={$updateStatus.message}>Bridge {$updateStatus.version} will install on close.</span>{/if}
      <span class="engine-state" class:ready={engineStatus === "ready"} class:error={engineStatus === "error"}
        role="status" aria-label={`Engine: ${engineStatus}`} use:tooltip={`Engine: ${engineStatus}`}>
        <span class="engine-dot" aria-hidden="true" />{#if engineStatus !== "ready"}Engine {engineStatus}{/if}
      </span>
    </div>
  {/if}

  {#if $project && opened}
    <ScopeNotice />
    {#if $scopeDialog}<ScopeConfirmDialog />{/if}
  {/if}

  <AlignmentHost />

  {#if placesMenu}
    <FindingContextMenu x={placesMenu.x} y={placesMenu.y} findingLabel="Bookmarks and recent chapters"
      actions={placesActions} on:action={onPlacesAction} on:close={() => (placesMenu = null)} />
  {/if}

  {#if $settingsOpen}
    <SettingsModal initialPane={settingsInitialPane} onClose={() => settingsOpen.set(false)} />
  {/if}

  {#if autoAlignDialogOpen && $project}
    <AutoAlignDialog
      onClose={() => (autoAlignDialogOpen = false)}
      onOpenChapter={(chapter) => { void switchChapter(chapter); }}
      onOpenReview={openAutoAlignReview}
    />
  {/if}

  <!-- #372: the in-app confirmation (chapter/book AI review, Remove key).
       Outside the project block: Settings can ask with no project open. -->
  {#if workspaceRecovery}<WorkspaceRecoveryDialog summary={workspaceRecovery} onClose={() => (workspaceRecovery = null)} />{/if}
  {#if $confirmRequest}<ConfirmDialog />{/if}
  <!-- #432: one review queue for the project; it stays open across a book switch. -->
  <ReviewQueueHost onNavigate={navigateToReportRow} />

  {#if $exportOpen}
    <ExportModal reviewComplete={allApproved} onClose={() => exportOpen.set(false)} />
  {/if}
  {#if $printPreviewOpen && $project}
    <!-- Another book is another preview: its pages must not stand under the new book's name. -->
    {#key $project.path}
      <PrintPreviewDialog bookId={$project.bookId} bookName={$project.bookName}
        projectKey={$project.collectionId || $project.projectId || $project.path}
        onOpenWindow={printPreviewDesktop() ? movePrintPreviewToWindow : null} openWindowError={printPreviewWindowError}
        onClose={() => printPreviewOpen.set(false)} />
    {/key}
  {/if}

  {#if dropError}
    <div class="drop-error">{dropError}<button on:click={() => (dropError = "")}>Dismiss</button></div>
  {/if}
</div>

<style>
  .frame { width: 100vw; height: 100vh; background: var(--bg); display: flex; flex-direction: column; position: relative; overflow: hidden; }
  .progress-row { height: 32px; background: var(--surface-2); border-bottom: 1px solid var(--border); display: flex; align-items: center; gap: 10px; padding: 0 16px; font-size: var(--fs-xs); color: var(--text-2); flex-shrink: 0; }
  .checking-row { display: grid; grid-template-columns: 12px minmax(220px, 320px) minmax(120px, 1fr) 84px; }
  .progress-label { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .spin { width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--accent-bg); border-top-color: var(--accent); animation: spin 0.8s linear infinite; flex-shrink: 0; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .track { width: 100%; height: 6px; background: #EEF0F3; border-radius: 4px; overflow: hidden; }
  .fill { height: 100%; background: var(--accent); transition: width 0.3s; }
  .indeterminate { width: 35%; animation: slide 1.1s ease-in-out infinite; }
  @keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(300%); } }
  .progress-action { border: 1px solid var(--border-strong); background: var(--surface); color: var(--text-2); border-radius: 5px; padding: 2px 8px; font-size: var(--fs-xs); cursor: pointer; }
  .cancel-action { width: 84px; }
  .progress-action:disabled { opacity: 0.55; cursor: wait; }
  .check-notice { color: var(--danger); height: auto; min-height: 32px; max-height: 96px; align-items: flex-start; padding-top: 7px; padding-bottom: 7px; }
  .check-message { flex: 1; min-width: 0; max-height: 78px; overflow: auto; white-space: normal; overflow-wrap: anywhere; line-height: 1.35; }
  /* The editor's frame (2026-11-13), after VS Code: the top bar, this row and
     the status bar share the window's background with no lines between them;
     the rail and the work area are two rounded boxes on it. */
  .body { flex: 1; display: flex; gap: 6px; padding: 0 6px; overflow: hidden; background: var(--bg); }
  /* A 66-book table must not push the dashboard off screen: it scrolls. */
  .work-col { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
  .work-row { position: relative; flex: 1; min-height: 0; display: flex; overflow: hidden; }
  .work-empty { position: absolute; inset: 0; z-index: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; padding: 24px; text-align: center; background: var(--surface); }
  .work-empty-icon { display: grid; place-items: center; width: 44px; height: 44px; margin-bottom: 4px; border-radius: 12px; background: var(--bg); color: var(--text-3); }
  .work-empty-icon :global(svg) { width: 22px; height: 22px; }
  .work-empty-title { margin: 0; font-size: var(--fs-sm); font-weight: 700; color: var(--text); }
  .work-empty-text { margin: 0 0 8px; font-size: var(--fs-2xs); color: var(--text-2); }
  .editor-col { flex: 1; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }
  .editor-col[hidden] { display: none; }
  .role-banner { margin: 0; padding: 6px 14px; background: var(--accent-bg); color: var(--accent); font-size: var(--fs-xs); font-weight: 600; border-bottom: 1px solid var(--border); }
  .grow { flex: 1; }
  .statusbar { height: 26px; background: var(--bg); display: flex; align-items: center; padding: 0 10px; gap: 8px; font-size: var(--fs-3xs); color: var(--text-2); flex-shrink: 0; overflow: hidden; white-space: nowrap; }
  .statusbar :global(.ui-chip) { padding: 1px 8px; font-weight: 500; background: var(--surface); }
  .statusbar :global(.ui-chip b) { font-weight: 700; }
  .status-link { font: inherit; font-size: var(--fs-3xs); cursor: pointer; transition: color .15s, background .15s; }
  .status-link:hover, .status-link:focus-visible { border-color: transparent; background: var(--accent-bg); color: var(--accent); }
  .engine-state { display: inline-flex; align-items: center; gap: 5px; font-weight: 600; }
  .engine-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--border-strong); }
  .engine-state.ready .engine-dot { background: var(--success); }
  .engine-state.error { color: var(--danger); }
  .engine-state.error .engine-dot { background: var(--danger); }
  .statusbar > * { flex-shrink: 0; }
  /* The facts give way first, then an engine notice; buttons keep their labels. */
  .statusbar > .status-facts { flex-shrink: 1; min-width: 0; overflow: hidden; display: flex; align-items: center; gap: 6px; }
  .status-facts > :global(.ui-chip) { flex: none; }
  .statusbar > .grow { flex-shrink: 1; min-width: 0; }
  .engine-notice { color: var(--warning); font-weight: 600; }
  .statusbar > .engine-notice { flex-shrink: 1; min-width: 40px; overflow: hidden; text-overflow: ellipsis; }
  .drop-error { position: absolute; z-index: 101; left: 50%; bottom: 42px; transform: translateX(-50%); display: flex; align-items: center; gap: 14px; border: 1px solid var(--danger); border-radius: 8px; background: var(--surface); color: var(--danger); padding: 9px 12px; font-size: var(--fs-xs); box-shadow: 0 8px 24px rgba(0,0,0,.14); }
  .drop-error button { border: 0; background: transparent; color: var(--accent); cursor: pointer; font-size: var(--fs-xs); }
</style>
