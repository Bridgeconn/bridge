// Accept on a proofreading finding (#528, decided by Joel for the team on
// 2026-11-30 and widened on 2026-12-01, docs/DECISIONS.md): the text the
// finding is about opens in the editor it already has, with the finding's
// proposal put in place of the words it quotes and selected, so the reviewer
// sees exactly what changed, can change it further, and saves or cancels as
// with any edit.
//
// Which editor, by where the finding is:
// - a verse's own words, and a footnote or a cross-reference, which are part
//   of the verse's stored string: the verse editor;
// - a heading: that heading's own one-line editor (HeadingRow, #507);
// - the book's introduction: that line's own editor (BookIntroduction, #507).
//
// What this is not: it writes nothing. Each save is the reviewer's own,
// through the writer that editor always used (verse.edit, heading.edit,
// book.introduction.edit), with the text the edit started from, journalled,
// and refused if the text changed meanwhile. No decision about the finding is
// recorded: whether it was taken is read off the text (proposalState below),
// so nothing is stored and nothing can drift from the text.
import { tick } from "svelte";
import { get, writable } from "svelte/store";
import { isIntroduction, sameVerse } from "./proofreadingPanelUi";
import { checkingProgress, currentChapter, headingsByVerse, selectedVerse, verseKey, verseTexts } from "./stores";
import { utf16ToCodePoint } from "./utils/codePoints";
import { editText, editingVerse, startVerseEdit } from "./verseEditor";
import type { VerseHeading } from "./types/finding";
import type { ProofreadingRow } from "./types/proofreading";

/** Which editor a finding's proposal goes into, or null when there is none
 *  for it (a finding with no verse that is neither a heading's nor the
 *  introduction's). */
export type AcceptKind = "verse" | "heading" | "introduction";

export function acceptKind(row: Pick<ProofreadingRow, "location" | "chapter" | "verse">): AcceptKind | null {
  if (isIntroduction(row.chapter) || row.location === "Introduction") return "introduction";
  if (row.location === "Heading") return "heading";
  // Verse text, and a footnote or a cross-reference: all in the verse's stored string.
  return row.verse ? "verse" : null;
}

/** Whether a finding is in a verse's stored string (its words, or a note in it). */
export function isVerseTextFinding(row: Pick<ProofreadingRow, "location" | "chapter" | "verse">): boolean {
  return acceptKind(row) === "verse";
}

function occurrences(text: string, words: string): number {
  if (!words) return 0;
  let count = 0;
  // Every place the words can be read, a place that overlaps another too
  // ("aa" in "aaa" is two): one more reason not to guess.
  for (let at = text.indexOf(words); at >= 0; at = text.indexOf(words, at + 1)) count += 1;
  return count;
}

/** Where a proposal goes in a stored string: `at` is the one place the quoted
 *  words stand (UTF-16), or -1 when they stand `count` times, which is not
 *  one; `next` is the string with the proposal in, or as it was. */
export function placeProposal(
  text: string, row: Pick<ProofreadingRow, "original" | "suggested">,
): { at: number; count: number; next: string } {
  const count = occurrences(text, row.original);
  const at = count === 1 ? text.indexOf(row.original) : -1;
  return { at, count, next: at < 0 ? text : text.slice(0, at) + row.suggested + text.slice(at + row.original.length) };
}

/** The stored text of the verse a finding is on, when its chapter is loaded:
 *  the verse's own id, or the bridge or segment that holds its number. */
export function verseTextFor(
  row: Pick<ProofreadingRow, "chapter" | "verse">, texts: Record<string, string>,
): { key: string; verse: string; text: string } | null {
  const exact = verseKey(row.chapter, row.verse);
  if (exact in texts) return { key: exact, verse: row.verse, text: texts[exact] };
  const prefix = `${row.chapter}:`;
  for (const key of Object.keys(texts)) {
    if (key.startsWith(prefix) && sameVerse(row.verse, key.slice(prefix.length))) {
      return { key, verse: key.slice(prefix.length), text: texts[key] };
    }
  }
  return null;
}

/** The headings of one chapter that are loaded, each with the verse it
 *  introduces and its place among that verse's headings. */
export function chapterHeadings(
  chapter: string, headings: Record<string, VerseHeading[]>,
): { verse: string; index: number; heading: VerseHeading }[] {
  const prefix = `${chapter}:`;
  const found: { verse: string; index: number; heading: VerseHeading }[] = [];
  for (const [key, list] of Object.entries(headings)) {
    if (!key.startsWith(prefix)) continue;
    list.forEach((heading, index) => found.push({ verse: key.slice(prefix.length), index, heading }));
  }
  return found;
}

