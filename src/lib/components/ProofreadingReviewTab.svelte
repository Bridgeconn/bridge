<script lang="ts">
  /** The Review panel's Proofreading tab (#528): the open book's proofreading
   *  report beside the text. The findings on the selected verse come first,
   *  then the whole book's, each with a reference that opens its verse.
   *
   *  Reading only. A proofreading finding is a row in a report: this tab
   *  shows the rows, as the dashboard does. It gives them no status, applies
   *  none, and turns none into a check finding; the other tabs' findings and
   *  their decisions are a different thing and are not mixed with these.
   *
   *  It asks the engine itself (proofreading.report for the book's recorded
   *  run, proofreading.rows for its findings) and only once the tab is on
   *  screen, so opening a book costs nothing more, and it works in a Review
   *  panel moved to its own window, where the main window's stores are not. */
  import { bridge } from "../api/bridgeClient";
  import UiIcon from "./UiIcon.svelte";
  import ProofreadingFindingCard from "./ProofreadingFindingCard.svelte";
  import { tooltip } from "../tooltip";
  import { proofreadingRecord, proofreadingRunDetails } from "../proofreading";
  import { isIntroduction, proofreadingTarget, sameVerse } from "../proofreadingPanelUi";
  import type { ProofreadingReportBook, ProofreadingRow } from "../types/proofreading";

  export let bookId = "";
  /** The editor's chapter and selected verse: their findings are listed first. */
  export let chapter = "";
  export let verse = "";
  /** The tab is the one on screen. Nothing is read before it first is. */
  export let active = false;
  /** Bound by the panel for the tab's count: the findings on the selected
   *  verse, 0 until the tab has been opened and the report read. */
  export let verseCount = 0;
  export let onNavigate: (book: string, chapter: string, verse: string) => void = () => {};

  const SEVERITIES = ["High", "Medium", "Low"] as const;
  const PAGE = 50;

  let book: ProofreadingReportBook | null = null;
  let rows: ProofreadingRow[] = [];
  let note = "";
  let loaded = false;
  let loading = false;
  let error = "";
  let ticket = 0;
  let severity = "";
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
      note = report.note ?? "";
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

  $: code = bookId.toUpperCase();
  $: filtered = severity ? rows.filter((row) => row.severity === severity) : rows;
  $: here = verse ? filtered.filter((row) => !isIntroduction(row.chapter) && row.chapter === chapter && sameVerse(row.verse, verse)) : [];
  $: hereIds = new Set(here.map((row) => row.id));
  $: verseCount = loaded && verse
    ? rows.filter((row) => !isIntroduction(row.chapter) && row.chapter === chapter && sameVerse(row.verse, verse)).length : 0;
  // A new filter starts the long list from its first page.
  $: if (severity !== undefined) shownCount = PAGE;

  function open(row: ProofreadingRow): void {
    const target = proofreadingTarget(row);
    onNavigate(row.book || bookId, target.chapter, target.verse);
  }
</script>

<div class="proof-tab">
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
      <span class="summary">{(book.findings ?? 0).toLocaleString()} {book.findings === 1 ? "finding" : "findings"} in {code}</span>
      <button type="button" class="about" aria-label="About this reading" use:tooltip={proofreadingRunDetails(book)}><UiIcon name="info" /></button>
      <select bind:value={severity} aria-label="Severity">
        <option value="">Every severity</option>
        {#each SEVERITIES as name}<option value={name}>{name}</option>{/each}
      </select>
    </div>

    <section aria-label="Proofreading findings on this verse">
      <h4>On {code} {chapter}:{verse} <span class="count">{here.length}</span></h4>
      {#each here as row (row.id)}
        <ProofreadingFindingCard {row} current onOpen={() => open(row)} />
      {:else}
        <p class="hint">{severity ? `No ${severity} finding on this verse.` : "Nothing was found on this verse."}</p>
      {/each}
    </section>

    <section aria-label="Proofreading findings in this book">
      <h4>The whole book <span class="count">{filtered.length.toLocaleString()}</span></h4>
      {#each filtered.slice(0, shownCount) as row (row.id)}
        <ProofreadingFindingCard {row} current={hereIds.has(row.id)} onOpen={() => open(row)} />
      {:else}
        <p class="hint">{severity ? `No ${severity} finding in this book.` : "The reading found nothing to report in this book."}</p>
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
    {#if note}<p class="foot">{note}</p>{/if}
  {/if}
</div>

<style>
  .proof-tab { display: flex; flex-direction: column; gap: 10px; }
  .state { margin: 0; color: var(--text-2); font-size: var(--fs-xs); }
  .state.danger { color: var(--danger); overflow-wrap: anywhere; }
  .state:empty { display: none; }
  .hint { margin: 0; color: var(--text-2); font-size: var(--fs-2xs); line-height: 1.5; }
  .head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; }
  .summary { color: var(--text); font-size: var(--fs-xs); font-weight: 650; }
  .about { display: grid; place-items: center; flex: none; width: 24px; height: 24px; padding: 0; border: 0; border-radius: 7px; background: transparent; color: var(--text-3); cursor: help; }
  .about:hover, .about:focus-visible { background: var(--accent-bg); color: var(--accent); }
  .about:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .about :global(svg) { width: 17px; height: 17px; }
  select { height: 30px; margin-left: auto; padding: 0 8px; border: 1px solid var(--border-strong); border-radius: 8px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-2xs); }
  section { display: flex; flex-direction: column; gap: 7px; }
  h4 { display: flex; align-items: center; gap: 7px; margin: 2px 0 0; color: var(--text); font-size: var(--fs-xs); font-weight: 700; }
  .count { display: grid; place-items: center; min-width: 20px; height: 18px; padding: 0 5px; box-sizing: border-box; border-radius: 9px; background: var(--border); color: var(--text-2); font-size: var(--fs-3xs); font-weight: 700; }
  .more { display: flex; align-items: center; gap: 10px; color: var(--text-2); font-size: var(--fs-3xs); }
  .foot { margin: 0; color: var(--text-3); font-size: var(--fs-3xs); line-height: 1.45; }
</style>
