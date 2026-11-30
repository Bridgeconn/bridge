import { writable } from "svelte/store";
import { setSidePanel } from "./editorPrefs";
import { reviewTabRequest } from "./stores";
import type { ProofreadingRow } from "./types/proofreading";

/**
 * Brings the Review panel's Proofreading tab on screen (#528): where a row of
 * a proofreading report lands once the editor is on its verse. Like
 * showLanguageQaTab: it opens the Review column if it is closed and asks for
 * the tab.
 */
export function showProofreadingTab(): void {
  setSidePanel("review", { open: true });
  reviewTabRequest.set("proofread");
  proofreadingArrivals.update((n) => n + 1);
}

/** Counts the arrivals from a report row. The tab watches it: each arrival
 *  puts it back on the editor's chapter with no filter, so the reviewer sees
 *  the finding they clicked whatever the tab was left on. */
export const proofreadingArrivals = writable(0);

/** "Intro" for a finding in the book's introduction, else "3:16". */
export function proofreadingPlace(row: Pick<ProofreadingRow, "chapter" | "verse">): string {
  return isIntroduction(row.chapter) ? "Intro" : `${row.chapter}:${row.verse}`;
}

export function isIntroduction(chapter: string): boolean {
  return chapter.trim().toLowerCase() === "intro";
}

/** The chapter and verse a finding opens in the editor. One in the book's
 *  introduction opens the top of chapter 1, above which the introduction is
 *  shown; it has no verse of its own. */
export function proofreadingTarget(row: Pick<ProofreadingRow, "chapter" | "verse">): { chapter: string; verse: string } {
  return isIntroduction(row.chapter) ? { chapter: "1", verse: "" } : { chapter: row.chapter, verse: row.verse };
}

/** "danger" for High, "warning" for Medium: the pill's colour class. */
export function severityTone(severity: string): string {
  return severity === "High" ? "danger" : severity === "Medium" ? "warning" : "";
}

/** The verse numbers an id covers: "3" is 3 to 3, "3a" too, "3-5" is 3 to 5. */
function span(id: string): [number, number] | null {
  const match = /^(\d+)[a-z]?(?:-(\d+)[a-z]?)?$/i.exec(id.trim());
  if (!match) return null;
  const first = Number(match[1]);
  return [first, match[2] === undefined ? first : Number(match[2])];
}

/** Whether a finding recorded on `rowVerse` is on the editor's verse `verse`:
 *  the same id, or verse numbers that meet, so a finding on verse 4 is on the
 *  bridge "3-5" and on the segment "4a" that holds it. */
export function sameVerse(rowVerse: string, verse: string): boolean {
  if (!rowVerse || !verse) return false;
  if (rowVerse.trim().toLowerCase() === verse.trim().toLowerCase()) return true;
  const a = span(rowVerse);
  const b = span(verse);
  return a !== null && b !== null && a[0] <= b[1] && b[0] <= a[1];
}
