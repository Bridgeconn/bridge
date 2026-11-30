<script lang="ts">
  import { waitWords } from "../holdWords";
  import UiIcon from "./UiIcon.svelte";
  import { proofreadingRunning } from "../proofreading";
  import { getContext as getSvelteContext } from "svelte";
  const bridge = getSvelteContext("panel-window") ? bindReviewProject(bridgeApi, getStore(project)?.path || "__no_project__") : bridgeApi;
  import PanelHeader from "./PanelHeader.svelte";
  import { onDestroy, onMount } from "svelte";
  import { bridge as bridgeApi } from "../api/bridgeClient";
  import { bindReviewProject } from "../reviewProjectGuard";
  import { get as getStore } from "svelte/store";
  import { decideLocalFinding } from "../findingActions";
  import LanguageQaPanel from "./LanguageQaPanel.svelte";
  import TranslationHelpsReview from "./TranslationHelpsReview.svelte";
  import { aiJobAppliesToReference, isAIReviewJobActive } from "../utils/aiJobScope";
  import { categoryClass, findingNumbers } from "../utils/highlight";
  import {
    selectedVerse, selectedFindings, currentChapter,
    checkingProgress, verseKey, checkGroupsByVerse,
    aiCheckReviewsByVerse, nativeChecksByVerse, project, reviewerMode, reviewTabRequest,
    alignmentStatusByVerse, noteAlignmentChanged,
  } from "../stores";
  import {
    editingChapter, editingVerse, editText, editSaving, editError, editErrorKey,
    recheckingKey, recheckedKey, startVerseEdit, cancelVerseEdit, setVerseEditSavedHook,
    setPendingAcceptFinding,
  } from "../verseEditor";
  import { findingSpan, revealFinding } from "../findingFocus";
  import { askConfirmation } from "../confirmAction";
  import { greekRoomChapterSummary, greekRoomVerseRunning, recheckVerse, runVerseGreekRoom } from "../verseChecks";
  import { aiReviewRequest, aiJobActive, aiWindowLabel } from "../aiReviewUi";
  import { setSidePanel } from "../editorPrefs";
  import type { ReviewTab } from "../verseIssues";
  import ProofreadingReviewTab from "./ProofreadingReviewTab.svelte";
  import type { AiCheckReview, AiExplainResult, AiQaIssue, AIReviewJobSnapshot, FindingStatus, NativeCheckListResponse, QaFinding } from "../types/finding";

  // #511: in a separate Review window the stores are that window's own copies.
  // The alignment tabs live in the main window, which is told through this.
  const panelWindow = getSvelteContext<{ alignmentChanged?: (chapter: string, verse: string) => void } | undefined>("panel-window");

  $: openFindingCount = $selectedFindings.filter((f) => f.status === "open").length;
  type DecisionSaveState = "saving" | "saved" | "error";
  let decisionSaveState: Record<string, DecisionSaveState> = {};
  let decisionSaveError: Record<string, string> = {};

  // Greek Room runs on demand (#252, Rina and Benz 2026-10-13; it re-ran live
  // on every verse selection until then): this verse from the button below,
  // the chapter or book from the toolbar's Checks menu.
  $: selectedKey = $selectedVerse ? verseKey($currentChapter, $selectedVerse) : "";
  $: greekRoomChecking = Boolean(selectedKey) && $greekRoomVerseRunning === selectedKey;
  $: greekRoomRan = ($checkGroupsByVerse[selectedKey] ?? []).includes("wildebeest");
  let greekRoomError = "";
  $: if (selectedKey) greekRoomError = "";

  async function runGreekRoomHere(): Promise<void> {
    if (!$selectedVerse) return;
    greekRoomError = "";
    try {
      await runVerseGreekRoom($currentChapter, $selectedVerse);
    } catch (e) {
      greekRoomError = e instanceof Error ? e.message : String(e);
    }
  }

  // -- Language QA (#487) ------------------------------------------------------
  // The tab's body is LanguageQaPanel: the verse's findings with the same
  // actions as the verse's right-click menu, the chapter and book lists, and
  // the Words / Flags / Edits / Dictionary sections. It is mounted once and
  // hidden with the tab, so its scope, kinds and F8 walk survive a tab
  // switch; `active` tells it when the paged list is on screen. The tab is
  // always there: showing or hiding the Review panel is the only toggle.
  let lqaCount = 0;
  /** #528: why AI review cannot be started during a proofreading run. */
  const AI_WAITS = "A proofreading run is using the AI. Wait for it, or cancel it, before starting an AI review";
  // -- Proofreading (#528) -------------------------------------------------------
  // The open book's proofreading report, read-only: the rows of a report, as
  // on the dashboard, beside the text. Mounted with its tab hidden so the
  // count stays, but it reads nothing until the tab is first shown.
  let proofCount = 0;
  /** Opens a verse anywhere in the book (an occurrence, a listed finding). */
  export let onNavigate: (book: string, chapter: string, verse: string) => void = () => {};

  async function decide(findingId: string, status: FindingStatus) {
    if (!$selectedVerse || decisionSaveState[findingId] === "saving") return;
    const chapter = $currentChapter;
    const verse = $selectedVerse;
    decisionSaveState = { ...decisionSaveState, [findingId]: "saving" };
    decisionSaveError = { ...decisionSaveError, [findingId]: "" };
    try {
      await decideLocalFinding(chapter, verse, findingId, status);
      decisionSaveState = { ...decisionSaveState, [findingId]: "saved" };
      window.setTimeout(() => {
        if (decisionSaveState[findingId] !== "saved") return;
        const next = { ...decisionSaveState };
        delete next[findingId];
        decisionSaveState = next;
      }, 2500);
    } catch (error) {
      decisionSaveState = { ...decisionSaveState, [findingId]: "error" };
      decisionSaveError = {
        ...decisionSaveError,
        [findingId]: error instanceof Error ? error.message : String(error),
      };
    }
  }

  let aiExplainError = "";
  let aiExplainErrorJobId = "";
  let aiExplainErrorReference = "";
  let aiExplainResult: AiExplainResult | null = null;
  let aiExplainKey = "";
  // #511: the explanation on screen was rebuilt from the verse's stored review,
  // not from a run that has just finished. It has no usage figures, and it may
  // be out of date (the verse, its alignment or its checks changed since).
  let aiExplainRestored = false;
  let aiExplainStale = false;
  type StoredAIReviewState = NativeCheckListResponse["aiReviewState"];
  // How each verse's stored review stands, as Translation helps last read it.
  let storedAIReviewState: Record<string, StoredAIReviewState> = {};
  let aiJob: AIReviewJobSnapshot | null = null;
  let visibleAIJob: AIReviewJobSnapshot | null = null;
  let aiJobBusy = false;
  let currentReviewReference = "";
  let visibleAIExplainError = "";
  let aiPollTimer: ReturnType<typeof setTimeout> | undefined;
  let aiPollSequence = 0;
  let processedAIResults = new Set<string>();
  let observedProjectPath = "";
  let aiFailedResults: Array<{ chapter: string; verse: string; error: string | null }> = [];
  let translationHelpsReview: TranslationHelpsReview;


  $: currentReviewReference = `${$project?.path ?? ""}::${$selectedVerse ? verseKey($currentChapter, $selectedVerse) : ""}`;
  $: aiJobBusy = isAIReviewJobActive(aiJob);
  $: aiJobActive.set(aiJobBusy);
  // Mirrors exactly what .panel-pinned renders. Without it the block shows
  // as an empty padded strip with a rule under it whenever the verse is
  // idle, which is most of the time now the AI status has moved to its tab.
  $: hasPinnedStatus = Boolean($selectedVerse) && (
    $recheckingKey === verseKey($currentChapter, $selectedVerse ?? "") ||
    $recheckedKey === verseKey($currentChapter, $selectedVerse ?? "") ||
    ($editError && $editErrorKey === verseKey($currentChapter, $selectedVerse ?? "") && !$editingChapter) ||
    ($editingChapter === $currentChapter && $editingVerse === $selectedVerse)
  );
  $: visibleAIJob = aiJob && $selectedVerse && aiJobAppliesToReference(
    aiJob, $project?.path ?? "", $currentChapter, $selectedVerse,
  ) ? aiJob : null;
  $: visibleAIExplainError = aiExplainError && (
    aiExplainErrorJobId
      ? visibleAIJob?.jobId === aiExplainErrorJobId
      : aiExplainErrorReference === currentReviewReference
  ) ? aiExplainError : "";
  $: aiFailedResults = visibleAIJob
    ? Object.values(visibleAIJob.results)
        .filter((result) => result.status === "failed")
        .map((result) => ({ chapter: result.chapter, verse: result.verse, error: result.error }))
    : [];
  // Roll-up across every verse in the run. Per-check reasons live on the check
  // itself in Translation helps; this is the "how much did it actually do"
  // answer for a chapter or book pass, where no single verse is on screen.
  $: aiSelectionTally = Object.values(visibleAIJob?.results ?? {}).reduce(
    (totals, result) => ({
      applied: totals.applied + (result.appliedCount ?? 0),
      pending: totals.pending + (result.skippedCount ?? 0),
    }),
    { applied: 0, pending: 0 },
  );

  function nativeCheckStateChanged(): void {
    aiExplainResult = null;
    aiExplainRestored = false;
    aiExplainStale = false;
    aiExplainError = "";
    aiExplainErrorJobId = "";
    aiExplainErrorReference = "";
    aiExplainKey = "";
  }

  $: if (
    $editingChapter && !$editSaving && $selectedVerse &&
    verseKey($currentChapter, $selectedVerse) !== verseKey($editingChapter, $editingVerse)
  ) {
    cancelVerseEdit();
    editError.set("");
  }

  $: if (
    aiExplainResult && $selectedVerse &&
    verseKey($currentChapter, $selectedVerse) !== aiExplainKey
  ) {
    aiExplainResult = null;
    aiExplainError = "";
  }

  async function hydrateCompletedAIReview(
    chapter: string, verse: string, expectedProjectPath: string,
  ): Promise<void> {
    try {
      const result = await bridge.listChecksForVerse(chapter, verse);
      if (result.state !== "ready" || ($project?.path ?? "") !== expectedProjectPath) return;
      const key = verseKey(chapter, verse);
      aiCheckReviewsByVerse.update((values) => ({ ...values, [key]: result.aiReviews ?? [] }));
      nativeChecksByVerse.update((values) => ({ ...values, [key]: result.checks ?? [] }));
    } catch (error) {
      console.error(`Could not hydrate completed AI review ${chapter}:${verse}`, error);
    }
  }

  /** #511: a verse's review can write its alignment (it fills the gaps) and
   *  its tN/tW selections. Every other alignment writer says so and rechecks
   *  the verse. Without this an open Word alignment tab, the Cross-verse page,
   *  the verse list's alignment badge and the verse's alignment findings kept
   *  showing what was there before the review. */
  async function refreshAfterAIReview(
    chapter: string, verse: string, expectedProjectPath: string,
  ): Promise<void> {
    if (($project?.path ?? "") !== expectedProjectPath) return;
    const key = verseKey(chapter, verse);
    noteAlignmentChanged(key);
    panelWindow?.alignmentChanged?.(chapter, verse);
    // Status and findings only for a verse whose chapter is loaded: a book run
    // also finishes verses of chapters that are read fresh when opened.
    if (!(key in getStore(alignmentStatusByVerse))) return;
    try {
      const context = await bridge.getAlignment(chapter, verse);
      if (($project?.path ?? "") !== expectedProjectPath) return;
      if (context?.status) {
        alignmentStatusByVerse.update((values) => ({ ...values, [key]: context.status }));
      }
      await recheckVerse(chapter, verse, ["alignment"], { expectedPath: expectedProjectPath });
    } catch (error) {
      console.error(`Could not refresh ${chapter}:${verse} after its AI review`, error);
    }
  }

  /** #511: Translation helps has read the selected verse's checks, and with
   *  them the verse's stored AI review. The explanation used to live only in
   *  this panel and was gone after a verse change, although the engine kept
   *  it; it is put back from what the engine returns. */
  function storedAIReviewLoaded(loaded: {
    key: string; state: StoredAIReviewState; summary: string;
    qaIssues: AiQaIssue[]; reviews: AiCheckReview[];
  }): void {
    storedAIReviewState = { ...storedAIReviewState, [loaded.key]: loaded.state };
    if (!$selectedVerse || loaded.key !== verseKey($currentChapter, $selectedVerse)) return;
    // A run for this verse is under way: its result replaces whatever is stored.
    if (visibleAIJob && isAIReviewJobActive(visibleAIJob)) return;
    // A run that has just finished is on screen with its own usage figures.
    if (aiExplainResult && aiExplainKey === loaded.key && !aiExplainRestored) return;
    const hasContent = Boolean(loaded.summary) || loaded.qaIssues.length > 0 || loaded.reviews.length > 0;
    if (loaded.state === "missing" || !hasContent) {
      if (aiExplainRestored && aiExplainKey === loaded.key) {
        aiExplainResult = null;
        aiExplainRestored = false;
        aiExplainStale = false;
      }
      return;
    }
    aiExplainKey = loaded.key;
    aiExplainRestored = true;
    aiExplainStale = loaded.state === "stale";
    aiExplainResult = {
      summary: loaded.summary,
      checkReviews: loaded.reviews,
      qaIssues: loaded.qaIssues,
      alignmentProposal: null,
      alignmentWasAIProposed: false,
      usage: { totalTokens: 0, estimatedCostUSD: 0 },
    };
  }

  function syncAIJobResult(snapshot: AIReviewJobSnapshot): void {
    for (const [key, resultStatus] of Object.entries(snapshot.results)) {
      if (resultStatus.status !== "succeeded") continue;
      const resultIdentity = `${snapshot.jobId}:${key}`;
      if (!processedAIResults.has(resultIdentity)) {
        processedAIResults = new Set([...processedAIResults, resultIdentity]);
        void hydrateCompletedAIReview(
          resultStatus.chapter, resultStatus.verse, snapshot.projectPath,
        );
        void refreshAfterAIReview(
          resultStatus.chapter, resultStatus.verse, snapshot.projectPath,
        );
        if ($selectedVerse && key === verseKey($currentChapter, $selectedVerse)) {
          void translationHelpsReview?.refresh();
        }
      }
    }
    const latest = snapshot.latestResult;
    if (latest?.result.status === "succeeded") {
      const { key, result } = latest;
      aiCheckReviewsByVerse.update((values) => ({ ...values, [key]: result.checkReviews ?? [] }));
      if ($selectedVerse && key === verseKey($currentChapter, $selectedVerse)) {
        aiExplainKey = key;
        aiExplainError = "";
        aiExplainErrorJobId = "";
        aiExplainErrorReference = "";
        aiExplainRestored = false;
        aiExplainStale = false;
        storedAIReviewState = { ...storedAIReviewState, [key]: "current" };
        aiExplainResult = {
          summary: result.summary,
          checkReviews: result.checkReviews,
          qaIssues: result.qaIssues,
          alignmentProposal: result.alignmentProposal,
          alignmentWasAIProposed: result.alignmentWasAIProposed,
          usage: result.usage,
        };
      }
    }
  }

  // #472: the usage line beside "AI explanation". Cached input tokens are the
  // part the provider served from its prefix cache at a tenth of the price;
  // a result stored before #472 has no count and shows the cost alone.
  // #476: the figures are the sum of every request the verse made (the
  // semantic mapping, the gap-fill alignment and the review); a request the
  // provider never answered is counted with its input estimated and said so.
  function aiUsageLine(usage: { totalTokens?: number; estimatedCostUSD?: number; cachedInputTokens?: number; calls?: number; unansweredCalls?: number }): string {
    const cost = `~$${(usage.estimatedCostUSD ?? 0).toFixed(4)}`;
    if (!usage.totalTokens) return cost;
    const cached = usage.cachedInputTokens ? ` (${usage.cachedInputTokens.toLocaleString()} cached)` : "";
    const calls = usage.calls && usage.calls > 1 ? ` · ${usage.calls} requests` : "";
    const unanswered = usage.unansweredCalls
      ? ` · ${usage.unansweredCalls} unanswered, input estimated`
      : "";
    return `${cost} · ${usage.totalTokens.toLocaleString()} tokens${cached}${calls}${unanswered}`;
  }

  // A failed poll says nothing about the job, which keeps running in the
  // engine: one lost `ai.review.status` used to freeze the panel on its last
  // snapshot for good. Polling continues through a few failures in a row, and
  // the first answer after them clears the error they put up.
  const AI_POLL_MAX_FAILURES = 5;
  let aiPollFailed = false;

  async function pollAIJob(jobId: string, sequence: number, failures = 0): Promise<void> {
    try {
      const snapshot = await bridge.aiReviewStatus(jobId);
      if (sequence !== aiPollSequence) return;
      if (aiPollFailed) {
        aiPollFailed = false;
        aiExplainError = "";
        aiExplainErrorJobId = "";
      }
      aiJob = snapshot;
      syncAIJobResult(snapshot);
      if (["queued", "running", "cancelling"].includes(snapshot.state)) {
        aiPollTimer = setTimeout(() => void pollAIJob(jobId, sequence), 650);
      } else {
        // #513: a cancelled verse review leaves the verse as it was before
        // the run (the engine stored nothing), so the panel goes back to
        // where it started: no "Cancelled" card and no Retry, and the refresh
        // below puts back the review the verse had, or nothing. Chapter and
        // Book keep their card: it says how far the run got, and Retry
        // resumes the rest.
        if (snapshot.state === "cancelled" && snapshot.scope === "verse") aiJob = null;
        if ($selectedVerse && aiJobAppliesToReference(
          snapshot, $project?.path ?? "", $currentChapter, $selectedVerse,
        )) {
          void translationHelpsReview?.refresh();
        }
        if (snapshot.state === "failed") {
          aiExplainError = snapshot.error || "AI review failed.";
          aiExplainErrorJobId = snapshot.jobId;
          aiExplainErrorReference = "";
        }
      }
    } catch (error) {
      if (sequence === aiPollSequence) {
        aiExplainError = error instanceof Error ? error.message : String(error);
        aiExplainErrorJobId = jobId;
        aiExplainErrorReference = "";
        aiPollFailed = true;
        if (failures + 1 < AI_POLL_MAX_FAILURES) {
          aiPollTimer = setTimeout(() => void pollAIJob(jobId, sequence, failures + 1), 650);
        }
      }
    }
  }

  async function startAIReview(
    scope: "verse" | "chapter" | "book",
    chapter: string = $currentChapter,
    verse: string = $selectedVerse ?? "",
  ) {
    // #528: a book the proofreading run has finished is open for work while
    // the run goes on, but an AI review beside the run would draw on the same
    // provider and allowance. The engine refuses it too.
    if (!verse || aiJobBusy || $proofreadingRunning) return;
    const requestedReference = `${$project?.path ?? ""}::${verseKey(chapter, verse)}`;
    // #372: an in-app question, awaited. window.confirm never asked in the
    // installed app (the dialog plugin's async stand-in rejects, and a Promise
    // is truthy), so a paid run over the whole chapter or book started at once.
    if (scope !== "verse" && !(await askConfirmation({
      title: `Run AI review for this ${scope}?`,
      body: "Each verse may use one or two model requests and incur API charges.",
      confirmLabel: `Run for the ${scope}`,
    }))) return;
    // #511: Chapter and Book skip a verse whose review is up to date; the
    // Verse button ran it again without a word. Asked only when the stored
    // review is current: a missing or out-of-date one is what the button is for.
    if (scope === "verse" && (await aiReviewStateOf(chapter, verse)) === "current" && !(await askConfirmation({
      title: "Run the AI review again for this verse?",
      body: "This verse's AI review is up to date: nothing it depends on has changed since it ran. Running it again sends new requests to the AI provider and replaces the stored result.",
      confirmLabel: "Run again",
      cancelLabel: "Keep this review",
    }))) return;
    if (aiJobBusy) return;
    aiExplainError = "";
    aiPollFailed = false;
    aiExplainErrorJobId = "";
    aiExplainErrorReference = "";
    aiExplainResult = null;
    aiExplainRestored = false;
    aiExplainStale = false;
    try {
      const snapshot = await bridge.startAIReview(scope, chapter, verse, $reviewerMode);
      aiJob = snapshot;
      processedAIResults = new Set();
      const sequence = ++aiPollSequence;
      void pollAIJob(snapshot.jobId, sequence);
    } catch (e) {
      aiExplainError = e instanceof Error ? e.message : String(e);
      aiExplainErrorJobId = "";
      aiExplainErrorReference = requestedReference;
    }
  }

  /** How a verse's stored review stands: what Translation helps last read for
   *  it, or asked of the engine for a verse that is not the selected one (the
   *  verse list's right-click menu). Unknown counts as missing: no question. */
  async function aiReviewStateOf(chapter: string, verse: string): Promise<StoredAIReviewState> {
    const key = verseKey(chapter, verse);
    if (storedAIReviewState[key]) return storedAIReviewState[key];
    try {
      const result = await bridge.listChecksForVerse(chapter, verse);
      return result?.aiReviewState ?? "missing";
    } catch {
      return "missing";
    }
  }

  /** #511: a saved issue can only close against the edited text, so the
   *  verse's review used to start by itself after the save, with no question.
   *  It sends requests to the AI provider, so it now asks first. With no AI
   *  set up nothing can be sent: the start is left to fail as it always has,
   *  which is what tells the reviewer why the issue stays open. */
  async function reviewAfterEdit(chapter: string, verse: string, issues: number): Promise<void> {
    let ready = false;
    try {
      const settings = await bridge.getSettings();
      ready = Boolean(settings?.aiReady ?? settings?.hasApiKey);
    } catch {
      ready = false;
    }
    if (ready && !(await askConfirmation({
      title: `Run the AI review for ${chapter}:${verse} now?`,
      body: `${issues === 1 ? "A saved issue" : `${issues} saved issues`} on this verse can only be closed against the new text. The review sends requests to the AI provider. If you skip it, ${issues === 1 ? "the issue stays" : "the issues stay"} marked for a recheck and you can run it later from Translation helps.`,
      confirmLabel: "Run AI review",
      cancelLabel: "Not now",
    }))) return;
    // The edit has made the stored review out of date, so the verse run asks
    // nothing further.
    storedAIReviewState = { ...storedAIReviewState, [verseKey(chapter, verse)]: "stale" };
    await startAIReview("verse", chapter, verse);
  }

  // The verse-row context menu (issue #69) requests a scope this way instead
  // of calling startAIReview directly, since it lives outside this
  // component and has no reason to duplicate the job/polling state above.
  $: if ($aiReviewRequest) {
    const { chapter, verse, scope } = $aiReviewRequest;
    aiReviewRequest.set(null);
    // The job's progress, errors and results live in the AI review tab: a
    // folded panel would run a paid call where nobody can see it.
    setSidePanel("review", { open: true });
    activeTab = "ai";
    void startAIReview(scope, chapter, verse);
  }

  async function cancelAIReview(): Promise<void> {
    if (!aiJob || !["queued", "running", "cancelling"].includes(aiJob.state)) return;
    try {
      aiJob = await bridge.cancelAIReview(aiJob.jobId);
    } catch (error) {
      aiExplainError = error instanceof Error ? error.message : String(error);
      aiExplainErrorJobId = aiJob?.jobId ?? "";
      aiExplainErrorReference = "";
    }
  }

  async function retryAIReview(): Promise<void> {
    if (!aiJob || !["failed", "cancelled"].includes(aiJob.state)) return;
    aiExplainError = "";
    aiPollFailed = false;
    aiExplainErrorJobId = "";
    aiExplainErrorReference = "";
    try {
      const snapshot = await bridge.retryAIReview(aiJob.jobId);
      aiJob = snapshot;
      processedAIResults = new Set();
      const sequence = ++aiPollSequence;
      void pollAIJob(snapshot.jobId, sequence);
    } catch (error) {
      aiExplainError = error instanceof Error ? error.message : String(error);
      aiExplainErrorJobId = aiJob?.jobId ?? "";
      aiExplainErrorReference = "";
    }
  }

  $: if (($project?.path ?? "") !== observedProjectPath) {
    if (observedProjectPath && aiJob && ["queued", "running", "cancelling"].includes(aiJob.state)) {
      void cancelAIReview();
    }
    observedProjectPath = $project?.path ?? "";
    aiJob = null;
    aiExplainResult = null;
    aiExplainError = "";
    aiPollFailed = false;
    aiExplainErrorJobId = "";
    aiExplainErrorReference = "";
    aiPollSequence += 1;
    if (aiPollTimer) clearTimeout(aiPollTimer);
  }

  onDestroy(() => {
    aiPollSequence += 1;
    if (aiPollTimer) clearTimeout(aiPollTimer);
  });


  /** Edit from a finding's card (#402): the verse opens with the finding's
   * words selected, or plain when the finding has no span. */
  function editFinding(finding: QaFinding) {
    startVerseEdit($currentChapter, $selectedVerse ?? "", findingSpan(finding));
  }

  // "Accept and edit" on a specific Greek Room finding: the same edit
  // session as the editor's Edit, but remembers which finding this was so a successful
  // save can record it as "accepted" (see setVerseEditSavedHook below)
  // rather than leaving it open for the next recheck to silently re-decide.
  // The caret lands on the finding's span (#402).
  function acceptAndEdit(finding: QaFinding) {
    if (startVerseEdit($currentChapter, $selectedVerse ?? "", findingSpan(finding))) {
      setPendingAcceptFinding(finding.id);
    }
  }

  /**
   * A card is clickable (#402): the finding's mark is ringed and scrolled
   * into view in the verse text. A click on one of the card's own controls
   * is that control's, not the card's. Keyboard: the number badge (Greek
   * Room, local checks) and the "Show in text" button (Language QA) are the
   * reachable controls; Enter on the card itself does the same when it has
   * focus. A finding with no drawn mark (no span, a heading or footnote
   * finding) changes nothing: the verse is selected already.
   */
  function showInText(findingId: string): void {
    void revealFinding(findingId);
  }

  function cardClick(event: MouseEvent, findingId: string): void {
    const target = event.target instanceof Element ? event.target : null;
    if (target?.closest("button, a, input, textarea, select, summary, details")) return;
    showInText(findingId);
  }

  function cardKeydown(event: KeyboardEvent, findingId: string): void {
    if (event.key !== "Enter" || event.target !== event.currentTarget) return;
    event.preventDefault();
    showInText(findingId);
  }

  onMount(() => {
    setVerseEditSavedHook(({ chapter, verse, issueResolutionsNeedingRecheck, acceptFindingId }) => {
      const key = verseKey(chapter, verse);
      if ($selectedVerse && verseKey($currentChapter, $selectedVerse) === key) {
        void translationHelpsReview?.refresh();
        // Record the human decision unconditionally — the same "a decision
        // persists even if the finding somehow still recurs" behavior
        // Ignore already relies on. Usually the edit actually fixed the
        // underlying text, so this specific finding id won't even reappear
        // in the fresh recheck results at all; this just makes sure it's
        // filed as accepted for the case where it does.
        if (acceptFindingId) void decide(acceptFindingId, "accepted");
      }
      if (issueResolutionsNeedingRecheck > 0) {
        // A saved issue can only close against the edited text. The
        // evidence-grounded verse review is offered at once (#511: it asks
        // first); a skipped or failed one stays visibly stale and retryable,
        // and never restores the previous resolved state.
        void reviewAfterEdit(chapter, verse, issueResolutionsNeedingRecheck);
      }
    });
  });

  const severityBadge: Record<string, string> = {
    high: "badge-wrong", medium: "badge-review", low: "badge-review", info: "badge-review",
  };

  let activeTab: ReviewTab = "greekroom";
  // #383: the verse row's open-issue pill asks for the tab of the first open
  // finding; taken once, then cleared, so a later click on the row's tab
  // bar is not overridden.
  $: if ($reviewTabRequest) {
    activeTab = $reviewTabRequest;
    reviewTabRequest.set(null);
  }

  // #202: a Greek Room result lands where the reader is looking. When a run
  // finishes for the selected verse -- the button here, or a chapter or book
  // job writing this verse's result -- the panel shows the Greek Room tab,
  // so the finding is on screen without a click on the verse's mark. Only on
  // the transition: a reader who then moves to another tab is left there.
  // Selecting a verse that ran earlier is not a landing: the switch happens
  // only when, for the same selected verse, the run goes from running to
  // done or from not run to run.
  let greekRoomSeen = { key: "", ran: false, checking: false };
  $: {
    const now = { key: selectedKey, ran: greekRoomRan, checking: greekRoomChecking };
    const sameVerse = now.key !== "" && now.key === greekRoomSeen.key;
    const finished = sameVerse && greekRoomSeen.checking && !now.checking && now.ran;
    const arrived = sameVerse && !greekRoomSeen.ran && now.ran && !now.checking;
    if (finished || arrived) activeTab = "greekroom";
    greekRoomSeen = now;
  }
  // The three real Greek Room engines (see each adapter's own engine_name:
  // wildebeest_adapter.py, usfm_adapter.py, names_adapter.py) — everything
  // else on a finding's `engine` field (tN/tW/alignment's own QAIssue.source,
  // or "local" as its fallback) is native tC/Bridge QA, not Greek Room.
  const GREEK_ROOM_ENGINES = new Set(["wildebeest", "usfm", "names"]);
  /** #273: an earlier decision on this item that is not applied to it. */
  function unmatchedText(prior: NonNullable<QaFinding["unmatched_decision"]>): string {
    const when = prior.decidedAt ? `, ${new Date(prior.decidedAt).toLocaleDateString()}` : "";
    return `An earlier decision on this item (${prior.decision}${when}) was recorded under another finding id `
      + "and is not applied here. Decide it again if it still holds.";
  }

  function isGreekRoom(engine: string): boolean {
    return GREEK_ROOM_ENGINES.has(engine);
  }
  $: greekRoomOpenCount = $selectedFindings.filter((f) => isGreekRoom(f.engine) && f.status === "open").length;
  $: tntwOpenCount = $selectedFindings.filter((f) => !isGreekRoom(f.engine) && f.status === "open").length;
  // Same cross-reference-style numbering shown inline in the verse text
  // (VerseList.svelte) — both read $selectedFindings for the same verse
  // and both exclude ignored/accepted findings before numbering (VerseList
  // excludes them from buildSegments' highlighting too), so the numbers
  // line up without any shared state beyond that.
  $: findingNumberMap = findingNumbers(
    $selectedFindings.filter((f) => f.status !== "ignored" && f.status !== "accepted"),
  );
  function byFindingNumber(a: { id: string }, b: { id: string }): number {
    const na = findingNumberMap.get(a.id) ?? Infinity;
    const nb = findingNumberMap.get(b.id) ?? Infinity;
    return na - nb;
  }
