<script lang="ts">
  /** The print preview in a window of its own (#533): the same preview as the
   *  dialog's, with the window's whole area for the pages, so it can be made
   *  large or moved to a second monitor. It shows the book the main window
   *  has open and follows it to another book. Closing the window hides it and
   *  hands the preview back to the dialog. Nothing here writes to a project. */
  import { onMount } from "svelte";
  import { getCurrentWindow } from "@tauri-apps/api/window";
  import WindowBar from "./WindowBar.svelte";
  import PrintPreviewDialog from "./PrintPreviewDialog.svelte";
  import {
    onPrintPreviewContext, printPreviewWindow, sendPrintPreviewMessage, type PrintPreviewContext,
  } from "../printPreviewWindow";

  let context: PrintPreviewContext | null = null;
  let error = "";

  function message(e: unknown): string {
    return e instanceof Error ? e.message : String(e);
  }

  onMount(() => {
    let disposed = false;
    const stops: (() => void)[] = [];
    const keep = (stop: () => void) => (disposed ? stop() : stops.push(stop));
    void (async () => {
      // With no book open in the main window there is nothing to preview.
      keep(await onPrintPreviewContext((value) => { if (value) { error = ""; context = value; } else void close(); }));
      keep(await getCurrentWindow().onCloseRequested((event) => { event.preventDefault(); void close(); }));
      await sendPrintPreviewMessage({ kind: "ready" });
    })().catch((cause) => { error = message(cause); });
    return () => { disposed = true; stops.forEach((stop) => stop()); };
  });

  async function close(): Promise<void> {
    // Taking the preview off the page stops one that is still being set.
    context = null;
    try {
      await sendPrintPreviewMessage({ kind: "closed" });
      await printPreviewWindow("hide");
    } catch (e) {
      error = message(e);
    }
  }
</script>

<main class="print-preview-window">
  <WindowBar title={`Print preview${context?.bookName ? ` · ${context.bookName}` : ""}`} onClose={() => void close()} />
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if context}
    <!-- Another book is another preview: start again from its remembered options. -->
    {#key `${context.path}\n${context.bookId}`}
      <PrintPreviewDialog windowed bookId={context.bookId} bookName={context.bookName} projectKey={context.projectKey}
        onClose={() => void close()} />
    {/key}
  {:else if !error}
    <p class="empty">Open a book in Bridge and choose Print preview.</p>
  {/if}
</main>

<style>
  .print-preview-window { height: 100vh; display: flex; flex-direction: column; overflow: hidden; min-width: 0; background: var(--surface); color: var(--text); }
  .error { margin: 8px 16px 0; color: var(--danger); font-size: var(--fs-2xs); overflow-wrap: anywhere; }
  .empty { margin: 40px 16px; text-align: center; color: var(--text-2); font-size: var(--fs-xs); }
</style>
