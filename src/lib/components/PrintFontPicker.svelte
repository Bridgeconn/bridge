<script lang="ts">
  /** The print preview's font choice (#533): a button that shows the chosen
   *  font, opening a list with a search box that filters as you type. The
   *  list has the automatic font first, then three groups: bundled with
   *  Bridge, added by you, on this computer. A font the reviewer added has
   *  its Remove in its own row. Arrow keys move, Enter chooses, Escape
   *  closes. The list is drawn `fixed`, since the options panel scrolls and
   *  would clip it. Shaped like BookPicker.svelte. */
  import { onDestroy, tick } from "svelte";
  import UiIcon from "./UiIcon.svelte";
  import { tooltip } from "../tooltip";
  import type { PrintPreviewFonts } from "../types/printPreview";

  /** The chosen family; "" is the automatic font of the project's language. */
  export let value = "";
  export let fonts: PrintPreviewFonts | null = null;
  /** A font is being added or removed. */
  export let busy = false;
  /** The id the panel's "Font" label points at. */
  export let id = "print-preview-font";
  export let onChange: (family: string) => void;
  export let onRemove: (file: string, family: string) => void;

  interface Row {
    /** What is chosen: a family, or "" for automatic. null: listed, but it cannot be chosen. */
    family: string | null;
    label: string;
    group: string;
    /** The file of a font the reviewer added: this row can be removed. */
    file?: string;
  }

  const GROUPS = ["", "Bundled with Bridge", "Added by you", "On this computer"];

  let open = false;
  let query = "";
  let active = 0;
  let root: HTMLElement;
  let trigger: HTMLButtonElement;
  let search: HTMLInputElement;
  let list: HTMLElement;
  let place = "";

  const fold = (text: string): string => text.normalize("NFKC").toLocaleLowerCase();

  $: automatic = `Automatic${fonts?.automatic.family ? ` (${fonts.automatic.family})` : ""}`;
  $: addedFamilies = new Set((fonts?.added ?? []).map((font) => font.family).filter(Boolean));
  $: known = new Set([...(fonts?.bundled ?? []), ...addedFamilies, ...(fonts?.system ?? [])]);
  $: rows = [
    { family: "", label: automatic, group: "" },
    // A remembered font this computer does not list (yet): still shown as the choice.
    ...(value && !known.has(value) ? [{ family: value, label: value, group: "" }] : []),
    ...(fonts?.bundled ?? []).map((family) => ({ family, label: family, group: GROUPS[1] })),
    // One row a file: until the fonts are listed a file's family is not known, and it can only be removed.
    ...(fonts?.added ?? []).map((font) => ({ family: font.family || null, label: font.family || font.file, group: GROUPS[2], file: font.file })),
    ...(fonts?.system ?? []).map((family) => ({ family, label: family, group: GROUPS[3] })),
  ] as Row[];
  $: needle = fold(query.trim());
  $: matches = needle ? rows.filter((row) => fold(row.label).includes(needle) || fold(row.file ?? "").includes(needle)) : rows;
  $: if (active >= matches.length) active = Math.max(0, matches.length - 1);
  $: shown = value === "" ? automatic : value;

  async function show(): Promise<void> {
    const rect = (root ?? trigger).getBoundingClientRect();
    const width = Math.max(240, rect.width);
    const below = window.innerHeight - rect.bottom - 12;
    const left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8));
    // Under the button, or above it when there is more room there.
    place = below >= 220 || below >= rect.top
      ? `left:${left}px;top:${rect.bottom + 4}px;width:${width}px;max-height:${Math.max(160, below)}px`
      : `left:${left}px;bottom:${window.innerHeight - rect.top + 4}px;width:${width}px;max-height:${Math.max(160, rect.top - 12)}px`;
    query = "";
    active = Math.max(0, rows.findIndex((row) => row.family === value));
    open = true;
    await tick();
    search?.focus();
    void reveal();
  }

  function close(refocus: boolean): void {
    if (!open) return;
    open = false;
    if (refocus) trigger?.focus();
  }

  function choose(row: Row | undefined): void {
    if (!row || row.family === null) return;
    close(true);
    if (row.family !== value) onChange(row.family);
  }

  async function reveal(): Promise<void> {
    await tick();
    list?.querySelector<HTMLElement>(".option.active")?.scrollIntoView?.({ block: "nearest" });
  }

  function step(by: number): void {
    if (!matches.length) return;
    active = (active + by + matches.length) % matches.length;
    void reveal();
  }

  function onSearchKey(event: KeyboardEvent): void {
    if (event.key === "ArrowDown") { event.preventDefault(); step(1); }
    else if (event.key === "ArrowUp") { event.preventDefault(); step(-1); }
    else if (event.key === "Home") { event.preventDefault(); active = 0; void reveal(); }
    else if (event.key === "End") { event.preventDefault(); active = Math.max(0, matches.length - 1); void reveal(); }
    else if (event.key === "Enter") { event.preventDefault(); choose(matches[active]); }
    else if (event.key === "Tab") close(false);
  }

  function onDocumentPointer(event: Event): void {
    if (open && root && !root.contains(event.target as Node)) close(false);
  }
  function onKey(event: KeyboardEvent): void {
    // The dialog under this closes on Escape too: this one is the list's.
    if (open && event.key === "Escape") { event.preventDefault(); event.stopPropagation(); close(true); }
  }
  // The list is placed once, by the button's place on screen: when the panel
  // behind it scrolls or the window changes size it would be left behind.
  function onScroll(event: Event): void {
    if (open && !(event.target instanceof Node && list?.contains(event.target))) close(false);
  }
  const onResize = () => close(false);
  document.addEventListener("pointerdown", onDocumentPointer, true);
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("scroll", onScroll, true);
  window.addEventListener("resize", onResize);
  onDestroy(() => {
    document.removeEventListener("pointerdown", onDocumentPointer, true);
    document.removeEventListener("keydown", onKey, true);
    document.removeEventListener("scroll", onScroll, true);
    window.removeEventListener("resize", onResize);
  });
