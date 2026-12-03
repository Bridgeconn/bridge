/** Wire types for the print preview (#532): engine/print_preview_service.py
 *  (`printPreview.*`) and engine/print_preview_jobs.py. */

export type PrintPreviewState = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type PrintPreviewPaper = "a4" | "letter";

export interface PrintPreviewOptions {
  columns: 1 | 2;
  paper: PrintPreviewPaper;
  /** A font family, or "" for the bundled face of the project's language. */
  font: string;
  /** The body text's size in points; everything else on the page scales with it. */
  fontSize: number;
  hyphenation: boolean;
  /** What is drawn where a word is broken at a line's end. */
  hyphenMark: "hyphen" | "none";
  /** Let a justified line stretch a little between letters as well as between words. */
  letterSpacing: boolean;
  footnotes: boolean;
  crossrefs: boolean;
  pageNumbers: boolean;
  verseNumbers: boolean;
  dropCaps: boolean;
}

/** Something the preview could not draw, or drew more simply than the text asks. */
export interface PrintPreviewNotice {
  code: string;
  message: string;
  count: number;
  /** Where it was first met, "3:16" or "introduction line 2". */
  first?: string;
  detail?: string;
}

export interface PrintPreviewSnapshot {
  jobId: string;
  state: PrintPreviewState;
  stage: string;
  bookId: string;
  bookName: string;
  /** The options used, after the engine turned off what the language cannot have. */
  options: PrintPreviewOptions;
  /** option name -> why it is not available for this project. */
  unavailable: Partial<Record<keyof PrintPreviewOptions, string>>;
  /** The font families tried, in order. */
  fonts: string[];
  chapters: number;
  verses: number;
  notices: PrintPreviewNotice[];
  /** What the typesetter said that a reviewer should know. */
  typesetting: PrintPreviewNotice[];
  pages: number;
  /** A page's size in points; every page of a preview is the same size. */
  pageWidth: number | null;
  pageHeight: number | null;
  error: string | null;
  elapsedSeconds: number;
  createdAt: string;
  finishedAt: string | null;
}

export interface PrintPreviewPage {
  jobId: string;
  page: number;
  pages: number;
  svg: string;
}

export interface PrintPreviewSaved {
  written: boolean;
  path: string;
  pages: number;
  bytes: number;
}

export interface PrintPreviewAddedFont {
  /** "" until the installed fonts have been listed. */
  family: string;
  file: string;
}

export interface PrintPreviewFonts {
  /** True while the fonts installed on this computer are still being listed. */
  loading: boolean;
  error: string;
  /** What "Automatic" means for this project. */
  automatic: { family: string; language: string };
  bundled: string[];
  added: PrintPreviewAddedFont[];
  system: string[];
}

export interface PrintPreviewFontAdded {
  added: boolean;
  file: string;
  families: string[];
  message: string;
}
