import { describe, expect, it, beforeEach } from "vitest";
import {
  PRINT_PREVIEW_DEFAULTS, loadPrintPreviewOptions, noticeLine, pageWindow, savePrintPreviewOptions, stepFontSize, svgUrl,
} from "../printPreview";

describe("print preview options (#533)", () => {
  beforeEach(() => localStorage.clear());

  it("starts from the defaults and keeps what a reviewer chose, per project", () => {
    expect(loadPrintPreviewOptions("a")).toEqual(PRINT_PREVIEW_DEFAULTS);
    savePrintPreviewOptions("a", { ...PRINT_PREVIEW_DEFAULTS, columns: 2, font: "Gentium Plus", verseNumbers: false });
    expect(loadPrintPreviewOptions("a")).toMatchObject({ columns: 2, font: "Gentium Plus", verseNumbers: false });
    expect(loadPrintPreviewOptions("b")).toEqual(PRINT_PREVIEW_DEFAULTS);
  });

  it("ignores stored values it does not know", () => {
    localStorage.setItem("bridge.printPreview.options.v2:a", JSON.stringify({ columns: 3, paper: "a5", footnotes: "no", font: "A|B" }));
    expect(loadPrintPreviewOptions("a")).toEqual(PRINT_PREVIEW_DEFAULTS);
    localStorage.setItem("bridge.printPreview.options.v2:a", "not json");
    expect(loadPrintPreviewOptions("a")).toEqual(PRINT_PREVIEW_DEFAULTS);
  });

  it("keeps a text size the engine takes, in half points, and steps inside the limits", () => {
    expect(PRINT_PREVIEW_DEFAULTS.fontSize).toBe(9);
    for (const [stored, kept] of [[11, 11], [10.3, 10.5], [5, 9], [40, 9], ["12", 9]] as const) {
      localStorage.setItem("bridge.printPreview.options.v2:a", JSON.stringify({ fontSize: stored }));
      expect(loadPrintPreviewOptions("a").fontSize, String(stored)).toBe(kept);
    }
    expect(stepFontSize(9, 1)).toBe(9.5);
    expect(stepFontSize(9, -1)).toBe(8.5);
    expect(stepFontSize(16, 1)).toBe(16);
    expect(stepFontSize(6, -1)).toBe(6);
  });
});

describe("print preview pages (#533)", () => {
  it("draws only the pages in or near view and pads for the rest", () => {
    // 50 pages of 1000 px with a 20 px gap, a 900 px viewport at the top.
    expect(pageWindow(50, 1000, 20, 0, 900)).toEqual({ pages: [1, 2], topPad: 0, bottomPad: 48 * 1020 });
    // Scrolled into page 11: one page before and after the visible ones.
    const middle = pageWindow(50, 1000, 20, 10 * 1020 + 300, 900);
    expect(middle.pages).toEqual([10, 11, 12, 13]);
    expect(middle.topPad).toBe(9 * 1020);
    expect(middle.topPad + middle.pages.length * 1020 + middle.bottomPad).toBe(50 * 1020);
    // The last page, and nothing past it.
    expect(pageWindow(50, 1000, 20, 49 * 1020, 900).pages).toEqual([49, 50]);
    expect(pageWindow(0, 1000, 20, 0, 900)).toEqual({ pages: [], topPad: 0, bottomPad: 0 });
  });

  it("makes an SVG page showable as an image", () => {
    const url = svgUrl('<svg xmlns="http://www.w3.org/2000/svg"/>');
    expect(url.startsWith("blob:") || url.startsWith("data:image/svg+xml")).toBe(true);
  });

  it("says how often and where something was left out", () => {
    expect(noticeLine({ code: "fig", message: "Pictures are left out.", count: 1, first: "3:4" })).toBe("Pictures are left out. (at 3:4)");
    expect(noticeLine({ code: "fig", message: "Pictures are left out.", count: 12, first: "3:4" })).toBe("Pictures are left out. (12 times, first at 3:4)");
    expect(noticeLine({ code: "font", message: "A chosen font was not found.", count: 1 })).toBe("A chosen font was not found.");
  });
});
