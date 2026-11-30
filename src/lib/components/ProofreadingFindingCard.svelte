<script lang="ts">
  /** One proofreading finding as a card, for the Review panel's narrow column
   *  (#528): the report's table has five columns and does not fit there. Its
   *  reference opens its verse. Accept, where the host offers it, opens that
   *  verse in the verse editor with the proposal in place: the card itself
   *  writes nothing, and what it says of the proposal (applied, or the verse
   *  changed) is read from the verse's text by the host, not stored. Reject
   *  sets the finding aside and Restore brings it back: the host keeps that
   *  (proofreading.decide); the finding stays a row of the report. */
  import UiIcon from "./UiIcon.svelte";
  import { tooltip } from "../tooltip";
  import { isIntroduction, proofreadingPlace, severityTone } from "../proofreadingPanelUi";
  import type { ProofreadingRow } from "../types/proofreading";

  export let row: ProofreadingRow;
  /** The finding is on the verse the editor has selected. */
  export let current = false;
  export let onOpen: () => void = () => {};
  /** Where the proposal stands against the verse as it reads now. */
  export let state: "open" | "applied" | "changed" | "unknown" = "unknown";
  /** Accept is offered: the host decides (a proposal, a verse's own words, an editor to open). */
  export let canAccept = false;
  /** Why Accept cannot be used just now, or "". */
  export let acceptBlocked = "";
  export let onAccept: () => void = () => {};
  /** What the last Accept or Reject did, in a sentence. */
  export let note = "";
  /** A reviewer set this finding aside: it is drawn quieter and offers Restore. */
  export let rejected = false;
  /** Reject and Restore are offered: the host decides (a place to keep the decision). */
  export let canDecide = false;
  /** Why a decision cannot be made just now, or "". */
  export let decideBlocked = "";
  export let onReject: () => void = () => {};
  export let onRestore: () => void = () => {};

  $: place = proofreadingPlace(row);
  $: openHint = isIntroduction(row.chapter)
    ? "Go to the introduction and show these words" : `Go to ${place} and show these words in the verse`;
  $: extra = [
    row.location && row.location !== "Verse text" ? row.location : "",
    row.confidence ? `confidence ${row.confidence}` : "",
    row.decisionNeeded && row.decisionNeeded !== "No" ? `decision: ${row.decisionNeeded}` : "",
  ].filter(Boolean).join(" · ");
</script>

