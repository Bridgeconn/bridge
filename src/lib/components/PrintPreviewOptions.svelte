<script lang="ts">
  /** The options of a print preview (#533): layout, font, what to show.
   *  It only reports what the reviewer chose; the dialog sets the pages
   *  again. Explanations are in the hints, not on the panel. */
  import UiIcon from "./UiIcon.svelte";
  import PrintFontPicker from "./PrintFontPicker.svelte";
  import { tooltip } from "../tooltip";
  import {
    PRINT_FONT_SIZE, PRINT_PREVIEW_NEVER_SHOWN, PRINT_PREVIEW_SWITCHES, noticeLine, stepFontSize,
  } from "../printPreview";
  import type { PrintPreviewFonts, PrintPreviewNotice, PrintPreviewOptions } from "../types/printPreview";

  export let options: PrintPreviewOptions;
  /** option name -> why this project cannot have it. */
  export let unavailable: Partial<Record<keyof PrintPreviewOptions, string>> = {};
  export let fonts: PrintPreviewFonts | null = null;
  export let fontBusy = false;
  export let notices: PrintPreviewNotice[] = [];
  /** True once pages exist, so "nothing was left out" can be said. */
  export let ready = false;
  export let onChange: (patch: Partial<PrintPreviewOptions>) => void;
  export let onAddFont: () => void;
  export let onRemoveFont: (file: string, family: string) => void;

  const FONT_HINT = "A chosen font is embedded in the saved PDF: add only fonts you have the right to use. Characters a font does not have are set in the automatic one.";

  $: sizeLabel = `${options.fontSize.toLocaleString()} pt`;
</script>

