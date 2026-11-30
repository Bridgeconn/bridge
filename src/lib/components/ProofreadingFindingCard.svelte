<script lang="ts">
  /** One proofreading finding as a card, for the Review panel's narrow column
   *  (#528): the report's table has five columns and does not fit there. Its
   *  reference opens its verse. Accept, where the host offers it, opens that
   *  verse in the verse editor with the proposal in place: the card itself
   *  writes nothing, and what it says of the proposal (applied, or the verse
   *  changed) is read from the verse's text by the host, not stored. Reject
   *  sets the finding aside and Restore brings it back: the host keeps that
   *  (proofreading.decide); the finding stays a row of the report.
   *
   *  A card at rest is the issue and the fix: where, how serious, what kind,
   *  the words and the proposal, two lines of the reason, the buttons. The
   *  rest of the reason and what the reading noted beside it (the reference's
   *  words, where in the text, confidence, the decision it asks for) open on
   *  More, so a list of cards reads as a list of fixes. */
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

  /** The whole reason and the reading's notes are shown. */
  let expanded = false;

  $: place = proofreadingPlace(row);
  $: openHint = isIntroduction(row.chapter)
    ? "Go to the introduction and show these words" : `Go to ${place} and show these words in the verse`;
  $: extra = [
    row.location && row.location !== "Verse text" ? row.location : "",
    row.confidence ? `confidence ${row.confidence}` : "",
    row.decisionNeeded && row.decisionNeeded !== "No" ? `decision: ${row.decisionNeeded}` : "",
  ].filter(Boolean).join(" · ");
  $: hasMore = Boolean(row.explanation || row.referenceNote || extra);
  $: offersAccept = !rejected && canAccept && state !== "applied" && state !== "changed";
  // What Accept opens: the verse, or the heading's or the introduction line's own editor.
  $: what = isIntroduction(row.chapter) || row.location === "Introduction" ? "introduction line"
    : row.location === "Heading" ? "heading" : "verse";
  $: detailsId = `proofreading-details-${row.id}`;
</script>

<article class="card" class:current class:rejected aria-current={current ? "true" : undefined}>
  <header>
    <button type="button" class="where" use:tooltip={openHint} on:click={onOpen}>{place}</button>
    <span class="pill {severityTone(row.severity)}">{row.severity}</span>
    <span class="issue">{row.issueType}</span>
    {#if rejected}
      <span class="state set-aside" use:tooltip={"A reviewer rejected this finding. It is still in the report"}>Rejected</span>
    {:else if state === "applied"}
      <span class="state applied" use:tooltip={`The proposal's words are in the ${what} now`}><UiIcon name="check" />Applied</span>
    {:else if state === "changed"}
      <span class="state changed" use:tooltip={"The quoted words are no longer in the verse: it was edited since the reading"}>Verse changed</span>
    {/if}
  </header>
  <p class="original">{row.original}</p>
  {#if row.suggested}<p class="suggested"><span class="arrow" aria-hidden="true">→</span>{row.suggested}</p>{/if}
  <div class="details" id={detailsId}>
    {#if row.explanation}<p class="why" class:clamped={!expanded}>{row.explanation}</p>{/if}
    {#if expanded}
      {#if row.referenceNote}<p class="muted">{row.referenceNote}</p>{/if}
      {#if extra}<p class="muted">{extra}</p>{/if}
    {/if}
  </div>
  {#if offersAccept || canDecide || hasMore}
    <div class="actions">
      {#if rejected}
        {#if canDecide}
          <button type="button" class="ui-btn small" disabled={Boolean(decideBlocked)}
            use:tooltip={decideBlocked || "Put this finding back in the list"}
            on:click={onRestore}><UiIcon name="undo" />Restore</button>
        {/if}
      {:else}
        {#if offersAccept}
          <button type="button" class="ui-btn small success" disabled={Boolean(acceptBlocked)}
            use:tooltip={acceptBlocked || `Open the ${what} for editing with this proposal in place of the quoted words. Nothing is saved until you save it`}
            on:click={onAccept}><UiIcon name="check" />Accept</button>
        {/if}
        {#if canDecide}
          <button type="button" class="ui-btn small danger" disabled={Boolean(decideBlocked)}
            use:tooltip={decideBlocked || "Set this finding aside. It moves to the Rejected list and can be restored"}
            on:click={onReject}><UiIcon name="close" />Reject</button>
        {/if}
      {/if}
      {#if hasMore}
        <button type="button" class="more" aria-expanded={expanded} aria-controls={detailsId}
          use:tooltip={expanded ? "Show less" : "Show the whole reason and the reading's notes"}
          on:click={() => (expanded = !expanded)}>
          {expanded ? "Less" : "More"}<span class="chevron" class:open={expanded} aria-hidden="true"><UiIcon name="chevronDown" /></span>
        </button>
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
  /* The issue and the fix are the card: a size up from the reason under them. */
  .original, .suggested { font-size: var(--fs-xs); }
  .suggested { color: var(--pass); }
  .arrow { margin-right: 5px; color: var(--text-3); }
  .details { display: flex; flex-direction: column; gap: 3px; }
  .details:empty { display: none; }
  .why { color: var(--text-2); }
  /* Two lines of the reason at rest; More shows the rest. */
  .why.clamped { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
  .muted { color: var(--text-3); font-size: var(--fs-3xs); }
  .state { display: inline-flex; align-items: center; gap: 3px; margin-left: auto; padding: 1px 8px; border-radius: 999px; font-size: var(--fs-3xs); font-weight: 650; white-space: nowrap; cursor: default; }
  .state :global(svg) { width: 12px; height: 12px; }
  .state.applied { background: var(--pass-bg); color: var(--pass); }
  .state.changed { background: var(--surface-2); color: var(--text-2); }
  .state.set-aside { background: var(--border); color: var(--text-2); }
  /* The buttons are the app's own (.ui-btn small, index.css): green for
     Accept, red for Reject, each with the standard hover. More sits at the
     row's far end and is text, not a button to weigh against the two. */
  .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 4px; }
  .actions :global(.ui-btn svg) { width: 14px; height: 14px; }
  .actions :global(.ui-btn) { gap: 5px; font-weight: 700; }
  .more { display: inline-flex; align-items: center; gap: 2px; margin-left: auto; padding: 3px 4px 3px 8px; border: 0; border-radius: 6px; background: transparent; color: var(--text-2); font: inherit; font-size: var(--fs-3xs); font-weight: 650; cursor: pointer; }
  .more:hover, .more:focus-visible { background: var(--surface-2); color: var(--accent); }
  .card.current .more:hover, .card.current .more:focus-visible { background: var(--surface); }
  .more:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .chevron { display: inline-grid; place-items: center; transition: transform .15s; }
  .chevron.open { transform: rotate(180deg); }
  .chevron :global(svg) { width: 14px; height: 14px; }
  .note { padding: 6px 9px; border-radius: 7px; background: var(--surface-2); color: var(--text-2); font-size: var(--fs-3xs); }
  @media (prefers-reduced-motion: reduce) { .card, .chevron { transition: none; } .card:hover { transform: none; } }
</style>
