<script lang="ts">
  /** One book's proofreading report in the dashboard's report card (#528):
   *  what the header's report dialog shows for a book, without the dialog and
   *  without the other books. While that book is being read it shows the run
   *  instead, and the new report when the run ends.
   *
   *  What it reads: the book's recorded run from `proofreadingRecord`, its
   *  rows from proofreading.rows (a read-only peek: the book is not opened in
   *  the engine), and the run in progress from `proofreading`. Reading only,
   *  as every proofreading report is: nothing here applies a finding. */
  import { bridge } from "../api/bridgeClient";
  import UiIcon from "./UiIcon.svelte";
  import ProofreadingBookFindings from "./ProofreadingBookFindings.svelte";
  import { formatDuration } from "../collectionQa";
  import {
    cancelProofreading, exportProofreadingFindings, proofreading, proofreadingRecord, proofreadingRunning,
  } from "../proofreading";
  import type { ProofreadingRows } from "../types/proofreading";

  export let bookId: string;
  export let bookName = "";
  export let projectName = "";
  /** A start that failed before any run existed (the dashboard's own click). */
  export let error = "";
  /** Another job holds the app: the offer to proofread is shown but not live. */
  export let disabled = false;
  /** Proofread this book: the dashboard opens the one-book dialog. */
  export let onProofread: () => void = () => {};
  /** A row opens its verse in the editor: book, chapter and verse as the row
   *  has them, and the words it quotes, to be shown in the text. */
  export let onNavigate: (book: string, chapter: string, verse: string, text: string) => void = () => {};
  /** The toolkit's workbook for this book, when the shown report has one. Bound
   *  by the dashboard: the card's head carries this report's buttons (Open
   *  workbook, Export this book), and they call exportBook and openWorkbook. */
  export let workbook = "";

  const SEVERITIES = ["High", "Medium", "Low"] as const;

  let rows: ProofreadingRows | null = null;
  let rowsLoading = false;
  let rowsError = "";
  let rowsTicket = 0;
  let loadedKey = "";
  let notice = "";
  let exporting = false;
  let cancelling = false;

  $: id = bookId.toLowerCase();
  $: name = bookName || bookId.toUpperCase();
  $: snapshot = $proofreading;
  $: recorded = ($proofreadingRecord?.books ?? []).find((book) => book.bookId.toLowerCase() === id && book.state === "done") ?? null;
  // This book in the run of this session, if it was part of it.
  $: runBook = snapshot?.jobId ? snapshot.books.find((book) => book.bookId.toLowerCase() === id) ?? null : null;
  // Being read now. A book still waiting its turn in a run of many keeps
  // showing the report it has; in a run of this book alone, or with no report
  // to show, the card is the run from its first moment (staging the text).
  $: reading = $proofreadingRunning && runBook !== null
    && (runBook.state === "running" || (runBook.state === "pending" && (snapshot?.books.length === 1 || !recorded)));
  // The engine's reckoning of the book (#528): parts read, the part in hand
  // as half, and short of 100 while the findings are verified and the
  // workbook written. Parts read over parts was full through both of those.
  $: percent = runBook?.percent ?? 0;
  // How the last run left this book, when it left it unread.
  $: stopped = $proofreadingRunning || !runBook || !snapshot ? ""
    : runBook.state === "failed" ? (runBook.error || "This book could not be read.")
    : runBook.state === "pending" ? (snapshot.state === "cancelled" ? "Proofreading was cancelled before this book was read." : snapshot.error || "")
    : "";
  // The run has read the book and its record is on its way: read again when
  // a run finishes a book, which may be while the run goes on with the next.
  $: awaiting = !recorded && (runBook?.state === "done" || runBook?.state === "skipped");

  // The rows belong to one recorded run of one book: another book, or the
  // same book read again, is another key and another read. Not while the book
  // is being read: the rows of the old report are replaced when it ends.
  $: wantKey = recorded && !reading ? `${id}|${recorded.completedAt ?? ""}` : "";
  $: if (wantKey && wantKey !== loadedKey) void loadRows(wantKey, id);
  $: if (!recorded && loadedKey) { loadedKey = ""; rows = null; ++rowsTicket; }
  $: workbook = recorded && !reading ? rows?.files.workbook ?? "" : "";

  async function loadRows(key: string, book: string): Promise<void> {
    loadedKey = key;
    rows = null;
    rowsError = "";
    notice = "";
    rowsLoading = true;
    const ticket = ++rowsTicket;
    try {
      const loaded = await bridge.proofreadingRows(book);
      if (ticket === rowsTicket) rows = loaded;
    } catch (e) {
      if (ticket === rowsTicket) rowsError = e instanceof Error ? e.message : String(e);
    } finally {
      if (ticket === rowsTicket) rowsLoading = false;
    }
  }

  export async function exportBook(): Promise<void> {
    if (exporting) return;
    exporting = true;
    notice = "";
    rowsError = "";
    try {
      notice = await exportProofreadingFindings(projectName, id);
    } catch (e) {
      rowsError = e instanceof Error ? e.message : String(e);
    } finally {
      exporting = false;
    }
  }

  export async function openWorkbook(): Promise<void> {
    if (!workbook) return;
    try {
      await bridge.openPath(workbook);
    } catch (e) {
      rowsError = e instanceof Error ? e.message : String(e);
    }
  }

  async function cancel(): Promise<void> {
    if (cancelling) return;
    cancelling = true;
    try {
      await cancelProofreading();
    } catch (e) {
      rowsError = e instanceof Error ? e.message : String(e);
    } finally {
      cancelling = false;
    }
  }

  function tone(severity: string): string {
    return severity === "High" ? "danger" : severity === "Medium" ? "warning" : "";
  }
