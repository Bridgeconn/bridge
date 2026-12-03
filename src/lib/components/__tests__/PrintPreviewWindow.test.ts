import { describe, expect, it, beforeEach, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/svelte";

const api = vi.hoisted(() => ({
  printPreviewStart: vi.fn(), printPreviewStatus: vi.fn(), printPreviewCancel: vi.fn(), printPreviewPage: vi.fn(),
  printPreviewSavePdf: vi.fn(), printPreviewFonts: vi.fn(), printPreviewAddFont: vi.fn(),
  printPreviewRemoveFont: vi.fn(), pickSavePath: vi.fn(), pickFontFile: vi.fn(),
}));
const win = vi.hoisted(() => ({
  context: null as null | ((value: unknown) => void),
  closeRequested: null as null | ((event: { preventDefault: () => void }) => void),
  printPreviewWindow: vi.fn(), sendPrintPreviewMessage: vi.fn(),
}));

vi.mock("../../api/bridgeClient", () => ({ bridge: api }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({
    onCloseRequested: async (fn: (event: { preventDefault: () => void }) => void) => { win.closeRequested = fn; return () => {}; },
  }),
}));
vi.mock("../../printPreviewWindow", () => ({
  onPrintPreviewContext: async (fn: (value: unknown) => void) => { win.context = fn; return () => {}; },
  sendPrintPreviewMessage: win.sendPrintPreviewMessage,
  printPreviewWindow: win.printPreviewWindow,
}));

import PrintPreviewWindow from "../PrintPreviewWindow.svelte";
import type { PrintPreviewSnapshot } from "../../types/printPreview";

const OPTIONS = {
  columns: 1, paper: "a4", font: "", fontSize: 9, hyphenation: true, hyphenMark: "hyphen", letterSpacing: false,
  footnotes: true, crossrefs: true, pageNumbers: true, verseNumbers: true, dropCaps: true,
} as const;

function snap(overrides: Partial<PrintPreviewSnapshot> = {}): PrintPreviewSnapshot {
  return {
    jobId: "ppj-w1", state: "succeeded", stage: "Ready", bookId: "PHP", bookName: "Philippians",
    options: { ...OPTIONS }, unavailable: {}, fonts: ["Noto Serif Tamil"], chapters: 4, verses: 104, notices: [],
    typesetting: [], pages: 6, pageWidth: 595.28, pageHeight: 841.89, error: null, elapsedSeconds: 0.4,
    createdAt: "2026-12-04T08:00:00+00:00", finishedAt: "2026-12-04T08:00:01+00:00", ...overrides,
  };
}

const PHP = { path: "C:/p/php", bookId: "php", bookName: "Philippians", projectKey: "collection-1" };
const TIT = { path: "C:/p/tit", bookId: "tit", bookName: "Titus", projectKey: "collection-1" };

async function mounted() {
  const view = render(PrintPreviewWindow);
  await waitFor(() => expect(win.sendPrintPreviewMessage).toHaveBeenCalledWith({ kind: "ready" }));
  return view;
}

describe("the print preview's own window (#533)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    win.context = null;
    win.closeRequested = null;
    win.printPreviewWindow.mockResolvedValue(undefined);
    win.sendPrintPreviewMessage.mockResolvedValue(undefined);
    api.printPreviewStart.mockResolvedValue(snap());
    api.printPreviewStatus.mockResolvedValue(snap());
    api.printPreviewCancel.mockResolvedValue(snap({ state: "cancelled" }));
    api.printPreviewPage.mockImplementation(async (jobId: string, page: number) => ({
      jobId, page, pages: 6, svg: `<svg xmlns="http://www.w3.org/2000/svg"><title>${page}</title></svg>`,
    }));
    api.printPreviewFonts.mockResolvedValue({
      loading: false, error: "", automatic: { family: "Noto Serif Tamil", language: "ta" }, bundled: [], added: [], system: [],
    });
  });

  it("says it has loaded, and previews nothing until it is told the book", async () => {
    await mounted();
    expect(screen.getByText("Open a book in Bridge and choose Print preview.")).toBeInTheDocument();
    expect(api.printPreviewStart).not.toHaveBeenCalled();
    expect(screen.getByTestId("window-bar")).toHaveTextContent("Print preview");
  });

  it("previews the book it is told, filling the window, with the remembered options", async () => {
    localStorage.setItem("bridge.printPreview.options.v2:collection-1", JSON.stringify({ columns: 2 }));
    await mounted();
    win.context?.(PHP);
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledWith({ ...OPTIONS, columns: 2 }));
    expect(await screen.findByText("Page 1 of 6")).toBeInTheDocument();
    expect(screen.getByTestId("window-bar")).toHaveTextContent("Print preview · Philippians");
    // The window's bar is its one Close; inside it is the dialog's preview, not a dialog.
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByRole("button", { name: "Close" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Move to separate window" })).toBeNull();
    expect(screen.getByRole("button", { name: /Save as PDF/ })).toBeInTheDocument();
  });

  it("follows the main window to another book, and is not disturbed by the same book told again", async () => {
    await mounted();
    win.context?.(PHP);
    await screen.findByText("Page 1 of 6");
    win.context?.({ ...PHP });
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(api.printPreviewStart).toHaveBeenCalledTimes(1);
    api.printPreviewStart.mockResolvedValue(snap({ jobId: "ppj-w2", bookId: "TIT", bookName: "Titus", pages: 3 }));
    win.context?.(TIT);
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledTimes(2));
    expect(await screen.findByText("Page 1 of 3")).toBeInTheDocument();
    expect(screen.getByTestId("window-bar")).toHaveTextContent("Print preview · Titus");
  });

  it("is hidden, not closed, and hands the preview back to the main window", async () => {
    await mounted();
    win.context?.(PHP);
    await screen.findByText("Page 1 of 6");
    const prevented = vi.fn();
    win.closeRequested?.({ preventDefault: prevented });
    expect(prevented).toHaveBeenCalledOnce();
    await waitFor(() => expect(win.printPreviewWindow).toHaveBeenCalledWith("hide"));
    expect(win.sendPrintPreviewMessage).toHaveBeenCalledWith({ kind: "closed" });
    expect(screen.queryByText("Page 1 of 6")).toBeNull();
    // Shown again on the same book, it sets the pages again.
    win.context?.(PHP);
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledTimes(2));
  });

  it("stops a preview still being set when it is closed, and closes when no book is open", async () => {
    api.printPreviewStart.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    api.printPreviewStatus.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    await mounted();
    win.context?.(PHP);
    await screen.findByText(/Setting the pages of Philippians/);
    // The main window closed its project.
    win.context?.(null);
    await waitFor(() => expect(win.printPreviewWindow).toHaveBeenCalledWith("hide"));
    expect(api.printPreviewCancel).toHaveBeenCalledWith("ppj-w1");
  });

  it("says why when it cannot be hidden", async () => {
    win.printPreviewWindow.mockRejectedValue(new Error("Unsupported print preview window caller"));
    await mounted();
    win.context?.(PHP);
    await screen.findByText("Page 1 of 6");
    await fireEvent.click(screen.getByRole("button", { name: /Refresh/ }));
    win.closeRequested?.({ preventDefault: () => {} });
    expect(await screen.findByRole("alert")).toHaveTextContent("Unsupported print preview window caller");
  });
});
