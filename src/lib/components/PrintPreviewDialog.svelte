<script lang="ts">
  /** Print preview (#533): the open book as printed pages, set by the engine
   *  (#532) from its saved text. The reviewer chooses the layout and the font,
   *  looks, and may save a PDF. Nothing here writes to the project: the pages
   *  live in a derived folder, the PDF goes where the reviewer says, and a font
   *  that is added is kept for this computer.
   *
   *  A preview is a job. Starting one replaces the one in hand, so an option
   *  changed twice quickly costs one compile, not two. Pages arrive as SVG a
   *  page at a time, only for the pages in or near view. */
  import { onMount } from "svelte";
  import { bridge } from "../api/bridgeClient";
  import UiIcon from "./UiIcon.svelte";
  import { tooltip } from "../tooltip";
  import {
    PRINT_PREVIEW_NEVER_SHOWN, PRINT_PREVIEW_SWITCHES, loadPrintPreviewOptions, noticeLine, pageWindow,
    previewNotices, releaseSvgUrl, savePrintPreviewOptions, svgUrl,
  } from "../printPreview";
  import type { PrintPreviewFonts, PrintPreviewOptions, PrintPreviewSnapshot } from "../types/printPreview";

  export let bookId = "";
  export let bookName = "";
  /** What the remembered options are kept under: the project, not the book. */
  export let projectKey = "";
  export let onClose: () => void;

  const POLL_MS = 400;
  const FONTS_POLL_MS = 1000;
  /** A change of option waits this long for another before the pages are set again. */
  const SETTLE_MS = 350;
  const PAGE_GAP = 14;
  /** Pages kept as images; the rest are fetched again when scrolled back to. */
  const KEEP_PAGES = 16;
  const ACTIVE = new Set(["queued", "running"]);

  let options: PrintPreviewOptions = loadPrintPreviewOptions(projectKey);
  let snapshot: PrintPreviewSnapshot | null = null;
  let fonts: PrintPreviewFonts | null = null;
  let error = "";
  let notice = "";
  let saving = false;
  let fontBusy = false;

  let ticket = 0;            // the preview the dialog is following
  let pollTimer: ReturnType<typeof setTimeout> | null = null;
  let settleTimer: ReturnType<typeof setTimeout> | null = null;
  let fontsTimer: ReturnType<typeof setTimeout> | null = null;
  let closed = false;

  let viewport: HTMLDivElement | null = null;
  let scrollTop = 0;
  let viewportHeight = 600;
  let viewportWidth = 700;
  let images: Record<number, string> = {};
  let fetching = false;

  let openedFrom: Element | null = null;
  onMount(() => {
    openedFrom = document.activeElement;
    void render();
    void loadFonts();
    const resize = typeof ResizeObserver !== "undefined" && viewport
      ? new ResizeObserver(() => measure())
      : null;
    if (resize && viewport) resize.observe(viewport);
    measure();
    return () => {
      closed = true;
      resize?.disconnect();
      for (const timer of [pollTimer, settleTimer, fontsTimer]) if (timer) clearTimeout(timer);
      const running = snapshot && ACTIVE.has(snapshot.state) ? snapshot.jobId : "";
      if (running) void bridge.printPreviewCancel(running).catch(() => {});
      dropImages();
      if (openedFrom instanceof HTMLElement && openedFrom.isConnected) openedFrom.focus();
    };
  });

  function message(e: unknown): string {
    return e instanceof Error ? e.message : String(e);
  }

  function measure(): void {
    if (!viewport) return;
    viewportHeight = viewport.clientHeight || viewportHeight;
    viewportWidth = viewport.clientWidth || viewportWidth;
  }

  function dropImages(): void {
    for (const url of Object.values(images)) releaseSvgUrl(url);
    images = {};
  }

  // -- the preview ------------------------------------------------------

  async function render(): Promise<void> {
    const mine = ++ticket;
    if (pollTimer) clearTimeout(pollTimer);
    error = "";
    notice = "";
    dropImages();
    try {
      const started = await bridge.printPreviewStart(options);
      if (mine !== ticket || closed) return;
      accept(started);
      follow(mine);
    } catch (e) {
      if (mine === ticket) { snapshot = null; error = message(e); }
    }
  }

  function accept(next: PrintPreviewSnapshot): void {
    snapshot = next;
    // The engine turns off what the language cannot have; show what was used.
    options = { ...options, ...next.options, font: options.font };
    if (viewport && next.state === "succeeded") { viewport.scrollTop = 0; scrollTop = 0; }
  }

  function follow(mine: number): void {
    if (!snapshot || !ACTIVE.has(snapshot.state)) return;
    pollTimer = setTimeout(async () => {
      if (mine !== ticket || closed || !snapshot) return;
      try {
        const next = await bridge.printPreviewStatus(snapshot.jobId);
        if (mine !== ticket || closed) return;
        accept(next);
        follow(mine);
      } catch (e) {
        if (mine === ticket) error = message(e);
      }
    }, POLL_MS);
  }

  function change(patch: Partial<PrintPreviewOptions>): void {
    options = { ...options, ...patch };
    savePrintPreviewOptions(projectKey, options);
    if (settleTimer) clearTimeout(settleTimer);
    settleTimer = setTimeout(() => { settleTimer = null; void render(); }, SETTLE_MS);
  }

  // -- pages ------------------------------------------------------------

  $: ready = snapshot?.state === "succeeded" && (snapshot?.pages ?? 0) > 0;
  $: ratio = snapshot?.pageWidth && snapshot?.pageHeight ? snapshot.pageHeight / snapshot.pageWidth : 1.414;
  $: pageWidth = Math.max(240, Math.min(820, viewportWidth - 28));
  $: pageHeight = Math.round(pageWidth * ratio);
  $: shown = ready && snapshot
    ? pageWindow(snapshot.pages, pageHeight, PAGE_GAP, scrollTop, viewportHeight)
    : { pages: [], topPad: 0, bottomPad: 0 };
  $: currentPage = ready ? Math.min(snapshot?.pages ?? 1, Math.floor((scrollTop + viewportHeight / 3) / (pageHeight + PAGE_GAP)) + 1) : 0;
  $: if (ready && shown.pages.length) void fetchPages(snapshot?.jobId ?? "", shown.pages);

  /** Fetch the pages in view that are not held yet, one at a time: the engine
   *  answers one request at a time, and the list may have moved on meanwhile. */
  async function fetchPages(jobId: string, wanted: number[]): Promise<void> {
    if (fetching || !jobId) return;
    fetching = true;
    try {
      for (const page of wanted) {
        if (closed || snapshot?.jobId !== jobId) return;
        if (images[page]) continue;
        const loaded = await bridge.printPreviewPage(jobId, page);
        if (closed || snapshot?.jobId !== jobId) return;
        const next = { ...images, [page]: svgUrl(loaded.svg) };
        // Keep what is in view; let go of the pages furthest from it.
        const held = Object.keys(next).map(Number);
        if (held.length > KEEP_PAGES) {
          const centre = wanted[Math.floor(wanted.length / 2)] ?? page;
          for (const far of held.sort((a, b) => Math.abs(b - centre) - Math.abs(a - centre)).slice(0, held.length - KEEP_PAGES)) {
            if (wanted.includes(far)) continue;
            releaseSvgUrl(next[far]);
            delete next[far];
          }
        }
        images = next;
      }
    } catch (e) {
      error = message(e);
    } finally {
      fetching = false;
      // The window may have moved while a page was being read.
      if (!closed && ready && shown.pages.some((page) => !images[page]) && snapshot?.jobId === jobId && !error) {
        void fetchPages(jobId, shown.pages);
      }
    }
  }

  function onScroll(event: Event): void {
    scrollTop = (event.currentTarget as HTMLDivElement).scrollTop;
  }

  async function savePdf(): Promise<void> {
    if (!snapshot || !ready || saving) return;
    saving = true;
    error = "";
    notice = "";
    try {
      const path = await bridge.pickSavePath(`${(snapshot.bookId || bookId || "book").toUpperCase()}.pdf`);
      if (!path) return;
      const saved = await bridge.printPreviewSavePdf(snapshot.jobId, path);
      notice = `Saved ${saved.pages.toLocaleString()} page${saved.pages === 1 ? "" : "s"} to ${saved.path}`;
    } catch (e) {
      error = message(e);
    } finally {
      saving = false;
    }
  }

  // -- fonts ------------------------------------------------------------

  async function loadFonts(): Promise<void> {
    if (fontsTimer) { clearTimeout(fontsTimer); fontsTimer = null; }
    try {
      const listed = await bridge.printPreviewFonts();
      if (closed) return;
      fonts = listed;
      if (listed.loading) fontsTimer = setTimeout(() => void loadFonts(), FONTS_POLL_MS);
    } catch (e) {
      if (!closed) fonts = { loading: false, error: message(e), automatic: { family: "", language: "" }, bundled: [], added: [], system: [] };
    }
  }

  $: addedFamilies = Array.from(new Set((fonts?.added ?? []).map((font) => font.family).filter(Boolean)));
  $: knownFonts = new Set([...(fonts?.bundled ?? []), ...addedFamilies, ...(fonts?.system ?? [])]);

  async function addFont(): Promise<void> {
    if (fontBusy) return;
    fontBusy = true;
    error = "";
    notice = "";
    try {
      const path = await bridge.pickFontFile();
      if (!path) return;
      const added = await bridge.printPreviewAddFont(path);
      notice = added.message;
      await loadFonts();
      if (added.families.length) change({ font: added.families[0] });
    } catch (e) {
      error = message(e);
    } finally {
      fontBusy = false;
    }
  }

  async function removeFont(file: string, family: string): Promise<void> {
    if (fontBusy) return;
    fontBusy = true;
    error = "";
    notice = "";
    try {
      await bridge.printPreviewRemoveFont(file);
      notice = `Removed ${file}.`;
      await loadFonts();
      if (family && options.font === family) change({ font: "" });
    } catch (e) {
      error = message(e);
    } finally {
      fontBusy = false;
    }
  }

  function onWindowKeydown(event: KeyboardEvent): void {
    if (event.key === "Escape" && !event.defaultPrevented) { event.preventDefault(); onClose(); }
  }

  function madeAt(value: string | null | undefined): string {
    if (!value) return "";
    const when = new Date(value);
    return Number.isNaN(when.getTime()) ? "" : when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  $: busy = Boolean(snapshot && ACTIVE.has(snapshot.state));
  $: notices = previewNotices(snapshot);
  $: title = bookName || snapshot?.bookName || (bookId || snapshot?.bookId || "").toUpperCase();
</script>

<svelte:window on:keydown={onWindowKeydown} />

<div class="overlay">
  <div class="dialog" role="dialog" aria-modal="true" aria-labelledby="print-preview-title">
    <header class="top">
      <div class="heading">
        <h2 id="print-preview-title">Print preview{title ? ` · ${title}` : ""}</h2>
        <p class="note">
          The saved text of this book{snapshot?.createdAt ? `, as it stood at ${madeAt(snapshot.createdAt)}` : ""}.
          Nothing is written to the project.
        </p>
      </div>
      <div class="top-actions">
        <button type="button" class="ui-btn quiet" use:tooltip={"Set the pages again from the text as it is now"}
          on:click={() => render()}><UiIcon name="resetLayout" />Refresh</button>
        <button type="button" class="ui-btn quiet" disabled={!ready || saving || busy}
          use:tooltip={"Save these pages as a PDF file"} on:click={savePdf}><UiIcon name="export" />Save as PDF</button>
        <button type="button" class="ui-icon-btn" aria-label="Close" on:click={onClose}><UiIcon name="close" /></button>
      </div>
    </header>

    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#if notice}<p class="notice" role="status">{notice}</p>{/if}

    <div class="body">
      <aside class="options" aria-label="Print preview options">
        <fieldset>
          <legend>Columns</legend>
          <div class="choice">
            <button type="button" class="ui-btn small" class:on={options.columns === 1} aria-pressed={options.columns === 1}
              on:click={() => change({ columns: 1 })}>Single</button>
            <button type="button" class="ui-btn small" class:on={options.columns === 2} aria-pressed={options.columns === 2}
              on:click={() => change({ columns: 2 })}>Double</button>
          </div>
        </fieldset>

        <fieldset>
          <legend>Page size</legend>
          <div class="choice">
            <button type="button" class="ui-btn small" class:on={options.paper === "a4"} aria-pressed={options.paper === "a4"}
              on:click={() => change({ paper: "a4" })}>A4</button>
            <button type="button" class="ui-btn small" class:on={options.paper === "letter"} aria-pressed={options.paper === "letter"}
              on:click={() => change({ paper: "letter" })}>Letter</button>
          </div>
        </fieldset>

        <fieldset>
          <legend><label for="print-preview-font">Font</label></legend>
          <select id="print-preview-font" class="font" value={options.font}
            on:change={(event) => change({ font: event.currentTarget.value })}>
            <option value="">Automatic{fonts?.automatic.family ? ` (${fonts.automatic.family})` : ""}</option>
            {#if options.font && !knownFonts.has(options.font)}<option value={options.font}>{options.font}</option>{/if}
            {#if fonts?.bundled.length}
              <optgroup label="Bundled with Bridge">
                {#each fonts.bundled as family (family)}<option value={family}>{family}</option>{/each}
              </optgroup>
            {/if}
            {#if addedFamilies.length}
              <optgroup label="Added by you">
                {#each addedFamilies as family (family)}<option value={family}>{family}</option>{/each}
              </optgroup>
            {/if}
            {#if fonts?.system.length}
              <optgroup label="On this computer">
                {#each fonts.system as family (family)}<option value={family}>{family}</option>{/each}
              </optgroup>
            {/if}
          </select>
          {#if fonts?.loading}<p class="hint" role="status">Listing the fonts on this computer…</p>{/if}
          {#if fonts?.error}<p class="hint warn">{fonts.error}</p>{/if}
          <button type="button" class="ui-btn small add-font" disabled={fontBusy}
            use:tooltip={"Add a .ttf or .otf font file. It is kept on this computer for every project."}
            on:click={addFont}><UiIcon name="plus" />Add font</button>
          {#if fonts?.added.length}
            <ul class="added" aria-label="Fonts you added">
              {#each fonts.added as font (font.file)}
                <li>
                  <span class="added-name" title={font.file}>{font.family || font.file}</span>
                  <button type="button" class="ui-icon-btn small danger" disabled={fontBusy}
                    aria-label={`Remove ${font.family || font.file}`} use:tooltip={`Remove ${font.file} from this computer's fonts`}
                    on:click={() => removeFont(font.file, font.family)}><UiIcon name="delete" /></button>
                </li>
              {/each}
            </ul>
          {/if}
          <p class="hint">A chosen font is embedded in the saved PDF. Add only fonts you have the right to use.
            Characters a font does not have are set in the automatic one.</p>
        </fieldset>

        <fieldset>
          <legend>Show</legend>
          {#each PRINT_PREVIEW_SWITCHES as item (item.key)}
            {@const reason = snapshot?.unavailable?.[item.key] ?? ""}
            <label class="switch" class:off={Boolean(reason)} use:tooltip={reason || item.hint}>
              <input type="checkbox" checked={Boolean(options[item.key]) && !reason} disabled={Boolean(reason)}
                on:change={(event) => change({ [item.key]: event.currentTarget.checked })} />
              <span>{item.label}</span>
            </label>
            {#if reason}<p class="hint reason">{reason}</p>{/if}
          {/each}
        </fieldset>

        <section class="left-out" aria-label="Not shown in this preview">
          <h3>Not shown in this preview</h3>
          {#if notices.length}
            <ul>
              {#each notices as item (item.code + (item.detail ?? ""))}
                <li title={item.detail || undefined}>{noticeLine(item)}</li>
              {/each}
            </ul>
          {:else if ready}
            <p class="hint">Everything this book's text holds was drawn.</p>
          {/if}
          <p class="hint">{PRINT_PREVIEW_NEVER_SHOWN}</p>
        </section>
      </aside>

      <section class="pages" aria-label="Pages">
        <div class="pages-bar">
          {#if busy}
            <span role="status">{snapshot?.stage || "Setting the pages"}…</span>
          {:else if ready && snapshot}
            <span>Page {currentPage} of {snapshot.pages.toLocaleString()}</span>
            <span class="muted">{snapshot.chapters} chapter{snapshot.chapters === 1 ? "" : "s"} · {snapshot.fonts[0] ?? ""}</span>
          {:else if snapshot?.state === "failed"}
            <span class="failed">The pages could not be set.</span>
          {:else if snapshot?.state === "cancelled"}
            <span class="muted">Cancelled.</span>
          {/if}
        </div>
        <!-- Focusable so the pages can be scrolled from the keyboard. -->
        <!-- svelte-ignore a11y-no-noninteractive-tabindex -->
        <div class="viewport" bind:this={viewport} on:scroll={onScroll} tabindex="0" role="group" aria-label="Preview pages">
          {#if ready}
            <div class="sheet-list" style={`padding-top:${shown.topPad}px;padding-bottom:${shown.bottomPad}px`}>
              {#each shown.pages as page (page)}
                <div class="sheet" style={`width:${pageWidth}px;height:${pageHeight}px;margin-bottom:${PAGE_GAP}px`}>
                  {#if images[page]}
                    <img src={images[page]} alt={`Page ${page}`} width={pageWidth} height={pageHeight} draggable="false" />
                  {:else}
                    <span class="loading-page">Page {page}</span>
                  {/if}
                </div>
              {/each}
            </div>
          {:else if busy}
            <p class="empty">Setting the pages of {title || "this book"}…</p>
          {:else if snapshot?.state === "failed"}
            <p class="empty failed">{snapshot.error || "The pages could not be set."}</p>
          {:else if !error}
            <p class="empty">No pages yet.</p>
          {/if}
        </div>
      </section>
    </div>
  </div>
</div>

<style>
  .overlay { position: fixed; inset: 0; background: rgba(15, 20, 26, 0.45); display: flex; align-items: center; justify-content: center; z-index: var(--z-dialog); }
  .dialog { width: min(1180px, calc(100% - 32px)); height: min(820px, calc(100% - 32px)); display: flex; flex-direction: column; gap: 10px; padding: 18px 22px; border-radius: 14px; background: var(--surface); box-shadow: 0 16px 40px rgba(25, 35, 55, .25); }
  .top { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-shrink: 0; }
  .heading { min-width: 0; }
  h2 { margin: 0; font-size: var(--fs-lg); color: var(--text); overflow-wrap: anywhere; }
  .note, .muted { margin: 2px 0 0; color: var(--text-2); font-size: var(--fs-3xs); line-height: 1.45; }
  .top-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
  .ui-btn.quiet { color: var(--accent); }
  .ui-btn.quiet:hover:not(:disabled) { border-color: transparent; }
  .error { margin: 0; color: var(--danger); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .notice { margin: 0; color: var(--pass); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .body { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(220px, 268px) minmax(0, 1fr); gap: 14px; }
  .options { min-height: 0; overflow: auto; display: flex; flex-direction: column; gap: 10px; padding-right: 10px; border-right: 1px solid var(--border); }
  fieldset { margin: 0; padding: 0; border: 0; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
  legend { padding: 0; margin-bottom: 4px; font-size: var(--fs-3xs); font-weight: 650; color: var(--text-2); text-transform: uppercase; letter-spacing: .04em; }
  .choice { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .choice .ui-btn.on { background: var(--accent-bg); border-color: var(--accent); color: var(--accent); }
  .font { width: 100%; min-height: 32px; padding: 4px 8px; border: 1px solid var(--border-strong); border-radius: 8px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-2xs); }
  .add-font { align-self: flex-start; }
  .added { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
  .added li { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: var(--fs-2xs); color: var(--text); }
  .added-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .switch { display: flex; align-items: center; gap: 8px; font-size: var(--fs-2xs); color: var(--text); cursor: pointer; }
  .switch.off { color: var(--text-3); cursor: not-allowed; }
  .switch input { width: 15px; height: 15px; margin: 0; accent-color: var(--accent); }
  .hint { margin: 0; color: var(--text-2); font-size: var(--fs-3xs); line-height: 1.45; }
  .hint.warn { color: var(--warning); }
  .hint.reason { margin: -2px 0 2px 23px; }
  .left-out { display: flex; flex-direction: column; gap: 6px; padding-top: 8px; border-top: 1px solid var(--border); }
  .left-out h3 { margin: 0; font-size: var(--fs-3xs); font-weight: 650; color: var(--text-2); text-transform: uppercase; letter-spacing: .04em; }
  .left-out ul { margin: 0; padding-left: 16px; display: flex; flex-direction: column; gap: 4px; font-size: var(--fs-3xs); color: var(--text); line-height: 1.45; }
  .pages { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; }
  .pages-bar { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; min-height: 18px; font-size: var(--fs-2xs); color: var(--text); flex-shrink: 0; }
  .failed { color: var(--danger); }
  .viewport { flex: 1; min-height: 0; overflow: auto; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--border); padding: 14px; }
  .viewport:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .sheet-list { display: flex; flex-direction: column; align-items: center; }
  /* A printed page is black on white whatever the app's theme. */
  .sheet { flex-shrink: 0; display: grid; place-items: center; background: #fff; box-shadow: 0 1px 6px rgba(25, 35, 55, .22); }
  .sheet img { display: block; width: 100%; height: 100%; user-select: none; }
  .loading-page { color: #8a8f98; font-size: var(--fs-2xs); }
  .empty { margin: 24px 0; text-align: center; color: var(--text-2); font-size: var(--fs-xs); overflow-wrap: anywhere; }
  @media (max-width: 900px) { .body { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(120px, 38%) minmax(0, 1fr); } .options { border-right: 0; border-bottom: 1px solid var(--border); padding-bottom: 8px; } }
</style>