<article class="card" class:current class:rejected aria-current={current ? "true" : undefined}>
  <header>
    <button type="button" class="where" use:tooltip={openHint} on:click={onOpen}>{place}</button>
    <span class="pill {severityTone(row.severity)}">{row.severity}</span>
    <span class="issue">{row.issueType}</span>
    {#if rejected}
      <span class="state set-aside" use:tooltip={"A reviewer rejected this finding. It is still in the report"}>Rejected</span>
    {:else if state === "applied"}
      <span class="state applied" use:tooltip={"The proposal's words are in the verse now"}><UiIcon name="check" />Applied</span>
    {:else if state === "changed"}
      <span class="state changed" use:tooltip={"The quoted words are no longer in the verse: it was edited since the reading"}>Verse changed</span>
    {/if}
  </header>
  <p class="original">{row.original}</p>
  {#if row.suggested}<p class="suggested"><span class="arrow" aria-hidden="true">→</span>{row.suggested}</p>{/if}
  {#if row.explanation}<p class="why">{row.explanation}</p>{/if}
  {#if row.referenceNote}<p class="muted">{row.referenceNote}</p>{/if}
  {#if extra}<p class="muted">{extra}</p>{/if}
  {#if rejected}
    {#if canDecide}
      <div class="actions">
        <button type="button" class="act restore" disabled={Boolean(decideBlocked)}
          use:tooltip={decideBlocked || "Put this finding back in the list"}
          on:click={onRestore}><UiIcon name="undo" />Restore</button>
      </div>
    {/if}
  {:else if (canAccept && state !== "applied" && state !== "changed") || canDecide}
    <div class="actions">
      {#if canAccept && state !== "applied" && state !== "changed"}
        <button type="button" class="act accept" disabled={Boolean(acceptBlocked)}
          use:tooltip={acceptBlocked || "Open the verse for editing with this proposal in place of the quoted words. Nothing is saved until you save the verse"}
          on:click={onAccept}><UiIcon name="check" />Accept</button>
      {/if}
      {#if canDecide}
        <button type="button" class="act reject" disabled={Boolean(decideBlocked)}
          use:tooltip={decideBlocked || "Set this finding aside. It moves to the Rejected list and can be restored"}
          on:click={onReject}><UiIcon name="close" />Reject</button>
      {/if}
    </div>
  {/if}
  {#if note}<p class="note" role="status">{note}</p>{/if}
</article>

<style>
  .card { display: flex; flex-direction: column; gap: 4px; padding: 9px 11px; border: 1px solid var(--border); border-left: 3px solid var(--border-strong); border-radius: 10px; background: var(--surface); }
  /* A hover that can be told from rest (the faint surface colour could not:
     Joel, 2026-11-30): the accent on the border and a soft lift. The card of
     the selected verse is filled with the tint, so the two stay apart. */
  .card { transition: border-color .12s, box-shadow .12s, transform .12s; }
  .card:hover { border-color: var(--accent); box-shadow: 0 3px 10px rgba(37, 99, 235, .14); transform: translateY(-1px); }
  .card.current { border-color: var(--accent); background: var(--accent-bg); }
  /* Set aside: quieter, its words struck from the reader's attention, not from the page. */
  .card.rejected { border-left-color: var(--border); background: var(--surface-2); }
  .card.rejected .original, .card.rejected .suggested, .card.rejected .why { color: var(--text-3); }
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
  .state { display: inline-flex; align-items: center; gap: 3px; margin-left: auto; padding: 1px 8px; border-radius: 999px; font-size: var(--fs-3xs); font-weight: 650; white-space: nowrap; cursor: default; }
  .state :global(svg) { width: 12px; height: 12px; }
  .state.applied { background: var(--pass-bg); color: var(--pass); }
  .state.changed { background: var(--surface-2); color: var(--text-2); }
  .state.set-aside { background: var(--border); color: var(--text-2); }
  .actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
  /* The card's actions: pills, as wide as their words, wrapping under each
     other in a narrow column. Tinted at rest, filled under the pointer. */
  .act { display: inline-flex; align-items: center; gap: 5px; height: 28px; padding: 0 12px 0 9px; border: 1px solid transparent; border-radius: 999px; font: inherit; font-size: var(--fs-3xs); font-weight: 700; cursor: pointer; transition: background .12s, color .12s, border-color .12s; }
  .act :global(svg) { width: 14px; height: 14px; }
  .act:disabled { opacity: .5; cursor: not-allowed; }
  .accept { background: var(--success-bg); color: var(--success); }
  .accept:hover:not(:disabled) { background: var(--success); color: #fff; }
  .accept:focus-visible { outline: 2px solid var(--success); outline-offset: 2px; }
  .reject { background: var(--surface-2); color: var(--text-2); border-color: var(--border); }
  .reject:hover:not(:disabled) { background: var(--danger-bg); color: var(--danger); border-color: transparent; }
  .reject:focus-visible { outline: 2px solid var(--danger); outline-offset: 2px; }
  .restore { background: var(--accent-bg); color: var(--accent); }
  .restore:hover:not(:disabled) { background: var(--accent); color: #fff; }
  .restore:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .note { padding: 6px 9px; border-radius: 7px; background: var(--surface-2); color: var(--text-2); font-size: var(--fs-3xs); }
  @media (prefers-reduced-motion: reduce) { .card, .act { transition: none; } .card:hover { transform: none; } }
</style>
