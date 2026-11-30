import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";

const api = vi.hoisted(() => ({
  proofreadingStatus: vi.fn(), proofreadingStart: vi.fn(), proofreadingPause: vi.fn(), proofreadingCancel: vi.fn(),
  proofreadingPreflight: vi.fn(), proofreadingSetReference: vi.fn(), proofreadingReport: vi.fn(),
  proofreadingRows: vi.fn(), proofreadingExport: vi.fn(), pickFolder: vi.fn(), pickSavePath: vi.fn(),
  openPath: vi.fn(), collectionQaStatus: vi.fn(), paratextLinkStatus: vi.fn(), paratextRelink: vi.fn(),
  paratextRefresh: vi.fn(),
}));

vi.mock("../../api/bridgeClient", () => ({ bridge: api }));

import ProjectDashboard from "../ProjectDashboard.svelte";
import { stopCollectionQa } from "../../collectionQa";
import { startProofreading, stopProofreading } from "../../proofreading";
import type { BookProgressEntry, ProjectReport } from "../../types/finding";
import type {
  ProofreadingBook, ProofreadingPreflight, ProofreadingReport, ProofreadingReportBook, ProofreadingRow,
  ProofreadingSnapshot,
} from "../../types/proofreading";

const books = [
  { path: "/p/rut", bookId: "rut", bookName: "Ruth", missing: false, lazy: false,
    progress: { chapterCount: 4, checkedChapterCount: 4, verseCount: 85, reviewedVerseCount: 0, updatedAt: "" } },
  { path: "/p/mat", bookId: "mat", bookName: "Matthew", missing: false, lazy: true, progress: null },
] as unknown as BookProgressEntry[];

const qaReport = {
  project: "IRV", bookId: "rut", exceptionQueue: [], qaSeverityCounts: {}, needsDiscussion: [],
  publicationGate: { readyForHumanPublicationSignoff: true, criticalFindings: 0, highFindings: 0, staleAIReviews: 0, openDiscussions: 0 },
  coverage: { verses: { counts: { PASS: 1, ISSUE: 0, REVIEW_REQUIRED: 0, NOT_CHECKED: 0 }, totalVerses: 1, checkedPercent: 100 }, resources: {} },
} as unknown as ProjectReport;

function runBook(bookId: string, overrides: Partial<ProofreadingBook> = {}): ProofreadingBook {
  return { bookId, bookName: bookId === "rut" ? "Ruth" : "Matthew", path: `/p/${bookId}`, state: "pending",
    elapsedSeconds: null, findings: 0, bySeverity: {}, chunksDone: 0, chunksTotal: 0, usage: {}, error: null,
    note: null, completedAt: null, ...overrides };
}

function snapshot(overrides: Partial<ProofreadingSnapshot> = {}): ProofreadingSnapshot {
  return { jobId: "", state: "idle", paused: false, stage: "", halted: false, collectionPath: "/p/rut",
    reference: "", totalBooks: 2, completedBooks: 0, percent: 0, currentBook: null,
    books: [runBook("rut"), runBook("mat")], findings: 0, usage: {}, elapsedSeconds: 0,
    estimatedRemainingSeconds: null, error: null, createdAt: null, finishedAt: null, ...overrides };
}

const READ: ProofreadingReportBook = {
  bookId: "rut", bookName: "Ruth", state: "done", completedAt: "2026-11-27T05:10:00Z", findings: 3,
  bySeverity: { High: 1, Medium: 0, Low: 2 }, reference: "esv", model: "gpt-test", reported: 4, unplaced: 1,
  overlapping: 0, notes: [], hasReference: true,
};

function record(...read: ProofreadingReportBook[]): ProofreadingReport {
  const done = new Map(read.map((book) => [book.bookId, book]));
  return {
    books: ["rut", "mat"].map((id) => done.get(id) ?? { bookId: id, bookName: id === "rut" ? "Ruth" : "Matthew", state: "notRun" as const }),
    booksRead: read.length, totalBooks: 2, findings: read.reduce((sum, book) => sum + (book.findings ?? 0), 0),
    bySeverity: { High: 0, Medium: 0, Low: 0 }, byIssueType: {}, usage: {}, outputFolder: "", files: {},
    note: "Every row is a proposal. No Scripture was changed.",
  };
}

