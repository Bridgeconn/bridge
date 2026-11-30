<script lang="ts">
  import { PROOFREADING_HOLD } from "../holdWords";
  import { proofreadingHoldsOpenBook } from "../proofreading";
  import QaFindingDetail from "./QaFindingDetail.svelte";
  import QaFindingList from "./QaFindingList.svelte";
  import FindingContextMenu from "./FindingContextMenu.svelte";
  import AnalysisControls from "./AnalysisControls.svelte";
  import {
    applyCorrectionProposal,
    getApplicableCorrection,
    type ApplicableCorrection,
  } from "../correctionApplication";
  import type {
    AnalysisJobSnapshot, AnalysisScopeState, AnalysisScopeStatus,
  } from "../types/analysisJob";
  import type { QaDisposition, ReviewQueueOrder, ReviewerDecision } from "../types/qaReview";
  import type { CoverageDimension } from "../types/passageSemanticV1";
  import { REVIEWER_ACTIONS } from "../utils/reviewLabels";
  import { requestCrossVerse } from "../alignmentUi";
  import { versesForReferences } from "../crossVerseSuggest";
  import type { ReviewFilters } from "../reviewStores";
  import {
    addReviewerNote,
    decideFinding,
    detailError,
    detailLoading,
    goToNextUnresolved,
    hasMoreFindings,
    loadMoreFindings,
    loadQueue,
    reviewError,
    reviewFilters,
    reviewLoading,
    reviewQueue,
    reviewTotal,
    setReviewCanonicalScope,
    selectFinding,
    selectedDetail,
    selectedFindingId,
    stepSelection,
  } from "../reviewStores";

  /**
   * QA mode: the primary Stage 9A work surface.
   *
   * Queue on the left, evidence and decision on the right. Filters restart
   * the queue rather than filtering the loaded page, so what the reviewer
   * sees always matches what the engine ordered.
   */

  export let chapter: string;
  export let verse: string | null = null;

  type IssueFilter = { kind?: string; dimension?: CoverageDimension; label: string };

  const ISSUE_FILTERS: IssueFilter[] = [
    { kind: "POSSIBLE_OMISSION", label: "Possible omissions" },
    { kind: "POSSIBLE_ADDITION", label: "Possible additions" },
    { kind: "POSSIBLE_UNDERTRANSLATION", label: "Undertranslation" },
    { kind: "POSSIBLE_OVERTRANSLATION", label: "Overtranslation" },
    { kind: "MEANING_SHIFT", label: "Meaning shifts" },
    { kind: "CONTRADICTION", label: "Contradictions" },
    { dimension: "POLARITY", label: "Negation" },
    { dimension: "QUANTITY", label: "Quantity" },
    { dimension: "TEMPORAL_ASPECTUAL", label: "Temporal" },
    { dimension: "PARTICIPANT", label: "Participant" },
    { dimension: "REFERENT", label: "Referent" },
    { kind: "RESOURCE_CONFLICT", label: "Resource conflict" },
    { kind: "SOURCE_VARIANT_REVIEW", label: "Source variant" },
  ];

  const STATE_FILTERS: Array<{ value: QaDisposition; label: string }> = [
    { value: "UNRESOLVED", label: "Unreviewed" },
    { value: "CONFIRMED_TRANSLATION_ERROR", label: "Confirmed" },
    { value: "ACCEPTABLE_TRANSLATION", label: "Accepted" },
    { value: "FALSE_POSITIVE", label: "False positives" },
    { value: "NEEDS_DISCUSSION", label: "Needs discussion" },
  ];

  let busy = false;
  let flash = "";
  let flashTone: "ok" | "warn" = "ok";
  let analysisState: AnalysisScopeState = "NOT_ANALYZED";
  let scopeReady = false;
  let contextMenu: { findingId: string; x: number; y: number } | null = null;
  let contextCorrection: ApplicableCorrection | null = null;
  let contextLoadError = "";
  let contextLoading = false;
  let contextBusy = false;
  let contextRequest = 0;

  $: contextFinding = contextMenu ? $reviewQueue.find((finding) => finding.id === contextMenu?.findingId) ?? null : null;
  $: contextCrossVerse = Boolean(
    contextFinding && ["POSSIBLE_OMISSION", "POSSIBLE_ADDITION"].includes(String(contextFinding.kind))
      && (contextFinding.displayedReferences?.length ?? 0) > 0,
  );
  $: contextActions = [
    {
      id: "crossVerse",
      label: "Cross-verse alignment",
      disabled: contextBusy || !contextCrossVerse,
      title: contextCrossVerse
        ? "Open the finding's verses side by side in the Cross-verse alignment page"
        : "Only for possible omissions and additions",
    },
    {
      id: "apply",
      label: "Apply proposed fix",
      disabled: contextLoading || contextBusy || !contextCorrection?.proposal
        || Boolean(contextCorrection.disabledReason),
      title: contextLoading ? "Checking for a reviewed proposed fixâ€¦"
        : contextLoadError || contextCorrection?.disabledReason || undefined,
    },
    ...REVIEWER_ACTIONS.map((action, index) => ({
      id: `decide:${action.disposition}`,
      label: action.label,
      disabled: contextBusy,
      title: action.hint,
      separatorBefore: index === 0,
    })),
  ];

  async function applyFilters(): Promise<void> {
    if (!scopeReady) return;
    await loadQueue();
    await selectFinding(null);
  }

  function toggle<T>(list: T[], value: T): T[] {
    return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
  }

  async function toggleIssueFilter(option: IssueFilter): Promise<void> {
    reviewFilters.update((filters) => ({
      ...filters,
      kinds: option.kind ? toggle(filters.kinds, option.kind) : filters.kinds,
      coverageDimensions: option.dimension
        ? toggle(filters.coverageDimensions, option.dimension)
        : filters.coverageDimensions,
    }));
    await applyFilters();
  }

  /* Takes the filters as an argument rather than reading the store itself.
     Svelte works out a template expression's dependencies syntactically, so
     `aria-pressed={issueFilterSelected(option)}` registered only
     `issueFilterSelected` and `option` -- the `$reviewFilters` read was hidden
     inside the function body, the expression never re-evaluated, and the chip
     rendered correctly on mount and then never updated again (#89). Naming the
     store in the call site is what makes it a dependency. */
  function issueFilterSelected(filters: ReviewFilters, option: IssueFilter): boolean {
    return option.kind
      ? filters.kinds.includes(option.kind)
      : Boolean(option.dimension && filters.coverageDimensions.includes(option.dimension));
  }

  $: hasActiveQueueFilters = Boolean(
    $reviewFilters.kinds.length
    || $reviewFilters.coverageDimensions.length
    || $reviewFilters.severities.length
    || $reviewFilters.dispositions.length
    || $reviewFilters.lifecycleStatuses.length,
  );

  async function toggleDisposition(value: QaDisposition): Promise<void> {
    reviewFilters.update((f) => ({ ...f, dispositions: toggle(f.dispositions, value) }));
    await applyFilters();
  }

  async function toggleStale(): Promise<void> {
    reviewFilters.update((f) => ({
      ...f,
      lifecycleStatuses: f.lifecycleStatuses.includes("STALE") ? [] : ["STALE"],
    }));
    await applyFilters();
  }

  async function setOrder(order: ReviewQueueOrder): Promise<void> {
    reviewFilters.update((f) => ({ ...f, order }));
    await applyFilters();
  }

  function announce(message: string, tone: "ok" | "warn" = "ok"): void {
    flash = message;
    flashTone = tone;
  }

  async function onDecide(
    event: CustomEvent<{ disposition: ReviewerDecision; note: string; promote: boolean }>,
  ): Promise<void> {
    const id = $selectedFindingId;
    if (!id) return;
    busy = true;
    const result = await decideFinding(id, event.detail.disposition, {
      note: event.detail.note,
      promote: event.detail.promote,
    });
    busy = false;
    if (result.ok) {
      const promoted = result.promoted.length
        ? ` Promoted ${result.promoted.length} coverage account${result.promoted.length === 1 ? "" : "s"}.`
        : "";
      announce(`Decision recorded.${promoted}`);
      // A confirmed issue now becomes eligible for Stage 9B.2 correction
      // review. Keep it open so the refreshed detail can expose that workflow;
      // the other conclusions continue the established review cadence.
      if (event.detail.disposition !== "CONFIRMED_TRANSLATION_ERROR") {
        await goToNextUnresolved();
      }
    } else {
      announce(result.message, "warn");
    }
  }

  async function onNote(event: CustomEvent<{ note: string }>): Promise<void> {
    const id = $selectedFindingId;
    if (!id) return;
    busy = true;
    const result = await addReviewerNote(id, event.detail.note);
    busy = false;
    announce(result.ok ? "Note saved." : result.message, result.ok ? "ok" : "warn");
  }

  async function onScopeStatus(event: CustomEvent<AnalysisScopeStatus>): Promise<void> {
    analysisState = event.detail.state;
    scopeReady = true;
    setReviewCanonicalScope(event.detail.canonicalReferences);
    await loadQueue();
    await selectFinding(null);
  }

  function onScopeInvalidated(): void {
    scopeReady = false;
    setReviewCanonicalScope([]);
  }

  async function analysisCompleted(
    event: CustomEvent<{ job: AnalysisJobSnapshot }>,
  ): Promise<void> {
    // The completed persisted job is authoritative, especially for an
    // AFFECTED run whose canonical references can be narrower than the base
    // scope status refreshed after completion.
    setReviewCanonicalScope(event.detail.job.canonicalReferences);
    await loadQueue();
    await selectFinding(null);
    announce("Analysis complete. The QA review queue has been refreshed.");
  }

  async function openFindingMenu(
    event: CustomEvent<{ id: string; x: number; y: number }>,
  ): Promise<void> {
    const request = ++contextRequest;
    contextMenu = { findingId: event.detail.id, x: event.detail.x, y: event.detail.y };
    contextCorrection = null;
    contextLoadError = "";
    contextLoading = true;
    void selectFinding(event.detail.id);
    try {
      const resolved = await getApplicableCorrection(event.detail.id);
      if (request === contextRequest && contextMenu?.findingId === event.detail.id) {
        contextCorrection = resolved;
      }
    } catch (error) {
      if (request === contextRequest && contextMenu?.findingId === event.detail.id) {
        contextLoadError = String(error);
      }
    } finally {
      if (request === contextRequest) contextLoading = false;
    }
  }

  function closeFindingMenu(): void {
    contextRequest += 1;
    contextMenu = null;
    contextCorrection = null;
    contextLoadError = "";
    contextLoading = false;
  }

  async function onContextAction(event: CustomEvent<{ id: string }>): Promise<void> {
    if (!contextMenu || contextBusy) return;
    const findingId = contextMenu.findingId;
    if (event.detail.id === "crossVerse") {
      if (contextFinding) openCrossVerseFromReferences(contextFinding.displayedReferences ?? []);
      closeFindingMenu();
      return;
    }
    if (event.detail.id === "apply") {
      if (!contextCorrection?.proposal || contextCorrection.disabledReason) return;
      contextBusy = true;
      try {
        const application = await applyCorrectionProposal({
          findingId,
          findingRevision: contextCorrection.eligibility.findingRevision,
          proposal: contextCorrection.proposal,
        });
        closeFindingMenu();
        if (application.applicationState === "COMPLETED") {
          announce("Fix applied. Semantic verification is pending.");
          await loadQueue();
          if ($reviewQueue.some((finding) => finding.id === findingId)) {
            await selectFinding(findingId);
          }
        } else {
          announce(`Correction application: ${application.applicationState}`, "warn");
        }
      } catch (error) {
        announce(String(error), "warn");
      } finally {
        contextBusy = false;
      }
      return;
    }

    if (event.detail.id.startsWith("decide:")) {
      const disposition = event.detail.id.slice("decide:".length) as ReviewerDecision;
      contextBusy = true;
      const result = await decideFinding(findingId, disposition);
      contextBusy = false;
      if (result.ok) {
        announce("Decision recorded.");
        closeFindingMenu();
      } else {
        announce(result.message, "warn");
      }
    }
  }

  /** #118: hand the finding's references to the Cross-verse alignment page;
   *  App.svelte switches chapter first when they are not in the current one. */
  function openCrossVerseFromReferences(references: string[]): void {
    const target = versesForReferences(references);
    if (!target) {
      announce("This finding has no verse reference to open.", "warn");
      return;
    }
    if (!requestCrossVerse(target.chapter, target.verses)) {
      announce($proofreadingHoldsOpenBook
        ? `${PROOFREADING_HOLD} before opening cross-verse alignment.`
        : "Wait for background checking or saving to finish before opening cross-verse alignment.", "warn");
    }
  }

  async function correctionReanalyzed(): Promise<void> {
    const selected = $selectedFindingId;
    await loadQueue();
    if (selected) await selectFinding(selected);
    announce("Affected passage re-analysis complete. Current QA evidence was refreshed; correction verification remains pending.");
  }

  function scopeLabel(references: string[]): string {
    if (!references.length) return "resolving...";
    if (references.length === 1) return references[0];
    return `${references[0]} - ${references[references.length - 1]}`;
  }