/** The introduction's lines as stored, set by BookIntroduction once it has
 *  read them; null before that, and where no introduction is on screen (a
 *  Review panel in its own window). Only for proposalState. */
export const introductionLines = writable<string[] | null>(null);

export type ProposalState = "open" | "applied" | "changed" | "unknown";

/**
 * Where a finding's proposal stands against the text as it reads now:
 * - "open": the quoted words are there; the proposal can be put in.
 * - "applied": the proposal's words are there in their place.
 * - "changed": a verse's quoted words are gone and the proposal is not there
 *   either (the verse was edited some other way since the reading).
 * - "unknown": the text is not loaded, or, for a heading or the introduction,
 *   neither the words nor the proposal are found (the reading's idea of a
 *   heading is not always Bridge's, so their absence proves nothing).
 * Read from the text each time, never stored.
 */
export function proposalState(
  row: ProofreadingRow, texts: Record<string, string>,
  headings: Record<string, VerseHeading[]> = {}, introduction: string[] | null = null,
): ProposalState {
  const kind = acceptKind(row);
  if (kind === null) return "unknown";
  let lines: string[];
  if (kind === "verse") {
    const verse = verseTextFor(row, texts);
    if (!verse) return "unknown";
    lines = [verse.text];
  } else if (kind === "heading") {
    lines = chapterHeadings(row.chapter, headings).map((item) => item.heading.text);
  } else {
    if (introduction === null) return "unknown";
    lines = introduction;
  }
  const hasOriginal = lines.some((line) => line.includes(row.original));
  const hasProposal = Boolean(row.suggested) && lines.some((line) => line.includes(row.suggested));
  // A proposal that adds to the quoted words still holds them ("God" in "the
  // God"): once it is in, the words alone no longer mean it is still open.
  if (hasProposal && (!hasOriginal || row.suggested.includes(row.original))) return "applied";
  if (hasOriginal) return "open";
  return kind === "verse" ? "changed" : "unknown";
}

export interface ProposalOutcome {
  /** The text is open in its editor. */
  opened: boolean;
  /** The proposal was put in place of the quoted words. */
  replaced: boolean;
  /** What to tell the reviewer. */
  message: string;
}

/** Marks an editor's field while a proposal is in it: index.css colours its
 *  selection green, so the words that were put in are told apart. */
export const PROPOSAL_ATTRIBUTE = "data-proofread-proposal";

/** Select the proposal in an editor's field, mark the field, and let it grow
 *  to its text. `at` and `length` are UTF-16, as a field's selection is. */
export function markProposalField(field: HTMLTextAreaElement | HTMLInputElement, at: number, length: number): void {
  field.setAttribute(PROPOSAL_ATTRIBUTE, "");
  // A textarea here grows with its text on "input".
  field.dispatchEvent(new Event("input", { bubbles: true }));
  field.focus();
  field.setSelectionRange(at, at + length);
}

/** A proposal for a heading or a line of the introduction, handed to the
 *  component that owns that text's editor: its editing state is its own, so
 *  it is asked rather than driven. `answer` is called once with what it did. */
export interface LineProposalRequest {
  kind: "heading" | "introduction";
  row: ProofreadingRow;
  /** For a heading: which one (the chapter, the verse it introduces, its place). */
  chapter?: string;
  verse?: string;
  index?: number;
  answer: (outcome: ProposalOutcome) => void;
}
export const lineProposalRequest = writable<LineProposalRequest | null>(null);

const LINE_WAIT_MS = 1500;
const fail = (message: string): ProposalOutcome => ({ opened: false, replaced: false, message });

/** The words for a proposal that was, or was not, put into a line's editor. */
export function lineOutcome(what: "heading" | "introduction line", placed: { at: number; count: number }, save: string): ProposalOutcome {
  if (placed.at >= 0) {
    return { opened: true, replaced: true,
      message: `The proposal is in the ${what}, selected. Change it if it needs it, then save it (${save}); Esc leaves the ${what} as it was.` };
  }
  return { opened: true, replaced: false,
    message: placed.count > 1
      ? `These words stand ${placed.count} times in the ${what}, so the proposal was not put in. It is open: make the change by hand.`
      : `These words are not in the ${what} as it is stored (a marker may stand among them), so the proposal was not put in. It is open: make the change by hand.` };
}

