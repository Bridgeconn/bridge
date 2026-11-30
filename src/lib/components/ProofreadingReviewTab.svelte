<script lang="ts">
  /** The Review panel's Proofreading tab (#528): the open book's proofreading
   *  report beside the text. It opens on the chapter the editor is in, since
   *  that is what a reviewer who came from a report row is looking at; Show
   *  all widens it to the whole book, with the selected verse's findings
   *  first. Each finding's reference opens its verse and lights the words
   *  the finding quotes.
   *
   *  A proofreading finding is a row in a report: this tab shows the rows,
   *  as the dashboard does, and turns none into a check finding; the other
   *  tabs' findings and their decisions are a different thing and are not
   *  mixed with these. It writes nothing and stores nothing. Accept (Joel
   *  for the team, 2026-11-30, docs/DECISIONS.md) opens the finding's verse
   *  in the verse editor with the proposal in place of the quoted words: the
   *  reviewer changes it if they wish and saves it there, as any edit, or
   *  cancels. Whether a proposal has been taken is read off the verse's
   *  text, so there is no decision to keep.
   *
   *  It asks the engine itself (proofreading.report for the book's recorded
   *  run, proofreading.rows for its findings) and only once the tab is on
   *  screen, so opening a book costs nothing more, and it works in a Review
   *  panel moved to its own window, where the main window's stores are not. */
  import { bridge } from "../api/bridgeClient";
  import UiIcon from "./UiIcon.svelte";
  import FilterSelect from "./FilterSelect.svelte";
  import ProofreadingFindingCard from "./ProofreadingFindingCard.svelte";
  import { tooltip } from "../tooltip";
  import { proofreadingRecord, proofreadingRunDetails } from "../proofreading";
  import {
    isIntroduction, proofreadingArrivals, proofreadingTarget, sameVerse, severityTone,
  } from "../proofreadingPanelUi";
  import { clearProofreadingHighlight, revealProofreadingText } from "../proofreadingReveal";
  import { isVerseTextFinding, openProofreadingProposal, proposalState } from "../proofreadingAccept";
  import { checkingProgress, verseTexts } from "../stores";
  import { editingVerse } from "../verseEditor";
  import type { ProofreadingReportBook, ProofreadingRow } from "../types/proofreading";

  export let bookId = "";
  /** The editor's chapter and selected verse. */
  export let chapter = "";
  export let verse = "";
  /** The tab is the one on screen. Nothing is read before it first is. */
  export let active = false;
  /** Bound by the panel for the tab's count: the findings on the selected
   *  verse, 0 until the tab has been opened and the report read. */
  export let verseCount = 0;
  /** Opens a verse in the editor; a promise, when it gives one, is waited for
   *  before the finding's words are looked for in the text. */
  export let onNavigate: (book: string, chapter: string, verse: string) => void | Promise<unknown> = () => {};
  /** The verse editor is in this window. False in a Review panel moved to its
   *  own window, where an edit opened here would not be the reader's: Accept
   *  is not offered there. */
  export let canEdit = true;

  const SEVERITIES = ["High", "Medium", "Low"] as const;
  const PAGE = 50;

  let book: ProofreadingReportBook | null = null;
  let rows: ProofreadingRow[] = [];
  let loaded = false;
  let loading = false;
  let error = "";
  let ticket = 0;
  let severity = "";
  let issueType = "";
  /** The editor's chapter only, or the whole book (Show all). */
  let scope: "chapter" | "book" = "chapter";
  let shownCount = PAGE;

  async function load(id: string): Promise<void> {
    const mine = ++ticket;
    loading = true;
    error = "";
    try {
      const [report, found] = await Promise.all([bridge.proofreadingReport(), bridge.proofreadingRows(id)]);
      if (mine !== ticket) return;
      book = (report.books ?? []).find((b) => b.bookId.toLowerCase() === id.toLowerCase() && b.state === "done") ?? null;
      rows = book ? found.rows ?? [] : [];
      loaded = true;
    } catch (e) {
      if (mine === ticket) error = e instanceof Error ? e.message : String(e);
    } finally {
      if (mine === ticket) loading = false;
    }
  }

  // Read when the tab comes on screen, when the book under it changes, and
  // when a proofreading run has stopped (the record is read again then).
  let seen = { active: false, bookId: "", record: null as unknown };
  $: {
    const now = { active, bookId, record: $proofreadingRecord as unknown };
    if (active && bookId && (!seen.active || seen.bookId !== bookId || seen.record !== now.record)) void load(bookId);
    seen = now;
  }

  // A reviewer who arrives from a report row is shown that row's chapter,
  // unfiltered, whatever the tab was left on.
  let arrivals = $proofreadingArrivals;
  $: if ($proofreadingArrivals !== arrivals) {
    arrivals = $proofreadingArrivals;
    scope = "chapter";
    severity = "";
    issueType = "";
  }

  $: code = bookId.toUpperCase();
  // The introduction is shown above chapter 1, so its findings are that chapter's.
  $: inChapter = rows.filter((row) => (isIntroduction(row.chapter) ? chapter === "1" : row.chapter === chapter));
  $: scoped = scope === "book" ? rows : inChapter;
  $: filtered = scoped.filter((row) => (!severity || row.severity === severity) && (!issueType || row.issueType === issueType));
  $: onVerse = new Set(rows
    .filter((row) => verse !== "" && !isIntroduction(row.chapter) && row.chapter === chapter && sameVerse(row.verse, verse))
    .map((row) => row.id));
  $: here = filtered.filter((row) => onVerse.has(row.id));
  $: verseCount = loaded ? onVerse.size : 0;
  $: severityOptions = SEVERITIES.map((name) => ({
    value: name as string, tone: severityTone(name), count: scoped.filter((row) => row.severity === name).length,
  }));
  // The chosen type stays in the list when another chapter has none of it.
  $: issueOptions = Array.from(new Set([...scoped.map((row) => row.issueType), ...(issueType ? [issueType] : [])])).sort()
    .map((name) => ({ value: name, count: scoped.filter((row) => row.issueType === name).length }));
  // Another scope, filter or chapter starts the list from its first page.
  $: if (scope || severity !== undefined || issueType !== undefined || chapter) shownCount = PAGE;
  $: filterWords = [severity, issueType].filter(Boolean).join(", ");

  function count(n: number): string {
    return `${n.toLocaleString()} ${n === 1 ? "finding" : "findings"}`;
  }

  // Where each proposal stands, read from the verses that are loaded: no
  // record of it is kept anywhere.
  $: states = new Map(rows.map((row) => [row.id, proposalState(row, $verseTexts)]));
  $: acceptBlocked = $checkingProgress.running ? "A check or a run is in progress"
    : $editingVerse ? "Save or cancel the verse you are editing first" : "";
  /** What the last Accept did, under the card it was pressed on. */
  let acceptNote: { id: string; text: string } | null = null;

  async function accept(row: ProofreadingRow): Promise<void> {
    acceptNote = null;
    clearProofreadingHighlight();
    if (chapter !== row.chapter || !sameVerse(row.verse, verse)) {
      await onNavigate(row.book || bookId, row.chapter, row.verse);
    }
    const outcome = await openProofreadingProposal(row);
    acceptNote = { id: row.id, text: outcome.message };
  }

  async function open(row: ProofreadingRow): Promise<void> {
    const target = proofreadingTarget(row);
    await onNavigate(row.book || bookId, target.chapter, target.verse);
    void revealProofreadingText(row);
  }
