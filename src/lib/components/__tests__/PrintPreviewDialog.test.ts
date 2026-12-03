import { describe, expect, it, beforeEach, afterEach, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";

const api = vi.hoisted(() => ({
  printPreviewStart: vi.fn(), printPreviewStatus: vi.fn(), printPreviewCancel: vi.fn(), printPreviewPage: vi.fn(),
  printPreviewSavePdf: vi.fn(), printPreviewFonts: vi.fn(), printPreviewAddFont: vi.fn(),
  printPreviewRemoveFont: vi.fn(), pickSavePath: vi.fn(), pickFontFile: vi.fn(),
}));

vi.mock("../../api/bridgeClient", () => ({ bridge: api }));

import PrintPreviewDialog from "../PrintPreviewDialog.svelte";
import type { PrintPreviewFonts, PrintPreviewSnapshot } from "../../types/printPreview";

const OPTIONS = {
  columns: 1, paper: "a4", font: "", fontSize: 9, hyphenation: true, hyphenMark: "hyphen", letterSpacing: false,
  footnotes: true, crossrefs: true, pageNumbers: true, verseNumbers: true, dropCaps: true,
} as const;

function snap(overrides: Partial<PrintPreviewSnapshot> = {}): PrintPreviewSnapshot {
  return {
    jobId: "ppj-1", state: "succeeded", stage: "Ready", bookId: "PHP", bookName: "Philippians",
    options: { ...OPTIONS }, unavailable: {}, fonts: ["Noto Serif Tamil", "Libertinus Serif"],
    chapters: 4, verses: 104, notices: [], typesetting: [], pages: 6, pageWidth: 595.28, pageHeight: 841.89,
    error: null, elapsedSeconds: 0.4, createdAt: "2026-12-03T08:00:00+00:00", finishedAt: "2026-12-03T08:00:01+00:00",
    ...overrides,
  };
}

const FONTS: PrintPreviewFonts = {
  loading: false, error: "", automatic: { family: "Noto Serif Tamil", language: "ta" },
  bundled: ["Gentium Plus", "Libertinus Serif", "Noto Serif Tamil"], added: [], system: ["Nirmala UI"],
};

function mount(onClose = vi.fn(), extra: Record<string, unknown> = {}) {
  return render(PrintPreviewDialog, { props: { bookId: "php", bookName: "Philippians", projectKey: "collection-1", onClose, ...extra } });
}

describe("PrintPreviewDialog (#533)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    api.printPreviewStart.mockResolvedValue(snap());
    api.printPreviewStatus.mockResolvedValue(snap());
    api.printPreviewCancel.mockResolvedValue(snap({ state: "cancelled" }));
    api.printPreviewPage.mockImplementation(async (jobId: string, page: number) => ({
      jobId, page, pages: 6, svg: `<svg xmlns="http://www.w3.org/2000/svg"><title>${page}</title></svg>`,
    }));
    api.printPreviewFonts.mockResolvedValue(FONTS);
  });
  afterEach(() => vi.useRealTimers());

  it("sets the open book with the remembered options and shows its pages", async () => {
    localStorage.setItem("bridge.printPreview.options.v2:collection-1", JSON.stringify({ columns: 2, paper: "letter", dropCaps: false }));
    api.printPreviewStart.mockResolvedValue(snap({ options: { ...OPTIONS, columns: 2, paper: "letter", dropCaps: false } }));
    mount();
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledWith({ ...OPTIONS, columns: 2, paper: "letter", dropCaps: false }));
    expect(screen.getByRole("dialog", { name: "Print preview · Philippians" })).toBeInTheDocument();
    expect(await screen.findByText("Page 1 of 6")).toBeInTheDocument();
    expect(await screen.findByRole("img", { name: "Page 1" })).toBeInTheDocument();
    expect(api.printPreviewPage).toHaveBeenCalledWith("ppj-1", 1);
    expect(screen.getByRole("button", { name: "Double" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Letter" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("Drop-cap chapters")).not.toBeChecked();
    expect(screen.getByText(/Nothing is written to the project/)).toBeInTheDocument();
  });

  it("offers every option that was asked for", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    for (const name of ["Single", "Double", "A4", "Letter"]) expect(screen.getByRole("button", { name })).toBeInTheDocument();
    for (const label of ["Hyphenation", "Letter spacing", "Footnotes", "Cross-references", "Page numbers", "Verse numbers", "Drop-cap chapters"]) {
      expect(screen.getByLabelText(label)).toBeInTheDocument();
    }
    // The font: a button that shows the choice and opens a list in three groups.
    const font = screen.getByLabelText("Font");
    await waitFor(() => expect(font).toHaveTextContent("Automatic (Noto Serif Tamil)"));
    await fireEvent.click(font);
    const list = screen.getByRole("listbox", { name: "Fonts" });
    expect(within(list).getByRole("option", { name: "Automatic (Noto Serif Tamil)" })).toHaveAttribute("aria-selected", "true");
    for (const group of ["Bundled with Bridge", "On this computer"]) expect(within(list).getByText(group)).toBeInTheDocument();
    expect(within(list).getAllByRole("option").map((option) => option.textContent?.trim())).toEqual([
      "Automatic (Noto Serif Tamil)", "Gentium Plus", "Libertinus Serif", "Noto Serif Tamil", "Nirmala UI",
    ]);
    // The text's size: smaller, the size itself, larger.
    const size = screen.getByRole("group", { name: "Size" });
    expect(within(size).getByRole("button", { name: "Text size 9 pt" })).toBeDisabled();
    expect(within(size).getByRole("button", { name: "Smaller text" })).toBeEnabled();
    expect(within(size).getByRole("button", { name: "Larger text" })).toBeEnabled();
  });

  it("finds a font by typing, and chooses it with the keyboard or a click", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    const font = screen.getByLabelText("Font");
    await fireEvent.click(font);
    const search = screen.getByRole("combobox", { name: "Search fonts" });
    await waitFor(() => expect(search).toHaveFocus());
    await fireEvent.input(search, { target: { value: "  SERIF " } });
    const list = screen.getByRole("listbox", { name: "Fonts" });
    expect(within(list).getAllByRole("option").map((option) => option.textContent?.trim())).toEqual([
      "Automatic (Noto Serif Tamil)", "Libertinus Serif", "Noto Serif Tamil",
    ]);
    // A group with nothing found in it is not named.
    expect(within(list).queryByText("On this computer")).toBeNull();
    await fireEvent.keyDown(search, { key: "ArrowDown" });
    await fireEvent.keyDown(search, { key: "Enter" });
    expect(screen.queryByRole("listbox", { name: "Fonts" })).toBeNull();
    expect(font).toHaveTextContent("Libertinus Serif");
    expect(font).toHaveFocus();
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, font: "Libertinus Serif" }));

    await fireEvent.click(font);
    await fireEvent.input(screen.getByRole("combobox", { name: "Search fonts" }), { target: { value: "zzz" } });
    expect(screen.getByText("No font matches “zzz”.")).toBeInTheDocument();
    await fireEvent.input(screen.getByRole("combobox", { name: "Search fonts" }), { target: { value: "nirmala" } });
    await fireEvent.click(screen.getByRole("option", { name: "Nirmala UI" }));
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, font: "Nirmala UI" }));
  });

  it("closes the font list on Escape and leaves the dialog open", async () => {
    const onClose = vi.fn();
    mount(onClose);
    await screen.findByText("Page 1 of 6");
    await fireEvent.click(screen.getByLabelText("Font"));
    await fireEvent.keyDown(screen.getByRole("combobox", { name: "Search fonts" }), { key: "Escape" });
    expect(screen.queryByRole("listbox", { name: "Fonts" })).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
    // A press outside the list closes it too.
    await fireEvent.click(screen.getByLabelText("Font"));
    await fireEvent.pointerDown(screen.getByRole("button", { name: /Refresh/ }));
    expect(screen.queryByRole("listbox", { name: "Fonts" })).toBeNull();
  });

  it("makes the text larger and smaller by half a point, and goes back to nine", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    await fireEvent.click(screen.getByRole("button", { name: "Larger text" }));
    await fireEvent.click(screen.getByRole("button", { name: "Larger text" }));
    expect(screen.getByRole("button", { name: "Text size 10 pt" })).toBeEnabled();
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, fontSize: 10 }));
    expect(JSON.parse(localStorage.getItem("bridge.printPreview.options.v2:collection-1") ?? "{}").fontSize).toBe(10);
    await fireEvent.click(screen.getByRole("button", { name: "Text size 10 pt" }));
    await fireEvent.click(screen.getByRole("button", { name: "Smaller text" }));
    expect(screen.getByRole("button", { name: "Text size 8.5 pt" })).toBeInTheDocument();
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, fontSize: 8.5 }));
  });

  it("stops at the smallest and the largest size", async () => {
    localStorage.setItem("bridge.printPreview.options.v2:collection-1", JSON.stringify({ fontSize: 16 }));
    const view = mount();
    await screen.findByText("Page 1 of 6");
    expect(screen.getByRole("button", { name: "Larger text" })).toBeDisabled();
    view.unmount();
    localStorage.setItem("bridge.printPreview.options.v2:collection-1", JSON.stringify({ fontSize: 6 }));
    mount();
    await screen.findByText("Page 1 of 6");
    expect(screen.getByRole("button", { name: "Smaller text" })).toBeDisabled();
  });

  it("sets the pages again after a change, once, and remembers the choice", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    vi.useFakeTimers();
    await fireEvent.click(screen.getByRole("button", { name: "Double" }));
    await fireEvent.click(screen.getByLabelText("Footnotes"));
    expect(api.printPreviewStart).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(400);
    expect(api.printPreviewStart).toHaveBeenCalledTimes(2);
    expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, columns: 2, footnotes: false });
    expect(JSON.parse(localStorage.getItem("bridge.printPreview.options.v2:collection-1") ?? "{}")).toMatchObject({
      columns: 2, footnotes: false,
    });
  });

  it("follows a preview that is still being set", async () => {
    api.printPreviewStart.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    api.printPreviewStatus.mockResolvedValue(snap());
    mount();
    expect(await screen.findByText("Setting the pages…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Save as PDF/ })).toBeDisabled();
    expect(await screen.findByText("Page 1 of 6", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(api.printPreviewStatus).toHaveBeenCalledWith("ppj-1");
  });

  it("keeps following a preview when one answer about it is lost", async () => {
    api.printPreviewStart.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    api.printPreviewStatus.mockRejectedValueOnce(new Error("The engine did not answer in time."));
    api.printPreviewStatus.mockResolvedValue(snap());
    mount();
    expect(await screen.findByText("Page 1 of 6", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(api.printPreviewStatus).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("gives up on a preview, with the reason, when no answer about it comes", async () => {
    api.printPreviewStart.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    api.printPreviewStatus.mockRejectedValue(new Error("The engine did not answer in time."));
    mount();
    expect(await screen.findByRole("alert", {}, { timeout: 6000 })).toHaveTextContent("did not answer in time");
    expect(api.printPreviewStatus).toHaveBeenCalledTimes(5);
  }, 10000);

  it("does not save pages the options no longer describe", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    const save = screen.getByRole("button", { name: /Save as PDF/ });
    expect(save).toBeEnabled();
    let answer: (value: PrintPreviewSnapshot) => void = () => {};
    api.printPreviewStart.mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    await fireEvent.click(screen.getByRole("button", { name: "Double" }));
    // While the change settles, and until the new pages are answered for.
    expect(save).toBeDisabled();
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledTimes(2));
    expect(save).toBeDisabled();
    answer(snap({ jobId: "ppj-2", options: { ...OPTIONS, columns: 2 } }));
    await waitFor(() => expect(save).toBeEnabled());
  });

  it("shows the pages of a preview that replaced one whose page was still being read", async () => {
    let fail: (reason: Error) => void = () => {};
    api.printPreviewPage.mockImplementationOnce(() => new Promise((_resolve, reject) => { fail = reject; }));
    mount();
    await screen.findByText("Page 1 of 6");
    await waitFor(() => expect(api.printPreviewPage).toHaveBeenCalledWith("ppj-1", 1));
    api.printPreviewStart.mockResolvedValue(snap({ jobId: "ppj-2" }));
    await fireEvent.click(screen.getByRole("button", { name: /Refresh/ }));
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledTimes(2));
    // The first preview is gone from the engine; its page comes back refused.
    fail(new Error("That print preview did not finish; refresh it."));
    await waitFor(() => expect(api.printPreviewPage).toHaveBeenCalledWith("ppj-2", 1));
    expect(await screen.findByRole("img", { name: "Page 1" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("greys an option the project's language cannot have and says why", async () => {
    api.printPreviewStart.mockResolvedValue(snap({
      options: { ...OPTIONS, hyphenation: false },
      unavailable: { hyphenation: "Bridge has no word-breaking rule for this project's language." },
    }));
    mount();
    await screen.findByText("Page 1 of 6");
    expect(screen.getByLabelText("Hyphenation")).toBeDisabled();
    // The reason is the row's hint, not a paragraph on the panel.
    expect(screen.getByLabelText("Hyphenation").closest("label")).toHaveAttribute("title", expect.stringContaining("no word-breaking rule"));
    // With no breaks to mark there is nothing to choose a mark for.
    expect(screen.queryByRole("group", { name: "At a break" })).toBeNull();
  });

  it("does not remember as the reviewer's choice a switch the engine turned off", async () => {
    api.printPreviewStart.mockResolvedValue(snap({
      options: { ...OPTIONS, hyphenation: false },
      unavailable: { hyphenation: "Bridge has no word-breaking rule for this project's language." },
    }));
    mount();
    await screen.findByText("Page 1 of 6");
    // Another option is changed: what is kept, and what is asked for next, still has hyphenation on.
    await fireEvent.click(screen.getByRole("button", { name: "Double" }));
    expect(JSON.parse(localStorage.getItem("bridge.printPreview.options.v2:collection-1") ?? "{}").hyphenation).toBe(true);
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenCalledTimes(2));
    expect(api.printPreviewStart.mock.calls[1][0]).toMatchObject({ columns: 2, hyphenation: true });
  });

  it("chooses what is drawn where a word is broken", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    const marks = screen.getByRole("group", { name: "At a break" });
    expect(within(marks).getByRole("button", { name: "Hyphen" })).toHaveAttribute("aria-pressed", "true");
    vi.useFakeTimers();
    await fireEvent.click(within(marks).getByRole("button", { name: "Nothing" }));
    await fireEvent.click(screen.getByLabelText("Letter spacing"));
    await vi.advanceTimersByTimeAsync(400);
    expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, hyphenMark: "none", letterSpacing: true });
    vi.useRealTimers();
    // Hyphenation off: no mark to choose.
    await fireEvent.click(screen.getByLabelText("Hyphenation"));
    expect(screen.queryByRole("group", { name: "At a break" })).toBeNull();
  });

  it("lists what the preview left out, and what a preview never shows", async () => {
    api.printPreviewStart.mockResolvedValue(snap({
      notices: [{ code: "table", message: "Table rows are shown as plain lines, with no columns.", count: 3, first: "7:12" }],
      typesetting: [{ code: "unsettled", message: "The page layout did not fully settle.", count: 2 }],
    }));
    mount();
    const section = await screen.findByRole("region", { name: "Not shown in this preview" });
    expect(await within(section).findByText("Table rows are shown as plain lines, with no columns. (3 times, first at 7:12)")).toBeInTheDocument();
    expect(within(section).getByText("The page layout did not fully settle. (2 times)")).toBeInTheDocument();
    expect(within(section).getByText(/Sidebars and chapter labels/)).toBeInTheDocument();
  });

  it("hides the options for a wider look at the pages, and remembers that", async () => {
    const view = mount();
    await screen.findByText("Page 1 of 6");
    expect(screen.getByRole("complementary", { name: "Print preview options" })).toBeInTheDocument();
    await fireEvent.click(screen.getByRole("button", { name: "Hide options" }));
    expect(screen.queryByRole("complementary", { name: "Print preview options" })).toBeNull();
    expect(screen.getByRole("img", { name: "Page 1" })).toBeInTheDocument();
    // Hiding the panel is not a change to the pages.
    expect(api.printPreviewStart).toHaveBeenCalledTimes(1);
    view.unmount();
    mount();
    await screen.findByText("Page 1 of 6");
    expect(screen.queryByRole("complementary", { name: "Print preview options" })).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Show options" }));
    expect(screen.getByLabelText("Footnotes")).toBeInTheDocument();
  });

  it("moves to a separate window where there is one, and says why when it cannot", async () => {
    const onOpenWindow = vi.fn();
    const view = mount(vi.fn(), { onOpenWindow });
    await screen.findByText("Page 1 of 6");
    await fireEvent.click(screen.getByRole("button", { name: "Move to separate window" }));
    expect(onOpenWindow).toHaveBeenCalledOnce();
    view.unmount();
    // The browser-only page has no such window.
    const plain = mount();
    await screen.findByText("Page 1 of 6");
    expect(screen.queryByRole("button", { name: "Move to separate window" })).toBeNull();
    plain.unmount();
    mount(vi.fn(), { onOpenWindow, openWindowError: "The print preview window is unavailable. Restart Bridge." });
    expect(await screen.findByRole("alert")).toHaveTextContent("print preview window is unavailable");
  });

  it("fills its own window: no dialog, no Close of its own, and Escape leaves it open", async () => {
    const onClose = vi.fn();
    mount(onClose, { windowed: true, onOpenWindow: vi.fn() });
    await screen.findByText("Page 1 of 6");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("region", { name: "Print preview · Philippians" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Close" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Move to separate window" })).toBeNull();
    // Everything else is the dialog's.
    expect(screen.getByRole("button", { name: /Refresh/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Save as PDF/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Footnotes")).toBeInTheDocument();
    await fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).not.toHaveBeenCalled();
  });

  it("offers the preview and its PDF, and no way into an editor", async () => {
    mount();
    await screen.findByText("Page 1 of 6");
    const names = screen.getAllByRole("button").map((button) => button.textContent?.trim());
    expect(names).toEqual(expect.arrayContaining(["Refresh", "Save as PDF"]));
    expect(screen.queryByRole("button", { name: /editor/i })).toBeNull();
  });

  it("saves the PDF of the pages on screen where the reviewer says", async () => {
    api.pickSavePath.mockResolvedValue("C:/out/PHP.pdf");
    api.printPreviewSavePdf.mockResolvedValue({ written: true, path: "C:/out/PHP.pdf", pages: 6, bytes: 1000 });
    mount();
    await screen.findByText("Page 1 of 6");
    await fireEvent.click(screen.getByRole("button", { name: /Save as PDF/ }));
    await waitFor(() => expect(api.printPreviewSavePdf).toHaveBeenCalledWith("ppj-1", "C:/out/PHP.pdf"));
    expect(api.pickSavePath).toHaveBeenCalledWith("PHP.pdf");
    expect(await screen.findByText("Saved 6 pages to C:/out/PHP.pdf")).toBeInTheDocument();
    // A cancelled save dialog writes nothing and says nothing.
    api.pickSavePath.mockResolvedValue(null);
    await fireEvent.click(screen.getByRole("button", { name: /Save as PDF/ }));
    await waitFor(() => expect(api.pickSavePath).toHaveBeenCalledTimes(2));
    expect(api.printPreviewSavePdf).toHaveBeenCalledTimes(1);
  });

  it("adds a font from a file, uses it, and can remove it", async () => {
    api.pickFontFile.mockResolvedValue("C:/fonts/MyFace.ttf");
    api.printPreviewAddFont.mockResolvedValue({ added: true, file: "MyFace.ttf", families: ["My Face"], message: "Added My Face." });
    mount();
    await screen.findByText("Page 1 of 6");
    api.printPreviewFonts.mockResolvedValue({ ...FONTS, added: [{ family: "My Face", file: "MyFace.ttf" }] });
    await fireEvent.click(screen.getByRole("button", { name: /Add font/ }));
    await waitFor(() => expect(api.printPreviewAddFont).toHaveBeenCalledWith("C:/fonts/MyFace.ttf"));
    expect(await screen.findByText("Added My Face.")).toBeInTheDocument();
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, font: "My Face" }));
    // The added font is in the list, in its own group, with its Remove in its row; nothing is listed under the button.
    expect(screen.queryByRole("list", { name: "Fonts you added" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove My Face" })).toBeNull();
    await fireEvent.click(screen.getByLabelText("Font"));
    const list = screen.getByRole("listbox", { name: "Fonts" });
    expect(within(list).getByText("Added by you")).toBeInTheDocument();
    const row = within(list).getByRole("option", { name: /My Face/ });
    expect(row).toHaveAttribute("aria-selected", "true");

    api.printPreviewRemoveFont.mockResolvedValue({ removed: true, file: "MyFace.ttf" });
    api.printPreviewFonts.mockResolvedValue(FONTS);
    await fireEvent.click(within(row).getByRole("button", { name: "Remove My Face" }));
    await waitFor(() => expect(api.printPreviewRemoveFont).toHaveBeenCalledWith("MyFace.ttf"));
    // Removing is not choosing: the list stays open, and the row goes when the fonts are listed again.
    await waitFor(() => expect(within(screen.getByRole("listbox", { name: "Fonts" })).queryByRole("option", { name: /My Face/ })).toBeNull());
    // The removed font was the one in use: the preview goes back to Automatic.
    await waitFor(() => expect(api.printPreviewStart).toHaveBeenLastCalledWith({ ...OPTIONS, font: "" }));
  });

  it("says why a font was not added and changes nothing", async () => {
    api.pickFontFile.mockResolvedValue("C:/fonts/face.woff2");
    api.printPreviewAddFont.mockRejectedValue(new Error("face.woff2 is a web font. Print preview needs the .ttf or .otf file of the same font."));
    mount();
    await screen.findByText("Page 1 of 6");
    await fireEvent.click(screen.getByRole("button", { name: /Add font/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("is a web font");
    expect(api.printPreviewStart).toHaveBeenCalledTimes(1);
  });

  it("shows the reason when the pages cannot be set", async () => {
    api.printPreviewStart.mockRejectedValue(new Error("Print preview is not available: its helper program was not found beside the engine."));
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("helper program was not found");
    expect(screen.getByRole("button", { name: /Save as PDF/ })).toBeDisabled();
  });

  it("closes on Escape, returns focus, and stops a preview still being set", async () => {
    api.printPreviewStart.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    api.printPreviewStatus.mockResolvedValue(snap({ state: "running", stage: "Setting the pages", pages: 0 }));
    const opener = document.createElement("button");
    document.body.appendChild(opener);
    opener.focus();
    const onClose = vi.fn();
    const view = mount(onClose);
    await screen.findByText("Setting the pages…");
    await fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
    view.unmount();
    expect(api.printPreviewCancel).toHaveBeenCalledWith("ppj-1");
    expect(document.activeElement).toBe(opener);
    opener.remove();
  });
});
