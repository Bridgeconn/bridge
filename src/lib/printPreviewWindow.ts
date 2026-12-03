/** The print preview's own window (#533): how the main window opens it and
 *  tells it which book is open, and how the window says it has loaded or was
 *  closed. The window is declared hidden in tauri.conf.json and only revealed
 *  here (alignment_window.rs says why); it shares the one engine. Shaped like
 *  alignmentWindow.ts.
 *
 *  The engine has one print preview in hand at a time, so the preview is in
 *  the dialog or in the window, never in both: `printPreviewDetached` is true
 *  in the main window while it is in the window. */
import { invoke } from "@tauri-apps/api/core";
import { emitTo, listen } from "@tauri-apps/api/event";
import { writable } from "svelte/store";

export const PRINT_PREVIEW_LABEL = "print-preview";

/** The book the main window has open, for the window to preview. */
export interface PrintPreviewContext {
  /** The open project's folder: with the book, what makes a preview another one. */
  path: string;
  bookId: string;
  bookName: string;
  /** What the remembered options are kept under: the project, not the book. */
  projectKey: string;
}

export type PrintPreviewWindowMessage = { kind: "ready" } | { kind: "closed" };

export const printPreviewDesktop = (): boolean => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
export const printPreviewWindow = (action: "open" | "hide"): Promise<void> => invoke<void>("print_preview_window", { action });

/** In the main window: the preview is shown in its own window. */
export const printPreviewDetached = writable(false);

let lastContext: PrintPreviewContext | null = null;

function sameBook(a: PrintPreviewContext | null, b: PrintPreviewContext | null): boolean {
  return a === b || Boolean(a && b && a.path === b.path && a.bookId === b.bookId && a.bookName === b.bookName && a.projectKey === b.projectKey);
}

/** Show the window, in front, on `context`'s book. */
export async function openPrintPreviewWindow(context: PrintPreviewContext): Promise<void> {
  await printPreviewWindow("open");
  lastContext = context;
  printPreviewDetached.set(true);
  await emitTo(PRINT_PREVIEW_LABEL, "print-preview-context", context);
}

/** Tell the window which book is open now, or, with null, that none is: the
 *  window then closes. Nothing is sent when it is the book already sent. */
export async function followPrintPreviewWindow(context: PrintPreviewContext | null): Promise<void> {
  if (sameBook(context, lastContext)) return;
  lastContext = context;
  await emitTo(PRINT_PREVIEW_LABEL, "print-preview-context", context);
}

/** In the main window, once. When the window's page has loaded it says so,
 *  and the book it was last asked to show is sent again: a context sent
 *  before the page was listening would otherwise be lost. When the window is
 *  closed, the preview is the dialog's again. */
export function hostPrintPreviewWindow(): Promise<() => void> {
  return listen<PrintPreviewWindowMessage>("print-preview-message", (event) => {
    if (event.payload.kind === "ready") {
      if (lastContext) void emitTo(PRINT_PREVIEW_LABEL, "print-preview-context", lastContext);
    } else if (event.payload.kind === "closed") {
      lastContext = null;
      printPreviewDetached.set(false);
    }
  });
}

/** In the preview's window. */
export const onPrintPreviewContext = (fn: (context: PrintPreviewContext | null) => void): Promise<() => void> =>
  listen<PrintPreviewContext | null>("print-preview-context", (event) => fn(event.payload));
export const sendPrintPreviewMessage = (message: PrintPreviewWindowMessage): Promise<void> =>
  emitTo("main", "print-preview-message", message);
