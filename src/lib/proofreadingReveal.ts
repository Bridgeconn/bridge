// Showing a proofreading finding's words in the reader (#528): the verse, or
// the book's introduction above chapter 1, with the words the finding quotes
// lit and brought to the middle of the reader.
//
// A proofreading finding is not drawn as a mark in the verse text (it is a
// row in a report, not a check finding), so findingFocus's route, which looks
// for a finding's own mark, has nothing to find. This one looks for the
// quoted words in the text that is on screen and lights them from outside:
// the CSS Custom Highlight API where the webview has it (no change to the
// page's elements, so the reader's own marks and their offsets are untouched),
// else the browser's selection. Nothing is written anywhere, and the light
// goes when the reader moves to another verse.
import { tick } from "svelte";
import { get } from "svelte/store";
import { introOpen } from "./editorPrefs";
import { isIntroduction, sameVerse } from "./proofreadingPanelUi";
import { currentChapter, selectedVerse, verseKey } from "./stores";

/** The name `::highlight(...)` styles in index.css. */
export const HIGHLIGHT_NAME = "proofread-focus";

const LOOKUP_ATTEMPTS = 8;
const LOOKUP_WAIT_MS = 50;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
const escapeRegExp = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * Where `text` stands in the words under `root`, as a Range, or null when it
 * is not there. The words may run through several elements (a styled span, a
 * check's mark), so the text nodes are read as one string; a button's own
 * text (a footnote's caller) is not part of the words and is passed over.
 * Spaces are matched loosely: a line break in the text is a space on screen.
 */
export function textRange(root: Node, text: string): Range | null {
  const wanted = text.trim();
  if (!wanted || typeof document === "undefined") return null;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes: { node: Text; start: number }[] = [];
  let all = "";
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.parentElement?.closest("button")) continue;
    nodes.push({ node: node as Text, start: all.length });
    all += (node as Text).data;
  }
  let at = all.indexOf(wanted);
  let length = wanted.length;
  if (at < 0) {
    const loose = new RegExp(wanted.split(/\s+/).map(escapeRegExp).join("\\s+")).exec(all);
    if (!loose) return null;
    at = loose.index;
    length = loose[0].length;
  }
  const end = at + length;
  const first = nodes.find((item) => at >= item.start && at < item.start + item.node.data.length);
  const last = [...nodes].reverse().find((item) => end > item.start && end <= item.start + item.node.data.length);
  if (!first || !last) return null;
  const range = document.createRange();
  range.setStart(first.node, at - first.start);
  range.setEnd(last.node, end - last.start);
  return range;
}

interface HighlightRegistry { set(name: string, highlight: unknown): void; delete(name: string): void }

function registry(): { highlights: HighlightRegistry; Highlight: new (range: Range) => unknown } | null {
  const highlights = (globalThis as { CSS?: { highlights?: HighlightRegistry } }).CSS?.highlights;
  const Highlight = (globalThis as { Highlight?: new (range: Range) => unknown }).Highlight;
  return highlights && Highlight ? { highlights, Highlight } : null;
}

let stopWatching: (() => void) | null = null;

/** Take the light off: another finding is about to be shown, or the reader moved on. */
export function clearProofreadingHighlight(): void {
  stopWatching?.();
  stopWatching = null;
  registry()?.highlights.delete(HIGHLIGHT_NAME);
}

function light(range: Range): void {
  const api = registry();
  if (api) {
    api.highlights.set(HIGHLIGHT_NAME, new api.Highlight(range));
  } else {
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
  }
  const anchor = range.startContainer.parentElement;
  if (anchor && typeof anchor.scrollIntoView === "function") anchor.scrollIntoView({ block: "center" });
  // The light is about the verse it was put on: gone when the reader leaves it.
  const lit = `${get(currentChapter)}|${get(selectedVerse) ?? ""}`;
  const moved = () => { if (`${get(currentChapter)}|${get(selectedVerse) ?? ""}` !== lit) clearProofreadingHighlight(); };
  const stops = [currentChapter.subscribe(moved), selectedVerse.subscribe(moved)];
  stopWatching = () => stops.forEach((stop) => stop());
}

function escapeAttribute(value: string): string {
  const css = (globalThis as { CSS?: { escape?: (value: string) => string } }).CSS;
  return css?.escape ? css.escape(value) : value.replace(/["\\]/g, "\\$&");
}

/**
 * Light the words a finding quotes, once the editor is on its verse (call
 * this after the navigation has settled). A finding in the introduction
 * opens the introduction if it is folded and goes to it, with or without the
 * words; one in a verse is lit only if the editor is on that verse and the
 * words stand in its text (a heading's or a footnote's do not). Resolves true
 * when the words were found and lit.
 */
export async function revealProofreadingText(finding: { chapter: string; verse: string; original: string }): Promise<boolean> {
  clearProofreadingHighlight();
  if (typeof document === "undefined") return false;
  const intro = isIntroduction(finding.chapter);
  if (intro) introOpen.set(true);
  // The verse list scrolls a newly selected verse to its top a tick after the
  // selection: look once that has started, so this scroll is the later one.
  await tick();
  await wait(LOOKUP_WAIT_MS);
  let root: HTMLElement | null = null;
  for (let attempt = 0; attempt < LOOKUP_ATTEMPTS; attempt += 1) {
    if (intro) {
      root = document.querySelector<HTMLElement>(".book-intro .intro-body");
    } else {
      const verse = get(selectedVerse) ?? "";
      if (get(currentChapter) !== finding.chapter || !sameVerse(finding.verse, verse)) return false;
      const row = document.querySelector<HTMLElement>(`[data-verse-key="${escapeAttribute(verseKey(finding.chapter, verse))}"]`);
      root = row?.querySelector<HTMLElement>(".vtext") ?? null;
    }
    if (root) break;
    await wait(LOOKUP_WAIT_MS);
  }
  const range = root ? textRange(root, finding.original) : null;
  if (range) {
    light(range);
    return true;
  }
  if (intro) {
    // The words are not on screen as quoted (or the book shows no
    // introduction here): the introduction itself, else the top of the chapter.
    const block = document.querySelector<HTMLElement>(".book-intro");
    if (block && typeof block.scrollIntoView === "function") block.scrollIntoView({ block: "start" });
    else document.querySelector<HTMLElement>(".editor-scroll")?.scrollTo?.({ top: 0 });
  }
  return false;
}
