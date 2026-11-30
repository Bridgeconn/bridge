import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { get } from "svelte/store";

const api = vi.hoisted(() => ({ proofreadingReport: vi.fn(), proofreadingRows: vi.fn() }));
const reveal = vi.hoisted(() => ({ revealProofreadingText: vi.fn(), clearProofreadingHighlight: vi.fn() }));

vi.mock("../../api/bridgeClient", () => ({ bridge: api }));
vi.mock("../../proofreadingReveal", () => reveal);

import ProofreadingReviewTab from "../ProofreadingReviewTab.svelte";
import { proofreadingRecord, stopProofreading } from "../../proofreading";
import {
  proofreadingArrivals, proofreadingPlace, proofreadingTarget, sameVerse, showProofreadingTab,
} from "../../proofreadingPanelUi";
import { setSidePanel, sidePanels } from "../../editorPrefs";
import { checkingProgress, currentChapter, reviewTabRequest, selectedVerse, verseTexts } from "../../stores";
import { cancelVerseEdit, editText, editingVerse } from "../../verseEditor";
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
        ? { bookId: "tit", bookName: "Titus", state: "done", completedAt: "2026-11-27T05:10:00Z", findings: 5,
            bySeverity: { High: 1, Medium: 0, Low: 4 }, reference: "esv", model: "gpt-test", reported: 6, unplaced: 1,
            overlapping: 0, notes: [] }
        : { bookId: "tit", bookName: "Titus", state: "notRun" },
      { bookId: "jdg", bookName: "Judges", state: "notRun" },
    ],
    booksRead: read ? 1 : 0, totalBooks: 2, findings: read ? 5 : 0, bySeverity: { High: 1, Medium: 0, Low: 4 },
    byIssueType: {}, usage: {}, outputFolder: "", files: {}, note: "Every row is a proposal. No Scripture was changed.",
  };
}

const ROWS = [
  finding("intro", { chapter: "Intro", verse: "", location: "Introduction", issueType: "Style" }),
  finding("a", { verse: "1", severity: "High", suggested: "better a", issueType: "Source comparison" }),
  finding("b", { verse: "3" }),
  finding("c", { chapter: "2", verse: "8" }),
  finding("d", { chapter: "3", verse: "2", issueType: "Style" }),
];

function mount(props: Record<string, unknown> = {}) {
  const onNavigate = vi.fn().mockResolvedValue(undefined);
  const utils = render(ProofreadingReviewTab, { props: {
    bookId: "tit", chapter: "1", verse: "3", active: true, onNavigate, ...props } });
  return { ...utils, onNavigate };
}

const chapterList = () => screen.getByRole("region", { name: "Proofreading findings in this chapter" });
const verseList = () => screen.getByRole("region", { name: "Proofreading findings on this verse" });
const bookList = () => screen.getByRole("region", { name: "Proofreading findings in this book" });
/** The lists are drawn once the report has been read. */
const ready = () => screen.findByRole("region", { name: "Proofreading findings in this chapter" });
const showAll = () => screen.getByRole("button", { name: "Show all" });
const cards = (list: HTMLElement) => within(list).queryAllByRole("article").map((card) => card.querySelector(".original")?.textContent);

async function choose(filter: RegExp, option: RegExp): Promise<void> {
  await fireEvent.click(screen.getByRole("button", { name: filter }));
  await fireEvent.click(screen.getByRole("option", { name: option }));
}

