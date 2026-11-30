<script lang="ts">
  /** One proofreading finding as a card, for the Review panel's narrow column
   *  (#528): the report's table has five columns and does not fit there.
   *  Reading only: the reference is a button that opens its verse, and that
   *  is the only thing a card does. */
  import { tooltip } from "../tooltip";
  import { isIntroduction, proofreadingPlace, severityTone } from "../proofreadingPanelUi";
  import type { ProofreadingRow } from "../types/proofreading";

  export let row: ProofreadingRow;
  /** The finding is on the verse the editor has selected. */
  export let current = false;
  export let onOpen: () => void = () => {};

  $: place = proofreadingPlace(row);
  $: openHint = isIntroduction(row.chapter)
    ? "Go to the introduction and show these words" : `Go to ${place} and show these words in the verse`;
  $: extra = [
    row.location && row.location !== "Verse text" ? row.location : "",
    row.confidence ? `confidence ${row.confidence}` : "",
    row.decisionNeeded && row.decisionNeeded !== "No" ? `decision: ${row.decisionNeeded}` : "",
  ].filter(Boolean).join(" · ");
</script>

<article class="card" class:current aria-current={current ? "true" : undefined}>
  <header>
    <button type="button" class="where" use:tooltip={openHint} on:click={onOpen}>{place}</button>
    <span class="pill {severityTone(row.severity)}">{row.severity}</span>
    <span class="issue">{row.issueType}</span>
  </header>
  <p class="original">{row.original}</p>
  {#if row.suggested}<p class="suggested"><span class="arrow" aria-hidden="true">→</span>{row.suggested}</p>{/if}
  {#if row.explanation}<p class="why">{row.explanation}</p>{/if}
  {#if row.referenceNote}<p class="muted">{row.referenceNote}</p>{/if}
  {#if extra}<p class="muted">{extra}</p>{/if}
</article>

<style>
  .card { display: flex; flex-direction: column; gap: 4px; padding: 9px 11px; border: 1px solid var(--border); border-left: 3px solid var(--border-strong); border-radius: 10px; background: var(--surface); }
  .card { transition: background .12s, border-color .12s; }
  .card:hover { background: var(--surface-2); border-color: var(--border-strong); }
  .card.current, .card.current:hover { border-color: var(--accent); background: var(--accent-bg); }
  header { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 7px; }
  .where { padding: 1px 6px; margin-left: -6px; border: 0; border-radius: 6px; background: transparent; color: var(--accent); font: inherit; font-size: var(--fs-2xs); font-weight: 700; cursor: pointer; white-space: nowrap; }
  .where:hover { background: var(--accent-bg); }
  .card.current .where:hover { background: var(--surface); }
  .where:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .pill { display: inline-block; padding: 1px 7px; border-radius: 999px; background: var(--border); color: var(--text-2); font-size: var(--fs-3xs); font-weight: 600; white-space: nowrap; }
  .pill.danger { background: var(--danger-bg); color: var(--danger); }
  .pill.warning { background: var(--warning-bg); color: var(--warning); }
  .issue { min-width: 0; color: var(--text-2); font-size: var(--fs-3xs); font-weight: 600; overflow-wrap: anywhere; }
  p { margin: 0; font-size: var(--fs-2xs); line-height: 1.5; color: var(--text); overflow-wrap: anywhere; }
  .suggested { color: var(--pass); }
  .arrow { margin-right: 5px; color: var(--text-3); }
  .why { color: var(--text-2); }
  .muted { color: var(--text-3); font-size: var(--fs-3xs); }
  @media (prefers-reduced-motion: reduce) { .card { transition: none; } }
</style>
