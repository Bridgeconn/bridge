import { describe, expect, it, beforeEach, vi } from "vitest";
import { get } from "svelte/store";

const tauri = vi.hoisted(() => ({
  invoke: vi.fn(), emitTo: vi.fn(),
  listeners: {} as Record<string, (event: { payload: unknown }) => void>,
}));

vi.mock("@tauri-apps/api/core", () => ({ invoke: tauri.invoke }));
vi.mock("@tauri-apps/api/event", () => ({
  emitTo: tauri.emitTo,
  listen: async (name: string, fn: (event: { payload: unknown }) => void) => { tauri.listeners[name] = fn; return () => { delete tauri.listeners[name]; }; },
}));

import {
  followPrintPreviewWindow, hostPrintPreviewWindow, openPrintPreviewWindow, printPreviewDetached,
} from "../printPreviewWindow";

const PHP = { path: "C:/p/php", bookId: "php", bookName: "Philippians", projectKey: "collection-1" };
const TIT = { path: "C:/p/tit", bookId: "tit", bookName: "Titus", projectKey: "collection-1" };

describe("the main window's side of the print preview window (#533)", () => {
  beforeEach(async () => {
    // The module remembers the last book; closing clears it between tests.
    await hostPrintPreviewWindow();
    tauri.listeners["print-preview-message"]?.({ payload: { kind: "closed" } });
    vi.clearAllMocks();
    tauri.invoke.mockResolvedValue(undefined);
    tauri.emitTo.mockResolvedValue(undefined);
  });

  it("opens the window, tells it the book, and marks the preview as moved there", async () => {
    expect(get(printPreviewDetached)).toBe(false);
    await openPrintPreviewWindow(PHP);
    expect(tauri.invoke).toHaveBeenCalledWith("print_preview_window", { action: "open" });
    expect(tauri.emitTo).toHaveBeenCalledWith("print-preview", "print-preview-context", PHP);
    expect(get(printPreviewDetached)).toBe(true);
  });

  it("leaves the preview with the dialog when the window cannot be shown", async () => {
    tauri.invoke.mockRejectedValue(new Error("The print preview window is unavailable. Restart Bridge."));
    await expect(openPrintPreviewWindow(PHP)).rejects.toThrow("unavailable");
    expect(get(printPreviewDetached)).toBe(false);
    expect(tauri.emitTo).not.toHaveBeenCalled();
  });

  it("tells the window of another book once, and of no book", async () => {
    await openPrintPreviewWindow(PHP);
    tauri.emitTo.mockClear();
    await followPrintPreviewWindow({ ...PHP });
    expect(tauri.emitTo).not.toHaveBeenCalled();
    await followPrintPreviewWindow(TIT);
    await followPrintPreviewWindow({ ...TIT });
    expect(tauri.emitTo.mock.calls).toEqual([["print-preview", "print-preview-context", TIT]]);
    await followPrintPreviewWindow(null);
    expect(tauri.emitTo).toHaveBeenLastCalledWith("print-preview", "print-preview-context", null);
  });

  it("sends the book again when the window's page says it has loaded, and takes the preview back when it closes", async () => {
    await openPrintPreviewWindow(PHP);
    tauri.emitTo.mockClear();
    tauri.listeners["print-preview-message"]({ payload: { kind: "ready" } });
    expect(tauri.emitTo).toHaveBeenCalledWith("print-preview", "print-preview-context", PHP);
    tauri.listeners["print-preview-message"]({ payload: { kind: "closed" } });
    expect(get(printPreviewDetached)).toBe(false);
    tauri.emitTo.mockClear();
    tauri.listeners["print-preview-message"]({ payload: { kind: "ready" } });
    expect(tauri.emitTo).not.toHaveBeenCalled();
  });
});
