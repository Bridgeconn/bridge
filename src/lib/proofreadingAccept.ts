// Accept on a proofreading finding (#528, decided by Joel for the team on
// 2026-11-30, docs/DECISIONS.md): the verse opens in the editor it already
// has, with the finding's proposal put in place of the words it quotes and
// selected, so the reviewer sees exactly what changed, can change it further,
// and saves or cancels as with any edit.
//
// What this is not: it writes nothing. The save is the reviewer's own, through
// the verse editor's one writer (verse.edit with the text the edit started
// from), journalled and re-checked like every other edit, and refused if the
// verse changed meanwhile. No decision about the finding is recorded: whether
// it was taken is read off the verse's text (proposalState below), so nothing
// is stored and nothing can drift from the text.
import { tick } from "svelte";
import { get } from "svelte/store";
import { sameVerse } from "./proofreadingPanelUi";
import { checkingProgress, currentChapter, selectedVerse, verseKey, verseTexts } from "./stores";
import { utf16ToCodePoint } from "./utils/codePoints";
import { editText, editingVerse, startVerseEdit } from "./verseEditor";
import type { ProofreadingRow } from "./types/proofreading";

/** The findings whose words are the verse's own: a heading's, a footnote's
 *  and the introduction's are not in the verse's text and are not offered. */
export function isVerseTextFinding(row: Pick<ProofreadingRow, "location" | "chapter" | "verse">): boolean {
  return Boolean(row.verse) && (!row.location || row.location === "Verse text");
}

function occurrences(text: string, words: string): number {
  if (!words) return 0;
  let count = 0;
  for (let at = text.indexOf(words); at >= 0; at = text.indexOf(words, at + words.length)) count += 1;
  return count;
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

/**
 * Where a finding's proposal stands against the verse as it reads now:
 * - "open": the quoted words are in the verse; the proposal can be put in.
 * - "applied": they are gone and the proposal's words are there.
 * - "changed": they are gone and the proposal is not there either (the verse
 *   was edited some other way since the reading).
 * - "unknown": not a verse-text finding, or its chapter is not loaded.
 * Read from the text each time, never stored.
 */
export function proposalState(
  row: ProofreadingRow, texts: Record<string, string>,
): "open" | "applied" | "changed" | "unknown" {
  if (!isVerseTextFinding(row)) return "unknown";
  const verse = verseTextFor(row, texts);
  if (!verse) return "unknown";
  const hasOriginal = verse.text.includes(row.original);
  const hasProposal = Boolean(row.suggested) && verse.text.includes(row.suggested);
  // A proposal that adds to the quoted words still holds them ("God" in "the
  // God"): once it is in, the words alone no longer mean it is still open.
  if (hasProposal && (!hasOriginal || row.suggested.includes(row.original))) return "applied";
  return hasOriginal ? "open" : "changed";
}

export interface ProposalOutcome {
  /** The verse is open in the editor. */
  opened: boolean;
  /** The proposal was put in place of the quoted words. */
  replaced: boolean;
  /** What to tell the reviewer. */
  message: string;
}

/** Marks the editor's textarea while a proposal is in it: index.css colours
 *  its selection green, so the words that were put in are told apart. */
export const PROPOSAL_ATTRIBUTE = "data-proofread-proposal";

function escapeAttribute(value: string): string {
  const css = (globalThis as { CSS?: { escape?: (value: string) => string } }).CSS;
  return css?.escape ? css.escape(value) : value.replace(/["\\]/g, "\\$&");
}

/**
 * Open the finding's verse in the verse editor with the proposal in place of
 * the quoted words, selected. The editor must already be on the verse (the
 * caller navigates first). When the words cannot be placed without guessing
 * (they stand more than once, or not as stored, behind a marker), the verse
 * is opened unchanged and the reviewer is told to make the change by hand.
 */
export async function openProofreadingProposal(row: ProofreadingRow): Promise<ProposalOutcome> {
  const fail = (message: string): ProposalOutcome => ({ opened: false, replaced: false, message });
  if (!isVerseTextFinding(row)) return fail("This finding is not in a verse's text, so it cannot be put into one.");
  if (!row.suggested) return fail("This finding has no proposal to put in.");
  const selected = get(selectedVerse) ?? "";
  if (get(currentChapter) !== row.chapter || !sameVerse(row.verse, selected)) return fail("The editor is not on this verse.");
  if (get(checkingProgress).running) return fail("A check or a run is in progress. Wait for it to end.");
  if (get(editingVerse)) return fail("Save or cancel the verse you are editing first.");
  const key = verseKey(row.chapter, selected);
  const current = get(verseTexts)[key];
  if (current === undefined) return fail("The verse text is not loaded.");

  const found = occurrences(current, row.original);
  const at = found === 1 ? current.indexOf(row.original) : -1;
  const next = at < 0 ? current : current.slice(0, at) + row.suggested + current.slice(at + row.original.length);
  // The editor's caret is given in code points over the text it will hold.
  const caret = at < 0 ? null : { start: utf16ToCodePoint(next, at), end: utf16ToCodePoint(next, at + row.suggested.length) };
  if (!startVerseEdit(row.chapter, selected, caret)) return fail("Finish the current check or edit first.");
  if (at >= 0) editText.set(next);
  await tick();
  const area = typeof document === "undefined" ? null
    : document.querySelector<HTMLTextAreaElement>(`[data-verse-key="${escapeAttribute(key)}"] textarea`);
  if (area && at >= 0) {
    area.setAttribute(PROPOSAL_ATTRIBUTE, "");
    // The textarea grows with its text on "input" (the verse list's autosize).
    area.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if (at >= 0) {
    return { opened: true, replaced: true,
      message: "The proposal is in the verse, selected. Change it if it needs it, then save the verse; cancel leaves the verse as it was." };
  }
  return { opened: true, replaced: false,
    message: found > 1
      ? `These words stand ${found} times in the verse, so the proposal was not put in. The verse is open: make the change by hand.`
      : "These words are not in the verse as it is stored (a marker may stand among them), so the proposal was not put in. The verse is open: make the change by hand." };
}