function askLine(request: Omit<LineProposalRequest, "answer">, absent: string): Promise<ProposalOutcome> {
  return new Promise((resolve) => {
    let settled = false;
    const answer = (outcome: ProposalOutcome) => { if (!settled) { settled = true; resolve(outcome); } };
    lineProposalRequest.set({ ...request, answer });
    // Nobody took it: the text's editor is not on screen (another chapter, or
    // a Review panel in its own window).
    setTimeout(() => {
      if (settled) return;
      lineProposalRequest.update((pending) => (pending?.answer === answer ? null : pending));
      answer(fail(absent));
    }, LINE_WAIT_MS);
  });
}

function escapeAttribute(value: string): string {
  const css = (globalThis as { CSS?: { escape?: (value: string) => string } }).CSS;
  return css?.escape ? css.escape(value) : value.replace(/["\\]/g, "\\$&");
}

async function openInVerse(row: ProofreadingRow): Promise<ProposalOutcome> {
  const selected = get(selectedVerse) ?? "";
  if (get(currentChapter) !== row.chapter || !sameVerse(row.verse, selected)) return fail("The editor is not on this verse.");
  if (get(editingVerse)) return fail("Save or cancel the verse you are editing first.");
  const key = verseKey(row.chapter, selected);
  const current = get(verseTexts)[key];
  if (current === undefined) return fail("The verse text is not loaded.");

  const placed = placeProposal(current, row);
  // The editor's caret is given in code points over the text it will hold.
  const caret = placed.at < 0 ? null
    : { start: utf16ToCodePoint(placed.next, placed.at), end: utf16ToCodePoint(placed.next, placed.at + row.suggested.length) };
  if (!startVerseEdit(row.chapter, selected, caret)) return fail("Finish the current check or edit first.");
  if (placed.at >= 0) editText.set(placed.next);
  await tick();
  const area = typeof document === "undefined" ? null
    : document.querySelector<HTMLTextAreaElement>(`[data-verse-key="${escapeAttribute(key)}"] textarea`);
  if (area && placed.at >= 0) {
    area.setAttribute(PROPOSAL_ATTRIBUTE, "");
    // The textarea grows with its text on "input" (the verse list's autosize).
    area.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if (placed.at >= 0) {
    return { opened: true, replaced: true,
      message: "The proposal is in the verse, selected. Change it if it needs it, then save the verse; cancel leaves the verse as it was." };
  }
  return { opened: true, replaced: false,
    message: placed.count > 1
      ? `These words stand ${placed.count} times in the verse, so the proposal was not put in. The verse is open: make the change by hand.`
      : "These words are not in the verse as it is stored (a marker may stand among them), so the proposal was not put in. The verse is open: make the change by hand." };
}

function openInHeading(row: ProofreadingRow): Promise<ProposalOutcome> | ProposalOutcome {
  if (get(currentChapter) !== row.chapter) return fail("The editor is not on this chapter.");
  // The reading's idea of which verse a heading belongs to is not always
  // Bridge's (a heading is kept with the verse it introduces): the heading is
  // found by its words, among the chapter's.
  const holding = chapterHeadings(row.chapter, get(headingsByVerse)).filter((item) => item.heading.text.includes(row.original));
  if (holding.length === 0) return fail("These words are not in a heading of this chapter as it is stored. Edit the heading by hand.");
  if (holding.length > 1) return fail(`These words stand in ${holding.length} headings of this chapter. Edit the right one by hand.`);
  return askLine({ kind: "heading", row, chapter: row.chapter, verse: holding[0].verse, index: holding[0].index },
    "The heading is not on screen. Open its chapter and try again.");
}

/**
 * Open the text a finding is about in its editor, with the proposal in place
 * of the quoted words, selected. The editor must already be on the right
 * place (the caller navigates first: the verse, the heading's chapter, or
 * chapter 1 for the introduction). When the words cannot be placed without
 * guessing (they stand more than once, or not as stored, behind a marker),
 * the text is opened unchanged where that is possible and the reviewer is
 * told to make the change by hand.
 */
export async function openProofreadingProposal(row: ProofreadingRow): Promise<ProposalOutcome> {
  const kind = acceptKind(row);
  if (kind === null) return fail("This finding is not in a verse, a heading or the introduction, so there is nowhere to put it.");
  if (!row.suggested) return fail("This finding has no proposal to put in.");
  if (get(checkingProgress).running) return fail("A check or a run is in progress. Wait for it to end.");
  if (kind === "verse") return openInVerse(row);
  if (kind === "heading") return openInHeading(row);
  return askLine({ kind: "introduction", row },
    "The introduction is not on screen. It is shown above the book's first chapter.");
}