// #528: the Review panel's Proofreading tab. The open book's report on the
// editor's chapter, the whole book on Show all. Reading only.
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
    await ready();
  });

  // Joel, 2026-11-30: the count, then the two filters, then Show all. It
  // opens on the chapter the editor is in; the introduction is chapter 1's.
  it("opens on the editor's chapter: its count, its findings, the selected verse's marked", async () => {
    mount();
    await ready();
    expect(screen.getByText("3 findings in chapter 1")).toBeInTheDocument();
    expect(cards(chapterList())).toEqual(["original intro", "original a", "original b"]);
    expect(within(chapterList()).getByText("original b").closest("article")?.getAttribute("aria-current")).toBe("true");
    expect(within(chapterList()).getByText("original a").closest("article")?.getAttribute("aria-current")).toBeNull();
    expect(showAll().getAttribute("aria-pressed")).toBe("false");
    // The head's order: the count, the filters, Show all last.
    const head = screen.getByText("3 findings in chapter 1").parentElement as HTMLElement;
    const order = [...head.querySelectorAll(".summary, .filter-select, .scope")].map((el) => el.className.split(" ")[0]);
    expect(order).toEqual(["summary", "filter-select", "filter-select", "ui-icon-btn"]);
    // No closing line under the list. Accept is offered only where there is
    // a proposal for a verse's own words; there is no Ignore or Reject.
    expect(screen.queryByText(/No Scripture was changed/)).toBeNull();
    expect(within(chapterList()).getAllByRole("button", { name: "Accept" })).toHaveLength(1);
    expect(within(within(chapterList()).getByText("original a").closest("article") as HTMLElement)
      .getByRole("button", { name: "Accept" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: /apply|ignore|reject/i })).toBeNull();
  });

  it("follows the editor's chapter and verse without reading the book again", async () => {
    const { component } = mount();
    await ready();
    await component.$set({ chapter: "2", verse: "8" });
    expect(screen.getByText("1 finding in chapter 2")).toBeInTheDocument();
    expect(cards(chapterList())).toEqual(["original c"]);
    await component.$set({ chapter: "4", verse: "1" });
    expect(screen.getByText("0 findings in chapter 4")).toBeInTheDocument();
    expect(within(chapterList()).getByText("Nothing was found in chapter 4. The whole book has 5 findings.")).toBeInTheDocument();
    expect(api.proofreadingRows).toHaveBeenCalledTimes(1);
  });

  it("shows the whole book on Show all, the selected verse's findings first, and goes back", async () => {
    mount();
    await ready();
    await fireEvent.click(showAll());
    expect(showAll().getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("5 findings in the whole book")).toBeInTheDocument();
    expect(within(verseList()).getByRole("heading", { level: 4 })).toHaveTextContent("On TIT 1:3 1");
    expect(cards(verseList())).toEqual(["original b"]);
    expect(within(bookList()).getByRole("heading", { level: 4 })).toHaveTextContent("The whole book 5");
    expect(cards(bookList())).toEqual(["original intro", "original a", "original b", "original c", "original d"]);
    await fireEvent.click(showAll());
    expect(screen.getByText("3 findings in chapter 1")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Proofreading findings on this verse" })).toBeNull();
  });

  it("filters by severity and by issue type, with each choice's count in the list", async () => {
    mount();
    await ready();
    await fireEvent.click(screen.getByRole("button", { name: /^Severity: Every severity/ }));
    expect(screen.getByRole("option", { name: /^High/ })).toHaveTextContent(/High\s*1/);
    expect(screen.getByRole("option", { name: /^Low/ })).toHaveTextContent(/Low\s*2/);
    await fireEvent.click(screen.getByRole("option", { name: /^Low/ }));
    expect(screen.getByText("2 findings in chapter 1")).toBeInTheDocument();
    expect(cards(chapterList())).toEqual(["original intro", "original b"]);
    // The issue types are the scope's own: chapter 1 has no need of chapter 3's.
    await fireEvent.click(screen.getByRole("button", { name: /^Issue type: Every issue type/ }));
    expect(screen.getAllByRole("option").map((option) => option.querySelector(".name")?.textContent))
      .toEqual(["Every issue type", "Possible typo", "Source comparison", "Style"]);
    await fireEvent.click(screen.getByRole("option", { name: /^Style/ }));
    expect(screen.getByText("1 finding in chapter 1")).toBeInTheDocument();
    expect(cards(chapterList())).toEqual(["original intro"]);
    await choose(/^Severity: Low/, /^High/);
    expect(within(chapterList()).getByText("No finding in chapter 1 matches High, Style.")).toBeInTheDocument();
    // A filter holds across the scopes.
    await choose(/^Severity: High/, /^Every severity/);
    await fireEvent.click(showAll());
    expect(cards(bookList())).toEqual(["original intro", "original d"]);
  });

  it("goes back to the editor's chapter, unfiltered, when a report row brings the reviewer here", async () => {
    mount();
    await ready();
    await fireEvent.click(showAll());
    await choose(/^Severity/, /^High/);
    expect(screen.getByText("1 finding in the whole book")).toBeInTheDocument();
    showProofreadingTab();
    await waitFor(() => expect(screen.getByText("3 findings in chapter 1")).toBeInTheDocument());
    expect(showAll().getAttribute("aria-pressed")).toBe("false");
    expect(get(proofreadingArrivals)).toBeGreaterThan(0);
    reviewTabRequest.set(null);
  });

  it("opens a finding's verse from its reference and shows its words; an introduction's finding at the top of chapter 1", async () => {
    const { onNavigate } = mount();
    await ready();
    await fireEvent.click(within(chapterList()).getByRole("button", { name: "1:1" }));
    expect(onNavigate).toHaveBeenLastCalledWith("TIT", "1", "1");
    await waitFor(() => expect(reveal.revealProofreadingText).toHaveBeenLastCalledWith(
      expect.objectContaining({ chapter: "1", verse: "1", original: "original a" })));
    await fireEvent.click(within(chapterList()).getByRole("button", { name: "Intro" }));
    expect(onNavigate).toHaveBeenLastCalledWith("TIT", "1", "");
    await waitFor(() => expect(reveal.revealProofreadingText).toHaveBeenLastCalledWith(
      expect.objectContaining({ chapter: "Intro", original: "original intro" })));
  });

  // Joel for the team, 2026-11-30: Accept opens the verse in the editor with
  // the proposal in place. The tab writes nothing; the save is the editor's.
  describe("Accept", () => {
    const idle = { running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter" } as never;
    const cardOf = (id: string) => screen.getAllByText(`original ${id}`)[0].closest("article") as HTMLElement;
    beforeEach(() => {
      cancelVerseEdit();
      checkingProgress.set(idle);
      currentChapter.set("1");
      selectedVerse.set("1");
      verseTexts.set({ "1:1": "before original a after", "1:3": "three original b" });
    });
    afterEach(() => {
      cancelVerseEdit();
      checkingProgress.set(idle);
      selectedVerse.set(null);
      verseTexts.set({});
    });

    it("opens the selected verse in the editor with the proposal in place, and says what to do next", async () => {
      const { onNavigate } = mount({ verse: "1" });
      await ready();
      await fireEvent.click(within(cardOf("a")).getByRole("button", { name: "Accept" }));
      await waitFor(() => expect(get(editingVerse)).toBe("1"));
      expect(get(editText)).toBe("before better a after");
      expect(get(verseTexts)["1:1"]).toBe("before original a after");
      expect(onNavigate).not.toHaveBeenCalled();  // the editor was on the verse already
      expect(await within(cardOf("a")).findByRole("status")).toHaveTextContent(/The proposal is in the verse, selected/);
      // With an edit in hand no other proposal can be opened over it.
      expect(within(cardOf("a")).getByRole("button", { name: "Accept" })).toBeDisabled();
    });

    it("goes to the finding's verse first when the editor is on another", async () => {
      const { onNavigate } = mount({ verse: "3" });
      await ready();
      onNavigate.mockImplementation(async (_book: string, _chapter: string, verse: string) => { selectedVerse.set(verse); });
      await fireEvent.click(within(cardOf("a")).getByRole("button", { name: "Accept" }));
      expect(onNavigate).toHaveBeenCalledWith("TIT", "1", "1");
      await waitFor(() => expect(get(editText)).toBe("before better a after"));
    });

    it("says a proposal is applied once its words are in the verse, and offers it no more", async () => {
      mount({ verse: "1" });
      await ready();
      expect(within(cardOf("a")).queryByText("Applied")).toBeNull();
      verseTexts.set({ "1:1": "before better a after", "1:3": "three original b" });
      expect(await within(cardOf("a")).findByText("Applied")).toBeInTheDocument();
      expect(within(cardOf("a")).queryByRole("button", { name: "Accept" })).toBeNull();
      // A verse edited some other way since the reading.
      verseTexts.set({ "1:1": "something else entirely", "1:3": "three original b" });
      expect(await within(cardOf("a")).findByText("Verse changed")).toBeInTheDocument();
      expect(within(cardOf("a")).queryByRole("button", { name: "Accept" })).toBeNull();
    });

    it("is not offered while a run holds the app, or in a Review panel that has no editor", async () => {
      checkingProgress.set({ ...(idle as object), running: true } as never);
      const first = mount({ verse: "1" });
      await ready();
      expect(within(cardOf("a")).getByRole("button", { name: "Accept" })).toBeDisabled();
      first.unmount();
      checkingProgress.set(idle);
      mount({ verse: "1", canEdit: false });
      await ready();
      expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    });
  });

  it("pages a long chapter fifty at a time", async () => {
    api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {},
      rows: Array.from({ length: 120 }, (_, i) => finding(`n${i}`, { chapter: "3", verse: String(i + 1) })) });
    mount({ chapter: "3", verse: "1" });
    await screen.findByText("showing 50 of 120");
    expect(within(chapterList()).getAllByRole("article")).toHaveLength(50);
    await fireEvent.click(screen.getByRole("button", { name: "Show 50 more" }));
    expect(within(chapterList()).getAllByRole("article")).toHaveLength(100);
    await fireEvent.click(screen.getByRole("button", { name: "Show 20 more" }));
    expect(within(chapterList()).getAllByRole("article")).toHaveLength(120);
    expect(screen.queryByRole("button", { name: /Show \d+ more/ })).toBeNull();
  });

  it("says the reading's details behind the info icon", async () => {
    mount();
    const about = await screen.findByRole("button", { name: "About this reading" });
    await fireEvent.mouseEnter(about);
    expect(screen.getByRole("tooltip")).toHaveTextContent(/^5 findings · read .* · against esv · gpt-test\. The reader reported 6; 1 not found/);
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
    expect(cards(chapterList())).toContain("original b");
  });

  it("reads the report again when a proofreading run has stopped", async () => {
    mount();
    await ready();
    api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: [finding("new", { verse: "3" })] });
    proofreadingRecord.set(report());
    await waitFor(() => expect(cards(chapterList())).toEqual(["original new"]));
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

  it("opens the Review column, asks for the Proofreading tab and counts the arrival", () => {
    setSidePanel("review", { open: false });
    reviewTabRequest.set(null);
    const before = get(proofreadingArrivals);
    showProofreadingTab();
    expect(get(sidePanels).review.open).toBe(true);
    expect(get(reviewTabRequest)).toBe("proofread");
    expect(get(proofreadingArrivals)).toBe(before + 1);
    reviewTabRequest.set(null);
  });
});
