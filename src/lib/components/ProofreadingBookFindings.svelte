<script lang="ts">
  /** One book's proofreading findings (#505, shared since #528): the filters
   *  and the table, under a head that names the book. Two hosts: the report
   *  dialog, beside its list of books, and the dashboard's report card for a
   *  single book, which has the name and the buttons in its own head and
   *  asks for none here. What the run recorded for the book (when, against
   *  what, what was not kept) is behind the info icon, not a paragraph. Pure
   *  display: the host fetches the rows and does the export and the opening
   *  of a file. Reading only, as the report is. With `onNavigate` a row is
   *  a way to its verse in the editor: a click anywhere on it, or its
   *  reference, which is the button a keyboard reaches. */
  import UiIcon from "./UiIcon.svelte";
  import FilterSelect from "./FilterSelect.svelte";
  import { tooltip } from "../tooltip";
  import { proofreadingRunDetails } from "../proofreading";
  import { proofreadingPlace as place, severityTone as tone } from "../proofreadingPanelUi";
  import type { ProofreadingReportBook, ProofreadingRow, ProofreadingRows } from "../types/proofreading";

  export let book: ProofreadingReportBook;
  export let rows: ProofreadingRows | null = null;
  export let loading = false;
  export let exporting = false;
  /** False where the host names the book and carries the buttons in its own head. */
  export let head = true;
  export let onExport: () => void = () => {};
  export let onOpen: (path: string | undefined) => void = () => {};
  /** Open a finding's verse in the editor; without it the rows are only read. */
  export let onNavigate: ((row: ProofreadingRow) => void) | null = null;

  const SEVERITIES = ["High", "Medium", "Low"] as const;

  let severity = "";
  let issueType = "";
  let search = "";

  // Another book starts with no filter: one book's issue types are not the next one's.
  let shownFor = "";
  $: if (book.bookId !== shownFor) { shownFor = book.bookId; severity = ""; issueType = ""; search = ""; }

  // #528: the findings a reviewer rejected (in the Review panel's tab). They
  // stay rows of the report: quieter, and named as rejected.
  $: rejected = new Set(rows?.rejected ?? []);
  $: issueTypes = Array.from(new Set((rows?.rows ?? []).map((row) => row.issueType))).sort();
  $: severityOptions = SEVERITIES.map((name) => ({
    value: name as string, tone: tone(name), count: (rows?.rows ?? []).filter((row) => row.severity === name).length,
  }));
  $: issueOptions = issueTypes.map((name) => ({ value: name, count: (rows?.rows ?? []).filter((row) => row.issueType === name).length }));
  $: needle = search.trim().toLowerCase();
  $: shown = (rows?.rows ?? []).filter((row) =>
    (!severity || row.severity === severity)
    && (!issueType || row.issueType === issueType)
    && (!needle || [row.original, row.suggested, row.explanation, row.referenceNote, `${row.chapter}:${row.verse}`]
      .some((text) => text.toLowerCase().includes(needle))));

  function openRow(event: MouseEvent, row: ProofreadingRow): void {
    if (!onNavigate) return;
    // A drag that selected some of the row's words (to copy a proposal) ends
    // in a click on the row too: that is not a wish to leave the report.
    const onButton = event.target instanceof Element && event.target.closest("button") !== null;
    if (!onButton && window.getSelection()?.toString()) return;
    onNavigate(row);
  }
</script>