</script>

<div class="qa-mode">
  <AnalysisControls
    {chapter}
    {verse}
    on:scopeStatus={onScopeStatus}
    on:scopeInvalidated={onScopeInvalidated}
    on:completed={analysisCompleted}
  />
  <p class="review-scope" aria-live="polite">
    Review scope: Current analysis range - {scopeLabel($reviewFilters.canonicalReferences)}
  </p>
  <div class="filters" role="group" aria-label="Filter the review queue">
    <div class="filter-row">
      <span class="filter-label" id="filter-order">Order</span>
      <div class="chips" role="group" aria-labelledby="filter-order">
        <button
          type="button"
          class="chip"
          aria-pressed={$reviewFilters.order === "CANONICAL"}
          on:click={() => setOrder("CANONICAL")}
        >Book order</button>
        <button
          type="button"
          class="chip"
          aria-pressed={$reviewFilters.order === "SEVERITY"}
          on:click={() => setOrder("SEVERITY")}
        >Highest priority first</button>
      </div>
    </div>

    <div class="filter-row">
      <span class="filter-label" id="filter-state">Review state</span>
      <div class="chips" role="group" aria-labelledby="filter-state">
        {#each STATE_FILTERS as option}
          <button
            type="button"
            class="chip"
            aria-pressed={$reviewFilters.dispositions.includes(option.value)}
            on:click={() => toggleDisposition(option.value)}
          >{option.label}</button>
        {/each}
        <button
          type="button"
          class="chip"
          aria-pressed={$reviewFilters.lifecycleStatuses.includes("STALE")}
          on:click={toggleStale}
        >Stale only</button>
      </div>
    </div>

    <div class="filter-row">
      <span class="filter-label" id="filter-kind">Issue type</span>
      <div class="chips" role="group" aria-labelledby="filter-kind">
        {#each ISSUE_FILTERS as option}
          <button
            type="button"
            class="chip"
            aria-pressed={issueFilterSelected($reviewFilters, option)}
            title={option.dimension ? `Includes all findings in the ${option.dimension.toLowerCase().replace("_", " ")} semantic category.` : undefined}
            on:click={() => toggleIssueFilter(option)}
          >{option.label}</button>
        {/each}
      </div>
    </div>
  </div>

  {#if flash}
    <p class="flash" class:warn={flashTone === "warn"} role="status">{flash}</p>
  {/if}
  {#if $reviewError}
    <p class="flash warn" role="alert">{$reviewError}</p>
  {/if}
  {#if scopeReady && !$reviewLoading && $reviewTotal === 0}
    <p class="empty-state" role="status">
      {#if analysisState === "NOT_ANALYZED"}
        This range has not been analyzed yet. Choose a scope and run analysis.
      {:else if analysisState === "PARTIALLY_ANALYZED"}
        Part of this range has analysis results. Run analysis for complete coverage.
      {:else if analysisState === "STALE"}
        Previous results are out of date because the target text or source resources changed.
      {:else if analysisState === "SEARCH_INCOMPLETE"}
        Analysis completed with incomplete semantic search. No omission was inferred from unresolved searches.
      {:else if analysisState === "FAILED"}
        The latest analysis failed. Retry it from the analysis controls above.
      {:else if analysisState === "CURRENT"}
        {#if hasActiveQueueFilters}
          Analysis complete. No findings match the selected filters in this range.
        {:else}
          Analysis complete. No possible QA issues were found in this range.
        {/if}
      {:else if analysisState === "RUNNING"}
        Analysis is running. Findings will appear here when the QA stage completes.
      {/if}
    </p>
  {/if}

  <div class="panes">
    <div class="pane list-pane">
      <QaFindingList
        findings={$reviewQueue}
        selectedId={$selectedFindingId}
        loading={$reviewLoading}
        hasMore={$hasMoreFindings}
        total={$reviewTotal}
        on:select={(event) => selectFinding(event.detail.id)}
        on:contextmenu={openFindingMenu}
        on:loadMore={() => loadMoreFindings()}
      />
    </div>

    <div class="pane detail-pane">
      <QaFindingDetail
        detail={$selectedDetail}
        loading={$detailLoading}
        error={$detailError}
        {busy}
        on:decide={onDecide}
        on:note={onNote}
        on:next={() => stepSelection(1)}
        on:previous={() => stepSelection(-1)}
        on:reanalyzed={correctionReanalyzed}
        on:crossVerse={(event) => openCrossVerseFromReferences(event.detail.references)}
      />
    </div>
  </div>

  {#if contextMenu}
    <FindingContextMenu
      x={contextMenu.x}
      y={contextMenu.y}
      findingLabel="Actions for selected finding"
      actions={contextActions}
      on:action={onContextAction}
      on:close={closeFindingMenu}
    />
  {/if}
</div>

<style>
  .qa-mode { display: flex; flex-direction: column; min-height: 0; height: 100%; }

  .review-scope {
    margin: 0;
    padding: 0.35rem 0.6rem;
    border-bottom: 1px solid #e5e7eb;
    color: #4b5563;
    font-size: var(--fs-sm);
    flex: none;
  }

  .filters {
    padding: 0.45rem 0.6rem;
    border-bottom: 1px solid #e5e7eb;
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
    flex: none;
    /* Many filters on a 1366x768 screen: cap the block and let it scroll
       rather than pushing the queue itself off the viewport. */
    max-height: 8.5rem;
    overflow-y: auto;
  }

  .filter-row { display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
  .filter-label { font-size: var(--fs-2xs); color: #6b7280; min-width: 5.5rem; }
  .chips { display: flex; flex-wrap: wrap; gap: 0.25rem; }

  .chip {
    font: inherit;
    font-size: var(--fs-xs);
    padding: 0.15rem 0.5rem;
    border: 1px solid #d1d5db;
    border-radius: 999px;
    background: #fff;
    color: #374151;
    cursor: pointer;
  }

  /* Pressed state carries a border weight and a check glyph position, not
     colour alone. */
  .chip[aria-pressed="true"] {
    border-color: #1d4ed8;
    border-width: 2px;
    padding: 0.1rem 0.45rem;
    background: #eff6ff;
    color: #1d4ed8;
    font-weight: 600;
  }

  .chip:focus-visible { outline: 2px solid #2563eb; outline-offset: 1px; }

  .flash {
    margin: 0;
    padding: 0.3rem 0.6rem;
    font-size: var(--fs-sm);
    background: #ecfdf5;
    color: #065f46;
    border-bottom: 1px solid #d1fae5;
    flex: none;
  }

  .flash.warn { background: #fef2f2; color: #991b1b; border-bottom-color: #fecaca; }
  .empty-state { margin: 0; padding: 0.4rem 0.6rem; font-size: var(--fs-sm); background: #f9fafb; color: #4b5563; border-bottom: 1px solid #e5e7eb; }

  .panes {
    display: grid;
    grid-template-columns: minmax(16rem, 22rem) minmax(0, 1fr);
    min-height: 0;
    flex: 1 1 auto;
  }

  .pane { min-height: 0; min-width: 0; }
  .list-pane { border-right: 1px solid #e5e7eb; }

  /* Below roughly a narrow laptop the two panes stack instead of shrinking
     the evidence column into unreadability. */
  @media (max-width: 900px) {
    .panes { grid-template-columns: minmax(0, 1fr); grid-template-rows: 14rem minmax(0, 1fr); }
    .list-pane { border-right: none; border-bottom: 1px solid #e5e7eb; }
  }
</style>
