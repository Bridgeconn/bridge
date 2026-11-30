// The proofreading run (#505): chosen books of the open collection are read
// one after another by Bridge's AI, through the bundled toolkit
// (proofreading.start). This module owns the run's status and its poll, as
// collectionQa.ts does for Collection QA, so the dashboard bar and the rest of
// the app (which is read-only while a run is active) read one source.
//
// It polls only while a run is active, every POLL_MS, and not at all
// otherwise: the performance contract's "zero pollers awake when idle".
import { derived, get, writable } from "svelte/store";
import { bridge } from "./api/bridgeClient";
import { project } from "./stores";
import type { ProofreadingReport, ProofreadingReportBook, ProofreadingSnapshot } from "./types/proofreading";

export const POLL_MS = 1000;
const ACTIVE = new Set(["queued", "running", "cancelling"]);

/** The latest snapshot (idle: each book's last recorded run), or null before the first read. */
export const proofreading = writable<ProofreadingSnapshot | null>(null);
/** True while a run is active: book switching, editing and checks are held. */
export const proofreadingRunning = writable(false);

/** #528: the books the run in progress has still to read, waiting or being
 *  read, lower case; empty when no run is active. These are the books a run
 *  holds: it reads their text as it stood when it started and writes their
 *  findings when each is done. A book it has finished, and one that was never
 *  in it, it does not touch again, so those are open for work while it runs
 *  (Joel for the team, 2026-12-01, docs/DECISIONS.md). */
export const proofreadingLockedBooks = derived(proofreading, ($snapshot) => new Set(
  $snapshot && ACTIVE.has($snapshot.state)
    ? $snapshot.books.filter((book) => book.state === "pending" || book.state === "running").map((book) => book.bookId.toLowerCase())
    : []));

/** Whether the run in progress still holds this book. */
export function isProofreadingLocked(bookId: string | null | undefined): boolean {
  return get(proofreadingLockedBooks).has((bookId ?? "").toLowerCase());
}

/** The open book is one the run still holds: editing and aligning it wait. */
export const proofreadingHoldsOpenBook = derived([proofreadingLockedBooks, project], ([$locked, $project]) =>
  $locked.has(($project?.bookId ?? "").toLowerCase()));

/** Each book's recorded run (proofreading.report: read from the recorded runs
 *  alone, no book is opened), or null before the first read. A run's own
 *  snapshot lists only the books of that run, so what is true of every book
 *  of the project (#528: a book row's proofreading icon, one book's report on
 *  the dashboard) is read from here. */
export const proofreadingRecord = writable<ProofreadingReport | null>(null);

let timer: ReturnType<typeof setTimeout> | undefined;
let sequence = 0;
let recordSequence = 0;
/** The books finished in the run being followed, as last seen. */
let finished = { jobId: "", count: 0 };

/** Read every book's recorded run. Done with the first read of the status
 *  (refreshProofreading), whenever a run finishes a book, and when it stops:
 *  the three moments a record can have changed. */
export async function refreshProofreadingRecord(): Promise<void> {
  const ticket = ++recordSequence;
  const report = await bridge.proofreadingReport();
  if (ticket === recordSequence) proofreadingRecord.set(report);
}

function publish(snapshot: ProofreadingSnapshot): boolean {
  const wasActive = get(proofreadingRunning);
  proofreading.set(snapshot);
  const active = ACTIVE.has(snapshot.state);
  proofreadingRunning.set(active);
  // The record is a convenience for the dashboard: a read that fails leaves
  // the last one in place, and the next run or the next open reads it again.
  if (wasActive && !active) void refreshProofreadingRecord().catch(() => {});
  // #528: and when a run finishes a book. Its report is there to be opened
  // while the next book is read; waiting for the whole run to stop kept a
  // book that was done an hour ago without its report icon.
  if (active && snapshot.jobId) {
    if (snapshot.jobId !== finished.jobId) {
      finished = { jobId: snapshot.jobId, count: snapshot.completedBooks };
    } else if (snapshot.completedBooks > finished.count) {
      finished.count = snapshot.completedBooks;
      void refreshProofreadingRecord().catch(() => {});
    }
  }
  return active;
}

async function poll(jobId: string, ticket: number): Promise<void> {
  try {
    const snapshot = await bridge.proofreadingStatus(jobId);
    if (ticket !== sequence) return;
    if (publish(snapshot)) timer = setTimeout(() => void poll(jobId, ticket), POLL_MS);
  } catch {
    if (ticket === sequence) timer = setTimeout(() => void poll(jobId, ticket), POLL_MS * 5);
  }
}

