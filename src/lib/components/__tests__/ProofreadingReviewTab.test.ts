import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { get } from "svelte/store";

const api = vi.hoisted(() => ({ proofreadingReport: vi.fn(), proofreadingRows: vi.fn(), proofreadingDecide: vi.fn() }));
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
    // a proposal for a verse's own words; Reject on every finding. Nothing
    // applies a finding in one click, and nothing is rejected yet.
    expect(screen.queryByText(/No Scripture was changed/)).toBeNull();
    expect(within(chapterList()).getAllByRole("button", { name: "Accept" })).toHaveLength(1);
    expect(within(within(chapterList()).getByText("original a").closest("article") as HTMLElement)
      .getByRole("button", { name: "Accept" })).toBeEnabled();
    expect(within(chapterList()).getAllByRole("button", { name: "Reject" })).toHaveLength(3);
    expect(screen.queryByRole("button", { name: /apply/i })).toBeNull();
    expect(screen.queryByRole("region", { name: "Rejected proofreading findings" })).toBeNull();
  });

  // Joel, 2026-11-30: a card had so much on it that the issue and the fix
  // were lost. At rest it is those, two lines of the reason and the buttons;
  // the rest opens on More. The buttons are the app's standard ones.
  it("keeps a card to the issue and the fix, with the rest behind More", async () => {
    mount();
    await ready();
    const card = within(chapterList()).getByText("original intro").closest("article") as HTMLElement;
    const reason = within(card).getByText("why intro");
    expect(reason.classList.contains("clamped")).toBe(true);
    expect(within(card).queryByText(/confidence Medium/)).toBeNull();
    const more = within(card).getByRole("button", { name: "More" });
    expect(more.getAttribute("aria-expanded")).toBe("false");

    await fireEvent.click(more);
    expect(within(card).getByText("Introduction · confidence Medium")).toBeInTheDocument();
    expect(reason.classList.contains("clamped")).toBe(false);
    const less = within(card).getByRole("button", { name: "Less" });
    expect(less.getAttribute("aria-expanded")).toBe("true");
    // One card's More is its own: the next card is as it was.
    const other = within(chapterList()).getByText("original a").closest("article") as HTMLElement;
    expect(within(other).getByRole("button", { name: "More" }).getAttribute("aria-expanded")).toBe("false");
    await fireEvent.click(less);
    expect(within(card).queryByText(/confidence Medium/)).toBeNull();

    // Accept and Reject are the app's own small buttons, green and red.
    const classes = (name: string) => [...within(other).getByRole("button", { name }).classList];
    expect(classes("Accept")).toEqual(expect.arrayContaining(["ui-btn", "small", "success"]));
    expect(classes("Reject")).toEqual(expect.arrayContaining(["ui-btn", "small", "danger"]));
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

    // Joel for the team, 2026-12-01: Accept wherever the text has an editor.
    it("offers Accept on an introduction's finding, goes to chapter 1 and asks the introduction's own editor", async () => {
      const { lineProposalRequest } = await import("../../proofreadingAccept");
      api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: [
        finding("intro", { chapter: "Intro", verse: "", location: "Introduction", suggested: "better intro" }),
        finding("c", { chapter: "2", verse: "8" }),
      ] });
      const asked: string[] = [];
      const stop = lineProposalRequest.subscribe((request) => {
        if (!request) return;
        asked.push(`${request.kind}:${request.row.id}`);
        lineProposalRequest.set(null);
        request.answer({ opened: true, replaced: true, message: "The proposal is in the introduction line, selected." });
      });
      try {
        const { onNavigate } = mount({ chapter: "2", verse: "8" });
        await ready();
        await fireEvent.click(showAll());
        await fireEvent.click(within(cardOf("intro")).getByRole("button", { name: "Accept" }));
        // The introduction is shown above chapter 1: the editor goes there first.
        await waitFor(() => expect(onNavigate).toHaveBeenCalledWith("TIT", "1", ""));
        await waitFor(() => expect(asked).toEqual(["introduction:intro"]));
        expect(await within(cardOf("intro")).findByRole("status")).toHaveTextContent(/proposal is in the introduction line/);
        // Nothing of a verse was opened.
        expect(get(editingVerse)).toBe("");
      } finally {
        stop();
      }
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

  // Joel, 2026-11-30: Reject sets a finding aside. It leaves the lists and
  // the counts and is kept in a Rejected list, from which it can be restored.
  describe("Reject", () => {
    const rejectedList = () => screen.getByRole("region", { name: "Rejected proofreading findings" });
    const cardIn = (list: HTMLElement, id: string) => within(list).getByText(`original ${id}`).closest("article") as HTMLElement;
    const answer = (rejected: string[]) => ({ bookId: "tit", findingId: "", decision: "rejected", rejected });

    it("moves a finding out of the list and the count into the Rejected list, and restores it", async () => {
      api.proofreadingDecide.mockResolvedValueOnce(answer(["b"])).mockResolvedValueOnce(answer([]));
      mount();
      await ready();
      expect(screen.getByText("3 findings in chapter 1")).toBeInTheDocument();
      await fireEvent.click(within(cardIn(chapterList(), "b")).getByRole("button", { name: "Reject" }));
      await waitFor(() => expect(api.proofreadingDecide).toHaveBeenCalledWith("b", "rejected"));
      await waitFor(() => expect(screen.getByText("2 findings in chapter 1")).toBeInTheDocument());
      expect(cards(chapterList())).toEqual(["original intro", "original a"]);

      // Folded at the foot until asked for, with its count.
      const toggle = within(rejectedList()).getByRole("button", { name: /^Rejected 1/ });
      expect(toggle.getAttribute("aria-expanded")).toBe("false");
      expect(within(rejectedList()).queryByRole("article")).toBeNull();
      await fireEvent.click(toggle);
      const card = cardIn(rejectedList(), "b");
      expect(within(card).getByText("Rejected")).toBeInTheDocument();
      expect(within(card).queryByRole("button", { name: /Accept|Reject/ })).toBeNull();

      await fireEvent.click(within(card).getByRole("button", { name: "Restore" }));
      await waitFor(() => expect(api.proofreadingDecide).toHaveBeenLastCalledWith("b", "restored"));
      await waitFor(() => expect(screen.getByText("3 findings in chapter 1")).toBeInTheDocument());
      expect(cards(chapterList())).toEqual(["original intro", "original a", "original b"]);
      expect(screen.queryByRole("region", { name: "Rejected proofreading findings" })).toBeNull();
    });

    it("shows the findings rejected earlier as rejected when the report is read, in every scope and count", async () => {
      api.proofreadingRows.mockResolvedValue({ bookId: "tit", files: {}, rows: ROWS, rejected: ["a", "d"] });
      mount({ verse: "1" });
      await ready();
      expect(screen.getByText("2 findings in chapter 1")).toBeInTheDocument();
      expect(cards(chapterList())).toEqual(["original intro", "original b"]);
      expect(within(rejectedList()).getByRole("button", { name: /^Rejected 1 in chapter 1/ })).toBeInTheDocument();
      // The dropdown's numbers are of what is open.
      await fireEvent.click(screen.getByRole("button", { name: /^Severity: Every severity/ }));
      expect(screen.getByRole("option", { name: /^High/ })).toHaveTextContent(/High\s*0/);
      await fireEvent.click(screen.getByRole("option", { name: /^Every severity/ }));
      await fireEvent.click(showAll());
      expect(screen.getByText("3 findings in the whole book")).toBeInTheDocument();
      expect(cards(bookList())).toEqual(["original intro", "original b", "original c"]);
      expect(within(verseList()).getByText("Nothing was found on this verse.")).toBeInTheDocument();
      expect(within(rejectedList()).getByRole("button", { name: /^Rejected 2 in the whole book/ })).toBeInTheDocument();
    });

    it("says so on the card when the engine refuses, and leaves the finding where it was", async () => {
      api.proofreadingDecide.mockRejectedValue(new Error("Your role cannot change the text, alignments or decisions."));
      mount();
      await ready();
      await fireEvent.click(within(cardIn(chapterList(), "b")).getByRole("button", { name: "Reject" }));
      expect(await within(cardIn(chapterList(), "b")).findByRole("status")).toHaveTextContent(
        "Not rejected: Your role cannot change the text, alignments or decisions.");
      expect(screen.getByText("3 findings in chapter 1")).toBeInTheDocument();
    });

    it("is not offered while a run holds the app, or in a Review panel moved to its own window", async () => {
      checkingProgress.set({ running: true, percent: 0, label: "", jobId: "", state: "running", error: "", scope: "chapter" } as never);
      const first = mount();
      await ready();
      for (const button of screen.getAllByRole("button", { name: "Reject" })) expect(button).toBeDisabled();
      first.unmount();
      checkingProgress.set({ running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter" } as never);
      mount({ canEdit: false });
      await ready();
      expect(screen.queryByRole("button", { name: "Reject" })).toBeNull();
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
