import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { get } from "svelte/store";

const api = vi.hoisted(() => ({ proofreadingReport: vi.fn(), proofreadingRows: vi.fn() }));

vi.mock("../../api/bridgeClient", () => ({ bridge: api }));

import ProofreadingReviewTab from "../ProofreadingReviewTab.svelte";
import { proofreadingRecord, stopProofreading } from "../../proofreading";
import {
  proofreadingPlace, proofreadingTarget, sameVerse, showProofreadingTab,
} from "../../proofreadingPanelUi";
import { setSidePanel, sidePanels } from "../../editorPrefs";
import { reviewTabRequest } from "../../stores";
import type { ProofreadingReport, ProofreadingRow } from "../../types/proofreading";

function finding(id: string, overrides: Partial<ProofreadingRow> = {}): ProofreadingRow {
  return { id, book: "TIT", chapter: "1", verse: "1", issueType: "Possible typo", category: "Typo",
    severity: "Low", confidence: "Medium", original: `original ${id}`, suggested: "", explanation: `why ${id}`,
    referenceNote: "", decisionNeeded: "No", location: "Verse text", anchor: "", ...overrides };
}

function report(read = true): ProofreadingReport {
  return {
    books: [
      read
        ? { bookId: "tit", bookName: "Titus", state: "done", completedAt: "2026-11-27T05:10:00Z", findings: 4,
            bySeverity: { High: 1, Medium: 0, Low: 3 }, reference: "esv", model: "gpt-test", reported: 5, unplaced: 1,
            overlapping: 0, notes: [] }
        : { bookId: "tit", bookName: "Titus", state: "notRun" },
      { bookId: "jdg", bookName: "Judges", state: "notRun" },
    ],
    booksRead: read ? 1 : 0, totalBooks: 2, findings: read ? 4 : 0, bySeverity: { High: 1, Medium: 0, Low: 3 },
    byIssueType: {}, usage: {}, outputFolder: "", files: {}, note: "Every row is a proposal. No Scripture was changed.",
  };
}

const ROWS = [
  finding("intro", { chapter: "Intro", verse: "", location: "Introduction" }),
  finding("a", { verse: "1", severity: "High", suggested: "better a" }),
  finding("b", { verse: "3" }),
  finding("c", { chapter: "2", verse: "8" }),
];

function mount(props: Record<string, unknown> = {}) {
  const onNavigate = vi.fn();
  const utils = render(ProofreadingReviewTab, { props: {
    bookId: "tit", chapter: "1", verse: "3", active: true, onNavigate, ...props } });
  return { ...utils, onNavigate };
}

const here = () => screen.getByRole("region", { name: "Proofreading findings on this verse" });
/** The two lists are drawn once the report has been read. */
const ready = () => screen.findByRole("region", { name: "Proofreading findings on this verse" });
const whole = () => screen.getByRole("region", { name: "Proofreading findings in this book" });

