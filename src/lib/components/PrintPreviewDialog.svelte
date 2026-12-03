<script lang="ts">
  /** Print preview (#533): the open book as printed pages, set by the engine
   *  (#532) from its saved text. The reviewer chooses the layout and the font,
   *  looks, and may save a PDF. Nothing here writes to the project: the pages
   *  live in a derived folder, the PDF goes where the reviewer says, and a
   *  font that is added is kept for this computer.
   *
   *  A preview is a job. Starting one replaces the one in hand, so an option
   *  changed twice quickly costs one compile, not two.
   *
   *  The same preview fills a window of its own (`windowed`,
   *  PrintPreviewWindow.svelte): no overlay, no Close of its own, and Escape
   *  does nothing, because the window's bar closes it. */
  import { onMount } from "svelte";
  import { bridge } from "../api/bridgeClient";
  import UiIcon from "./UiIcon.svelte";
  import PrintPreviewOptions from "./PrintPreviewOptions.svelte";
  import PrintPreviewPages from "./PrintPreviewPages.svelte";
  import { tooltip } from "../tooltip";
  import { loadPrintPreviewOptions, loadPrintPreviewPanel, previewNotices, savePrintPreviewOptions, savePrintPreviewPanel } from "../printPreview";
  import type { PrintPreviewFonts, PrintPreviewOptions as Options, PrintPreviewSnapshot } from "../types/printPreview";

  export let bookId = "";
  export let bookName = "";
  /** What the remembered options are kept under: the project, not the book. */
  export let projectKey = "";
  export let onClose: () => void;
  /** Move the preview to a window of its own. Absent where there is no such
   *  window (the browser-only dev server) and in that window itself. */
  export let onOpenWindow: (() => void) | null = null;
  /** Why that window could not be shown, when it could not. */
  export let openWindowError = "";
  /** True in the preview's own window: it fills the window. */
  export let windowed = false;

  const POLL_MS = 400;
  const FONTS_POLL_MS = 1000;
  /** A change of option waits this long for another before the pages are set again. */
  const SETTLE_MS = 350;
  const ACTIVE = new Set(["queued", "running"]);
  /** How many answers in a row may fail before a preview is no longer followed. */
  const MAX_FAILED_POLLS = 5;

  let options: Options = loadPrintPreviewOptions(projectKey);
  let panelOpen = loadPrintPreviewPanel();
  let snapshot: PrintPreviewSnapshot | null = null;
  let fonts: PrintPreviewFonts | null = null;
  let error = "";
  let notice = "";
  let saving = false;
  let fontBusy = false;
  let currentPage = 0;

  let ticket = 0;            // the preview the dialog is following
  let failedPolls = 0;
  /** An option was changed, or a preview asked for, and its first answer has
   *  not come: the pages on screen are not what the options say. */
  let pending = false;
  let pollTimer: ReturnType<typeof setTimeout> | null = null;
  let settleTimer: ReturnType<typeof setTimeout> | null = null;
  let fontsTimer: ReturnType<typeof setTimeout> | null = null;
  let closed = false;

  let openedFrom: Element | null = null;
  onMount(() => {
    openedFrom = windowed ? null : document.activeElement;
    void render();
    void loadFonts();
    return () => {
      closed = true;
      for (const timer of [pollTimer, settleTimer, fontsTimer]) if (timer) clearTimeout(timer);
      const running = snapshot && ACTIVE.has(snapshot.state) ? snapshot.jobId : "";
      if (running) void bridge.printPreviewCancel(running).catch(() => {});
      if (openedFrom instanceof HTMLElement && openedFrom.isConnected) openedFrom.focus();
    };
  });

  function message(e: unknown): string {
    return e instanceof Error ? e.message : String(e);
  }

  // -- the preview ------------------------------------------------------

  async function render(): Promise<void> {
    const mine = ++ticket;
    if (pollTimer) clearTimeout(pollTimer);
    error = "";
    notice = "";
    failedPolls = 0;
    pending = true;
    try {
      const started = await bridge.printPreviewStart(options);
      if (mine !== ticket || closed) return;
      pending = false;
      accept(started);
      follow(mine);
    } catch (e) {
      if (mine === ticket) { pending = false; snapshot = null; error = message(e); }
    }
  }

  function accept(next: PrintPreviewSnapshot): void {
    // The engine turns off what the language cannot have and says so in
    // `unavailable`; the panel greys those from that. `options` stays the
    // reviewer's own choices and nothing else: taking the engine's values
    // back in made a switch it had turned off the remembered choice at the
    // next change, and let an answer about an older preview undo a switch
    // the reviewer had just moved.
    snapshot = next;
  }

  function follow(mine: number): void {
    if (!snapshot || !ACTIVE.has(snapshot.state)) return;
    pollTimer = setTimeout(async () => {
      if (mine !== ticket || closed || !snapshot) return;
      try {
        const next = await bridge.printPreviewStatus(snapshot.jobId);
        if (mine !== ticket || closed) return;
        failedPolls = 0;
        accept(next);
        follow(mine);
      } catch (e) {
        if (mine !== ticket || closed) return;
        // One answer lost is not the preview lost: it is asked about again,
        // and given up on (with the reason shown) only after several in a row.
        failedPolls += 1;
        if (failedPolls < MAX_FAILED_POLLS) follow(mine);
        else error = message(e);
      }
    }, POLL_MS);
  }

  function change(patch: Partial<Options>): void {
    options = { ...options, ...patch };
    savePrintPreviewOptions(projectKey, options);
    pending = true;
    if (settleTimer) clearTimeout(settleTimer);
    settleTimer = setTimeout(() => { settleTimer = null; void render(); }, SETTLE_MS);
  }

  function togglePanel(): void {
    panelOpen = !panelOpen;
    savePrintPreviewPanel(panelOpen);
  }

  async function savePdf(): Promise<void> {
    if (!snapshot || !ready || saving || pending) return;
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
    if (windowed) return;
    if (event.key === "Escape" && !event.defaultPrevented) { event.preventDefault(); onClose(); }
  }

  function madeAt(value: string | null | undefined): string {
    if (!value) return "";
    const when = new Date(value);
    return Number.isNaN(when.getTime()) ? "" : when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  $: busy = Boolean(snapshot && ACTIVE.has(snapshot.state));
  $: ready = snapshot?.state === "succeeded" && (snapshot?.pages ?? 0) > 0;
  $: notices = previewNotices(snapshot);
  $: title = bookName || snapshot?.bookName || (bookId || snapshot?.bookId || "").toUpperCase();
</script>

<svelte:window on:keydown={onWindowKeydown} />

<div class="overlay" class:windowed>
  <div class="dialog" role={windowed ? "region" : "dialog"} aria-modal={windowed ? undefined : "true"} aria-labelledby="print-preview-title">
    <header class="top">
      <button type="button" class="ui-icon-btn" aria-label={panelOpen ? "Hide options" : "Show options"} aria-pressed={panelOpen}
        use:tooltip={panelOpen ? "Hide the options" : "Show the options"} on:click={togglePanel}><UiIcon name="sidebar" /></button>
      <div class="heading">
        <h2 id="print-preview-title">Print preview{title ? ` · ${title}` : ""}</h2>
        <p class="note">Saved text{snapshot?.createdAt ? ` at ${madeAt(snapshot.createdAt)}` : ""}. Nothing is written to the project.</p>
      </div>
      <div class="top-actions">
        <button type="button" class="ui-btn quiet" use:tooltip={"Set the pages again from the text as it is now"}
          on:click={() => render()}><UiIcon name="resetLayout" />Refresh</button>
        <button type="button" class="ui-btn quiet" disabled={!ready || saving || busy || pending}
          use:tooltip={"Save these pages as a PDF file"} on:click={savePdf}><UiIcon name="export" />Save as PDF</button>
        {#if onOpenWindow && !windowed}
          <button type="button" class="ui-icon-btn" aria-label="Move to separate window"
            use:tooltip={"Move the preview to a separate window: make it larger, or put it on another monitor"}
            on:click={onOpenWindow}><UiIcon name="detach" /></button>
        {/if}
        {#if !windowed}<button type="button" class="ui-icon-btn" aria-label="Close" on:click={onClose}><UiIcon name="close" /></button>{/if}
      </div>
    </header>

    {#if error || openWindowError}<p class="error" role="alert">{error || openWindowError}</p>{/if}
    {#if notice}<p class="notice" role="status">{notice}</p>{/if}

    <div class="body" class:wide={!panelOpen}>
      {#if panelOpen}
        <aside class="panel" aria-label="Print preview options">
          <PrintPreviewOptions {options} unavailable={snapshot?.unavailable ?? {}} {fonts} {fontBusy} {notices} {ready}
            onChange={change} onAddFont={addFont} onRemoveFont={removeFont} />
        </aside>
      {/if}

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
        <PrintPreviewPages jobId={ready && snapshot ? snapshot.jobId : ""} pages={snapshot?.pages ?? 0}
          pageWidthPt={snapshot?.pageWidth ?? null} pageHeightPt={snapshot?.pageHeight ?? null}
          bind:currentPage onError={(text) => (error = text)}>
          {#if busy}
            <p class="empty">Setting the pages of {title || "this book"}…</p>
          {:else if snapshot?.state === "failed"}
            <p class="empty failed">{snapshot.error || "The pages could not be set."}</p>
          {:else if !error}
            <p class="empty">No pages yet.</p>
          {/if}
        </PrintPreviewPages>
      </section>
    </div>
  </div>
</div>

<style>
  .overlay { position: fixed; inset: 0; background: rgba(15, 20, 26, 0.45); display: flex; align-items: center; justify-content: center; z-index: var(--z-dialog); }
  .dialog { width: min(1180px, calc(100% - 32px)); height: min(820px, calc(100% - 32px)); display: flex; flex-direction: column; gap: 10px; padding: 16px 20px; border-radius: 14px; background: var(--surface); box-shadow: 0 16px 40px rgba(25, 35, 55, .25); }
  /* In its own window: the whole window, under the window's bar. */
  .overlay.windowed { position: static; flex: 1; min-height: 0; background: none; display: flex; align-items: stretch; }
  .overlay.windowed .dialog { width: 100%; height: auto; flex: 1; min-height: 0; border-radius: 0; box-shadow: none; padding: 12px 16px; }
  .top { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
  .heading { flex: 1; min-width: 0; }
  h2 { margin: 0; font-size: var(--fs-lg); color: var(--text); overflow-wrap: anywhere; }
  .note, .muted { margin: 2px 0 0; color: var(--text-2); font-size: var(--fs-3xs); line-height: 1.45; }
  .top-actions { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
  .ui-btn.quiet { color: var(--accent); }
  .ui-btn.quiet:hover:not(:disabled) { border-color: transparent; }
  .error { margin: 0; color: var(--danger); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .notice { margin: 0; color: var(--pass); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .body { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(210px, 250px) minmax(0, 1fr); gap: 16px; }
  .body.wide { grid-template-columns: minmax(0, 1fr); }
  .panel { min-height: 0; overflow: auto; padding-right: 14px; border-right: 1px solid var(--border); }
  .pages { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; }
  .pages-bar { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; min-height: 18px; font-size: var(--fs-2xs); color: var(--text); flex-shrink: 0; }
  .failed { color: var(--danger); }
  .empty { margin: 24px 0; text-align: center; color: var(--text-2); font-size: var(--fs-xs); overflow-wrap: anywhere; }
  @media (max-width: 900px) { .body { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(120px, 38%) minmax(0, 1fr); } .body.wide { grid-template-rows: minmax(0, 1fr); } .panel { border-right: 0; border-bottom: 1px solid var(--border); padding: 0 0 8px; } }
</style>
