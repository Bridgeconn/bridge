import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { get } from "svelte/store";

// #528: the Review panel has a Proofreading tab beside Greek Room, Core
// check, Language QA and AI review. It shows the open book's proofreading
// report, read-only, and is where a row of a proofreading report lands.
const { proofreadingReport, proofreadingRows, known } = vi.hoisted(() => ({
  proofreadingReport: vi.fn(),
  proofreadingRows: vi.fn(),
  known: {} as Record<string, unknown>,
}));

vi.mock("../../api/bridgeClient", () => ({
  // Everything else the panel calls on mount resolves to an empty answer.
  bridge: new Proxy(known, {
    get: (target, name: string) => {
      if (name === "proofreadingReport") return proofreadingReport;
      if (name === "proofreadingRows") return proofreadingRows;
      if (name === "runVerseChecks") return vi.fn().mockResolvedValue([]);
      if (!(name in target)) target[name] = vi.fn().mockResolvedValue({ items: [] });
      return target[name];
    },
  }),
}));

import ReviewPanel from "../ReviewPanel.svelte";
import { currentChapter, project, reviewTabRequest, selectedVerse, verseKey, verseTexts } from "../../stores";
import { setSidePanel, sidePanels } from "../../editorPrefs";
import { showProofreadingTab } from "../../proofreadingPanelUi";
import { stopProofreading } from "../../proofreading";
import type { ProofreadingRow } from "../../types/proofreading";

function finding(id: string, overrides: Partial<ProofreadingRow> = {}): ProofreadingRow {
  return { id, book: "TIT", chapter: "1", verse: "6", issueType: "Possible typo", category: "Typo",
    severity: "Low", confidence: "Medium", original: `original ${id}`, suggested: "", explanation: "",
    referenceNote: "", decisionNeeded: "No", location: "Verse text", anchor: "", ...overrides };
}

describe("ReviewPanel Proofreading tab (#528)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    project.set({ path: "/p/tit", bookId: "tit" } as never);
    currentChapter.set("1");
    verseTexts.set({ [verseKey("1", "6")]: "ഒരു വാക്യം." });
    selectedVerse.set("6");
    reviewTabRequest.set(null);
    proofreadingReport.mockResolvedValue({
      books: [{ bookId: "tit", bookName: "Titus", state: "done", findings: 3, completedAt: "2026-11-27T05:10:00Z" }],
      booksRead: 1, totalBooks: 1, findings: 3, bySeverity: {}, byIssueType: {}, usage: {}, outputFolder: "", files: {},
      note: "Every row is a proposal. No Scripture was changed.",
    });
    proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: [
      finding("x"), finding("y", { severity: "High" }), finding("z", { chapter: "2", verse: "1" }),
    ] });
  });
  afterEach(() => {
    selectedVerse.set(null);
    reviewTabRequest.set(null);
    stopProofreading();
  });

  it("is the last tab, reads nothing until it is shown, and counts the selected verse's findings once it is", async () => {
    render(ReviewPanel);
    const tab = screen.getByRole("tab", { name: /Proofreading/ });
    expect(screen.getAllByRole("tab").at(-1)).toBe(tab);
    expect(tab.getAttribute("aria-selected")).toBe("false");
    await Promise.resolve();
    expect(proofreadingRows).not.toHaveBeenCalled();
    expect(tab.querySelector(".tab-count")).toBeNull();

    await fireEvent.click(tab);
    expect(tab.getAttribute("aria-selected")).toBe("true");
    await waitFor(() => expect(proofreadingRows).toHaveBeenCalledWith("tit"));
    // It opens on the editor's chapter: chapter 1's two, not chapter 2's one.
    const here = await screen.findByRole("region", { name: "Proofreading findings in this chapter" });
    expect(await within(here).findByText("original x")).toBeInTheDocument();
    expect(within(here).getByText("original y")).toBeInTheDocument();
    expect(within(here).queryByText("original z")).toBeNull();
    expect(screen.getByText("2 findings in chapter 1")).toBeInTheDocument();
    await waitFor(() => expect(tab.querySelector(".tab-count")?.textContent).toBe("2"));
    // The count stays on the tab when another tab is looked at.
    await fireEvent.click(screen.getByRole("tab", { name: /Greek Room/ }));
    expect(tab.querySelector(".tab-count")?.textContent).toBe("2");
  });

  it("is where a row of a proofreading report lands: the column opens on this tab", async () => {
    render(ReviewPanel);
    setSidePanel("review", { open: false });
    showProofreadingTab();
    await waitFor(() => expect(screen.getByRole("tab", { name: /Proofreading/ }).getAttribute("aria-selected")).toBe("true"));
    expect(get(sidePanels).review.open).toBe(true);
    expect(get(reviewTabRequest)).toBeNull();
    expect(await screen.findByText("2 findings in chapter 1")).toBeInTheDocument();
  });

  it("opens another finding's verse through the panel's navigation", async () => {
    const onNavigate = vi.fn();
    render(ReviewPanel, { props: { onNavigate } });
    await fireEvent.click(screen.getByRole("tab", { name: /Proofreading/ }));
    await fireEvent.click(await screen.findByRole("button", { name: "Show all" }));
    await fireEvent.click(screen.getByRole("button", { name: "2:1" }));
    expect(onNavigate).toHaveBeenCalledWith("TIT", "2", "1");
  });
});
