// #399: the strip under the top bar during Collection QA. The run's own
// snapshot (collection.qaStatus: books done, percent, time left, paused,
// cancelling) feeds the same checkingProgress store the check job feeds, so
// the strip moves from the editor and the report screen too, and its Cancel
// reaches the collection job, not the chapter job that is not running.
import { get } from "svelte/store";
import { cancelCollectionQa, collectionQa, collectionQaRunning, formatDuration } from "./collectionQa";
import { cancelProofreading, proofreading, proofreadingHoldsOpenBook, proofreadingRunning } from "./proofreading";
import { checkingProgress, type CheckingProgress } from "./stores";
import type { CollectionQaSnapshot } from "./types/collectionQa";
import type { ProofreadingSnapshot } from "./types/proofreading";

export type StripProgress = Pick<CheckingProgress, "running" | "percent" | "label" | "state">;

/** #505: the same strip for a proofreading run: "Proofreading · 3/66 books ·
 *  Reading chapters 4 to 6". Since #528 it holds the app only while the open
 *  book is one the run has still to read; for any other book the same line is
 *  shown by App as a notice that holds nothing. */
export function proofreadingStripProgress(snapshot: ProofreadingSnapshot): StripProgress {
  const parts = [`Proofreading · ${snapshot.completedBooks}/${snapshot.totalBooks} books`];
  if (snapshot.state === "cancelling") parts.push("cancelling");
  else if (snapshot.paused) parts.push("paused");
  else if (snapshot.stage) parts.push(snapshot.stage);
  return {
    running: true,
    percent: Math.max(0, Math.min(100, Math.round(snapshot.percent))),
    label: parts.join(" · "),
    state: snapshot.state === "cancelling" ? "cancelling" : "running",
  };
}

/** The strip's line once a proofreading run has stopped, by how it stopped. */
export function proofreadingFinishedLabel(snapshot: ProofreadingSnapshot | null): string {
  if (snapshot?.state === "cancelled") return "Proofreading cancelled";
  if (snapshot?.state === "failed") return `Proofreading stopped${snapshot.error ? `: ${snapshot.error}` : ""}`;
  return "Proofreading finished";
}

/** What the strip shows for an active run: "Collection QA · 3/66 books ·
 *  about 40 min left", the job's own percent, "cancelling" while it is. */
export function collectionStripProgress(snapshot: CollectionQaSnapshot): StripProgress {
  const parts = [`Collection QA · ${snapshot.completedBooks}/${snapshot.totalBooks} books`];
  if (snapshot.state === "cancelling") parts.push("cancelling");
  else if (snapshot.paused) parts.push("paused");
  else if (snapshot.estimatedRemainingSeconds !== null && snapshot.estimatedRemainingSeconds !== undefined) {
    parts.push(`about ${formatDuration(snapshot.estimatedRemainingSeconds)} left`);
  }
  return {
    running: true,
    percent: Math.max(0, Math.min(100, Math.round(snapshot.percent))),
    label: parts.join(" · "),
    state: snapshot.state === "cancelling" ? "cancelling" : "running",
  };
}

/** The strip's line once the run has stopped, by how it stopped. */
export function collectionFinishedLabel(snapshot: CollectionQaSnapshot | null): string {
  if (snapshot?.state === "cancelled") return "Collection QA cancelled";
  if (snapshot?.state === "failed") return `Collection QA failed${snapshot.error ? `: ${snapshot.error}` : ""}`;
  return "Collection QA finished";
}

/** Keep the strip in step with the run for as long as the app lives: while a
 *  run is active the strip is held (checkingProgress.running is what holds
 *  editing, alignment and AI review) and shows the run's own progress; when
 *  it stops, the hold is released with a line saying how. Returns the
 *  unsubscriber. */
export function bindCollectionStrip(): () => void {
  let held = false;
  const stopRunning = collectionQaRunning.subscribe((running) => {
    const snapshot = get(collectionQa);
    if (running && snapshot) {
      held = true;
      checkingProgress.update((p) => ({ ...p, ...collectionStripProgress(snapshot) }));
    } else if (!running && held) {
      held = false;
      // state stays "succeeded" whatever the outcome: the failed/cancelled
      // notice rows offer Retry, which re-runs a chapter job by id, not this run.
      checkingProgress.update((p) => ({ ...p, running: false, label: collectionFinishedLabel(snapshot), state: "succeeded" }));
    }
  });
  const stopSnapshot = collectionQa.subscribe((snapshot) => {
    if (held && snapshot && get(collectionQaRunning)) {
      checkingProgress.update((p) => ({ ...p, ...collectionStripProgress(snapshot) }));
    }
  });
  // #505: a proofreading run holds the strip the same way. The engine never
  // runs the two at once, so they do not compete for it.
  // #528: but only while the open book is one the run has still to read (it
  // is waiting or being read). A book the run has finished, and one that was
  // never in it, are open for work while the run goes on with the others.
  let proofreadingHeld = false;
  const stopProofreadingRunning = proofreadingHoldsOpenBook.subscribe((holds) => {
    const snapshot = get(proofreading);
    if (holds && snapshot) {
      proofreadingHeld = true;
      checkingProgress.update((p) => ({ ...p, ...proofreadingStripProgress(snapshot) }));
    } else if (!holds && proofreadingHeld) {
      proofreadingHeld = false;
      // Let go because the run stopped, or because it goes on and this book
      // is no longer its own (it was finished, or another book was opened).
      // Judged by the snapshot: proofreadingRunning is set just after it.
      const goesOn = Boolean(snapshot) && ["queued", "running", "cancelling"].includes(snapshot!.state);
      checkingProgress.update((p) => (goesOn
        ? { ...p, running: false, label: "", state: "idle" }
        : { ...p, running: false, label: proofreadingFinishedLabel(snapshot), state: "succeeded" }));
    }
  });
  const stopProofreadingSnapshot = proofreading.subscribe((snapshot) => {
    if (proofreadingHeld && snapshot && get(proofreadingRunning) && get(proofreadingHoldsOpenBook)) {
      checkingProgress.update((p) => ({ ...p, ...proofreadingStripProgress(snapshot) }));
    }
  });
  return () => { stopRunning(); stopSnapshot(); stopProofreadingRunning(); stopProofreadingSnapshot(); };
}

/** The strip's Cancel: the collection job or the proofreading run while one
 *  runs, else the check job the caller holds. Says which it reached. */
export async function cancelStripJob(
  activeJobId: string, cancelCheckJob: (jobId: string) => Promise<void>,
): Promise<"collection" | "proofreading" | "checks" | "none"> {
  if (get(collectionQaRunning)) {
    await cancelCollectionQa();
    return "collection";
  }
  if (get(proofreadingRunning)) {
    await cancelProofreading();
    return "proofreading";
  }
  if (!activeJobId) return "none";
  await cancelCheckJob(activeJobId);
  return "checks";
}
