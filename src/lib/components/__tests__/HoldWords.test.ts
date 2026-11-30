import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/svelte";
import { get } from "svelte/store";

const { editHeading } = vi.hoisted(() => ({ editHeading: vi.fn() }));
vi.mock("../../api/bridgeClient", () => ({ bridge: { editHeading } }));

import HeadingRow from "../HeadingRow.svelte";
import { PROOFREADING_HOLD, waitWords } from "../../holdWords";
import { proofreadingRunning } from "../../proofreading";
import { checkingProgress } from "../../stores";

const idle = { running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter" } as const;

// #528: testers met "Wait for background checking to finish" on Edit and Align
// while a proofreading run held the app, and took it for a fault. A held
// control now names the run. What is held is unchanged.
describe("what a held control says", () => {
  beforeEach(() => {
    proofreadingRunning.set(false);
    checkingProgress.set({ ...idle });
  });
  afterEach(() => {
    cleanup();
    proofreadingRunning.set(false);
    checkingProgress.set({ ...idle });
  });

  it("names the proofreading run while one is active, and is as it was otherwise", () => {
    expect(get(waitWords)).toBe("Wait for background checking to finish");
    proofreadingRunning.set(true);
    expect(get(waitWords)).toBe(PROOFREADING_HOLD);
    expect(PROOFREADING_HOLD).toBe("A proofreading run is in progress: wait for it or cancel it");
    proofreadingRunning.set(false);
    expect(get(waitWords)).toBe("Wait for background checking to finish");
  });

  it("says so on a held Edit, and still holds it", async () => {
    // As collectionStrip does during a run: the same flag a check job sets.
    checkingProgress.set({ ...idle, running: true });
    proofreadingRunning.set(true);
    render(HeadingRow, { props: { chapter: "3", verse: "1", index: 0, heading: { tag: "s", text: "A heading" } } });
    const edit = screen.getByRole("button", { name: /^Edit the .+: A heading$/ });
    expect(edit).toBeDisabled();
    await fireEvent.mouseEnter(edit);
    expect(screen.getByRole("tooltip")).toHaveTextContent(
      "A proofreading run is in progress: wait for it or cancel it before editing");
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