// #528: the Review panel's Proofreading tab. The open book's report, the
// selected verse's findings first, each reference a way to its verse.
// Reading only: no status, no Apply.
describe("ProofreadingReviewTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.proofreadingReport.mockResolvedValue(report());
    api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: ROWS });
  });
  afterEach(() => { stopProofreading(); });

  it("reads nothing until the tab is on screen, then the open book's report", async () => {
    const { component } = mount({ active: false });
    await Promise.resolve();
    expect(api.proofreadingReport).not.toHaveBeenCalled();
    expect(api.proofreadingRows).not.toHaveBeenCalled();
    await component.$set({ active: true });
    await waitFor(() => expect(api.proofreadingRows).toHaveBeenCalledWith("tit"));
    expect(await screen.findByText("4 findings in TIT")).toBeInTheDocument();
    expect(screen.getByText("Every row is a proposal. No Scripture was changed.")).toBeInTheDocument();
  });

  it("lists the selected verse's findings first, then the whole book's, and marks the verse's own", async () => {
    mount();
    await ready();
    expect(within(here()).getByText("original b")).toBeInTheDocument();
    expect(within(here()).getByRole("heading", { level: 4 })).toHaveTextContent("On TIT 1:3 1");
    expect(within(here()).queryByText("original a")).toBeNull();
    expect(within(whole()).getByRole("heading", { level: 4 })).toHaveTextContent("The whole book 4");
    for (const id of ["intro", "a", "b", "c"]) expect(within(whole()).getByText(`original ${id}`)).toBeInTheDocument();
    expect(within(whole()).getByText("original b").closest("article")?.getAttribute("aria-current")).toBe("true");
    expect(within(whole()).getByText("original a").closest("article")?.getAttribute("aria-current")).toBeNull();
    // A card carries the finding's words and nothing to act on it with.
    const card = within(whole()).getByText("original a").closest("article") as HTMLElement;
    expect(card).toHaveTextContent("better a");
    expect(card).toHaveTextContent("why a");
    expect(within(card).getAllByRole("button")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: /apply|accept|ignore|reject/i })).toBeNull();
  });

  it("follows the editor's verse without reading the book again", async () => {
    const { component } = mount();
    await ready();
    await component.$set({ verse: "1" });
    expect(within(here()).getByText("original a")).toBeInTheDocument();
    expect(within(here()).queryByText("original b")).toBeNull();
    await component.$set({ chapter: "2", verse: "5" });
    expect(within(here()).getByText("Nothing was found on this verse.")).toBeInTheDocument();
    await component.$set({ verse: "8" });
    expect(within(here()).getByText("original c")).toBeInTheDocument();
    expect(api.proofreadingRows).toHaveBeenCalledTimes(1);
  });

  it("opens a finding's verse from its reference, and an introduction's finding at the top of chapter 1", async () => {
    const { onNavigate } = mount();
    await ready();
    await fireEvent.click(within(whole()).getByRole("button", { name: "2:8" }));
    expect(onNavigate).toHaveBeenLastCalledWith("TIT", "2", "8");
    await fireEvent.click(within(whole()).getByRole("button", { name: "Intro" }));
    expect(onNavigate).toHaveBeenLastCalledWith("TIT", "1", "");
  });

  it("filters by severity, in both lists", async () => {
    mount({ verse: "1" });
    await ready();
    await fireEvent.change(screen.getByRole("combobox", { name: "Severity" }), { target: { value: "Low" } });
    expect(within(here()).getByText("No Low finding on this verse.")).toBeInTheDocument();
    expect(within(whole()).getByRole("heading", { level: 4 })).toHaveTextContent("The whole book 3");
    expect(within(whole()).queryByText("original a")).toBeNull();
  });

  it("pages a long book fifty at a time", async () => {
    api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {},
      rows: Array.from({ length: 120 }, (_, i) => finding(`n${i}`, { chapter: "3", verse: String(i + 1) })) });
    mount();
    await screen.findByText("showing 50 of 120");
    expect(within(whole()).getAllByRole("article")).toHaveLength(50);
    await fireEvent.click(screen.getByRole("button", { name: "Show 50 more" }));
    expect(within(whole()).getAllByRole("article")).toHaveLength(100);
    await fireEvent.click(screen.getByRole("button", { name: "Show 20 more" }));
    expect(within(whole()).getAllByRole("article")).toHaveLength(120);
    expect(screen.queryByRole("button", { name: /Show \d+ more/ })).toBeNull();
  });

  it("says the reading's details behind the info icon", async () => {
    mount();
    const about = await screen.findByRole("button", { name: "About this reading" });
    await fireEvent.mouseEnter(about);
    expect(screen.getByRole("tooltip")).toHaveTextContent(/^4 findings · read .* · against esv · gpt-test\. The reader reported 5; 1 not found/);
    await fireEvent.mouseLeave(about);
  });

  it("says a book has not been proofread, and where a reading is started", async () => {
    api.proofreadingReport.mockResolvedValue(report(false));
    api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: [] });
    mount();
    expect(await screen.findByText("TIT has not been proofread.")).toBeInTheDocument();
    expect(screen.getByText(/started from the project dashboard/)).toBeInTheDocument();
    expect(screen.queryByRole("article")).toBeNull();
  });

  it("says when the report could not be read, and reads it again on Try again", async () => {
    api.proofreadingRows.mockRejectedValueOnce(new Error("The engine did not answer."));
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("The engine did not answer.");
    await fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await ready();
    expect(within(here()).getByText("original b")).toBeInTheDocument();
  });

  it("reads the report again when a proofreading run has stopped", async () => {
    mount();
    await ready();
    api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: [finding("new", { verse: "3" })] });
    proofreadingRecord.set(report());
    await waitFor(() => expect(within(here()).getByText("original new")).toBeInTheDocument());
    expect(api.proofreadingRows).toHaveBeenCalledTimes(2);
  });
});

describe("proofreadingPanelUi", () => {
  it("knows a finding is on a verse that holds its number", () => {
    expect(sameVerse("3", "3")).toBe(true);
    expect(sameVerse("4", "3-5")).toBe(true);
    expect(sameVerse("3", "3a")).toBe(true);
    expect(sameVerse("3-4", "4")).toBe(true);
    expect(sameVerse("3", "30")).toBe(false);
    expect(sameVerse("13", "1-3")).toBe(false);
    expect(sameVerse("", "3")).toBe(false);
    expect(sameVerse("3", "")).toBe(false);
  });

  it("names an introduction's finding and opens it at the top of chapter 1", () => {
    expect(proofreadingPlace({ chapter: "Intro", verse: "" })).toBe("Intro");
    expect(proofreadingPlace({ chapter: "2", verse: "8" })).toBe("2:8");
    expect(proofreadingTarget({ chapter: "intro", verse: "" })).toEqual({ chapter: "1", verse: "" });
    expect(proofreadingTarget({ chapter: "2", verse: "8" })).toEqual({ chapter: "2", verse: "8" });
  });

  it("opens the Review column and asks for the Proofreading tab", () => {
    setSidePanel("review", { open: false });
    reviewTabRequest.set(null);
    showProofreadingTab();
    expect(get(sidePanels).review.open).toBe(true);
    expect(get(reviewTabRequest)).toBe("proofread");
    reviewTabRequest.set(null);
  });
});
