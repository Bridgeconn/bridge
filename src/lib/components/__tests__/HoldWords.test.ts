import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/svelte";
import { get } from "svelte/store";

const { editHeading } = vi.hoisted(() => ({ editHeading: vi.fn() }));
vi.mock("../../api/bridgeClient", () => ({ bridge: { editHeading } }));

import HeadingRow from "../HeadingRow.svelte";
import { PROOFREADING_HOLD, waitWords } from "../../holdWords";
import { proofreading, proofreadingRunning } from "../../proofreading";
import { checkingProgress, project } from "../../stores";
import type { ProofreadingSnapshot } from "../../types/proofreading";

/** A run in progress in which `bookId` is at `state`. */
function run(bookId: string, state: "pending" | "running" | "done"): ProofreadingSnapshot {
  return { jobId: "prj-1", state: "running", paused: false, stage: "Reading", halted: false, collectionPath: "/p",
    reference: "esv", totalBooks: 2, completedBooks: 0, percent: 10, currentBook: null, findings: 0, usage: {},
    elapsedSeconds: 1, estimatedRemainingSeconds: null, error: null, createdAt: null, finishedAt: null,
    books: [{ bookId, bookName: bookId, path: `/p/${bookId}`, state, elapsedSeconds: null, findings: 0, bySeverity: {},
      chunksDone: 0, chunksTotal: 0, usage: {}, error: null, note: null, completedAt: null }] };
}

function hold(bookId: string, state: "pending" | "running" | "done"): void {
  project.set({ path: "/p/tit", bookId: "tit" } as never);
  proofreading.set(run(bookId, state));
  proofreadingRunning.set(true);
}

const idle = { running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter" } as const;

// #528: testers met "Wait for background checking to finish" on Edit and Align
// while a proofreading run held the app, and took it for a fault. A held
// control now names the run. What is held is unchanged.
describe("what a held control says", () => {
  const reset = () => {
    proofreading.set(null);
    proofreadingRunning.set(false);
    project.set(null);
    checkingProgress.set({ ...idle });
  };
  beforeEach(reset);
  afterEach(() => { cleanup(); reset(); });

  it("names the proofreading run while it has the open book still to read, and is as it was otherwise", () => {
    expect(get(waitWords)).toBe("Wait for background checking to finish");
    hold("tit", "running");
    expect(get(waitWords)).toBe(PROOFREADING_HOLD);
    expect(PROOFREADING_HOLD).toBe("This book is still to be read by the proofreading run: wait for it or cancel the run");
    // The run has read the open book, or is reading another: these are not its words to say.
    hold("tit", "done");
    expect(get(waitWords)).toBe("Wait for background checking to finish");
    hold("jdg", "running");
    expect(get(waitWords)).toBe("Wait for background checking to finish");
  });

  it("says so on a held Edit, and still holds it", async () => {
    // As collectionStrip does during a run: the same flag a check job sets.
    checkingProgress.set({ ...idle, running: true });
    hold("tit", "pending");
    render(HeadingRow, { props: { chapter: "3", verse: "1", index: 0, heading: { tag: "s", text: "A heading" } } });
    const edit = screen.getByRole("button", { name: /^Edit the .+: A heading$/ });
    expect(edit).toBeDisabled();
    await fireEvent.mouseEnter(edit);
    expect(screen.getByRole("tooltip")).toHaveTextContent(
      "This book is still to be read by the proofreading run: wait for it or cancel the run before editing");
    await fireEvent.mouseLeave(edit);
  });

  it("keeps the old words for an ordinary check", async () => {
    checkingProgress.set({ ...idle, running: true });
    render(HeadingRow, { props: { chapter: "3", verse: "1", index: 0, heading: { tag: "s", text: "A heading" } } });
    const edit = screen.getByRole("button", { name: /^Edit the .+: A heading$/ });
    await fireEvent.mouseEnter(edit);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Wait for background checking to finish before editing");
    await fireEvent.mouseLeave(edit);
  });
});