</script>

<!-- The review column (SidePanel "review"). Closed, it is hidden, not
     unmounted: a running check, an open tab or a draft carries on. -->
<div class="panel">
  {#if $selectedVerse}
    <!-- The shared header bar (#379): the reference, then in its actions
         slot the open count (item 6: one line, like every panel). The Align
         and Edit glyph buttons that sat here until #486 are gone: both
         actions are on the verse in the editor. The AI run is not here
         either -- it lives in the AI review tab with its progress and
         errors, so a run can be started and watched in one place. -->
    <PanelHeader id="review" label="the review panel"
      title={`Review ${($project?.bookId ?? "").toUpperCase()} ${$currentChapter}:${$selectedVerse}`}>
      <span class="open-count" title={`${openFindingCount} open finding(s) on this verse`}>{openFindingCount} open</span>
    </PanelHeader>

    {#if hasPinnedStatus}
    <div class="panel-pinned">
      {#if $recheckingKey === verseKey($currentChapter, $selectedVerse)}
        <div class="operation-status checking"><span class="spin" /> Verse saved. Re-checking local and Greek Room QA…</div>
      {:else if $recheckedKey === verseKey($currentChapter, $selectedVerse)}
        <div class="operation-status saved">✓ Verse saved and re-check completed.</div>
      {:else if $editError && $editErrorKey === verseKey($currentChapter, $selectedVerse) && !$editingChapter}
        <div class="operation-status failed">The verse was not fully rechecked: {$editError}</div>
      {/if}

      {#if $editingChapter === $currentChapter && $editingVerse === $selectedVerse}
        <div class="operation-status checking">✎ Editing this verse in the left panel — save or cancel there.</div>
      {/if}
    </div>
    {/if}

    <div class="panel-scroll">
      <div class="tabs" role="tablist" aria-label="Verse report">
        <button
          type="button" role="tab" aria-selected={activeTab === "greekroom"} title="Greek Room"
          class:active={activeTab === "greekroom"} on:click={() => (activeTab = "greekroom")}
        >
          <span class="tab-label">Greek Room</span>
          {#if greekRoomChecking}<span class="tab-live" />{/if}
          {#if greekRoomOpenCount > 0}<span class="tab-count">{greekRoomOpenCount}</span>{/if}
        </button>
        <button
          type="button" role="tab" aria-selected={activeTab === "tntw"}
          class:active={activeTab === "tntw"} on:click={() => (activeTab = "tntw")}
          title="Translation Notes, Words alignment"
        >
          <span class="tab-label">Core check</span>
          {#if tntwOpenCount > 0}<span class="tab-count">{tntwOpenCount}</span>{/if}
        </button>
        <button
          type="button" role="tab" aria-selected={activeTab === "lqa"} title="Language QA"
          class:active={activeTab === "lqa"} on:click={() => (activeTab = "lqa")}
        >
          <span class="tab-label">Language QA</span>
          {#if lqaCount > 0}<span class="tab-count">{lqaCount}</span>{/if}
        </button>
        <button
          type="button" role="tab" aria-selected={activeTab === "ai"} title="AI review"
          class:active={activeTab === "ai"} on:click={() => (activeTab = "ai")}
        ><span class="tab-label">AI review</span></button>
        <button
          type="button" role="tab" aria-selected={activeTab === "proofread"}
          title={proofCount > 0 ? `Proofreading: ${proofCount} open on this verse` : "Proofreading"}
          class:active={activeTab === "proofread"} on:click={() => (activeTab = "proofread")}
        >
          <span class="tab-label">Proofreading</span>
          <!-- As every tab's count: what is on the selected verse, not the
               chapter the tab lists. The title says so. -->
          {#if proofCount > 0}<span class="tab-count">{proofCount}</span>{/if}
        </button>
      </div>

      <div class="tab-content">
      <div class="tab-panel" role="tabpanel" hidden={activeTab !== "tntw"}>
        <TranslationHelpsReview
          bind:this={translationHelpsReview}
          chapter={$currentChapter}
          verse={$selectedVerse}
          onStateChanged={nativeCheckStateChanged}
          onReviewLoaded={storedAIReviewLoaded}
          onRerunAIReview={() => void startAIReview("verse")}
          aiReviewBusy={$checkingProgress.running || aiJobBusy || $proofreadingRunning}
        />

        <div class="section plain">
          <div class="section-title">Already computed in background pass</div>
          {#each $selectedFindings.filter((f) => !isGreekRoom(f.engine)) as f}
            <div class="finding ui-finding source-{categoryClass(f.category)}" role="presentation"
              on:click={(event) => cardClick(event, f.id)} on:keydown={(event) => cardKeydown(event, f.id)}>
              <div class="verdict">
                {#if findingNumberMap.has(f.id)}<button type="button" class="finding-num-badge" title="Show in the verse text"
                  aria-label={`Show finding ${findingNumberMap.get(f.id)} in the verse text`}
                  on:click={() => showInText(f.id)}>{findingNumberMap.get(f.id)}</button>{/if}
                <span class="badge {severityBadge[f.severity]}">{f.severity}</span>
                <span class="check-id">{f.category}</span>
                {#if f.status !== "open"}<span class="badge badge-decided">{f.status}</span>{/if}
                {#if decisionSaveState[f.id] === "saving"}
                  <span class="save-state">Saving…</span>
                {:else if decisionSaveState[f.id] === "saved"}
                  <span class="save-state saved">✓ Saved</span>
                {:else if decisionSaveState[f.id] === "error"}
                  <span class="save-state failed" title={decisionSaveError[f.id]}>Save failed</span>
                {/if}
              </div>
              <p class="explain">{f.explanation}</p>
              {#if f.unmatched_decision}<p class="unmatched" title={`Recorded under id ${f.unmatched_decision.findingId}`}>{unmatchedText(f.unmatched_decision)}</p>{/if}
            </div>
          {:else}
            <p class="none">No local QA findings.</p>
          {/each}
        </div>
      </div>

      {#if activeTab === "greekroom"}
        {@const grFindings = $selectedFindings.filter((f) => isGreekRoom(f.engine))}
        {@const grOpenFindings = grFindings.filter((f) => f.status !== "ignored" && f.status !== "accepted").sort(byFindingNumber)}
        {@const grIgnoredFindings = grFindings.filter((f) => f.status === "ignored")}
        {@const grAcceptedFindings = grFindings.filter((f) => f.status === "accepted")}
        <div class="tab-panel" role="tabpanel">
          <div class="section plain">
            <!-- #486: no title inside the tab (the tab label is the title); the
                 run button, its live state and the chapter line stay. -->
            <div class="greek-room-run">
              <button type="button" class="ui-btn small"
                disabled={!$selectedVerse || greekRoomChecking || $checkingProgress.running || Boolean($editingChapter) || $editSaving}
                title={$checkingProgress.running ? $waitWords : "Run Greek Room's checks on this verse"}
                on:click={runGreekRoomHere}><UiIcon name="runQa" />{greekRoomRan ? "Run Greek Room again" : "Run Greek Room on this verse"}</button>
              {#if greekRoomChecking}
                <span class="live"><span class="spin" /> running</span>
              {/if}
              {#if !greekRoomRan && !greekRoomChecking}
                <span class="not-run">Not run on this verse yet. The Checks menu runs it for the chapter or the book.</span>
              {/if}
            </div>
            <!-- #202: the chapter's result, visible without a click on any verse's mark. -->
            <p class="chapter-summary" data-testid="greek-room-chapter-summary">
              {#if $greekRoomChapterSummary.checkedVerses === 0}
                Greek Room: not run in this chapter.
              {:else}
                Greek Room: {$greekRoomChapterSummary.openFindings} open in this chapter
                · {$greekRoomChapterSummary.checkedVerses} of {$greekRoomChapterSummary.totalVerses} verses checked.
              {/if}
            </p>
            {#if greekRoomError}<p class="none failed">Greek Room could not run: {greekRoomError}</p>{/if}
            {#each grOpenFindings as f}
              <div class="finding ui-finding source-{categoryClass(f.category)}" role="presentation"
                on:click={(event) => cardClick(event, f.id)} on:keydown={(event) => cardKeydown(event, f.id)}>
                <div class="verdict">
                  {#if findingNumberMap.has(f.id)}<button type="button" class="finding-num-badge" title="Show in the verse text"
                    aria-label={`Show finding ${findingNumberMap.get(f.id)} in the verse text`}
                    on:click={() => showInText(f.id)}>{findingNumberMap.get(f.id)}</button>{/if}
                  <span class="badge {severityBadge[f.severity]}">{f.severity}</span>
                  <span class="engine-badge">{f.engine}</span>
                  <span class="check-id">{f.check_type}</span>
                  {#if f.status !== "open"}<span class="badge badge-decided">{f.status}</span>{/if}
                  {#if decisionSaveState[f.id] === "saving"}
                    <span class="save-state">Saving…</span>
                  {:else if decisionSaveState[f.id] === "saved"}
                    <span class="save-state saved">✓ Saved</span>
                  {:else if decisionSaveState[f.id] === "error"}
                    <span class="save-state failed" title={decisionSaveError[f.id]}>Save failed</span>
                  {/if}
                </div>
                <p class="explain">{f.explanation}</p>
                {#if f.unmatched_decision}<p class="unmatched" title={`Recorded under id ${f.unmatched_decision.findingId}`}>{unmatchedText(f.unmatched_decision)}</p>{/if}
                {#if f.evidence.length > 0}
                  <ul class="evidence">
                    {#each f.evidence as e}<li>{e.label}: {e.value}</li>{/each}
                  </ul>
                {/if}
                <!-- #529: the app's standard small buttons, green and red, as on
                     the Proofreading tab's cards. -->
                <div class="actions">
                  <button
                    class="ui-btn small success"
                    on:click={() => acceptAndEdit(f)}
                    disabled={$checkingProgress.running || Boolean($editingChapter) || $editSaving || Boolean($recheckingKey)}
                    title={$checkingProgress.running ? `${$waitWords} before editing` : "Edit this verse and mark this finding accepted"}
                  ><UiIcon name="rename" />Accept and edit</button>
                  <button class="ui-btn small danger" disabled={decisionSaveState[f.id] === "saving"}
                    title="Set this finding aside; it can be brought back from Ignored"
                    on:click={() => decide(f.id, "ignored")}><UiIcon name="close" />Ignore</button>
                </div>
              </div>
            {/each}
            {#if grFindings.length === 0 && !greekRoomChecking && greekRoomRan}<p class="none">No Greek Room findings.</p>{/if}
          </div>

          {#if grAcceptedFindings.length > 0}
            <details class="section plain accepted-section">
              <summary class="section-title ignored-summary">Accepted ({grAcceptedFindings.length})</summary>
              {#each grAcceptedFindings as f}
                <div class="finding ui-finding decided source-{categoryClass(f.category)}">
                  <div class="verdict">
                    <span class="badge {severityBadge[f.severity]}">{f.severity}</span>
                    <span class="engine-badge">{f.engine}</span>
                    <span class="check-id">{f.check_type}</span>
                    <span class="badge badge-decided">{f.status}</span>
                    {#if decisionSaveState[f.id] === "saving"}
                      <span class="save-state">Saving…</span>
                    {:else if decisionSaveState[f.id] === "saved"}
                      <span class="save-state saved">✓ Saved</span>
                    {:else if decisionSaveState[f.id] === "error"}
                      <span class="save-state failed" title={decisionSaveError[f.id]}>Save failed</span>
                    {/if}
                  </div>
                  <p class="explain">{f.explanation}</p>
                  <div class="actions">
                    <button class="ui-btn small" disabled={decisionSaveState[f.id] === "saving"} on:click={() => decide(f.id, "open")}><UiIcon name="undo" />Undo accept</button>
                  </div>
                </div>
              {/each}
            </details>
          {/if}

          {#if grIgnoredFindings.length > 0}
            <details class="section plain ignored-section">
              <summary class="section-title ignored-summary">Ignored ({grIgnoredFindings.length})</summary>
              {#each grIgnoredFindings as f}
                <div class="finding ui-finding decided source-{categoryClass(f.category)}">
                  <div class="verdict">
                    {#if findingNumberMap.has(f.id)}<span class="finding-num-badge" title="Marked in the verse text">{findingNumberMap.get(f.id)}</span>{/if}
                    <span class="badge {severityBadge[f.severity]}">{f.severity}</span>
                    <span class="engine-badge">{f.engine}</span>
                    <span class="check-id">{f.check_type}</span>
                    <span class="badge badge-decided">{f.status}</span>
                    {#if decisionSaveState[f.id] === "saving"}
                      <span class="save-state">Saving…</span>
                    {:else if decisionSaveState[f.id] === "saved"}
                      <span class="save-state saved">✓ Saved</span>
                    {:else if decisionSaveState[f.id] === "error"}
                      <span class="save-state failed" title={decisionSaveError[f.id]}>Save failed</span>
                    {/if}
                  </div>
                  <p class="explain">{f.explanation}</p>
                  <div class="actions">
                    <button
                      class="ui-btn small"
                      on:click={() => editFinding(f)}
                      disabled={$checkingProgress.running || Boolean($editingChapter) || $editSaving || Boolean($recheckingKey)}
                      title={$checkingProgress.running ? `${$waitWords} before editing` : "Edit this verse"}
                    ><UiIcon name="rename" />Edit verse</button>
                    <button class="ui-btn small" disabled={decisionSaveState[f.id] === "saving"} on:click={() => decide(f.id, "open")}><UiIcon name="undo" />Undo ignore</button>
                  </div>
                </div>
              {/each}
            </details>
          {/if}
        </div>
      {/if}
      {#if $project}
        <!-- Kept mounted and hidden with its tab. The element that carries
             `hidden` must have no `display` of its own (see the style block):
             the layout that needs one is on the inner .lqa-body. -->
        <div class="tab-panel" role="tabpanel" data-tab="lqa" hidden={activeTab !== "lqa"}>
          <div class="lqa-body">
            {#key $project.path}
              <LanguageQaPanel projectPath={$project.path} {onNavigate} active={activeTab === "lqa"} bind:verseCount={lqaCount} />
            {/key}
          </div>
        </div>
      {/if}
      {#if $project}
        <div class="tab-panel" role="tabpanel" data-tab="proofread" hidden={activeTab !== "proofread"}>
          {#key $project.path}
            <ProofreadingReviewTab bookId={$project.bookId ?? ""} chapter={$currentChapter} verse={$selectedVerse ?? ""}
              active={activeTab === "proofread"} {onNavigate} canEdit={!panelWindow} bind:verseCount={proofCount} />
          {/key}
        </div>
      {/if}
      {#if activeTab === "ai"}
        <div class="tab-panel" role="tabpanel">
          <!-- All three scopes together, so the choice is one row and the
               progress/errors for whichever ran sit directly under it.
               Narrowest scope first, so the cheapest and most common run is
               the leftmost. Verse waits on the verse-edit lifecycle as well
               as a background check and a running job, because it is the
               scope an open editor would conflict with; Chapter and Book
               wait only on the latter two. -->
          <div class="ai-run-row">
            <span class="ai-run-label">Run for:</span>
            <div class="ai-run-buttons">
              <button
                class="ai-scope-btn"
                on:click={() => startAIReview("verse")}
                disabled={$checkingProgress.running || Boolean($editingChapter) || $editSaving || Boolean($recheckingKey) || aiJobBusy || $proofreadingRunning}
                title={$proofreadingRunning ? AI_WAITS : "Run an evidence-grounded AI review for this verse in the background"}
              >Verse</button>
              <button
                class="ai-scope-btn"
                on:click={() => startAIReview("chapter")}
                disabled={$checkingProgress.running || aiJobBusy || $proofreadingRunning}
                title={$proofreadingRunning ? AI_WAITS : "Run an evidence-grounded AI review across every verse in this chapter"}
              >Chapter</button>
              <button
                class="ai-scope-btn"
                on:click={() => startAIReview("book")}
                disabled={$checkingProgress.running || aiJobBusy || $proofreadingRunning}
                title={$proofreadingRunning ? AI_WAITS : "Run an evidence-grounded AI review across every verse in this book"}
              >Book</button>
            </div>
          </div>
        {#if visibleAIJob || aiJobBusy || visibleAIExplainError}
        <div class="section ai-review-controls">
          {#if visibleAIJob}
            <div class="ai-job-status" class:failed={visibleAIJob.state === "failed"}>
              <div><b>{visibleAIJob.state === "succeeded" ? "Complete" : visibleAIJob.currentStage}</b><span>{visibleAIJob.percent}%</span></div>
              <progress max="100" value={visibleAIJob.percent} />
              <small>{visibleAIJob.completedVerses}/{visibleAIJob.totalVerses} verses{visibleAIJob.failedVerses ? ` · ${visibleAIJob.failedVerses} failed` : ""}</small>
              {#if aiWindowLabel(visibleAIJob)}
                <small data-ai-window>{aiWindowLabel(visibleAIJob)}</small>
              {/if}
              {#if aiSelectionTally.applied + aiSelectionTally.pending > 0}
                <small class="ai-selection-tally">
                  <b>{aiSelectionTally.applied}</b> {aiSelectionTally.applied === 1 ? "check" : "checks"} selected automatically ·
                  <b>{aiSelectionTally.pending}</b> left for review
                </small>
              {/if}
              {#if visibleAIJob.skippedCurrentVerses > 0}
                <small>{visibleAIJob.skippedCurrentVerses} already-current verse(s) preserved and skipped.</small>
              {/if}
              {#if visibleAIJob.resumeOf}<small>Resumed from the previous unfinished job.</small>{/if}
              {#if aiFailedResults.length > 0}
                <div class="ai-failure-list">
                  {#each aiFailedResults.slice(0, 3) as failure}
                    <div><b>{failure.chapter}:{failure.verse}</b> — {failure.error || "Unknown AI review error"}</div>
                  {/each}
                  {#if aiFailedResults.length > 3}<div>+ {aiFailedResults.length - 3} more failed verse(s)</div>{/if}
                </div>
              {/if}
              <div class="ai-job-actions">
                {#if ["queued", "running", "cancelling"].includes(visibleAIJob.state)}
                  <button on:click={cancelAIReview} disabled={visibleAIJob.state === "cancelling"}>{visibleAIJob.state === "cancelling" ? "Cancelling…" : "Cancel"}</button>
                {:else if ["failed", "cancelled"].includes(visibleAIJob.state)}
                  <button on:click={retryAIReview}>Retry</button>
                {/if}
              </div>
            </div>
          {:else if aiJobBusy}
            <div class="ai-job-background" role="status">
              An AI review is continuing in the background for another reference. Return to its starting reference to view progress or cancel it.
            </div>
          {/if}
          {#if visibleAIExplainError}<p class="ai-control-error">{visibleAIExplainError}</p>{/if}
        </div>
        {/if}
          {#if visibleAIExplainError}
            <div class="section ai-explain-section">
              <div class="section-title">AI explanation</div>
              <p class="ai-error">{visibleAIExplainError}</p>
            </div>
          {:else if aiExplainResult}
            <div class="section ai-explain-section">
              <div class="section-title">
                AI explanation
                {#if !aiExplainRestored}<span class="ai-cost">{aiUsageLine(aiExplainResult.usage)}</span>{/if}
              </div>
              {#if aiExplainStale}
                <p class="ai-stale" role="status" data-ai-stale>This review is out of date: the verse, its alignment or its checks changed after it ran. Run it for the verse above for a current one.</p>
              {/if}
              <p class="ai-summary">{aiExplainResult.summary}</p>
              {#each aiExplainResult.checkReviews as review}
                <div class="finding ai-check-review">
                  <div class="verdict">
                    <span class="badge {severityBadge[review.severity] ?? 'badge-review'}">{review.verdict}</span>
                    <span class="check-id">{review.tool}{review.group_id ? ` · ${review.group_id}` : ""}</span>
                  </div>
                  <p class="explain">{review.rationale}</p>
                  {#if review.suggested_correction}<p class="ai-suggestion">Suggested: {review.suggested_correction}</p>{/if}
                </div>
              {/each}
              {#each aiExplainResult.qaIssues as issue}
                <div class="finding ai-qa-issue">
                  <div class="verdict">
                    <span class="badge {severityBadge[issue.severity] ?? 'badge-review'}">{issue.severity}</span>
                    <span class="check-id">{issue.title}</span>
                  </div>
                  <p class="explain">{issue.detail}</p>
                </div>
              {/each}
              {#if aiExplainResult.checkReviews.length === 0 && aiExplainResult.qaIssues.length === 0}
                <p class="none">AI found nothing to flag for this verse.</p>
              {/if}
            </div>
          {:else}
            <p class="none">No AI explanation yet for this verse — run it for the verse, chapter or book above.</p>
          {/if}
        </div>
      {/if}
      </div>

    </div>

  {:else}
    <PanelHeader id="review" title="Review" label="the review panel" />
    <div class="empty-panel">
      <span>Select a verse to review its findings.</span>
    </div>
  {/if}
</div>




<style>
  /* Its column (SidePanel) sets the width and the left border. */
  /* #379 item 6: the body is --surface at --fs-xs, padded 10px 12px. */
  .panel { flex: 1; min-height: 0; background: var(--surface); display: flex; flex-direction: column; overflow: hidden;
    font-size: var(--fs-xs); }
  .panel-pinned { flex-shrink: 0; padding: 10px 12px; border-bottom: 1px solid var(--border); overflow-y: auto; max-height: 60vh; }
  .panel-scroll { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
  .operation-status { display: flex; align-items: center; gap: 7px; border-radius: 8px; padding: 8px 10px; margin-bottom: 12px; font-size: var(--fs-xs); line-height: 1.4; }
  .operation-status.checking { color: var(--accent); background: var(--accent-bg); }
  .operation-status.saved { color: var(--success); background: var(--success-bg); }
  .operation-status.failed { color: var(--danger); background: var(--danger-bg); }
  /* #379 item 6: Language QA's tab bar (.panel-tabs there), right under the
     bar. One line; the count and the live dot stay out of the flow (they sit
     in the corner). The four labels need ~330px whole; narrower than that
     (the column squeezed by its neighbours at 1366) each label is cut with
     an ellipsis and keeps its full name in its title, so every tab stays
     visible -- the row used to scroll with its scrollbar hidden, and the
     last tab simply vanished. */
  .tabs { display: flex; gap: 2px; border-bottom: 1px solid var(--border); flex-shrink: 0; padding: 0 12px;
    background: var(--surface); font-size: var(--fs-3xs); }
  .tab-content { flex: 1; overflow-y: auto; padding: 10px 12px; }
  .tabs button {
    flex: 1 1 auto; min-width: 0; position: relative; display: flex; align-items: center; justify-content: center;
    padding: 8px 6px 6px; font-size: inherit; font-weight: 700; color: var(--text-2); white-space: nowrap;
    background: none; border: none; border-bottom: 2px solid transparent; border-radius: 0;
    cursor: pointer;
  }
  .tab-label { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
  .tabs button:hover:not(.active) { color: var(--text); }
  .tabs button.active { color: var(--accent); border-bottom-color: var(--accent); }
  .tab-count {
    position: absolute; top: 0; right: 0; line-height: 14px;
    font-size: var(--fs-3xs); font-weight: 700; padding: 0 4px; border-radius: 999px;
    background: var(--accent-bg); color: var(--accent);
  }
  .tabs button.active .tab-count { background: var(--accent); color: white; }
  .tab-live { position: absolute; top: 4px; left: 0; width: 6px; height: 6px; border-radius: 50%; background: var(--pass); }
  .tab-panel:empty { display: none; }
  /* #487: a tab kept mounted is hidden by the `hidden` attribute, and any
     author `display` on the same element beats the browser's rule for it.
     `.lqa-panel { display: flow-root }` did exactly that: the Language QA tab
     stayed drawn under every other tab, its pinned head on top of them. So
     no `display` is ever set on a .tab-panel, and this rule holds the line. */
  .tab-panel[hidden] { display: none !important; }
  .section { border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; margin-bottom: 12px; }
  /* #529: a section whose findings are cards has no box of its own. A card in
     a box was two frames round one thing. */
  .section.plain { border: 0; border-radius: 0; padding: 0; }
  .section-title { font-size: var(--fs-xs); font-weight: 700; color: var(--text); display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
  .ignored-summary { cursor: pointer; user-select: none; margin-bottom: 0; list-style: none; }
  .ignored-summary::-webkit-details-marker { display: none; }
  .ignored-summary::before { content: "▸"; font-size: var(--fs-3xs); color: var(--text-3); transition: transform 0.15s ease; }
  .ignored-section[open] .ignored-summary, .accepted-section[open] .ignored-summary { margin-bottom: 8px; }
  .ignored-section[open] .ignored-summary::before, .accepted-section[open] .ignored-summary::before { transform: rotate(90deg); }
  .live { display: flex; align-items: center; gap: 5px; font-size: var(--fs-2xs); font-weight: 700; color: var(--pass); }
  .spin { width: 10px; height: 10px; border-radius: 50%; border: 2px solid var(--pass-bg); border-top-color: var(--pass); animation: spin 0.8s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  /* #529: a finding is a card (.ui-finding, index.css), as on the
     Proofreading tab; this only spaces one from the next. */
  .finding { margin-top: 8px; }
  .finding:first-child { margin-top: 0; }
  .finding.decided { background: var(--surface-2); }
  /* Same four-colour source legend as the verse-text underlines (index.css
     mark.m-*), so a green underline in the verse and its tN entry here read
     as one thing: the card's left edge. Class names come from highlight.ts's
     categoryClass(). */
  .finding.source-m-tn { border-left-color: var(--tn); }
  .finding.source-m-tw { border-left-color: var(--tw); }
  .finding.source-m-align { border-left-color: var(--align); }
  .finding.source-m-gr { border-left-color: var(--gr); }
  .verdict { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 7px; }
  .badge { font-size: var(--fs-3xs); font-weight: 600; padding: 1px 8px; border-radius: 999px; flex-shrink: 0; white-space: nowrap; }
  .badge-wrong { background: var(--danger-bg); color: var(--danger); }
  .badge-review { background: var(--warning-bg); color: var(--warning); }
  .badge-decided { background: var(--success-bg); color: var(--success); text-transform: capitalize; }
  .check-id { font-size: var(--fs-3xs); font-weight: 600; color: var(--text-2); min-width: 0; overflow-wrap: anywhere; }
  .engine-badge { font-size: var(--fs-3xs); font-weight: 700; text-transform: capitalize; color: var(--accent); background: var(--accent-bg); padding: 2px 7px; border-radius: 999px; flex-shrink: 0; }
  .finding-num-badge {
    display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px;
    font-size: var(--fs-3xs); font-weight: 800; color: white; background: var(--accent); border-radius: 50%;
    flex-shrink: 0;
  }
  /* #402: the badge is the card's keyboard route to its mark in the text. A
     button keeps the badge's look. */
  button.finding-num-badge { font-family: var(--font-ui); border: none; padding: 0; cursor: pointer; line-height: 1; }
  button.finding-num-badge:hover, button.finding-num-badge:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .finding[role="presentation"] { cursor: pointer; }
  .save-state { margin-left: auto; font-size: var(--fs-2xs); color: var(--text-3); white-space: nowrap; }
  .save-state.saved { color: var(--success); }
  .save-state.failed { color: var(--danger); }
  .explain { font-size: var(--fs-xs); color: var(--text); line-height: 1.5; margin: 0; overflow-wrap: anywhere; }
  .evidence { font-size: var(--fs-2xs); color: var(--text-2); padding-left: 16px; margin: 0; }
  /* The card's buttons: the app's own small ones (index.css), as wide as
     their words, wrapping in a narrow column. */
  .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 2px; }
  .actions :global(.ui-btn) { gap: 5px; font-weight: 700; }
  .actions :global(.ui-btn svg), .greek-room-run :global(.ui-btn svg) { width: 14px; height: 14px; }
  .none { font-size: var(--fs-xs); color: var(--text-3); }
  .none.failed { color: var(--danger); }
  .unmatched { margin: 4px 0; font-size: var(--fs-2xs); color: var(--warning); }
  .greek-room-run { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 0 0 6px; }
  .greek-room-run :global(.ui-btn) { gap: 5px; font-weight: 700; }
  .not-run { font-size: var(--fs-2xs); color: var(--text-2); }
  /* #202: the chapter's Greek Room result, under the run button. */
  .chapter-summary { margin: 0 0 8px; font-size: var(--fs-2xs); color: var(--text-2); }
  /* The bar's one action slot item: the count as text (#486). */
  .open-count { font-size: var(--fs-2xs); color: var(--text-2); white-space: nowrap; }
  .ai-run-row { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
  .ai-run-label { font-size: var(--fs-sm); font-weight: 700; color: var(--text); white-space: nowrap; }
  .ai-run-buttons { display: flex; gap: 6px; margin-left: auto; }
  .ai-scope-btn { padding: 7px 12px; font-size: var(--fs-xs); font-weight: 700; border-radius: 7px; border: 1px solid var(--border-strong); background: var(--surface); color: var(--accent); cursor: pointer; white-space: nowrap; }
  .ai-scope-btn:disabled { opacity: .55; cursor: not-allowed; }
  .empty-panel { padding: 10px 12px; font-size: var(--fs-sm); color: var(--text-3); display: flex; align-items: flex-start; gap: 10px; }
  .empty-panel span { flex: 1; }
  .ai-explain-section { border-color: var(--accent); }
  .ai-cost { margin-left: auto; font-size: var(--fs-2xs); font-weight: 400; color: var(--text-3); }
  .ai-summary { font-size: var(--fs-sm); color: var(--text); line-height: 1.5; margin: 0 0 10px; }
  .ai-error { font-size: var(--fs-sm); color: var(--danger); line-height: 1.5; margin: 0; }
  .ai-stale { font-size: var(--fs-xs); color: var(--warning); line-height: 1.5; margin: 0 0 8px; }
  .ai-suggestion { font-size: var(--fs-xs); color: var(--accent); margin: -4px 0 8px; }
  .ai-review-controls { border-color: var(--accent); }
  .ai-job-actions button { padding: 6px; font-size: var(--fs-2xs); font-weight: 700; border-radius: 6px; border: 1px solid var(--border-strong); color: var(--accent); background: var(--surface); cursor: pointer; }
  .ai-job-actions button:disabled { opacity: .55; cursor: not-allowed; }
  .ai-job-status { margin-top: 9px; padding: 8px; border-radius: 7px; color: var(--accent); background: var(--accent-bg); }
  .ai-job-status.failed { color: var(--danger); background: var(--danger-bg); }
  .ai-job-status > div:first-child { display: flex; justify-content: space-between; gap: 8px; font-size: var(--fs-2xs); }
  .ai-job-status progress { width: 100%; height: 6px; margin: 5px 0; accent-color: var(--accent); }
  .ai-job-status small { display: block; font-size: var(--fs-3xs); color: var(--text-3); }
  .ai-selection-tally { margin-top: 3px; color: inherit; }
  .ai-selection-tally b { color: inherit; }
  .ai-failure-list { margin-top: 7px; padding-top: 6px; border-top: 1px solid color-mix(in srgb, var(--danger) 25%, transparent); font-size: var(--fs-3xs); line-height: 1.4; overflow-wrap: anywhere; }
  .ai-job-actions { margin-top: 6px; }
  .ai-job-background { margin-top: 9px; padding: 8px; border-radius: 7px; font-size: var(--fs-3xs); line-height: 1.4; color: var(--text-2); background: var(--surface-2); }
  .ai-control-error { margin: 8px 0 0; font-size: var(--fs-2xs); line-height: 1.4; color: var(--danger); overflow-wrap: anywhere; }
  /* #487: the Language QA tab is its own component; it lays out the full
     column (its pinned rows and pager span the gutters). flow-root keeps its
     negative margins inside; it is on the inner element, never on the
     .tab-panel that carries `hidden`. */
  .lqa-body { display: flow-root; }
</style>