function preflight(overrides: Partial<ProofreadingPreflight> = {}): ProofreadingPreflight {
  const estimate = { requests: 3, inputTokens: 40000, outputTokens: 4000, cachedInputTokens: 0, estimatedCostUSD: 0.5 };
  return {
    aiReady: true, planUsage: false, model: "gpt-test", haltReason: "",
    reference: { path: "C:/bibles/esv", label: "esv", origin: "proofreading", kind: "usfm", files: "66", error: "" },
    language: { code: "ml", label: "Malayalam" },
    profile: { name: "Any language (generic profile)", code: "generic", status: "Generic" },
    toolkit: { name: "bible-qa-universal", fingerprint: "abc", pipeline: 1 }, paratextLinked: false,
    books: [
      { bookId: "rut", bookName: "Ruth", path: "/p/rut", supported: true, estimate, previous: null },
      { bookId: "mat", bookName: "Matthew", path: "/p/mat", supported: true, estimate, previous: null },
    ],
    running: false, checkRunning: false, ...overrides,
  };
}

function finding(id: string, overrides: Partial<ProofreadingRow> = {}): ProofreadingRow {
  return { id, book: "RUT", chapter: "1", verse: "1", issueType: "Possible typo", category: "Typo",
    severity: "Low", confidence: "Medium", original: "ഒരു വാക്ക്", suggested: "", explanation: "Because.",
    referenceNote: "RUT 1:1", decisionNeeded: "No", location: "Verse text", anchor: "RUT 1:1", ...overrides };
}

function mount(props: Record<string, unknown> = {}) {
  const onPreviewBook = vi.fn();
  // As App does: closing puts the shown QA report away.
  const onCloseReport = vi.fn(() => { void utils.component.$set({ report: null }); });
  const utils = render(ProjectDashboard, { props: {
    projectName: "IRV Malayalam", books, loading: false, error: "", onSelectBook: () => {}, onPreviewBook,
    onRetry: () => {}, report: qaReport, reportLoading: false, reportError: "", onCloseReport, ...props,
  } });
  return { ...utils, onPreviewBook, onCloseReport };
}

/** A dialog's Start waits for the preflight: click it once it is live. */
async function clickWhenEnabled(button: HTMLElement): Promise<void> {
  await waitFor(() => expect(button).toBeEnabled());
  await fireEvent.click(button);
}

/** A book's row in the list, by the code on its badge. */
function row(code: string): HTMLElement {
  const badge = [...document.querySelectorAll(".book-badge")].find((el) => el.textContent === code);
  return badge?.closest(".book-row") as HTMLElement;
}