</script>

<span class="font-picker" bind:this={root}>
  <button type="button" class="trigger" class:open {id} bind:this={trigger}
    aria-haspopup="listbox" aria-expanded={open} title={shown}
    on:click={() => (open ? close(false) : void show())}
    on:keydown={(event) => { if (event.key === "ArrowDown" && !open) { event.preventDefault(); void show(); } }}>
    <span class="name">{shown}</span><UiIcon name="chevronDown" />
  </button>
  {#if open}
    <div class="panel" style={place}>
      <div class="search-row">
        <span class="search-icon" aria-hidden="true"><UiIcon name="search" /></span>
        <input class="search" bind:this={search} bind:value={query} type="text" role="combobox" aria-label="Search fonts"
          aria-expanded="true" aria-controls="print-font-list" aria-autocomplete="list"
          aria-activedescendant={matches.length ? `print-font-option-${active}` : undefined}
          placeholder="Search fonts" autocomplete="off" spellcheck="false"
          on:input={() => (active = 0)} on:keydown={onSearchKey} />
      </div>
      <div class="options" id="print-font-list" role="listbox" aria-label="Fonts" bind:this={list}>
        {#each matches as row, index (`${row.group}\n${row.file ?? row.label}`)}
          {#if row.group && (index === 0 || matches[index - 1].group !== row.group)}
            <p class="group" role="presentation">{row.group}</p>
          {/if}
          <!-- svelte-ignore a11y-click-events-have-key-events -->
          <div class="option" id={`print-font-option-${index}`} role="option" tabindex="-1"
            class:active={index === active} class:current={row.family === value} class:unlisted={row.family === null}
            aria-selected={row.family === value} aria-disabled={row.family === null || undefined}
            on:mousemove={() => (active = index)} on:click={() => choose(row)}>
            <span class="tick" aria-hidden="true">{#if row.family === value}<UiIcon name="check" />{/if}</span>
            <span class="label" title={row.file || row.label}>{row.label}</span>
            {#if row.file}
              <button type="button" class="remove" disabled={busy} aria-label={`Remove ${row.label}`}
                use:tooltip={`Remove ${row.file} from this computer's fonts`}
                on:click|stopPropagation={() => row.file && onRemove(row.file, row.family ?? "")}><UiIcon name="delete" /></button>
            {/if}
          </div>
        {:else}
          <p class="none">No font matches “{query.trim()}”.</p>
        {/each}
        {#if fonts?.loading}<p class="none" role="status">Listing the fonts on this computer…</p>{/if}
      </div>
    </div>
  {/if}
</span>

<style>
  .font-picker { display: flex; flex: 1; min-width: 0; }
  .trigger { display: flex; align-items: center; gap: 6px; flex: 1; min-width: 0; height: 30px; box-sizing: border-box; padding: 0 6px 0 10px;
    border: 1px solid var(--border-strong); border-radius: 8px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-2xs);
    text-align: left; cursor: pointer; transition: border-color .15s, box-shadow .15s; }
  .trigger:hover, .trigger.open { border-color: var(--accent); }
  .trigger.open { box-shadow: 0 0 0 3px var(--accent-bg); }
  .trigger:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .trigger .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .trigger :global(svg) { width: 15px; height: 15px; flex: none; color: var(--text-2); transition: transform .15s; }
  .trigger.open :global(svg) { transform: rotate(180deg); color: var(--accent); }
  .panel { position: fixed; z-index: var(--z-dropdown); box-sizing: border-box; display: flex; flex-direction: column; gap: 6px; padding: 8px;
    border: 1px solid var(--border-strong); border-radius: 10px; background: var(--surface); box-shadow: 0 12px 32px rgba(0, 0, 0, .16); }
  .search-row { position: relative; flex: none; display: flex; }
  .search-icon { position: absolute; left: 9px; top: 50%; transform: translateY(-50%); display: grid; color: var(--text-3); pointer-events: none; }
  .search-icon :global(svg) { width: 14px; height: 14px; }
  .search { flex: 1; min-width: 0; height: 30px; box-sizing: border-box; padding: 0 10px 0 30px; border: 1px solid var(--border); border-radius: 8px;
    background: var(--surface-2); color: var(--text); font: inherit; font-size: var(--fs-2xs); }
  .search:focus-visible { outline: none; border-color: var(--accent); background: var(--surface); box-shadow: 0 0 0 3px var(--accent-bg); }
  .options { min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 1px; }
  .group { margin: 6px 0 2px; padding: 0 8px; color: var(--text-2); font-size: var(--fs-3xs); font-weight: 650; text-transform: uppercase; letter-spacing: .05em; }
  .option { display: flex; align-items: center; gap: 6px; min-height: 28px; box-sizing: border-box; padding: 3px 4px 3px 8px; border-radius: 6px; color: var(--text); font-size: var(--fs-2xs); cursor: pointer; }
  .option.active { background: var(--accent-bg); color: var(--accent); }
  .option.current { font-weight: 700; }
  .option.unlisted { color: var(--text-2); cursor: default; }
  .tick { display: grid; place-items: center; width: 14px; flex: none; color: var(--accent); }
  .tick :global(svg) { width: 14px; height: 14px; }
  .label { min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .remove { display: grid; place-items: center; flex: none; width: 22px; height: 22px; padding: 0; border: 0; border-radius: 6px; background: transparent; color: var(--text-2); cursor: pointer; }
  .remove:hover:not(:disabled) { background: var(--danger-bg); color: var(--danger); }
  .remove:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .remove:disabled { opacity: .5; cursor: not-allowed; }
  .remove :global(svg) { width: 13px; height: 13px; }
  .none { margin: 0; padding: 8px; color: var(--text-2); font-size: var(--fs-2xs); }
  @media (prefers-reduced-motion: reduce) { .trigger, .trigger :global(svg) { transition: none; } }
</style>