<div class="findings" data-filter-bounds>
  {#if head}
    <div class="book-head">
      <div class="book-name">
        <h3>{book.bookName || book.bookId.toUpperCase()}</h3>
        <button type="button" class="about" aria-label="About this reading" use:tooltip={proofreadingRunDetails(book)}><UiIcon name="info" /></button>
      </div>
      <div class="book-actions">
        {#if rows?.files.workbook}
          <button type="button" class="ui-btn small" on:click={() => onOpen(rows?.files.workbook)}>Open workbook</button>
        {/if}
        <button type="button" class="ui-btn small" disabled={exporting} on:click={onExport}>Export this book</button>
      </div>
    </div>
  {/if}
  <div class="filters">
    <FilterSelect label="Severity" all="Every severity" bind:value={severity} options={severityOptions} />
    <FilterSelect label="Issue type" all="Every issue type" bind:value={issueType} options={issueOptions} />
    <input type="search" bind:value={search} placeholder="Find in the findings" aria-label="Find in the findings" />
    <span class="muted shown">{shown.length.toLocaleString()} of {(rows?.rows.length ?? 0).toLocaleString()}</span>
  </div>
  {#if loading}
    <p class="empty">Loading the findings…</p>
  {:else if !shown.length}
    <p class="empty">{rows?.rows.length ? "No finding matches these filters." : "The run found nothing to report in this book."}</p>
  {:else}
    <div class="table-wrap">
      <table>
        <thead><tr><th>Where</th><th>Severity</th><th>Issue</th><th>Text and proposal</th><th>Why</th></tr></thead>
        <tbody>
          {#each shown as row (row.id)}
            <!-- The reference is the row's button: its click, and Enter on it,
                 arrive here too, so the row needs no key handler of its own. -->
            <!-- svelte-ignore a11y-click-events-have-key-events a11y-no-noninteractive-element-interactions -->
            <tr class:link={Boolean(onNavigate)} class:rejected={rejected.has(row.id)} on:click={(event) => openRow(event, row)}>
              <td class="where">{#if onNavigate}<button type="button" class="open" use:tooltip={`Open ${place(row)} in the editor`}>{place(row)}</button>{:else}{place(row)}{/if}{#if row.location && row.location !== "Verse text"}<span class="muted block">{row.location}</span>{/if}</td>
              <td><span class="pill {tone(row.severity)}">{row.severity}</span><span class="muted block">{row.confidence}</span>{#if rejected.has(row.id)}<span class="pill set-aside">Rejected</span>{/if}</td>
              <td>{row.issueType}{#if row.decisionNeeded && row.decisionNeeded !== "No"}<span class="muted block">decision: {row.decisionNeeded}</span>{/if}</td>
              <td class="text">
                <span class="original">{row.original}</span>
                {#if row.suggested}<span class="suggested"><span class="arrow" aria-hidden="true">→</span>{row.suggested}</span>{/if}
              </td>
              <td class="why">{row.explanation}{#if row.referenceNote}<span class="muted block">{row.referenceNote}</span>{/if}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>

<style>
  /* Fills the host's column: the head and the filters keep their height and
     the table scrolls under them. A host with no fixed height (the stacked
     dashboard below 900px) lets the table take its own. */
  .findings { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 10px; }
  h3 { margin: 0; font-size: var(--fs-md); color: var(--text); }
  .muted { margin: 2px 0 0; color: var(--text-2); font-size: var(--fs-3xs); line-height: 1.45; }
  .block { display: block; margin-top: 2px; }
  .empty { margin: 24px 0; text-align: center; color: var(--text-2); font-size: var(--fs-xs); }
  .pill { display: inline-block; padding: 1px 7px; border-radius: 999px; background: var(--border); color: var(--text-2); font-size: var(--fs-3xs); font-weight: 600; white-space: nowrap; }
  .pill.danger { background: var(--danger-bg); color: var(--danger); }
  .pill.warning { background: var(--warning-bg); color: var(--warning); }
  .book-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-shrink: 0; }
  .book-name { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .about { display: grid; place-items: center; flex: none; width: 24px; height: 24px; padding: 0; border: 0; border-radius: 7px; background: transparent; color: var(--text-3); cursor: help; }
  .about:hover, .about:focus-visible { background: var(--accent-bg); color: var(--accent); }
  .about:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .about :global(svg) { width: 17px; height: 17px; }
  .book-actions { display: flex; gap: 6px; flex-shrink: 0; }
  .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; flex-shrink: 0; }
  input[type="search"] { flex: 1 1 180px; min-width: 0; height: 30px; padding: 0 10px; box-sizing: border-box; border: 1px solid var(--border-strong); border-radius: 8px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-2xs); }
  input[type="search"]:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-bg); }
  .shown { margin: 0 0 0 auto; white-space: nowrap; }
  .table-wrap { flex: 1; min-height: 0; overflow: auto; border: 1px solid var(--border); border-radius: 10px; }
  table { width: 100%; border-collapse: collapse; font-size: var(--fs-2xs); }
  th { position: sticky; top: 0; z-index: 1; padding: 8px 10px; background: var(--surface-2); border-bottom: 1px solid var(--border); color: var(--text-2); font-size: var(--fs-3xs); font-weight: 650; text-align: left; white-space: nowrap; }
  td { padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; color: var(--text); line-height: 1.45; }
  tr:last-child td { border-bottom: 0; }
  .where { white-space: nowrap; font-weight: 650; }
  /* A light hover on every row, so the eye keeps its line across the five
     columns: the accent's tint and a bar at the row's start. (The first try,
     the faint surface colour, could not be told from the white: Joel,
     2026-11-30.) A row that opens its verse has the pointer too. */
  tbody tr td { transition: background .12s, box-shadow .12s; }
  tbody tr:hover td { background: var(--accent-bg); }
  tbody tr:hover td:first-child { box-shadow: inset 3px 0 0 var(--accent); }
  tr.link { cursor: pointer; }
  tr.rejected td { color: var(--text-3); }
  tr.rejected .suggested { color: var(--text-3); }
  .pill.set-aside { display: block; width: max-content; margin-top: 4px; }
  .open { padding: 1px 6px; margin-left: -6px; border: 0; border-radius: 6px; background: transparent; color: var(--accent); font: inherit; font-weight: 700; cursor: pointer; }
  .open:hover { background: var(--accent-bg); }
  .open:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .text { min-width: 180px; max-width: 320px; overflow-wrap: anywhere; }
  .original { display: block; }
  .suggested { display: block; margin-top: 3px; color: var(--pass); }
  .arrow { margin-right: 5px; color: var(--text-3); }
  .why { min-width: 220px; overflow-wrap: anywhere; }
  @media (prefers-reduced-motion: reduce) { tbody tr td { transition: none; } }
</style>
