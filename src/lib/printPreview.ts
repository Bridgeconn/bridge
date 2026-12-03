/** The print preview's options and page geometry (#532). No engine calls here:
 *  PrintPreviewDialog.svelte makes those. What a reviewer last chose is kept
 *  per project in localStorage, best effort, like the editor's layout. */
import type { PrintPreviewNotice, PrintPreviewOptions, PrintPreviewSnapshot } from "./types/printPreview";

/** The body text's size in points: what the engine takes (print_preview_service.py). */
export const PRINT_FONT_SIZE = { min: 6, max: 16, step: 0.5, standard: 9 } as const;

/** One step smaller (-1) or larger (1), kept inside what the engine takes. */
export function stepFontSize(size: number, direction: -1 | 1): number {
  const next = Math.round((size + direction * PRINT_FONT_SIZE.step) / PRINT_FONT_SIZE.step) * PRINT_FONT_SIZE.step;
  return Math.min(PRINT_FONT_SIZE.max, Math.max(PRINT_FONT_SIZE.min, next));
}

export const PRINT_PREVIEW_DEFAULTS: PrintPreviewOptions = {
  columns: 1, paper: "a4", font: "", fontSize: PRINT_FONT_SIZE.standard, hyphenation: true, hyphenMark: "hyphen", letterSpacing: false,
  footnotes: true, crossrefs: true, pageNumbers: true, verseNumbers: true, dropCaps: true,
};

/** The on/off options, in the order the dialog lists them. */
export const PRINT_PREVIEW_SWITCHES: { key: keyof PrintPreviewOptions; label: string; hint: string }[] = [
  { key: "hyphenation", label: "Hyphenation", hint: "Break a long word between two syllables at the end of a line, so the gaps between words stay even" },
  { key: "letterSpacing", label: "Letter spacing", hint: "Let a justified line stretch a little between letters too, not only between words" },
  { key: "footnotes", label: "Footnotes", hint: "Notes at the foot of the page, with their callers in the text" },
  { key: "crossrefs", label: "Cross-references", hint: "References at the foot of the page" },
  { key: "pageNumbers", label: "Page numbers", hint: "The number in the running head" },
  { key: "verseNumbers", label: "Verse numbers", hint: "The small number before each verse" },
  { key: "dropCaps", label: "Drop-cap chapters", hint: "A large chapter number at the start of the first verse, instead of a heading line" },
];

/** What the stored text cannot tell a preview, so it cannot even be counted. */
export const PRINT_PREVIEW_NEVER_SHOWN = "Sidebars and chapter labels (\\cl, \\cd, \\cp) are not in the text Bridge keeps, so a preview never shows them.";

// v2: Hyphenation is on unless turned off (it works for Indic scripts now).
const STORAGE_PREFIX = "bridge.printPreview.options.v2:";

function clean(value: unknown): PrintPreviewOptions {
  const saved = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const options: PrintPreviewOptions = { ...PRINT_PREVIEW_DEFAULTS };
  if (saved.columns === 1 || saved.columns === 2) options.columns = saved.columns;
  if (saved.paper === "a4" || saved.paper === "letter") options.paper = saved.paper;
  if (typeof saved.font === "string" && saved.font.length <= 120 && !saved.font.includes("|")) options.font = saved.font;
  if (typeof saved.fontSize === "number" && saved.fontSize >= PRINT_FONT_SIZE.min && saved.fontSize <= PRINT_FONT_SIZE.max) {
    options.fontSize = Math.round(saved.fontSize / PRINT_FONT_SIZE.step) * PRINT_FONT_SIZE.step;
  }
  if (saved.hyphenMark === "hyphen" || saved.hyphenMark === "none") options.hyphenMark = saved.hyphenMark;
  for (const { key } of PRINT_PREVIEW_SWITCHES) {
    if (typeof saved[key] === "boolean") (options[key] as boolean) = saved[key] as boolean;
  }
  return options;
}

/** The options last used for this project, or the defaults. */
export function loadPrintPreviewOptions(projectKey: string): PrintPreviewOptions {
  try {
    return clean(JSON.parse(localStorage.getItem(STORAGE_PREFIX + projectKey) || "null"));
  } catch {
    return { ...PRINT_PREVIEW_DEFAULTS };
  }
}

export function savePrintPreviewOptions(projectKey: string, options: PrintPreviewOptions): void {
  try { localStorage.setItem(STORAGE_PREFIX + projectKey, JSON.stringify(options)); } catch { /* this session only */ }
}

const PANEL_KEY = "bridge.printPreview.optionsPanel.v1";

/** Whether the options panel is shown. Shown unless the reviewer hid it. */
export function loadPrintPreviewPanel(): boolean {
  try { return localStorage.getItem(PANEL_KEY) !== "hidden"; } catch { return true; }
}

export function savePrintPreviewPanel(shown: boolean): void {
  try { localStorage.setItem(PANEL_KEY, shown ? "shown" : "hidden"); } catch { /* this session only */ }
}

/** Everything the preview left out or drew more simply, most frequent first:
 *  what the text held that could not be drawn, then what the typesetter said. */
export function previewNotices(snapshot: PrintPreviewSnapshot | null): PrintPreviewNotice[] {
  if (!snapshot) return [];
  return [...(snapshot.notices ?? []), ...(snapshot.typesetting ?? [])];
}

export function noticeLine(notice: PrintPreviewNotice): string {
  const where = notice.first ? `, first at ${notice.first}` : "";
  const times = notice.count > 1 ? ` (${notice.count.toLocaleString()} times${where})` : notice.first ? ` (at ${notice.first})` : "";
  return `${notice.message}${times}`;
}

export interface PageWindow {
  /** 1-based page numbers to draw, in order. */
  pages: number[];
  topPad: number;
  bottomPad: number;
}

/** Which pages of a tall scrolling list are in or near view. Every page has
 *  the same height, so this is arithmetic and no page has to be measured. */
export function pageWindow(
  total: number, pageHeight: number, gap: number, scrollTop: number, viewportHeight: number, overscan = 1,
): PageWindow {
  if (total <= 0 || pageHeight <= 0) return { pages: [], topPad: 0, bottomPad: 0 };
  const step = pageHeight + gap;
  const first = Math.max(0, Math.floor(scrollTop / step) - overscan);
  const last = Math.min(total, Math.ceil((scrollTop + viewportHeight) / step) + overscan);
  const pages: number[] = [];
  for (let index = first; index < last; index += 1) pages.push(index + 1);
  return { pages, topPad: first * step, bottomPad: Math.max(0, (total - last) * step) };
}

/** An SVG page as something an `<img>` can show. A blob URL where the
 *  platform has them (the desktop webviews do); a data URL otherwise. */
export function svgUrl(svg: string): string {
  if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function" && typeof Blob !== "undefined") {
    return URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  }
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export function releaseSvgUrl(url: string): void {
  if (url.startsWith("blob:") && typeof URL !== "undefined" && typeof URL.revokeObjectURL === "function") {
    URL.revokeObjectURL(url);
  }
}