</script>

<div class="proof-report">
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if rowsError}<p class="error" role="alert">{rowsError}</p>{/if}
  {#if reading && snapshot}
    <div class="state job" aria-live="polite">
      <div class="job-head">
        <div class="spin" aria-hidden="true"></div>
        <div class="job-copy">
          <p class="state-title">Proofreading {name}…</p>
          <p class="state-hint">
            {snapshot.state === "cancelling" ? "Cancelling after the current step" : snapshot.stage || "Starting"}{#if runBook && runBook.chunksTotal > 0}{` · ${runBook.chunksDone} of ${runBook.chunksTotal} parts read`}{/if} · {formatDuration(snapshot.elapsedSeconds)} elapsed
          </p>
        </div>
      </div>
      <div class="job-track" aria-hidden="true"><div class="job-fill" class:indeterminate={percent === 0} style={percent ? `width:${percent}%` : ""}></div></div>
      <p class="state-hint">
        The book is sent to the AI provider a few chapters at a time, and its report is shown here when the reading ends.
        This book cannot be edited until then; books already read, and books not in the run, stay open for work.
      </p>
      <button type="button" class="ui-btn danger" on:click={cancel} disabled={cancelling || snapshot.state === "cancelling"}>
        <UiIcon name="close" />{snapshot.state === "cancelling" ? "Cancelling…" : "Cancel"}</button>
    </div>
  {:else}
    {#if stopped}
      <p class="stopped" role="status">{stopped}{#if recorded}{" The report below is the one from the reading before."}{/if}</p>
    {/if}
    {#if notice}<p class="notice" role="status">{notice}</p>{/if}
    {#if recorded}
      <div class="tiles" aria-label="Findings by severity">
        <div class="tile"><span class="value">{(recorded.findings ?? 0).toLocaleString()}</span><span class="label">findings</span></div>
        {#each SEVERITIES as severity}
          <div class="tile {tone(severity)}"><span class="value">{(recorded.bySeverity?.[severity] ?? 0).toLocaleString()}</span><span class="label">{severity}</span></div>
        {/each}
      </div>
      <ProofreadingBookFindings book={recorded} {rows} loading={rowsLoading} head={false}
        onNavigate={(row) => onNavigate(row.book || id, row.chapter, row.verse, row.original)} />
    {:else if awaiting}
      <p class="empty">Loading the findings…</p>
    {:else}
      <div class="state">
        <span class="state-icon" aria-hidden="true"><UiIcon name="proofread" /></span>
        <p class="state-title">{name} has not been proofread yet.</p>
        <p class="state-hint">Proofreading reads the book against the reference Bible with the AI and lists what it found for a person to review.</p>
        <button type="button" class="ui-btn primary" {disabled} on:click={onProofread}><UiIcon name="proofread" />Proofread {name}</button>
      </div>
    {/if}
  {/if}
</div>

<style>
  /* Fills the report card: the tiles and the findings' head keep their height
     and the table scrolls inside the card. */
  .proof-report { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 10px; }
  .error { margin: 0; color: var(--danger); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .notice { margin: 0; color: var(--pass); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .stopped { margin: 0; padding: 8px 12px; border-radius: 8px; background: var(--warning-bg); color: var(--warning); font-size: var(--fs-2xs); line-height: 1.5; overflow-wrap: anywhere; }
  .empty { margin: 24px 0; text-align: center; color: var(--text-2); font-size: var(--fs-xs); }
  .tiles { flex-shrink: 0; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .tile { display: flex; flex-direction: column; gap: 2px; min-width: 0; padding: 8px 12px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
  .tile .value { font-size: var(--fs-xl); font-weight: 700; color: var(--text); line-height: 1.2; font-variant-numeric: tabular-nums; }
  .tile .label { color: var(--text-2); font-size: var(--fs-3xs); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tile.danger .value { color: var(--danger); }
  .tile.warning .value { color: var(--warning); }
  .state { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; max-width: 560px; padding: 14px 6px; }
  .state.job { max-width: 640px; width: 100%; box-sizing: border-box; }
  .state-icon { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 12px; background: var(--success-bg); color: var(--success); margin-bottom: 4px; }
  .state-title { margin: 0; font-size: var(--fs-sm); font-weight: 600; color: var(--text); overflow-wrap: anywhere; }
  .state-hint { margin: 0 0 6px; color: var(--text-2); font-size: var(--fs-2xs); line-height: 1.55; }
  .job-head { display: flex; align-items: center; gap: 12px; }
  .job-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .job-copy .state-hint { margin: 0; }
  .job-track { width: 100%; height: 8px; border-radius: 4px; background: var(--border); overflow: hidden; }
  .job-fill { height: 100%; background: var(--accent); transition: width .3s linear; }
  .job-fill.indeterminate { width: 40%; animation: slide 1.2s ease-in-out infinite; }
  @keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(250%); } }
  .spin { flex-shrink: 0; width: 22px; height: 22px; border: 3px solid var(--border); border-top-color: var(--accent); border-radius: 50%; animation: spin .9s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (max-width: 640px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (prefers-reduced-motion: reduce) {
    .spin { animation: none; }
    .job-fill { transition: none; animation: none; }
    .job-fill.indeterminate { width: 100%; }
  }
</style>