/** Read the current state once (the last recorded runs when nothing is running),
 * and keep polling if a run is active -- e.g. after the dashboard was reopened mid-run. */
export async function refreshProofreading(): Promise<void> {
  const ticket = ++sequence;
  if (timer) clearTimeout(timer);
  // Beside the status, not after it: what has been read in all is not in the
  // status once a run has finished in this session. A read that fails leaves
  // the bar and the rows on what the status says.
  void refreshProofreadingRecord().catch(() => {});
  const snapshot = await bridge.proofreadingStatus("");
  if (ticket !== sequence) return;
  if (publish(snapshot) && snapshot.jobId) timer = setTimeout(() => void poll(snapshot.jobId, ticket), POLL_MS);
}

/** `books`: the ids to read, or null for every book. `force`: read a book
 *  again though it is unchanged since its recorded run. */
export async function startProofreading(books: string[] | null, force = false): Promise<void> {
  const ticket = ++sequence;
  if (timer) clearTimeout(timer);
  const snapshot = await bridge.proofreadingStart(books, force);
  if (ticket !== sequence) return;
  if (publish(snapshot)) timer = setTimeout(() => void poll(snapshot.jobId, ticket), POLL_MS);
}

// An answer that arrives after the run was let go of (the project closed:
// stopProofreading) or re-read (a refresh or a new start) is dropped. Published
// late it would mark a run as active with nothing polling it, and the app,
// which is read-only while one is, would stay held.
export async function pauseProofreading(paused: boolean): Promise<void> {
  const ticket = sequence;
  const snapshot = await bridge.proofreadingPause(paused);
  if (ticket === sequence) publish(snapshot);
}

export async function cancelProofreading(): Promise<void> {
  const ticket = sequence;
  const snapshot = await bridge.proofreadingCancel();
  if (ticket === sequence) publish(snapshot);
}

/** Stop polling (project closed); the next refresh starts afresh. */
export function stopProofreading(): void {
  ++sequence;
  if (timer) clearTimeout(timer);
  timer = undefined;
  ++recordSequence;
  finished = { jobId: "", count: 0 };
  proofreading.set(null);
  proofreadingRunning.set(false);
  proofreadingRecord.set(null);
}

/** Ask where to save, then write the stored findings of one book, or of every
 *  book read when none is named, as one CSV (TSV when the chosen name ends in
 *  .tsv). Returns the line to show the reviewer, or "" when they cancelled. */
export async function exportProofreadingFindings(projectName: string, bookId = ""): Promise<string> {
  const stem = (projectName || "project").replace(/[^\p{L}\p{N}_-]+/gu, "-");
  const name = bookId ? `${stem}-${bookId.toUpperCase()}-proofreading.csv` : `${stem}-proofreading.csv`;
  const path = await bridge.pickSavePath(name);
  if (!path) return "";
  const format = path.toLowerCase().endsWith(".tsv") ? "tsv" : "csv";
  const written = await bridge.proofreadingExport(path, format, bookId ? [bookId] : null);
  return `Exported ${written.rows.toLocaleString()} findings to ${written.path}`;
}

/** One book's recorded run in a few sentences, for the info icon beside the
 *  book's name: how much was found, when it was read, against what and by
 *  which model, what of the reader's answer was not kept, and the toolkit's
 *  own notes. One string: a hint shows plain text. */
export function proofreadingRunDetails(book: ProofreadingReportBook): string {
  const findings = book.findings ?? 0;
  const run = [
    `${findings.toLocaleString()} ${findings === 1 ? "finding" : "findings"}`,
    book.completedAt ? `read ${new Date(book.completedAt).toLocaleString()}` : "",
    book.reference ? `against ${book.reference}` : "",
    book.model ?? "",
  ].filter(Boolean).join(" · ");
  const lines = [
    `${run}.`,
    `The reader reported ${book.reported ?? 0}; ${book.unplaced ?? 0} not found in the text and ${book.overlapping ?? 0} overlapping another were not kept.`,
  ];
  if (book.hasReference === false) lines.push("No reference text was available for this book.");
  lines.push(...(book.notes ?? []));
  return lines.join(" ");
}

/** "1.2k", "3.4M": a token count for a status line. */
export function compactCount(value: number | undefined | null): string {
  const n = Number(value ?? 0);
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n >= 10_000_000 ? 0 : 1)}M`;
  if (n >= 1000) return `${(n / 1000).toFixed(n >= 10_000 ? 0 : 1)}k`;
  return String(Math.round(n));
}