</script>

<div class="proof-tab" data-filter-bounds>
  {#if error}
    <p class="state danger" role="alert">The proofreading report could not be read: {error}</p>
    <button type="button" class="ui-btn small" on:click={() => void load(bookId)}>Try again</button>
  {:else if !loaded}
    <p class="state">{loading ? "Loading the proofreading report…" : ""}</p>
  {:else if !book}
    <p class="state">{code} has not been proofread.</p>
    <p class="hint">A reading is started from the project dashboard: the Proofread icon on the book's row.</p>
  {:else}
    <div class="head">
      <span class="summary" aria-live="polite">{count(filtered.length)} {scope === "book" ? "in the whole book" : `in chapter ${chapter}`}</span>
      <button type="button" class="about" aria-label="About this reading" use:tooltip={proofreadingRunDetails(book)}><UiIcon name="info" /></button>
      <div class="filters">
        <FilterSelect label="Severity" all="Every severity" bind:value={severity} options={severityOptions} />
        <FilterSelect label="Issue type" all="Every issue type" bind:value={issueType} options={issueOptions} />
      </div>
      <button type="button" class="ui-icon-btn scope" class:on={scope === "book"} aria-label="Show all" aria-pressed={scope === "book"}
        use:tooltip={scope === "book" ? `The whole book is shown. Show chapter ${chapter} only` : `Show all: the whole book's ${count(rows.length)}`}
        on:click={() => (scope = scope === "book" ? "chapter" : "book")}><UiIcon name="verses" /></button>
    </div>

    {#if scope === "book"}
      <section aria-label="Proofreading findings on this verse">
        <h4>On {code} {chapter}:{verse} <span class="count">{here.length}</span></h4>
        {#each here as row (row.id)}
          <ProofreadingFindingCard {row} current onOpen={() => void open(row)}
            state={states.get(row.id)} canAccept={canEdit && Boolean(row.suggested) && isVerseTextFinding(row)} {acceptBlocked}
            onAccept={() => void accept(row)} note={acceptNote?.id === row.id ? acceptNote.text : ""} />
        {:else}
          <p class="hint">{filterWords ? `No finding on this verse matches ${filterWords}.` : "Nothing was found on this verse."}</p>
        {/each}
      </section>
    {/if}

    <section aria-label={scope === "book" ? "Proofreading findings in this book" : "Proofreading findings in this chapter"}>
      {#if scope === "book"}<h4>The whole book <span class="count">{filtered.length.toLocaleString()}</span></h4>{/if}
      {#each filtered.slice(0, shownCount) as row (row.id)}
        <ProofreadingFindingCard {row} current={onVerse.has(row.id)} onOpen={() => void open(row)}
          state={states.get(row.id)} canAccept={canEdit && Boolean(row.suggested) && isVerseTextFinding(row)} {acceptBlocked}
          onAccept={() => void accept(row)} note={acceptNote?.id === row.id ? acceptNote.text : ""} />
      {:else}
        <p class="hint">
          {#if filterWords}
            No finding {scope === "book" ? "in this book" : `in chapter ${chapter}`} matches {filterWords}.
          {:else if scope === "book"}
            The reading found nothing to report in this book.
          {:else}
            Nothing was found in chapter {chapter}. The whole book has {count(rows.length)}.
          {/if}
        </p>
      {/each}
      {#if filtered.length > shownCount}
        <div class="more">
          <button type="button" class="ui-btn small" on:click={() => (shownCount += PAGE)}>
            Show {Math.min(PAGE, filtered.length - shownCount)} more
          </button>
          <span>showing {shownCount} of {filtered.length.toLocaleString()}</span>
        </div>
      {/if}
    </section>
  {/if}
</div>

<style>
  .proof-tab { display: flex; flex-direction: column; gap: 10px; }
  .state { margin: 0; color: var(--text-2); font-size: var(--fs-xs); }
  .state.danger { color: var(--danger); overflow-wrap: anywhere; }
  .state:empty { display: none; }
  .hint { margin: 0; color: var(--text-2); font-size: var(--fs-2xs); line-height: 1.5; }
  /* The count, the two filters, then Show all at the far end. Wraps in a
     narrow column: the filters drop under the count as a pair. */
  .head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; }
  .summary { color: var(--text); font-size: var(--fs-xs); font-weight: 650; white-space: nowrap; }
  .about { display: grid; place-items: center; flex: none; width: 24px; height: 24px; padding: 0; border: 0; border-radius: 7px; background: transparent; color: var(--text-3); cursor: help; }
  .about:hover, .about:focus-visible { background: var(--accent-bg); color: var(--accent); }
  .about:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .about :global(svg) { width: 17px; height: 17px; }
  .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-width: 0; }
  .ui-icon-btn.scope { margin-left: auto; width: 30px; height: 30px; min-height: 30px; }
  .ui-icon-btn.scope.on { background: var(--accent-bg); color: var(--accent); }
  section { display: flex; flex-direction: column; gap: 7px; }
  h4 { display: flex; align-items: center; gap: 7px; margin: 2px 0 0; color: var(--text); font-size: var(--fs-xs); font-weight: 700; }
  .count { display: grid; place-items: center; min-width: 20px; height: 18px; padding: 0 5px; box-sizing: border-box; border-radius: 9px; background: var(--border); color: var(--text-2); font-size: var(--fs-3xs); font-weight: 700; }
  .more { display: flex; align-items: center; gap: 10px; color: var(--text-2); font-size: var(--fs-3xs); }
</style>