<div class="options">
  <section>
    <h3>Layout</h3>
    <div class="row">
      <span class="label" id="pp-columns">Columns</span>
      <div class="segmented" role="group" aria-labelledby="pp-columns">
        <button type="button" class:on={options.columns === 1} aria-pressed={options.columns === 1}
          on:click={() => onChange({ columns: 1 })}>Single</button>
        <button type="button" class:on={options.columns === 2} aria-pressed={options.columns === 2}
          on:click={() => onChange({ columns: 2 })}>Double</button>
      </div>
    </div>
    <div class="row">
      <span class="label" id="pp-paper">Page size</span>
      <div class="segmented" role="group" aria-labelledby="pp-paper">
        <button type="button" class:on={options.paper === "a4"} aria-pressed={options.paper === "a4"}
          on:click={() => onChange({ paper: "a4" })}>A4</button>
        <button type="button" class:on={options.paper === "letter"} aria-pressed={options.paper === "letter"}
          on:click={() => onChange({ paper: "letter" })}>Letter</button>
      </div>
    </div>
  </section>

  <section>
    <h3><label for="print-preview-font">Font</label>
      <span class="info" use:tooltip={FONT_HINT} aria-label={FONT_HINT} role="img"><UiIcon name="info" /></span></h3>
    <div class="font-row">
      <PrintFontPicker value={options.font} {fonts} busy={fontBusy}
        onChange={(family) => onChange({ font: family })} onRemove={onRemoveFont} />
      <button type="button" class="ui-icon-btn small add-font" disabled={fontBusy} aria-label="Add font"
        use:tooltip={"Add a .ttf or .otf font file, kept on this computer for every project"}
        on:click={onAddFont}><UiIcon name="plus" /></button>
    </div>
    {#if fonts?.loading}<p class="quiet" role="status">Listing the fonts on this computer…</p>{/if}
    {#if fonts?.error}<p class="quiet warn">{fonts.error}</p>{/if}
    <div class="row">
      <span class="label" id="pp-font-size">Size</span>
      <div class="stepper" role="group" aria-labelledby="pp-font-size">
        <button type="button" aria-label="Smaller text" disabled={options.fontSize <= PRINT_FONT_SIZE.min}
          use:tooltip={"Smaller text"} on:click={() => onChange({ fontSize: stepFontSize(options.fontSize, -1) })}>−</button>
        <button type="button" class="size" aria-label={`Text size ${sizeLabel}`} disabled={options.fontSize === PRINT_FONT_SIZE.standard}
          use:tooltip={options.fontSize === PRINT_FONT_SIZE.standard ? "The size of the body text, in points" : `Back to ${PRINT_FONT_SIZE.standard} pt`}
          on:click={() => onChange({ fontSize: PRINT_FONT_SIZE.standard })}>{sizeLabel}</button>
        <button type="button" aria-label="Larger text" disabled={options.fontSize >= PRINT_FONT_SIZE.max}
          use:tooltip={"Larger text"} on:click={() => onChange({ fontSize: stepFontSize(options.fontSize, 1) })}>+</button>
      </div>
    </div>
  </section>

  <section>
    <h3>Show</h3>
    {#each PRINT_PREVIEW_SWITCHES as item (item.key)}
      {@const reason = unavailable?.[item.key] ?? ""}
      <label class="switch" class:off={Boolean(reason)} title={reason || undefined} use:tooltip={reason || item.hint}>
        <span>{item.label}</span>
        <input type="checkbox" role="switch" checked={Boolean(options[item.key]) && !reason} disabled={Boolean(reason)}
          on:change={(event) => onChange({ [item.key]: event.currentTarget.checked })} />
      </label>
      {#if item.key === "hyphenation" && options.hyphenation && !reason && !unavailable?.hyphenMark}
        <div class="row sub">
          <span class="label" id="pp-hyphen-mark">At a break</span>
          <div class="segmented" role="group" aria-labelledby="pp-hyphen-mark">
            <button type="button" class:on={options.hyphenMark === "hyphen"} aria-pressed={options.hyphenMark === "hyphen"}
              on:click={() => onChange({ hyphenMark: "hyphen" })}>Hyphen</button>
            <button type="button" class:on={options.hyphenMark === "none"} aria-pressed={options.hyphenMark === "none"}
              on:click={() => onChange({ hyphenMark: "none" })}>Nothing</button>
          </div>
        </div>
      {/if}
    {/each}
  </section>

  <section class="left-out" aria-label="Not shown in this preview">
    <details>
      <summary>Not shown{notices.length ? ` (${notices.length})` : ""}</summary>
      {#if notices.length}
        <ul>
          {#each notices as item (item.code + (item.detail ?? ""))}
            <li title={item.detail || undefined}>{noticeLine(item)}</li>
          {/each}
        </ul>
      {:else if ready}
        <p class="quiet">Everything this book's text holds was drawn.</p>
      {/if}
      <p class="quiet">{PRINT_PREVIEW_NEVER_SHOWN}</p>
    </details>
  </section>
</div>

<style>
  .options { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  section { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
  h3 { margin: 0; display: flex; align-items: center; gap: 6px; font-size: var(--fs-3xs); font-weight: 650; color: var(--text-2); text-transform: uppercase; letter-spacing: .05em; }
  h3 label { cursor: inherit; }
  .info { display: inline-flex; color: var(--text-3); cursor: help; }
  .info :global(svg) { width: 13px; height: 13px; }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .label { font-size: var(--fs-2xs); color: var(--text); }
  .row.sub { padding-left: 12px; }
  .row.sub .label { color: var(--text-2); }
  /* One control with two halves, the chosen half filled. */
  .segmented { display: inline-flex; padding: 2px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--border); }
  .segmented button { min-width: 58px; padding: 4px 10px; border: 0; border-radius: 6px; background: transparent; color: var(--text-2); font: inherit; font-size: var(--fs-3xs); font-weight: 600; cursor: pointer; transition: background .15s, color .15s; }
  .segmented button:hover { color: var(--text); }
  .segmented button.on { background: var(--surface); color: var(--accent); box-shadow: 0 1px 2px rgba(25, 35, 55, .16); }
  .segmented button:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .font-row { display: flex; align-items: center; gap: 6px; }
  .add-font { flex: none; border: 1px solid var(--border-strong); }
  /* Smaller, the size, larger: one control, like the two-way ones above. */
  .stepper { display: inline-flex; align-items: center; padding: 2px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--border); }
  .stepper button { display: grid; place-items: center; width: 26px; height: 24px; padding: 0; border: 0; border-radius: 6px; background: transparent; color: var(--text-2); font: inherit; font-size: var(--fs-sm); line-height: 1; cursor: pointer; transition: background .15s, color .15s; }
  .stepper button:hover:not(:disabled) { background: var(--surface); color: var(--accent); box-shadow: 0 1px 2px rgba(25, 35, 55, .16); }
  .stepper button:disabled { opacity: .4; cursor: not-allowed; }
  .stepper button:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .stepper button.size { width: auto; min-width: 52px; padding: 0 4px; color: var(--text); font-size: var(--fs-3xs); font-weight: 600; font-variant-numeric: tabular-nums; }
  .stepper button.size:disabled { opacity: 1; cursor: default; }
  /* A row with its name on the left and a switch on the right. */
  .switch { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: var(--fs-2xs); color: var(--text); cursor: pointer; }
  .switch.off { color: var(--text-3); cursor: not-allowed; }
  .switch input { appearance: none; -webkit-appearance: none; position: relative; flex-shrink: 0; width: 30px; height: 17px; margin: 0; border-radius: 999px; background: var(--border-strong); cursor: inherit; transition: background .15s; }
  .switch input::after { content: ""; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0, 0, 0, .25); transition: transform .15s; }
  .switch input:checked { background: var(--accent); }
  .switch input:checked::after { transform: translateX(13px); }
  .switch input:disabled { opacity: .5; }
  .switch input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .quiet { margin: 0; color: var(--text-2); font-size: var(--fs-3xs); line-height: 1.45; }
  .quiet.warn { color: var(--warning); }
  .left-out { padding-top: 10px; border-top: 1px solid var(--border); }
  summary { font-size: var(--fs-3xs); font-weight: 650; color: var(--text-2); text-transform: uppercase; letter-spacing: .05em; cursor: pointer; }
  details[open] summary { margin-bottom: 6px; }
  details ul { margin: 0 0 6px; padding-left: 16px; display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-3xs); color: var(--text); line-height: 1.45; }
  @media (prefers-reduced-motion: reduce) { .segmented button, .stepper button, .switch input, .switch input::after { transition: none; } }
</style>