// #528: a book's row carries its proofreading state as the QA icon carries
// its QA state: Proofread, then View proofreading report, which shows that
// one book's findings in the report card; Proofread again asks first.
describe("ProjectDashboard: one book's proofreading from its row (#528)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.paratextLinkStatus.mockResolvedValue({ state: "notLinked", folder: "", files: { notes: { count: 0, users: [] } }, notesIndex: null });
    api.collectionQaStatus.mockResolvedValue({ jobId: "", state: "idle", paused: false, collectionPath: "", checks: [],
      totalBooks: 2, completedBooks: 0, percent: 0, currentBook: null, books: [], finalStage: null,
      elapsedSeconds: 0, estimatedRemainingSeconds: null, error: null, createdAt: null, finishedAt: null });
    api.proofreadingStatus.mockResolvedValue(snapshot());
    api.proofreadingPreflight.mockResolvedValue(preflight());
    api.proofreadingReport.mockResolvedValue(record());
    api.proofreadingRows.mockResolvedValue({ bookId: "rut", files: { workbook: "C:/out/RUT/RUT_QA_Report.xlsx" }, rows: [
      finding("a", { severity: "High", issueType: "Source comparison", original: "ആദ്യം", suggested: "ആദിയിൽ" }),
      finding("b", { verse: "2" }),
      finding("c", { chapter: "Intro", verse: "", location: "Introduction" }),
    ] });
  });
  afterEach(() => { stopProofreading(); stopCollectionQa(); });

  it("offers Proofread on every book that has no proofreading report, beside the QA icon", async () => {
    mount();
    await waitFor(() => expect(api.proofreadingReport).toHaveBeenCalled());
    for (const code of ["RUT", "MAT"]) {
      expect(within(row(code)).getByRole("button", { name: "Proofread" })).toBeEnabled();
      expect(within(row(code)).queryByRole("button", { name: "View proofreading report" })).toBeNull();
    }
    // The QA icon is still there, and comes first.
    const icons = within(row("RUT")).getAllByRole("button").map((button) => button.getAttribute("aria-label"));
    expect(icons.indexOf("View QA report")).toBeLessThan(icons.indexOf("Proofread"));
    expect(icons.indexOf("Proofread")).toBeLessThan(icons.indexOf("Open"));
  });

  it("opens the Proofread dialog for that one book: AI, reference, language and its estimate, no choice of books", async () => {
    api.proofreadingStatus.mockResolvedValueOnce(snapshot());
    const running = snapshot({ jobId: "prj-1", state: "running", stage: "Staging the books", totalBooks: 1,
      elapsedSeconds: 3, books: [runBook("rut", { percent: 0 })] });
    api.proofreadingStart.mockResolvedValue(running);
    mount();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "Proofread" }));
    const dialog = await screen.findByRole("dialog", { name: "Proofread Ruth" });
    expect(await within(dialog).findByText(/gpt-test · your API key/)).toBeInTheDocument();
    expect(within(dialog).getByText("esv")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Change" })).toBeEnabled();
    expect(within(dialog).getByText(/Malayalam/)).toBeInTheDocument();
    expect(within(dialog).queryByRole("radio")).toBeNull();
    expect(within(dialog).queryByRole("checkbox")).toBeNull();
    // That book alone: 3 requests, 44k tokens, $0.50, not the project's total.
    expect(within(dialog).getByText("about 3 requests")).toBeInTheDocument();
    expect(within(dialog).getByText("~44k tokens")).toBeInTheDocument();
    expect(within(dialog).getByText("about $0.50")).toBeInTheDocument();
    expect(within(dialog).queryByText(/replaces the report/)).toBeNull();
    expect(api.proofreadingStart).not.toHaveBeenCalled();

    api.proofreadingStatus.mockResolvedValue(running);
    await clickWhenEnabled(within(dialog).getByRole("button", { name: "Start" }));
    await waitFor(() => expect(api.proofreadingStart).toHaveBeenCalledWith(["rut"], false));
    expect(screen.queryByRole("dialog")).toBeNull();
    // The row spins and the card is the run, with its Cancel.
    expect(await within(row("RUT")).findByRole("status", { name: "Proofreading Ruth" })).toBeInTheDocument();
    const card = screen.getByRole("main", { name: "Proofreading report" });
    expect(within(card).getByText("Proofreading Ruth…")).toBeInTheDocument();
    expect(within(card).getByText(/Staging the books · 3 s elapsed/)).toBeInTheDocument();
    // No report yet, so nothing in the head to export or to read about.
    expect(within(card).queryByRole("button", { name: "Export this book" })).toBeNull();
    expect(within(card).queryByRole("button", { name: "About this reading" })).toBeNull();
    expect(screen.queryByText("Verses needing attention")).toBeNull();
    // Nothing else may start meanwhile.
    expect(within(row("MAT")).getByRole("button", { name: "Proofread" })).toBeDisabled();
    api.proofreadingCancel.mockResolvedValue({ ...running, state: "cancelling" });
    await fireEvent.click(within(card).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(api.proofreadingCancel).toHaveBeenCalled());
  });

  it("will not start a book the toolkit cannot read, or while a check runs", async () => {
    const base = preflight();
    api.proofreadingPreflight.mockResolvedValueOnce({ ...base, books: [{ ...base.books[0], supported: false }, base.books[1]] });
    const first = mount();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "Proofread" }));
    const dialog = await screen.findByRole("dialog", { name: "Proofread Ruth" });
    expect(await within(dialog).findByText(/Ruth is outside the 66 books the proofreading toolkit knows/)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Start" })).toBeDisabled();
    first.unmount();
    stopProofreading();

    mount({ qaBusy: true });
    expect(within(row("RUT")).getByRole("button", { name: "Proofread" })).toBeDisabled();
  });

  it("shows View proofreading report once the book has one, and its findings in the report card", async () => {
    api.proofreadingReport.mockResolvedValue(record(READ));
    api.pickSavePath.mockResolvedValue("C:/out/rut.csv");
    api.proofreadingExport.mockResolvedValue({ written: true, path: "C:/out/rut.csv", rows: 3, format: "csv" });
    const { onPreviewBook } = mount();
    const view = await within(row("RUT")).findByRole("button", { name: "View proofreading report" });
    expect(within(row("RUT")).queryByRole("button", { name: "Proofread" })).toBeNull();
    // A book of the same project that was not read still offers Proofread.
    expect(within(row("MAT")).getByRole("button", { name: "Proofread" })).toBeEnabled();
    expect(screen.getByText("Verses needing attention")).toBeInTheDocument();
    expect(api.proofreadingRows).not.toHaveBeenCalled();

    await fireEvent.click(view);
    const card = screen.getByRole("main", { name: "Proofreading report" });
    expect(within(card).getByRole("heading", { level: 2, name: "Proofreading report" })).toBeInTheDocument();
    expect(within(card).getByTitle("Ruth")).toBeInTheDocument();
    expect(screen.queryByText("Verses needing attention")).toBeNull();
    await waitFor(() => expect(api.proofreadingRows).toHaveBeenCalledWith("rut"));
    expect(await within(card).findByText("ആദ്യം")).toBeInTheDocument();
    expect(within(card).getByText("ആദിയിൽ")).toBeInTheDocument();
    // What the run recorded is behind the info icon in the card's head, with
    // the report's buttons; the card's body is the counts and the table.
    const about = within(card).getByRole("button", { name: "About this reading" });
    await fireEvent.mouseEnter(about);
    expect(screen.getByRole("tooltip")).toHaveTextContent(
      /^3 findings · read .* · against esv · gpt-test\. The reader reported 4; 1 not found in the text and 0 overlapping another were not kept\.$/);
    await fireEvent.mouseLeave(about);
    expect(within(card).queryByText(/The reader reported/)).toBeNull();
    const head = card.querySelector(".card-head") as HTMLElement;
    expect(within(head).getByRole("button", { name: "Export this book" })).toBeEnabled();
    expect(within(head).getByRole("button", { name: "Proofread again" })).toBeEnabled();
    const body = card.querySelector(".card-body") as HTMLElement;
    expect(within(body).queryByRole("button", { name: /Export|workbook|About/ })).toBeNull();
    // The card body is not the progress meter's ".fill" bar: that name gave it the bar's colour.
    expect(card.querySelector(".card-body")?.classList.contains("fill")).toBe(false);
    expect(within(card).getByText("3 of 3")).toBeInTheDocument();
    // Joel, 2026-11-30: no closing line under the table; the room is the table's.
    expect(within(card).queryByText("Every row is a proposal. No Scripture was changed.")).toBeNull();
    // Only this book: no list of the other books, as the dialog has.
    expect(within(card).queryByText("Matthew")).toBeNull();
    expect(row("RUT").getAttribute("aria-current")).toBe("true");

    // Bridge's own dropdown, not the system's select.
    expect(within(card).queryByRole("combobox")).toBeNull();
    await fireEvent.click(within(card).getByRole("button", { name: /^Severity: Every severity/ }));
    await fireEvent.click(within(card).getByRole("option", { name: /^High/ }));
    expect(within(card).getByText("1 of 3")).toBeInTheDocument();
    await fireEvent.click(within(card).getByRole("button", { name: "Export this book" }));
    await waitFor(() => expect(api.proofreadingExport).toHaveBeenCalledWith("C:/out/rut.csv", "csv", ["rut"]));
    expect(api.pickSavePath).toHaveBeenCalledWith("IRV-Malayalam-RUT-proofreading.csv");
    expect(await within(card).findByText(/Exported 3 findings to C:\/out\/rut\.csv/)).toBeInTheDocument();
    await fireEvent.click(within(head).getByRole("button", { name: "Open workbook" }));
    expect(api.openPath).toHaveBeenCalledWith("C:/out/RUT/RUT_QA_Report.xlsx");

    // Viewing never starts a reading and never opens the book.
    expect(api.proofreadingStart).not.toHaveBeenCalled();
    expect(onPreviewBook).not.toHaveBeenCalled();
  });

  // Joel, 2026-11-30: as a row of the QA report opens its verse, so does a
  // row of the proofreading report; App then shows the Review panel's
  // Proofreading tab. The dashboard hands on the row's own book, chapter and
  // verse: where an introduction opens is decided on the editor's side.
  it("opens a finding's verse from a row of the one-book report: a click on the row, or its reference", async () => {
    api.proofreadingReport.mockResolvedValue(record(READ));
    const onNavigateToProofreading = vi.fn();
    mount({ onNavigateToProofreading });
    await fireEvent.click(await within(row("RUT")).findByRole("button", { name: "View proofreading report" }));
    const card = screen.getByRole("main", { name: "Proofreading report" });
    // Anywhere on the row.
    await fireEvent.click(await within(card).findByText("ആദ്യം"));
    expect(onNavigateToProofreading).toHaveBeenLastCalledWith("RUT", "1", "1", "ആദ്യം");
    // The reference is the button a keyboard reaches.
    await fireEvent.click(within(card).getByRole("button", { name: "1:2" }));
    expect(onNavigateToProofreading).toHaveBeenLastCalledWith("RUT", "1", "2", "ഒരു വാക്ക്");
    await fireEvent.click(within(card).getByRole("button", { name: "Intro" }));
    expect(onNavigateToProofreading).toHaveBeenLastCalledWith("RUT", "Intro", "", "ഒരു വാക്ക്");
    expect(onNavigateToProofreading).toHaveBeenCalledTimes(3);
    // Reading the report still starts nothing.
    expect(api.proofreadingStart).not.toHaveBeenCalled();
  });

  // #528: a finding rejected in the Review panel stays a row of the report,
  // quieter and named as rejected.
  it("marks the findings a reviewer rejected, and keeps them in the table", async () => {
    api.proofreadingReport.mockResolvedValue(record(READ));
    api.proofreadingRows.mockResolvedValue({ bookId: "rut", files: {}, rejected: ["b"], rows: [
      finding("a", { severity: "High", original: "ആദ്യം" }), finding("b", { verse: "2", original: "രണ്ടാമത്" })] });
    mount();
    await fireEvent.click(await within(row("RUT")).findByRole("button", { name: "View proofreading report" }));
    const card = screen.getByRole("main", { name: "Proofreading report" });
    const rejectedRow = (await within(card).findByText("രണ്ടാമത്")).closest("tr") as HTMLElement;
    expect(rejectedRow.classList.contains("rejected")).toBe(true);
    expect(within(rejectedRow).getByText("Rejected")).toBeInTheDocument();
    const openRow = within(card).getByText("ആദ്യം").closest("tr") as HTMLElement;
    expect(openRow.classList.contains("rejected")).toBe(false);
    expect(within(openRow).queryByText("Rejected")).toBeNull();
    expect(within(card).getByText("2 of 2")).toBeInTheDocument();
  });

  it("goes back to the QA report from the row's View QA report", async () => {
    api.proofreadingReport.mockResolvedValue(record(READ));
    const { onPreviewBook, onCloseReport } = mount();
    await fireEvent.click(await within(row("RUT")).findByRole("button", { name: "View proofreading report" }));
    expect(screen.queryByText("Verses needing attention")).toBeNull();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "View QA report" }));
    expect(onPreviewBook).toHaveBeenCalledWith("/p/rut");
    expect(onCloseReport).not.toHaveBeenCalled();
    expect(screen.getByRole("main", { name: "QA report" })).toBeInTheDocument();
    expect(screen.getByText("Verses needing attention")).toBeInTheDocument();
  });

  // Joel, 2026-11-30: each report has a close icon, and closing either one
  // leaves the card as it was before any book was picked, not on the other.
  it("closes either report to the card's first state", async () => {
    api.proofreadingReport.mockResolvedValue(record(READ));
    const { onCloseReport, component } = mount();
    const first = "Pick a book on the left to see its QA report.";
    expect(screen.queryByText(first)).toBeNull();

    // The QA report's own close icon.
    await fireEvent.click(screen.getByRole("button", { name: "Close the QA report" }));
    expect(onCloseReport).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(first)).toBeInTheDocument();
    expect(screen.queryByText("Verses needing attention")).toBeNull();
    expect(screen.queryByRole("button", { name: "Close the QA report" })).toBeNull();
    expect(row("RUT").getAttribute("aria-current")).toBeNull();

    // The proofreading report's, with a QA report shown before it: neither is left.
    await component.$set({ report: qaReport });
    await fireEvent.click(await within(row("RUT")).findByRole("button", { name: "View proofreading report" }));
    expect(screen.getByRole("main", { name: "Proofreading report" })).toBeInTheDocument();
    await fireEvent.click(screen.getByRole("button", { name: "Close the proofreading report" }));
    expect(onCloseReport).toHaveBeenCalledTimes(2);
    expect(await screen.findByText(first)).toBeInTheDocument();
    expect(screen.getByRole("main", { name: "QA report" })).toBeInTheDocument();
    expect(screen.queryByText("Verses needing attention")).toBeNull();
    expect(row("RUT").getAttribute("aria-current")).toBeNull();
    // Both are one click away again.
    expect(within(row("RUT")).getByRole("button", { name: "View QA report" })).toBeEnabled();
    expect(within(row("RUT")).getByRole("button", { name: "View proofreading report" })).toBeEnabled();
  });

  it("asks before reading a book again, says what it costs, and reads it though unchanged", async () => {
    api.proofreadingReport.mockResolvedValue(record(READ));
    const base = preflight({ planUsage: true });
    api.proofreadingPreflight.mockResolvedValue({ ...base, books: [
      { ...base.books[0], previous: { completedAt: "2026-11-27T05:10:00Z", findings: 3 } }, base.books[1]] });
    mount();
    await fireEvent.click(await within(row("RUT")).findByRole("button", { name: "View proofreading report" }));
    const card = screen.getByRole("main", { name: "Proofreading report" });
    await fireEvent.click(within(card).getByRole("button", { name: "Proofread again" }));
    const dialog = await screen.findByRole("dialog", { name: "Proofread Ruth again" });
    const warning = await within(dialog).findByRole("note");
    expect(warning).toHaveTextContent(/Ruth already has a proofreading report \(read .*, 3 findings\)/);
    expect(warning).toHaveTextContent(/sends the whole book to the AI provider once more and uses your ChatGPT plan allowance/);
    expect(warning).toHaveTextContent(/it replaces the report you have now/);
    expect(within(dialog).getByText("~44k tokens")).toBeInTheDocument();
    expect(api.proofreadingStart).not.toHaveBeenCalled();

    // Cancel sends nothing and leaves the report as it was.
    await fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(api.proofreadingStart).not.toHaveBeenCalled();
    expect(await within(card).findByText("ആദ്യം")).toBeInTheDocument();

    api.proofreadingStart.mockResolvedValue(snapshot({ jobId: "prj-2", state: "running", totalBooks: 1, books: [runBook("rut")] }));
    api.proofreadingStatus.mockResolvedValue(snapshot({ jobId: "prj-2", state: "running", totalBooks: 1, books: [runBook("rut")] }));
    await fireEvent.click(within(card).getByRole("button", { name: "Proofread again" }));
    const again = await screen.findByRole("dialog", { name: "Proofread Ruth again" });
    await clickWhenEnabled(within(again).getByRole("button", { name: "Proofread again" }));
    await waitFor(() => expect(api.proofreadingStart).toHaveBeenCalledWith(["rut"], true));
  });

  it("shows the new report when the reading ends, and keeps the other books' icons", async () => {
    // Matthew was read before; Ruth is read now, alone. The run's snapshot
    // lists only Ruth, so the rows must not be judged by it.
    const matthew: ProofreadingReportBook = { ...READ, bookId: "mat", bookName: "Matthew", findings: 9 };
    api.proofreadingReport.mockResolvedValueOnce(record(matthew)).mockResolvedValue(record(READ, matthew));
    api.proofreadingStatus.mockResolvedValueOnce(snapshot());
    api.proofreadingStart.mockResolvedValue(snapshot({ jobId: "prj-1", state: "running", totalBooks: 1, books: [runBook("rut")] }));
    mount();
    expect(await within(row("MAT")).findByRole("button", { name: "View proofreading report" })).toBeInTheDocument();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "Proofread" }));
    api.proofreadingStatus.mockResolvedValue(snapshot({ jobId: "prj-1", state: "succeeded", stage: "Complete", totalBooks: 1,
      completedBooks: 1, books: [runBook("rut", { state: "done", findings: 3, completedAt: "2026-11-27T05:10:00Z" })] }));
    await clickWhenEnabled(await screen.findByRole("button", { name: "Start" }));
    await waitFor(() => expect(api.proofreadingStart).toHaveBeenCalledWith(["rut"], false));

    // The poll (one second) sees the run ended; the record is read again.
    const card = screen.getByRole("main", { name: "Proofreading report" });
    expect(await within(card).findByText("ആദ്യം", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(within(row("RUT")).getByRole("button", { name: "View proofreading report" })).toBeEnabled();
    expect(within(row("RUT")).queryByRole("status")).toBeNull();
    expect(within(row("MAT")).getByRole("button", { name: "View proofreading report" })).toBeEnabled();
    expect(within(card).getByRole("button", { name: "Proofread again" })).toBeEnabled();
  });

  // Testers of 0.27.0, and Joel's plan of 2026-11-30: in a run of several
  // books, however it was started, the rows say where each book is, and a
  // finished book's report can be opened while the next one is read.
  it("shows where each book of a run is, and opens a finished book's report while the run goes on", async () => {
    const running = (overrides: Partial<ProofreadingSnapshot>) => snapshot({ jobId: "prj-7", state: "running", totalBooks: 2, ...overrides });
    api.proofreadingStatus.mockResolvedValueOnce(snapshot());
    api.proofreadingStart.mockResolvedValue(running({ stage: "Reading chapter 1",
      books: [runBook("rut", { state: "running", chunksTotal: 2, percent: 13 }), runBook("mat")] }));
    mount();
    await waitFor(() => expect(api.proofreadingReport).toHaveBeenCalled());
    // Started from the header, for both books.
    api.proofreadingStatus.mockResolvedValue(running({ stage: "Reading chapter 1",
      books: [runBook("rut", { state: "running", chunksTotal: 2, percent: 13 }), runBook("mat")] }));
    await startProofreading(null);
    // The book being read spins; the one waiting shows it is waiting. Neither can be started again.
    expect(await within(row("RUT")).findByRole("status", { name: "Proofreading Ruth" })).toBeInTheDocument();
    expect(within(row("MAT")).getByRole("status", { name: "Waiting to be proofread: Matthew" })).toBeInTheDocument();
    expect(within(row("MAT")).queryByRole("button", { name: /Proofread|View proofreading report/ })).toBeNull();
    // The header keeps its run controls and offers no report while the run is on.
    const bar = screen.getByRole("region", { name: "Proofreading" });
    expect(within(bar).getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    expect(within(bar).queryByRole("button", { name: "Proofreading report" })).toBeNull();

    // Ruth finishes; Matthew is being read. The record is read again for Ruth.
    const reads = api.proofreadingReport.mock.calls.length;
    api.proofreadingReport.mockResolvedValue(record(READ));
    api.proofreadingStatus.mockResolvedValue(running({ stage: "Reading chapters 1 to 3", completedBooks: 1, percent: 56,
      books: [runBook("rut", { state: "done", findings: 3, percent: 100 }),
        runBook("mat", { state: "running", chunksTotal: 3, percent: 13 })] }));
    const view = await within(row("RUT")).findByRole("button", { name: "View proofreading report" }, { timeout: 4000 });
    await waitFor(() => expect(api.proofreadingReport.mock.calls.length).toBeGreaterThan(reads));
    expect(view).toBeEnabled();
    expect(within(row("MAT")).getByRole("status", { name: "Proofreading Matthew" })).toBeInTheDocument();

    // Its report opens in the card while the run goes on.
    await fireEvent.click(view);
    const card = screen.getByRole("main", { name: "Proofreading report" });
    expect(await within(card).findByText("ആദ്യം")).toBeInTheDocument();
    expect(api.proofreadingRows).toHaveBeenCalledWith("rut");
    expect(within(bar).getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    // A second reading of it waits for the run.
    expect(within(card).getByRole("button", { name: "Proofread again" })).toBeDisabled();
  });

  // Testers: "the progress bar does not work as expected". The card's bar was
  // parts read over parts, so it stood full through verifying and writing.
  it("does not show the card's bar full while the findings are verified", async () => {
    api.proofreadingStatus.mockResolvedValueOnce(snapshot());
    const verifying = snapshot({ jobId: "prj-1", state: "running", totalBooks: 1, percent: 67,
      stage: "Verifying every finding against the text",
      books: [runBook("rut", { state: "running", chunksDone: 2, chunksTotal: 2, percent: 67 })] });
    api.proofreadingStart.mockResolvedValue(verifying);
    mount();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "Proofread" }));
    api.proofreadingStatus.mockResolvedValue(verifying);
    await clickWhenEnabled(await screen.findByRole("button", { name: "Start" }));
    const card = await screen.findByRole("main", { name: "Proofreading report" });
    expect(await within(card).findByText(/Verifying every finding against the text · 2 of 2 parts read/)).toBeInTheDocument();
    const fill = card.querySelector(".job-fill") as HTMLElement;
    expect(fill.style.width).toBe("67%");
    expect(fill.classList.contains("indeterminate")).toBe(false);
  });

  it("says why a reading stopped and keeps the offer to proofread", async () => {
    api.proofreadingStatus.mockResolvedValueOnce(snapshot());
    api.proofreadingStart.mockResolvedValue(snapshot({ jobId: "prj-1", state: "running", totalBooks: 1, books: [runBook("rut")] }));
    mount();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "Proofread" }));
    api.proofreadingStatus.mockResolvedValue(snapshot({ jobId: "prj-1", state: "failed", halted: true, totalBooks: 1,
      error: "Your ChatGPT plan limit has been reached.", books: [runBook("rut")] }));
    await clickWhenEnabled(await screen.findByRole("button", { name: "Start" }));
    const card = screen.getByRole("main", { name: "Proofreading report" });
    expect(await within(card).findByText("Your ChatGPT plan limit has been reached.", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(within(card).getByText("Ruth has not been proofread yet.")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Proofread Ruth" })).toBeEnabled();
    expect(within(row("RUT")).getByRole("button", { name: "Proofread" })).toBeEnabled();
  });

  it("says so in the card when a reading could not be started", async () => {
    api.proofreadingStart.mockRejectedValue(new Error("Choose a reference Bible before proofreading."));
    mount();
    await fireEvent.click(within(row("RUT")).getByRole("button", { name: "Proofread" }));
    await clickWhenEnabled(await screen.findByRole("button", { name: "Start" }));
    const card = await screen.findByRole("main", { name: "Proofreading report" });
    expect(await within(card).findByRole("alert")).toHaveTextContent("Choose a reference Bible before proofreading.");
    expect(within(row("RUT")).queryByRole("status")).toBeNull();
  });
});
