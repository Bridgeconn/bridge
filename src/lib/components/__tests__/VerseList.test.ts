import { describe, expect, it, beforeEach, afterEach, vi } from "vitest";
// @ts-expect-error The app tsconfig has no node types; vitest runs under node.
import { readFileSync } from "node:fs";
// @ts-expect-error As above.
import { resolve } from "node:path";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/svelte";
import { get } from "svelte/store";
import { tick } from "svelte";

const { decideVerse, editVerse, runVerseChecks, languageQaHistory, housestyleRecord, housestyleSetState, languageQaLearnedForget, languageQaScopeFind, verseHistory, languageQaWordsAdd, languageQaOccurrences, paratextNotesForChapter, verseMarkup, editHeading, bookIntroduction } = vi.hoisted(() => ({
  verseMarkup: vi.fn(),
  editHeading: vi.fn(),
  bookIntroduction: vi.fn(),
  paratextNotesForChapter: vi.fn(),
  languageQaWordsAdd: vi.fn(),
  languageQaOccurrences: vi.fn(),
  verseHistory: vi.fn(),
  languageQaLearnedForget: vi.fn(),
  languageQaScopeFind: vi.fn(),
  housestyleRecord: vi.fn(),
  housestyleSetState: vi.fn(),
  decideVerse: vi.fn(),
  editVerse: vi.fn(),
  runVerseChecks: vi.fn(),
  languageQaHistory: vi.fn(),
}));

vi.mock("../../api/bridgeClient", () => ({
  bridge: { decideVerse, editVerse, runVerseChecks, languageQaHistory, housestyleRecord, housestyleSetState, languageQaLearnedForget, languageQaScopeFind, verseHistory, languageQaWordsAdd, languageQaOccurrences, paratextNotesForChapter, verseMarkup, editHeading, bookIntroduction },
}));
import { lqaFinding } from "./languageQaFixture";
import { scopeDialog } from "../../scopedApply";
import { displayFor } from "./verseDisplayFixtures";
import { selectionInVerse } from "../../utils/selection";
import type { LanguageQaSuggestion } from "../../types/languageQa";

import VerseList from "../VerseList.svelte";
import {
  chapterVerseNums,
  currentChapter,
  verseTexts,
  verseDisplay,
  findingsByVerse,
  checkStatusByVerse, checkGroupsByVerse,
  checkingProgress,
  alignmentStatusByVerse,
  nativeChecksByVerse,
  aiCheckReviewsByVerse,
  headingsByVerse,
  paraOpenersByVerse,
  selectedVerse,
  verseKey,
  languageQaFindingsByVerse,
  project,
  historyCountByVerse,
  paratextNoteCountsByVerse,
  focusedFindingId,
  resetBookState, reviewTabRequest
} from "../../stores";
import { editorChecks, rawView, setSidePanel, sidePanels, tabRequest } from "../../editorPrefs";
import { alignmentOpen, alignmentKey } from "../../alignmentUi";
import { cancelVerseEdit, editingChapter, editingVerse, editSaving, recheckingKey } from "../../verseEditor";
import { revealFinding } from "../../findingFocus";
import { aiReviewRequest, aiJobActive } from "../../aiReviewUi";
import { proofreadingRunning } from "../../proofreading";
import type { QaFinding } from "../../types/finding";
import { perfInFlight, perfSamples } from "../../perf";
import { paratextNoteRequest } from "../../paratextNotes";

/** The store holds full QaFindings; fixtures.ts only builds summaries/details. */
function finding(overrides: Partial<QaFinding> = {}): QaFinding {
  return {
    id: "f1",
    project_id: "p1",
    book: "php",
    chapter: 1,
    verse: 6,
    start_offset: null,
    end_offset: null,
    original_text: "",
    engine: "greek_room",
    check_type: "spelling",
    category: "spelling",
    severity: "low",
    confidence: 0.5,
    suggested_replacement: null,
    explanation: "Possible spelling issue",
    evidence: [],
    engine_version: "1",
    resource_versions: {},
    status: "open",
    human_comment: null,
    created_at: "2026-09-06T00:00:00Z",
    resolved_at: null,
    ...overrides,
  };
}

const PHP_1_6 =
  "\\it मुझे इस बात का भरोसा है\\it*\\f + \\fr 1.6 \\fq मुझे इस बात का भरोसा है: " +
  "\\ft इसका मतलब यह है पौलुस ने जो कुछ कहा उसका सच पूरी तरह से आश्वस्त था।\\f* " +
  "कि जिसने तुम में अच्छा काम आरम्भ किया है।";

function seed(text: string, findings: QaFinding[] = []): void {
  editorChecks.set(["tN", "tW", "alignment", "text", "languageQa"]);
  currentChapter.set("1");
  chapterVerseNums.set({ "1": ["6"] });
  verseTexts.set({ [verseKey("1", "6")]: text });
  // What the engine sends alongside the raw text (#91 Phase 2b): the display
  // fixtures are the engine's own output for these strings.
  verseDisplay.set({ [verseKey("1", "6")]: displayFor(text) });
  headingsByVerse.set({});
  paraOpenersByVerse.set({});
  findingsByVerse.set({ [verseKey("1", "6")]: findings });
  checkStatusByVerse.set({});
  checkGroupsByVerse.set({});
  alignmentStatusByVerse.set({});
  nativeChecksByVerse.set({});
  aiCheckReviewsByVerse.set({});
  selectedVerse.set(null);
  checkingProgress.set({
    running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter",
  });
  alignmentOpen.set(false);
  alignmentKey.set("");
  editingChapter.set("");
  editingVerse.set("");
  editSaving.set(false);
  recheckingKey.set("");
  aiReviewRequest.set(null);
  aiJobActive.set(false);
  vi.clearAllMocks();
  decideVerse.mockResolvedValue(undefined);
  editVerse.mockResolvedValue({ issueResolutionsNeedingRecheck: 0 });
  runVerseChecks.mockResolvedValue([]);
  // #507: the list reads the open book's introduction; most tests have none.
  bookIntroduction.mockResolvedValue({ bookId: "php", entries: [] });
}

/** The one verse row seed() renders, addressed the way the component keys it. */
function verseRow(): HTMLElement {
  return document.querySelector('[data-verse-key="1:6"]') as HTMLElement;
}

const FOOTNOTE_MARKER = /Show footnote at this point in verse 1:6/;
const XREF_MARKER = /Show cross reference at this point in verse 1:6/;

describe("VerseList footnote handling", () => {
  beforeEach(() => seed(PHP_1_6));

  it("keeps footnote markup out of the verse area", () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(document.body.textContent).not.toContain("\\f");
    expect(document.body.textContent).not.toContain("\\fr");
  });

  it("does not show styling markers, only their text", () => {
    // Flipped deliberately in #91 Phase 2b: the engine lifts character styles
    // out of the display and reports them as spans, so `\it` is never shown.
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(document.body.textContent).not.toContain("\\it");
    expect(document.body.textContent).toContain("मुझे इस बात का भरोसा है");
  });

  it("does not show the footnote text inline with the verse", () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.queryByText(/इसका मतलब यह है/)).toBeNull();
  });

  it("still shows the Scripture itself", () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(document.body.textContent).toContain("कि जिसने तुम में अच्छा काम आरम्भ किया है।");
  });

  it("offers an f marker for a verse that has a footnote", () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.getByLabelText(FOOTNOTE_MARKER)).toHaveTextContent("f");
  });

  it("places the marker where the footnote was, not at the end of the verse", () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    const vtext = document.querySelector(".vtext .vbody") as HTMLElement;
    const nodes = Array.from(vtext.childNodes);
    const markerIndex = nodes.findIndex(
      (node) => node instanceof HTMLElement && node.classList.contains("note-btn"),
    );
    expect(markerIndex).toBeGreaterThan(-1);
    // Scripture still follows the marker, so it is not trailing the verse.
    const after = nodes.slice(markerIndex + 1).map((n) => n.textContent ?? "").join("");
    expect(after).toContain("कि जिसने");
  });

  it("shows no marker for a verse with no notes", () => {
    seed("मसीह यीशु के दास पौलुस");
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.queryByLabelText(/Show footnote/)).toBeNull();
    expect(screen.queryByLabelText(/Show cross reference/)).toBeNull();
  });

  it("opens a titled popup carrying the footnote text", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.click(screen.getByLabelText(FOOTNOTE_MARKER));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Footnotes")).toBeInTheDocument();
    expect(screen.getByText(/इसका मतलब यह है/)).toBeInTheDocument();
  });

  it("closes the popup again", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.click(screen.getByLabelText(FOOTNOTE_MARKER));
    await fireEvent.click(screen.getByLabelText("Close footnotes"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("does not select the verse when the marker is clicked", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(screen.getByLabelText(FOOTNOTE_MARKER));
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("uses the cross reference title for an x marker", async () => {
    seed("पवित्र लोगों\\x + \\xo 1.1 \\xt रोम. 1:7\\x* के नाम");
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.click(screen.getByLabelText(XREF_MARKER));
    expect(screen.getByText("Cross reference")).toBeInTheDocument();
    expect(screen.getByText("रोम. 1:7")).toBeInTheDocument();
  });

  it("renders one marker per note on a verse with several", () => {
    seed("a\\f + \\ft one\\f* b\\f + \\ft two\\f*");
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.getAllByLabelText(/Show footnote at this point/)).toHaveLength(2);
  });

  it("opens only the note whose marker was clicked", async () => {
    seed("a\\f + \\ft first note\\f* b\\f + \\ft second note\\f*");
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.click(screen.getAllByLabelText(/Show footnote at this point/)[1]);
    expect(screen.getByText("second note")).toBeInTheDocument();
    expect(screen.queryByText("first note")).toBeNull();
  });

  it("keeps a finding underline on its word after the note is lifted out", () => {
    // "आरम्भ" sits after the footnote, so its raw offset is far beyond where
    // the word lands once the note is removed. Without offset remapping the
    // mark would be dropped entirely.
    const word = "आरम्भ";
    const start = PHP_1_6.indexOf(word);
    seed(PHP_1_6, [finding({ start_offset: start, end_offset: start + word.length })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const marks = Array.from(document.querySelectorAll("mark")).map((m) => m.textContent);
    expect(marks).toContain(word);
  });

  it("applies a Language QA fix after a footnote at the raw offset, not the display one", async () => {
    // Regression: the menu used to receive the display-shifted copy of the
    // finding, so the fix spliced the raw verse at the wrong place and its
    // own staleness guard refused it. Use must equal a manual raw splice.
    const raw = "அவன் சொன்னான்\\f + \\ft குறிப்பு\\f* அந்த காகம் பறந்தது.";
    const flagged = "அந்த காகம்";
    const points = Array.from(raw);
    const start = Array.from(raw.slice(0, raw.indexOf(flagged))).length;
    const end = start + Array.from(flagged).length;
    seed(raw);
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ start, end, originalText: flagged })] });
    try {
      render(VerseList, { props: { onSelect: vi.fn() } });
      const mark = document.querySelector("mark.m-lqa-sandhi") as HTMLElement;
      expect(mark.textContent).toBe(flagged);
      await fireEvent.contextMenu(mark);
      await fireEvent.click(screen.getByRole("menuitem", { name: 'Use "அந்தக் காகம்"' }));
      const manual = points.slice(0, start).join("") + "அந்தக் காகம்" + points.slice(end).join("");
      expect(editVerse).toHaveBeenCalledWith("1", "6", manual, raw);
      expect(manual).toContain("\\f + \\ft குறிப்பு\\f* அந்தக் காகம் பறந்தது.");
    } finally {
      languageQaFindingsByVerse.set({});
    }
  });

  it("ignores a Language QA mark with an issue that keeps it out of review progress", async () => {
    seed("அந்த காகம் பறந்தது.");
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ id: "lqa-2" })] });
    try {
      render(VerseList, { props: { onSelect: vi.fn() } });
      await fireEvent.contextMenu(document.querySelector("mark.m-lqa-sandhi") as HTMLElement);
      await fireEvent.click(screen.getByRole("menuitem", { name: "Ignore this occurrence" }));
      expect(decideVerse).toHaveBeenCalledWith("1", "6", "lqa-2", "ignored", undefined, {
        source: "languageQa", rule: "tamil.vallinam-missing", ruleId: "ta-irv/tamil.vallinam-missing",
        ruleVersion: "language-qa-7", packVersion: "language-qa-7", ruleRevision: 1,
        layer: "pattern", category: "sandhi",
        originalText: "அந்த காகம்", suggestedReplacement: "அந்தக் காகம்",
        chosenSuggestion: null, chosenRank: null,
        message: "Possible missing வல்லினம்.", start: 0, end: 10,
      });
      expect(document.querySelector("mark.m-lqa-sandhi")).toBeNull();
    } finally {
      languageQaFindingsByVerse.set({});
    }
  });

  describe("Language QA menu", () => {
    const five: LanguageQaSuggestion[] = ["அந்தக் காகம்", "அந்தக்காகம்", "அக்காகம்", "அந்த க் காகம்", "அக் காகம்"]
      .map((text, i) => ({ text, rank: i + 1, source: "rule", rationale: `reason ${i + 1}` }));

    async function openMenu(overrides: Parameters<typeof lqaFinding>[0] = {}, text = "அந்த காகம் பறந்தது.") {
      seed(text);
      languageQaFindingsByVerse.set({ "1:6": [lqaFinding(overrides)] });
      render(VerseList, { props: { onSelect: vi.fn() } });
      await fireEvent.contextMenu(document.querySelector("mark.m-lqa-sandhi") as HTMLElement);
      return screen.getAllByRole("menuitem").map((item) => [item.textContent, item.getAttribute("title")]);
    }

    afterEach(() => languageQaFindingsByVerse.set({}));

    it("offers Forget on a learned fix's mark, which drops it at once without recording a decision", async () => {
      seed("அவர் தேவன் என்றார்.");
      languageQaLearnedForget.mockReset().mockResolvedValue({ fix: {} });
      project.set({ path: "/p", bookId: "php" } as never);
      languageQaFindingsByVerse.set({ "1:6": [lqaFinding({
        id: "l1", rule: "learned.replacement", category: "learned", layer: "housestyle", inline: true,
        start: 4, end: 9, originalText: "தேவன்",
        suggestions: [{ text: "கர்த்தர்", rank: 1, source: "learned", rationale: "Replaced with this 1× before." }],
      })] });
      render(VerseList, { props: { onSelect: vi.fn() } });
      await fireEvent.contextMenu(document.querySelector("mark.m-lqa-learned") as HTMLElement);
      await fireEvent.click(screen.getByRole("menuitem", { name: "Forget this learned fix" }));
      expect(document.querySelector("mark.m-lqa-learned")).toBeNull();
      await waitFor(() => expect(languageQaLearnedForget).toHaveBeenCalledWith("/p", "தேவன்", "கர்த்தர்"));
      expect(decideVerse).not.toHaveBeenCalled();
    });

    it("offers no Use item when the finding has no suggestion", async () => {
      expect((await openMenu({ suggestions: [] })).map(([label]) => label)).toEqual(["Ignore this occurrence", "Book", "Project", "Ignore this rule▸", "Mark as false positive",
          "Why is this flagged?▸", "Flag for review…", "Copy word", "Search in this book", "Show IRV occurrences…", "Show OV occurrences…", "Edit…"]);
    });

    it("offers one Use item, with Chapter and Book on its row and the rationale as its tooltip", async () => {
      const items = await openMenu();
      expect(items[0]).toEqual(['Use "அந்தக் காகம்"', "test rationale"]);
      expect(items.map(([label]) => label)).toEqual(['Use "அந்தக் காகம்"', "Chapter", "Book", "Ignore this occurrence", "Book", "Project", "Ignore this rule▸", "Mark as false positive",
          "Why is this flagged?▸", "Flag for review…", "Copy word", "Search in this book", "Show IRV occurrences…", "Show OV occurrences…", "Edit…"]);
      // The word and what was found head the menu, as in the indic-qa editor: text, not an item.
      expect(screen.getByRole("menu").textContent).toContain("“அந்த காகம்”");
    });

    it("shows a suggestion's kind and frequency, learned fixes first, and nine at most", async () => {
      const suggestions: LanguageQaSuggestion[] = [
        ...Array.from({ length: 9 }, (_, i) => ({ text: `form${i + 1}`, rank: i + 1, source: "lexicon" as const,
          rationale: "r", kind: "vowel_length", freq: 100 + i })),
        { text: "earlier", rank: 10, source: "learned", rationale: "Replaced with this 3× before." },
      ];
      await openMenu({ suggestions });
      const uses = screen.getAllByRole("menuitem").filter((item) => /^(Use|Change to) /.test(item.textContent ?? ""));
      expect(uses).toHaveLength(9);
      expect(uses[0].getAttribute("aria-label")).toBe('Change to "earlier", learned fix');
      expect(uses[1].getAttribute("aria-label")).toBe('Use "form1", vowel length · 100');
      expect(uses[1].querySelector(".tag")?.textContent).toBe("vowel length · 100");
    });

    it("offers the same change in the chapter or the book, and asks first", async () => {
      languageQaScopeFind.mockReset().mockResolvedValue({
        chapter: "1", verse: "6", findingId: "lqa-1", scope: "book", count: 1, verses: 1,
        key: { ruleId: "ta-irv/tamil.vallinam-missing", detailRule: "", originalText: "அந்த காகம்", kind: "word" },
        occurrences: [{ chapter: "1", verse: "6", findingId: "lqa-1", start: 0, end: 10, old: "அந்த காகம்", new: "அந்தக் காகம்" }],
      });
      project.set({ path: "/p", bookId: "php" } as never);
      await openMenu();
      expect(screen.getByRole("menuitem", { name: 'Use "அந்தக் காகம்": Chapter' })).toBeInTheDocument();
      await fireEvent.click(screen.getByRole("menuitem", { name: 'Use "அந்தக் காகம்": Book' }));
      await waitFor(() => expect(languageQaScopeFind).toHaveBeenCalledWith("/p", "1", "6", "lqa-1", "book", "அந்தக் காகம்"));
      expect(get(scopeDialog)?.scope).toBe("book");
      expect(editVerse).not.toHaveBeenCalled();
      scopeDialog.set(null);
    });

    it("offers the ranked Use items in order, and Use applies the one chosen and records its rank", async () => {
      const items = await openMenu({ suggestions: five });
      expect(items.filter(([label]) => label?.startsWith("Use "))).toEqual(five.map((s) => [`Use "${s.text}"`, s.rationale]));
      await fireEvent.click(screen.getByRole("menuitem", { name: 'Use "அந்தக்காகம்"' }));
      expect(editVerse).toHaveBeenCalledWith("1", "6", "அந்தக்காகம் பறந்தது.", "அந்த காகம் பறந்தது.");
      await waitFor(() => expect(decideVerse).toHaveBeenCalledWith("1", "6", "lqa-1", "accepted", undefined,
        expect.objectContaining({ chosenSuggestion: "அந்தக்காகம்", chosenRank: 2, suggestedReplacement: "அந்தக்காகம்" })));
    });

    it("Use changes the verse before the engine answers, and closes the menu at once", async () => {
      let finish: (value: unknown) => void = () => {};
      await openMenu();
      editVerse.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
      await fireEvent.click(screen.getByRole("menuitem", { name: 'Use "அந்தக் காகம்"' }));
      expect(screen.queryByRole("menu")).toBeNull();
      expect(get(verseTexts)["1:6"]).toBe("அந்தக் காகம் பறந்தது.");
      expect(document.querySelector('[data-verse-key="1:6"] .vtext')?.textContent).toContain("அந்தக் காகம்");
      finish({ issueResolutionsNeedingRecheck: 0 });
      await waitFor(() => expect(runVerseChecks).toHaveBeenCalled());
    });

    it("Use puts the old text and mark back if the save fails", async () => {
      await openMenu();
      editVerse.mockRejectedValue(new Error("disk full"));
      await fireEvent.click(screen.getByRole("menuitem", { name: 'Use "அந்தக் காகம்"' }));
      await waitFor(() => expect(screen.getByRole("status").textContent).toContain("disk full"));
      expect(get(verseTexts)["1:6"]).toBe("அந்த காகம் பறந்தது.");
      expect(get(languageQaFindingsByVerse)["1:6"]).toHaveLength(1);
    });

    it("marks a false positive: the mark goes at once, and comes back if recording fails", async () => {
      let fail: (reason: unknown) => void = () => {};
      await openMenu();
      decideVerse.mockReturnValue(new Promise((_, reject) => { fail = reject; }));
      await fireEvent.click(screen.getByRole("menuitem", { name: "Mark as false positive" }));
      expect(document.querySelector("mark.m-lqa-sandhi")).toBeNull();
      expect(decideVerse).toHaveBeenCalledWith("1", "6", "lqa-1", "rejected", undefined,
        expect.objectContaining({ source: "languageQa", ruleId: "ta-irv/tamil.vallinam-missing" }));
      fail(new Error("workbench locked"));
      await waitFor(() => expect(document.querySelector("mark.m-lqa-sandhi")).not.toBeNull());
      expect(screen.getByRole("status").textContent).toContain("workbench locked");
    });

    it("Edit… opens the verse with the flagged text selected, in UTF-16 units past an astral character", async () => {
      // "𝔸" is one code point but two UTF-16 units: the engine's start (3) is
      // a code-point offset, the textarea's selection is not.
      const text = "𝔸 அந்த காகம் பறந்தது.";
      const start = 2;
      const end = start + Array.from("அந்த காகம்").length;
      await openMenu({ start, end }, text);
      await fireEvent.click(screen.getByRole("menuitem", { name: "Edit…" }));
      const area = await waitFor(() => {
        const found = document.querySelector('[data-verse-key="1:6"] textarea') as HTMLTextAreaElement;
        expect(found).not.toBeNull();
        return found;
      });
      await waitFor(() => expect(area.selectionStart).toBe(3));
      expect(area.value.slice(area.selectionStart, area.selectionEnd)).toBe("அந்த காகம்");
    });

    it("meets the click budget: every action changes the screen in under 100 ms with the engine silent", async () => {
      // The engine never answers, so any action that waited on it would never
      // change the screen at all. jsdom does not paint; this times the DOM change.
      const never = () => new Promise(() => {});
      for (const [label, changed] of [
        ["Ignore this occurrence", () => document.querySelector("mark.m-lqa-sandhi") === null],
        ["Mark as false positive", () => document.querySelector("mark.m-lqa-sandhi") === null],
        ['Use "அந்தக் காகம்"', () => Boolean(document.querySelector('[data-verse-key="1:6"] .vtext')
          ?.textContent?.includes("அந்தக் காகம்"))],
      ] as const) {
        // The fastest of three clicks: one wall-clock sample under a parallel
        // run measures the machine (a GC pause, another worker), while an
        // action that waited on the engine would be slow -- in fact never
        // change the screen -- every time. Every click must change the screen.
        let fastest = Infinity;
        for (let attempt = 0; attempt < 3; attempt += 1) {
          // Destroy the previous round's component, not just its DOM: a live
          // one stays subscribed to the stores, so each click would re-render
          // every earlier copy too, and the budget would measure leftovers.
          cleanup();
          await openMenu();
          decideVerse.mockImplementation(never);
          editVerse.mockImplementation(never);
          const started = performance.now();
          await fireEvent.click(screen.getByRole("menuitem", { name: label }));
          expect(changed(), label).toBe(true);
          fastest = Math.min(fastest, performance.now() - started);
          cancelVerseEdit();
          editSaving.set(false);
        }
        expect(fastest, label).toBeLessThan(100);
      }
    });

    it("Why shows what was found, how far reviewers confirmed the rule, and why it is underlined", async () => {
      await openMenu({ inline: false, drawn: true, rulePrecision: 0.874, ruleLabelled: 38 });
      await fireEvent.click(screen.getByRole("menuitem", { name: "Why is this flagged?" }));
      const lines = Array.from(screen.getByRole("note").querySelectorAll("p")).map((p) => p.textContent);
      expect(lines).toEqual([
        "Possible missing வல்லினம்.",
        "Reviewers confirmed 87% of 38 labelled findings of this rule.",
        "Underlined because your Settings › Language QA threshold lets it through (rule confidence: medium).",
        "Fix: test rationale",
        "Rule: ta-irv/tamil.vallinam-missing",
      ]);
      expect(decideVerse).not.toHaveBeenCalled();
      expect(editVerse).not.toHaveBeenCalled();
    });

    it("Why says a reviewed-inline rule is always underlined, and an unlabelled one is unlabelled", async () => {
      await openMenu({ inline: true, rulePrecision: null, ruleLabelled: 0, suggestions: [] });
      await fireEvent.click(screen.getByRole("menuitem", { name: "Why is this flagged?" }));
      const text = screen.getByRole("note").textContent ?? "";
      expect(text).toContain("No reviewer has labelled findings of this rule yet.");
      expect(text).toContain("Reviewed inline (at least 90% confirmed): always underlined.");
      expect(text).not.toContain("Fix:");
    });

    // #250: every kind is drawn behind the slider, and every drawn kind gets
    // the same complete menu: its Use items, Ignore, False positive and Why.
    it.each([
      ["typo (lexicon)", "tamil.wordlist-variant"],
      ["spacing", "spacing.extra"],
      ["unicode", "unicode.corruption"],
      ["termbase", "terminology.deprecated-form"],
      ["sandhi", "tamil.vallinam-missing"],
    ])("a drawn %s finding that is not reviewed inline has the full menu", async (_kind, rule) => {
      seed("அந்த காகம் பறந்தது.");
      languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ rule, inline: false, drawn: true })] });
      render(VerseList, { props: { onSelect: vi.fn() } });
      const mark = document.querySelector('[data-verse-key="1:6"] mark[class*="m-lqa"], [data-verse-key="1:6"] mark.m-term');
      expect(mark, rule).not.toBeNull();
      await fireEvent.contextMenu(mark as HTMLElement);
      const labels = screen.getAllByRole("menuitem").map((item) => item.textContent);
      for (const label of ['Use "அந்தக் காகம்"', "Chapter", "Ignore this occurrence", "Mark as false positive",
        "Why is this flagged?▸"]) {
        expect(labels, `${rule}: ${label}`).toContain(label);
      }
    });

    it("a finding the engine did not draw has no mark and so no menu", () => {
      seed("அந்த காகம் பறந்தது.");
      languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ rule: "spacing.extra", inline: false, drawn: false })] });
      render(VerseList, { props: { onSelect: vi.fn() } });
      expect(document.querySelector('[data-verse-key="1:6"] mark[class*="m-lqa"]')).toBeNull();
    });

    it("the verse menu opens this verse's Language QA history", async () => {
      languageQaHistory.mockResolvedValue({ chapter: "1", verse: "6", findingId: null, entries: [] });
      project.set({ path: "C:/project" } as never);
      seed("அந்த காகம் பறந்தது.");
      render(VerseList, { props: { onSelect: vi.fn() } });
      await fireEvent.contextMenu(verseRow());
      await fireEvent.click(screen.getByRole("menuitem", { name: "Language QA history…" }));
      expect(await screen.findByRole("dialog", { name: "Language QA history for verse 1:6" })).toBeTruthy();
      expect(languageQaHistory).toHaveBeenCalledWith("C:/project", "1", "6", undefined);
      await screen.findByText("No decisions recorded yet.");
      project.set(null);
    });
  });

  it("offers the review panel's two actions, then the word actions", async () => {
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "alpha", suggested_replacement: null,
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement, {
      clientX: 25, clientY: 35,
    });
    expect(screen.getByRole("menu", { name: /Actions for Possible spelling issue/i }))
      .toBeInTheDocument();
    expect(screen.getAllByRole("menuitem").map((item) => item.textContent))
      .toEqual(["Accept finding", "Ignore", "Flag for review…", "Copy word", "Search in this book", "Edit…", "Send to Paratext…"]);
    // Both stay usable whether or not the check proposed a correction — the
    // menu never changes height between findings.
    for (const name of ["Accept finding", "Ignore"]) expect(screen.getByRole("menuitem", { name })).toBeEnabled();
  });

  it("accepts without touching the verse when the check proposed no correction", async () => {
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "alpha", suggested_replacement: null,
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement);
    expect(screen.getByRole("menuitem", { name: "Accept finding" }))
      .toHaveAttribute("title", expect.stringContaining("left alone"));
    await fireEvent.click(screen.getByRole("menuitem", { name: "Accept finding" }));
    expect(decideVerse).toHaveBeenCalledWith("1", "6", "f1", "accepted");
    expect(editVerse).not.toHaveBeenCalled();
  });

  it("applies the proposed correction as part of accepting", async () => {
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "alpha", suggested_replacement: "omega",
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement);
    expect(screen.getByRole("menuitem", { name: "Accept finding" }))
      .toHaveAttribute("title", expect.stringContaining("proposed correction"));
    await fireEvent.click(screen.getByRole("menuitem", { name: "Accept finding" }));
    expect(editVerse).toHaveBeenCalledWith("1", "6", "omega beta", "alpha beta");
    expect(runVerseChecks).toHaveBeenCalledWith("1", "6", ["tN", "tW", "alignment", "text"]);
  });

  it("does not accept a correction that could not be applied", async () => {
    // original_text no longer matches the verse, so the fix is stale.
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "moved", suggested_replacement: "omega",
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Accept finding" }));
    expect(editVerse).not.toHaveBeenCalled();
    expect(decideVerse).not.toHaveBeenCalled();
    // Menu stays open with the reason, rather than silently filing a decision.
    expect(screen.getByRole("menu")).toBeInTheDocument();
    expect(screen.getByRole("status").textContent).toMatch(/stale/i);
  });

  it("ignores a finding and drops its underline", async () => {
    seed("alpha beta", [finding({ start_offset: 0, end_offset: 5, original_text: "alpha" })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Ignore" }));
    expect(decideVerse).toHaveBeenCalledWith("1", "6", "f1", "ignored");
    expect(editVerse).not.toHaveBeenCalled();
    expect(document.querySelector("mark")).toBeNull();
  });

  it("opens the same finding menu from the keyboard, with no pointer involved", async () => {
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "alpha", suggested_replacement: "omega",
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const row = verseRow();
    expect(row).toHaveAttribute("aria-keyshortcuts", "Shift+F10");
    await fireEvent.keyDown(row, { key: "F10", shiftKey: true });
    expect(screen.getByRole("menu")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Accept finding" })).toBeEnabled();
  });

  it("also opens it with the dedicated Menu key", async () => {
    seed("alpha beta", [finding({ start_offset: 0, end_offset: 5, original_text: "alpha" })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.keyDown(verseRow(), { key: "ContextMenu" });
    expect(screen.getByRole("menu")).toBeInTheDocument();
  });

  it("walks between a verse's findings with the arrow keys before opening the menu", async () => {
    seed("alpha beta", [
      finding({ id: "f1", start_offset: 0, end_offset: 5, original_text: "alpha",
        explanation: "First finding" }),
      finding({ id: "f2", start_offset: 6, end_offset: 10, original_text: "beta",
        explanation: "Second finding" }),
    ]);
    selectedVerse.set("6");
    render(VerseList, { props: { onSelect: vi.fn() } });
    const row = verseRow();

    // Starts on the first underline in reading order.
    expect(document.querySelector("mark.active-finding")?.textContent).toBe("alpha");
    await fireEvent.keyDown(row, { key: "ArrowRight" });
    expect(document.querySelector("mark.active-finding")?.textContent).toBe("beta");

    await fireEvent.keyDown(row, { key: "F10", shiftKey: true });
    expect(screen.getByRole("menu", { name: /Actions for Second finding/i })).toBeInTheDocument();
  });

  it("opens the general verse menu, not the finding menu, when the shortcut fires with no underlined finding", async () => {
    seed("alpha beta", [finding({ start_offset: null, end_offset: null })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const row = verseRow();
    await fireEvent.keyDown(row, { key: "F10", shiftKey: true });
    expect(screen.getByRole("menu", { name: /Actions for verse 6/i })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Accept finding" })).toBeNull();
  });

  it("advertises the popup on the focusable row rather than the plain mark", () => {
    seed("alpha beta", [finding({ start_offset: 0, end_offset: 5, original_text: "alpha" })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(verseRow()).toHaveAttribute("aria-haspopup", "menu");
    expect(document.querySelector("mark")).not.toHaveAttribute("aria-haspopup");
  });
});

describe("VerseList alignment glyph (issue #70)", () => {
  beforeEach(() => seed(PHP_1_6));

  function glyph(): HTMLElement {
    return screen.getByLabelText(/Open Align Words/) as HTMLElement;
  }

  it("always renders the ⇄ arrow, colored by completion status", () => {
    alignmentStatusByVerse.set({ [verseKey("1", "6")]: "complete" });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(glyph().querySelector("svg")).not.toBeNull();
    expect(glyph()).toHaveClass("complete");
  });

  it("colors the arrow for partial, invalid and untouched alignment too", () => {
    alignmentStatusByVerse.set({ [verseKey("1", "6")]: "partial" });
    const { unmount } = render(VerseList, { props: { onSelect: vi.fn() } });
    expect(glyph().querySelector("svg")).not.toBeNull();
    expect(glyph()).toHaveClass("partial");
    unmount();

    alignmentStatusByVerse.set({ [verseKey("1", "6")]: "invalid" });
    const rendered2 = render(VerseList, { props: { onSelect: vi.fn() } });
    expect(glyph().querySelector("svg")).not.toBeNull();
    expect(glyph()).toHaveClass("invalid");
    rendered2.unmount();

    alignmentStatusByVerse.set({});
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(glyph().querySelector("svg")).not.toBeNull();
    expect(glyph()).toHaveClass("untouched");
  });

  it("selects the verse and opens the Align Words modal when clicked", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(glyph());
    expect(onSelect).toHaveBeenCalledWith("6");
    expect(get(alignmentOpen)).toBe(true);
    expect(get(alignmentKey)).toBe(verseKey("1", "6"));
  });

  // 2026-11-15 (Joel): the alignment editor is the work area's Alignment
  // tab, not a dialog mounted in the Review panel, so opening it no longer
  // opens Review (#306 did; closing the dialog then left Review open).
  it("opens the Alignment tab and leaves the Review panel as it was", async () => {
    setSidePanel("review", { open: false });
    setSidePanel("paratext", { open: true });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.click(glyph());
    expect(get(alignmentOpen)).toBe(true);
    expect(get(sidePanels).review.open).toBe(false);
    expect(get(sidePanels).paratext.open).toBe(true);
    expect(get(tabRequest).id).toBe("alignment");
    alignmentOpen.set(false);
    setSidePanel("paratext", { open: false });
    setSidePanel("review", { open: true });
  });

  it("leaves the Review panel closed when the guard refuses to open (#306)", async () => {
    setSidePanel("review", { open: false });
    checkingProgress.set({
      running: true, percent: 40, label: "Checking…", jobId: "j1", state: "running", error: "", scope: "chapter",
    });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.click(glyph());
    expect(get(alignmentOpen)).toBe(false);
    expect(get(sidePanels).review.open).toBe(false);
    setSidePanel("review", { open: true });
  });

  it("does not also trigger the row's own select/edit handlers", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(glyph());
    // selectFromList runs exactly once (from the glyph handler itself, not
    // once more via the row's on:click) -- stopPropagation is load-bearing.
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("disables the glyph and refuses to open while background checking runs", async () => {
    checkingProgress.set({
      running: true, percent: 40, label: "Checking…", jobId: "j1", state: "running", error: "", scope: "chapter",
    });
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    expect(glyph()).toBeDisabled();
    await fireEvent.click(glyph());
    expect(onSelect).not.toHaveBeenCalled();
    expect(get(alignmentOpen)).toBe(false);
  });
});

describe("VerseList text direction (#323)", () => {
  beforeEach(() => seed(PHP_1_6));
  afterEach(() => { cancelVerseEdit(); project.set(null); });

  async function rendered(direction: string | undefined) {
    project.set({ path: "/p", bookId: "rut", targetLanguageId: "URD", targetLanguageDirection: direction } as never);
    const { container } = render(VerseList, { props: { onSelect: vi.fn() } });
    const body = container.querySelector(".vbody") as HTMLElement;
    const text = container.querySelector(".vtext") as HTMLElement;
    const dirs = { body: body.getAttribute("dir"), text: text.getAttribute("dir"), lang: body.getAttribute("lang") };
    await fireEvent.click(screen.getByLabelText("Edit verse 6"));
    const editor = container.querySelector("textarea") as HTMLTextAreaElement;
    return { ...dirs, editor: editor.getAttribute("dir"), editorLang: editor.getAttribute("lang") };
  }

  it("lays out an RTL project's verse text and editor right to left", async () => {
    expect(await rendered("rtl")).toEqual({ body: "rtl", text: "rtl", lang: "urd", editor: "rtl", editorLang: "urd" });
  });

  it("keeps an LTR project, or one with no recorded direction, left to right", async () => {
    expect(await rendered("ltr")).toMatchObject({ body: "ltr", text: "ltr", editor: "ltr" });
    cleanup();
    cancelVerseEdit();
    expect(await rendered(undefined)).toMatchObject({ body: "ltr", editor: "ltr" });
  });
});

describe("VerseList edit pencil (issue #73)", () => {
  beforeEach(() => seed(PHP_1_6));

  function pencil(): HTMLElement {
    return screen.getByLabelText("Edit verse 6") as HTMLElement;
  }

  it("renders a pencil before the alignment arrow, in the same action group, both as icon buttons", () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    const arrow = screen.getByLabelText(/Open Align Words/);
    const column = pencil().parentElement!;

    expect(pencil().querySelector("svg")).not.toBeNull();
    expect(pencil()).toHaveClass("ui-icon-btn");
    expect(arrow).toHaveClass("ui-icon-btn");
    expect(column).toHaveClass("row-actions");
    expect(arrow.parentElement).toBe(column);
    // The pencil precedes the arrow (side by side since 2026-11-15).
    expect(Array.from(column.children).indexOf(pencil())).toBeLessThan(
      Array.from(column.children).indexOf(arrow),
    );
  });

  it("selects the verse and opens the editor when clicked", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(pencil());

    expect(onSelect).toHaveBeenCalledWith("6");
    expect(get(editingChapter)).toBe("1");
    expect(get(editingVerse)).toBe("6");
  });

  it("does not also trigger the row's own select handler", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(pencil());
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("disables the pencil and refuses to open while background checking runs", async () => {
    checkingProgress.set({
      running: true, percent: 40, label: "Checking…", jobId: "j1",
      state: "running", error: "", scope: "chapter",
    });
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });

    expect(pencil()).toBeDisabled();
    await fireEvent.click(pencil());
    expect(onSelect).not.toHaveBeenCalled();
    expect(get(editingVerse)).toBe("");
  });

  it("refuses to open while an edit save or recheck is in flight", async () => {
    editSaving.set(true);
    const { unmount } = render(VerseList, { props: { onSelect: vi.fn() } });
    expect(pencil()).toBeDisabled();
    unmount();
    editSaving.set(false);

    recheckingKey.set(verseKey("1", "6"));
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(pencil()).toBeDisabled();
    recheckingKey.set("");
  });

  // 2026-11-15 (Joel): a double-click no longer opens the verse for editing;
  // the pencil does. It is left to the browser, which selects the word under
  // the pointer, so Ctrl+C copies it.
  it("a double-click on a verse does not open it for editing", async () => {
    const onSelect = vi.fn();
    const { container } = render(VerseList, { props: { onSelect } });
    const row = container.querySelector(`[data-verse-key="${verseKey("1", "6")}"]`)!;

    await fireEvent.dblClick(row);
    expect(get(editingVerse)).toBe("");
    expect(container.querySelector("textarea")).toBeNull();
    const source: string = readFileSync(resolve("src/lib/components/VerseList.svelte"), "utf8");
    expect(source).not.toMatch(/on:dblclick=\{\(\) => beginEditFromList/);
    // Nothing stops the text being selected.
    expect(source).not.toMatch(/user-select:\s*none/);
  });

  it("gives way to the edit form once that verse is being edited", () => {
    editingChapter.set("1");
    editingVerse.set("6");
    render(VerseList, { props: { onSelect: vi.fn() } });

    expect(screen.queryByLabelText("Edit verse 6")).toBeNull();
    expect(screen.queryByLabelText(/Open Align Words/)).toBeNull();
  });
});

describe("VerseList verse context menu (issue #69)", () => {
  beforeEach(() => seed("alpha beta"));

  it("opens on a plain right-click with AI review and Edit verse", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.contextMenu(verseRow());
    expect(screen.getByRole("menu", { name: /Actions for verse 6/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "AI review" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Edit verse" })).toBeInTheDocument();
    expect(onSelect).toHaveBeenCalledWith("6");
  });

  it("does not also open the finding menu when a finding mark is right-clicked", async () => {
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "alpha", suggested_replacement: null,
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement);
    expect(screen.getAllByRole("menu")).toHaveLength(1);
    expect(screen.getByRole("menuitem", { name: "Accept finding" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "AI review" })).toBeNull();
  });

  it("opens the AI review submenu and requests a scope, then closes", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(verseRow());
    await fireEvent.click(screen.getByRole("menuitem", { name: "AI review" }));
    await fireEvent.click(screen.getByRole("menuitem", { name: "Chapter" }));
    expect(get(aiReviewRequest)).toEqual({ chapter: "1", verse: "6", scope: "chapter" });
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("starts editing the verse from the menu's Edit verse item", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(verseRow());
    await fireEvent.click(screen.getByRole("menuitem", { name: "Edit verse" }));
    expect(get(editingChapter)).toBe("1");
    expect(get(editingVerse)).toBe("6");
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("disables every action while background checking runs", async () => {
    checkingProgress.set({
      running: true, percent: 40, label: "Checking…", jobId: "j1", state: "running", error: "", scope: "chapter",
    });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(verseRow());
    expect(screen.getByRole("menuitem", { name: "Edit verse" })).toBeDisabled();
    await fireEvent.click(screen.getByRole("menuitem", { name: "AI review" }));
    expect(screen.getByRole("menuitem", { name: "Verse" })).toBeDisabled();
    expect(screen.getByRole("menuitem", { name: "Chapter" })).toBeDisabled();
    expect(screen.getByRole("menuitem", { name: "Book" })).toBeDisabled();
  });

  it("disables only the verse scope while an AI review job is already active", async () => {
    aiJobActive.set(true);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(verseRow());
    await fireEvent.click(screen.getByRole("menuitem", { name: "AI review" }));
    expect(screen.getByRole("menuitem", { name: "Verse" })).toBeDisabled();
    expect(screen.getByRole("menuitem", { name: "Chapter" })).toBeDisabled();
    expect(screen.getByRole("menuitem", { name: "Book" })).toBeDisabled();
  });

  it("offers no AI review while a proofreading run goes on, in a book the run does not hold", async () => {
    // #528: the engine refuses it and ReviewPanel drops the request, so an
    // enabled item here was a click that did nothing.
    proofreadingRunning.set(true);
    try {
      render(VerseList, { props: { onSelect: vi.fn() } });
      await fireEvent.contextMenu(verseRow());
      await fireEvent.click(screen.getByRole("menuitem", { name: "AI review" }));
      for (const name of ["Verse", "Chapter", "Book"]) {
        const item = screen.getByRole("menuitem", { name });
        expect(item).toBeDisabled();
        expect(item.getAttribute("title")).toMatch(/proofreading run is using the AI/);
      }
      // Editing is not the run's to hold in this book.
      expect(screen.getByRole("menuitem", { name: /Edit verse/ })).not.toBeDisabled();
    } finally {
      proofreadingRunning.set(false);
    }
  });

  it("opens the same verse menu via Shift+F10 and closes it on Escape", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    const row = verseRow();
    await fireEvent.keyDown(row, { key: "F10", shiftKey: true });
    const menu = screen.getByRole("menu", { name: /Actions for verse 6/i });
    await fireEvent.keyDown(menu, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
  });
});

describe("VerseList section headings (#180)", () => {
  beforeEach(() => seed("कि जिसने तुम में अच्छा काम आरम्भ किया है।"));

  it("renders a heading above the verse it introduces", () => {
    headingsByVerse.set({ [verseKey("1", "6")]: [{ tag: "s", text: "पहला दिन—उजियाला" }] });
    render(VerseList, { props: { onSelect: vi.fn() } });

    const heading = screen.getByRole("heading", { name: "पहला दिन—उजियाला" });
    expect(heading).toBeInTheDocument();
    // Above, not inside: a heading used to be stored in the previous verse's
    // text, which is what put its words into the alignable target list.
    expect(heading.compareDocumentPosition(verseRow()))
      .toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(verseRow().textContent).not.toContain("पहला दिन—उजियाला");
  });

  it("is not part of the selectable verse row", async () => {
    const onSelect = vi.fn();
    headingsByVerse.set({ [verseKey("1", "6")]: [{ tag: "s", text: "The work in Crete" }] });
    render(VerseList, { props: { onSelect } });

    await fireEvent.click(screen.getByRole("heading", { name: "The work in Crete" }));
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("renders every heading when a verse carries more than one", () => {
    headingsByVerse.set({
      [verseKey("1", "6")]: [
        { tag: "ms", text: "Book Two" },
        { tag: "s", text: "A psalm of David" },
      ],
    });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.getByRole("heading", { name: "Book Two" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "A psalm of David" })).toBeInTheDocument();
  });

  it("renders nothing extra for a project imported before headings were split out", () => {
    headingsByVerse.set({});
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(document.querySelectorAll(".section-heading")).toHaveLength(0);
  });
});

describe("VerseList one review surface (layered-rules 4.3)", () => {
  const text = "அந்த காகம் பறந்தது.";
  const flaggedEnd = Array.from("அந்த காகம்").length;

  afterEach(() => languageQaFindingsByVerse.set({}));

  it("offers every finding on a span carried by two sources, each with its own actions", async () => {
    seed(text, [finding({ id: "gr-1", start_offset: 0, end_offset: flaggedEnd, engine: "wildebeest",
      explanation: "Mixed script" })]);
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ id: "lqa-9" })] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="lqa-9"]') as HTMLElement);
    const menu = screen.getByRole("menu", { name: "Findings on this text" });
    // One flat menu: a header line per finding, then its own actions.
    expect(menu.textContent).toContain("wildebeest: Mixed script");
    expect(menu.textContent).toContain("Language QA: Possible missing வல்லினம்.");
    expect(screen.getByRole("menuitem", { name: "Accept finding" })).toBeInTheDocument();
    await fireEvent.click(screen.getByRole("menuitem", { name: "Ignore this occurrence" }));
    expect(decideVerse).toHaveBeenCalledWith("1", "6", "lqa-9", "ignored", undefined,
      expect.objectContaining({ source: "languageQa" }));
  });

  it("reaches a Language QA scope from the mixed menu, which a flyout used to hide", async () => {
    seed(text, [finding({ id: "gr-2", start_offset: 0, end_offset: flaggedEnd, engine: "wildebeest",
      explanation: "Mixed script" })]);
    housestyleRecord.mockResolvedValue({ entries: [], proposals: [], thresholds: {}, entry: {} });
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ id: "lqa-m" })] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="lqa-m"]') as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Ignore this occurrence: Book" }));
    await waitFor(() => expect(housestyleRecord).toHaveBeenCalledWith(expect.objectContaining({
      scope: "word-in-book", word: "அந்த காகம்" })));
  });

  it("walks Language QA marks with the keyboard and opens their menu", async () => {
    seed(text);
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ id: "lqa-k" })] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.keyDown(verseRow(), { key: "F10", shiftKey: true });
    expect(screen.getByRole("menuitem", { name: 'Use "அந்தக் காகம்"' })).toBeInTheDocument();
  });

  it("does not show a verse as clean while a Language QA mark is drawn on it", () => {
    seed(text);
    checkStatusByVerse.set({ "1:6": "succeeded" });
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding()] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(verseRow().classList.contains("approved")).toBe(false);
    expect(verseRow().querySelector(".vnum")?.textContent).not.toContain("✓");
  });
});


describe("VerseList house style (layered-rules 6.3/6.4)", () => {
  afterEach(() => languageQaFindingsByVerse.set({}));

  it("records a scoped Ignore as house style after ignoring the occurrence", async () => {
    seed("அந்த காகம் பறந்தது.");
    housestyleRecord.mockResolvedValue({ entries: [], proposals: [], thresholds: {}, entry: {} });
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ id: "lqa-s" })] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark.m-lqa-sandhi") as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Ignore this occurrence: Book" }));
    await waitFor(() => expect(housestyleRecord).toHaveBeenCalledWith({
      scope: "word-in-book", ruleId: "ta-irv/tamil.vallinam-missing", word: "அந்த காகம்", provenance: "explicit",
      evidence: [{ chapter: "1", verse: "6", decisionId: "lqa-s" }] }));
    expect(decideVerse).toHaveBeenCalledWith("1", "6", "lqa-s", "ignored", undefined, expect.anything());
  });

  it("shows what the learner learned from an Ignore, with Undo", async () => {
    seed("அந்த காகம் பறந்தது.");
    const learned = { key: "k-learned", word: "அந்த காகம்", ruleId: "ta-irv/tamil.vallinam-missing",
                      evidence: [{}, {}, {}] };
    decideVerse.mockResolvedValue({ houseStyle: { learned } });
    housestyleSetState.mockResolvedValue({ entries: [], proposals: [], thresholds: {}, entry: learned });
    languageQaFindingsByVerse.set({ "1:6": [lqaFinding({ id: "lqa-l" })] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark.m-lqa-sandhi") as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Ignore this occurrence" }));
    expect(await screen.findByText(/Learned: “அந்த காகம்” is house style/)).toBeInTheDocument();
    await fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(housestyleSetState).toHaveBeenCalledWith("k-learned", "undone");
    expect(screen.queryByText(/Learned:/)).toBeNull();
  });
});

describe("VerseList change history and Raw view", () => {
  beforeEach(() => {
    seed(PHP_1_6);
    historyCountByVerse.set({});
  });
  afterEach(() => {
    rawView.set(false);
    project.set(null);
  });

  it("shows ↺ with the edit count only on an edited verse, and opens its history", async () => {
    verseHistory.mockResolvedValue({ total: 0, truncated: false, entries: [] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.queryByRole("button", { name: /Change history of verse/ })).toBeNull();
    historyCountByVerse.set({ [verseKey("1", "6")]: 2 });
    const button = await screen.findByRole("button", { name: "Change history of verse 6: 2 edits" });
    expect(button).toHaveTextContent("↺2");
    await fireEvent.click(button);
    expect(await screen.findByRole("dialog", { name: /Change history of/ })).toBeTruthy();
    expect(verseHistory).toHaveBeenCalledWith({ chapter: "1", verse: "6" });
  });

  it("offers Change history in the verse menu", async () => {
    verseHistory.mockResolvedValue({ total: 0, truncated: false, entries: [] });
    project.set({ path: "/p", bookId: "php" } as never);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector('[data-verse-key="1:6"]') as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Change history…" }));
    expect(await screen.findByRole("dialog", { name: /Change history of/ })).toBeTruthy();
  });

  it("Raw view shows the stored string, markers and footnote included, and keeps marks on the same words", async () => {
    const raw = Array.from(PHP_1_6);
    const start = raw.join("").indexOf("कि जिसने");
    const at = Array.from(PHP_1_6.slice(0, start)).length;
    seed(PHP_1_6, [finding({ start_offset: at, end_offset: at + 2, original_text: "कि" })]);
    rawView.set(true);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const text = document.querySelector(".vtext") as HTMLElement;
    expect(text.classList.contains("raw")).toBe(true);
    expect(text.textContent).toContain("\\f + \\fr 1.6");
    expect(screen.queryByLabelText(FOOTNOTE_MARKER)).toBeNull();
    expect(text.querySelector("mark")?.textContent).toBe("कि");
  });
});

describe("landing on a finding's span (#402)", () => {
  afterEach(() => {
    cancelVerseEdit();
    focusedFindingId.set(null);
    languageQaFindingsByVerse.set({});
  });

  const twoFindings = () => [
    finding({ id: "f1", start_offset: 0, end_offset: 5, original_text: "alpha" }),
    finding({ id: "f2", start_offset: 6, end_offset: 10, original_text: "beta" }),
  ];

  function textarea(): HTMLTextAreaElement {
    return document.querySelector('[data-verse-key="1:6"] textarea') as HTMLTextAreaElement;
  }

  it("a left click on a mark rings that finding instead of clearing the ring, and scrolls nothing", async () => {
    seed("alpha beta", twoFindings());
    focusedFindingId.set("f1");
    const scrollTo = vi.spyOn(Element.prototype, "scrollTo");
    try {
      render(VerseList, { props: { onSelect: (verse: string) => selectedVerse.set(verse) } });
      expect(document.querySelector("mark.panel-ring")?.textContent).toBe("alpha");
      await fireEvent.click(document.querySelector('[data-finding-ids~="f2"]') as HTMLElement);
      expect(get(selectedVerse)).toBe("6");
      expect(get(focusedFindingId)).toBe("f2");
      await waitFor(() => expect(document.querySelector("mark.panel-ring")?.textContent).toBe("beta"));
      await waitFor(() => expect(document.querySelector("mark.reveal-flash")?.textContent).toBe("beta"));
      await tick();
      expect(scrollTo).not.toHaveBeenCalled();
    } finally {
      scrollTo.mockRestore();
    }
  });

  it("a reveal into a verse skips the verse-to-top scroll and centres the mark", async () => {
    seed("alpha beta", twoFindings());
    chapterVerseNums.set({ "1": ["6", "7"] });
    verseTexts.update((texts) => ({ ...texts, [verseKey("1", "7")]: "gamma delta" }));
    verseDisplay.update((display) => ({ ...display, [verseKey("1", "7")]: displayFor("gamma delta") }));
    findingsByVerse.update((map) => ({ ...map, [verseKey("1", "7")]: [
      finding({ id: "f7", verse: 7, start_offset: 0, end_offset: 5, original_text: "gamma" })] }));
    const scrollTo = vi.spyOn(Element.prototype, "scrollTo");
    const scrollIntoView = vi.fn();
    (Element.prototype as unknown as { scrollIntoView: unknown }).scrollIntoView = scrollIntoView;
    try {
      render(VerseList, { props: { onSelect: (verse: string) => selectedVerse.set(verse) } });
      selectedVerse.set("6");
      await waitFor(() => expect(scrollTo).toHaveBeenCalled());
      scrollTo.mockClear();
      expect(await revealFinding("f7", { navigate: () => selectedVerse.set("7") })).toBe(true);
      expect(get(selectedVerse)).toBe("7");
      expect(scrollTo).not.toHaveBeenCalled();
      expect(scrollIntoView).toHaveBeenCalledWith({ block: "center" });
      const mark = document.querySelector('[data-finding-ids~="f7"]') as HTMLElement;
      expect(mark.classList.contains("panel-ring")).toBe(true);
      expect(mark.classList.contains("reveal-flash")).toBe(true);
    } finally {
      scrollTo.mockRestore();
      delete (Element.prototype as unknown as { scrollIntoView?: unknown }).scrollIntoView;
    }
  });

  it("Edit… on a Greek Room mark opens the verse with the finding's words selected", async () => {
    seed("alpha beta", twoFindings());
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="f2"]') as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Edit…" }));
    const area = await waitFor(() => {
      expect(textarea()).not.toBeNull();
      return textarea();
    });
    await waitFor(() => expect(area.selectionStart).toBe(6));
    expect(area.value.slice(area.selectionStart, area.selectionEnd)).toBe("beta");
  });

  it("a double-click on the ringed mark keeps the ring and opens no editor", async () => {
    seed("alpha beta", twoFindings());
    render(VerseList, { props: { onSelect: (verse: string) => selectedVerse.set(verse) } });
    const mark = document.querySelector('[data-finding-ids~="f2"]') as HTMLElement;
    await fireEvent.click(mark);
    expect(get(focusedFindingId)).toBe("f2");
    await fireEvent.dblClick(mark);
    await tick();
    expect(textarea()).toBeNull();
    expect(get(focusedFindingId)).toBe("f2");
  });
});

describe("character styles from the display payload (#213)", () => {
  // The engine's own display for this string (verseDisplayFixtures.ts):
  // \nd over "Lord", \wj over "said so to him" with a nested \+it over "so".
  const RED_LETTERS = "the \\nd Lord\\nd*, \\wj said \\+it so\\+it* to him\\wj*.";

  it("wraps the styled words in their classes, nested styles stacked, and shows no marker", () => {
    seed(RED_LETTERS);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const body = document.querySelector(".vbody") as HTMLElement;
    expect(body.textContent?.trim()).toBe("the Lord, said so to him.");
    expect(body.textContent).not.toContain("\\");
    expect(body.querySelector(".st-nd")?.textContent).toBe("Lord");
    expect(Array.from(body.querySelectorAll(".st-wj")).map((el) => el.textContent)).toEqual(["said ", "so", " to him"]);
    const nested = body.querySelector(".st-it") as HTMLElement;
    expect(nested.textContent).toBe("so");
    expect(nested.classList.contains("st-wj")).toBe(true);
  });

  it("keeps a finding's underline on a styled word, and the style on the underlined word", () => {
    // Finding offsets index the stored string, where the markers before
    // "said" push it well past its place in the plain text.
    const start = Array.from(RED_LETTERS.slice(0, RED_LETTERS.indexOf("said"))).length;
    seed(RED_LETTERS, [finding({ id: "f1", start_offset: start, end_offset: start + 4, original_text: "said" })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const mark = document.querySelector('[data-finding-ids~="f1"]') as HTMLElement;
    expect(mark.textContent).toBe("said");
    expect(mark.classList.contains("m-gr")).toBe(true);
    expect(mark.classList.contains("st-wj")).toBe(true);
    expect(document.querySelector(".st-nd")?.textContent).toBe("Lord");
  });

  it("converts style bounds past an astral character to UTF-16, like note positions", () => {
    // Not in the fixtures: a hand-built display with one italic span after a
    // two-unit character. Code points 2-5 of "𝔸 abc d" are "abc".
    const text = "𝔸 abc d";
    seed(text);
    verseDisplay.set({ [verseKey("1", "6")]: { plain: text, notes: [], removed: [], styles: [{ marker: "it", start: 2, end: 5 }], warnings: [] } });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(document.querySelector(".st-it")?.textContent).toBe("abc");
  });

  it("draws nothing in Raw view, where the markers themselves are shown", () => {
    seed(RED_LETTERS);
    rawView.set(true);
    try {
      render(VerseList, { props: { onSelect: vi.fn() } });
      expect(document.querySelector(".st-wj")).toBeNull();
      expect(document.querySelector(".vtext")?.textContent).toContain("\\wj");
    } finally {
      rawView.set(false);
    }
  });
});

describe("VerseList ring from the panel's F8", () => {
  beforeEach(() => seed("मसीह यीशु के दास पौलुस"));
  afterEach(() => {
    focusedFindingId.set(null);
    languageQaFindingsByVerse.set({});
  });

  it("rings the mark F8 moved to, and a row click clears it", async () => {
    languageQaFindingsByVerse.set({ [verseKey("1", "6")]: [
      lqaFinding({ id: "q1", chapter: "1", verse: "6", start: 0, end: 4, originalText: "मसीह" }),
      lqaFinding({ id: "q2", chapter: "1", verse: "6", start: 5, end: 9, originalText: "यीशु" })] });
    focusedFindingId.set("q2");
    render(VerseList, { props: { onSelect: vi.fn() } });
    const ringed = await waitFor(() => {
      const mark = document.querySelector("mark.active-finding");
      expect(mark).not.toBeNull();
      return mark as HTMLElement;
    });
    expect(ringed.textContent).toBe("यीशु");
    expect(ringed.classList.contains("panel-ring")).toBe(true);
    await fireEvent.click(document.querySelector('[data-verse-key="1:6"]') as HTMLElement);
    expect(get(focusedFindingId)).toBeNull();
  });
});


describe("VerseList word actions, as the indic-qa editor offers them", () => {
  const text = "मसीह यीशु के दास पौलुस";

  /** The browser's answer to "which character is under the pointer". */
  function pointAt(word: string, within = 1): void {
    const root = document.querySelector('[data-verse-key="1:6"] .vtext') as HTMLElement;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const at = (node.nodeValue ?? "").indexOf(word);
      if (at >= 0) {
        (document as unknown as { caretRangeFromPoint: () => Partial<Range> }).caretRangeFromPoint =
          () => ({ startContainer: node as Node, startOffset: at + within });
        return;
      }
    }
    throw new Error(`${word} is not in the verse`);
  }

  beforeEach(() => {
    seed(text);
    project.set({ path: "/p", bookId: "php" } as never);
    languageQaWordsAdd.mockReset().mockResolvedValue({ entries: [], count: 1 });
    languageQaOccurrences.mockReset().mockResolvedValue({ word: "यीशु", source: "irv", match: "text", ready: true,
      total: 0, truncated: false, hits: [] });
  });
  afterEach(() => {
    delete (document as unknown as { caretRangeFromPoint?: unknown }).caretRangeFromPoint;
    languageQaFindingsByVerse.set({});
    project.set(null);
  });

  it("offers Add, Copy and Search on an unmarked word under the pointer", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    pointAt("यीशु");
    await fireEvent.contextMenu(verseRow(), { clientX: 5, clientY: 5 });
    const menu = screen.getByRole("menu");
    expect(menu.textContent).toContain("“यीशु”");
    expect(screen.getByRole("menuitem", { name: "Copy word" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Flag “यीशु” for review…" })).toBeEnabled();
    await fireEvent.click(screen.getByRole("menuitem", { name: "Add “यीशु” to dictionary (this book)" }));
    await waitFor(() => expect(languageQaWordsAdd).toHaveBeenCalledWith("/p", ["यीशु"], "book"));
  });

  it("Search in this book looks for any run of the text", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    pointAt("यीशु");
    await fireEvent.contextMenu(verseRow(), { clientX: 5, clientY: 5 });
    await fireEvent.click(screen.getByRole("menuitem", { name: "Search in this book" }));
    await waitFor(() => expect(languageQaOccurrences).toHaveBeenCalledWith("/p", "यीशु", "irv", 200, "text"));
  });

  it("offers Add on a misspelling's mark and drops the mark at once; not where Add cannot silence it", async () => {
    const typo = lqaFinding({ id: "u1", rule: "hi.lex.unknown", ruleId: "hi-irv/hi.lex.unknown", category: "typo",
      layer: "lexicon", start: 5, end: 9, originalText: "यीशु", suggestions: [] });
    languageQaFindingsByVerse.set({ "1:6": [typo] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="u1"]') as HTMLElement);
    const started = performance.now();
    await fireEvent.click(screen.getByRole("menuitem", { name: "Add “यीशु” to dictionary (this book)" }));
    expect(document.querySelector('[data-finding-ids~="u1"]')).toBeNull();
    expect(performance.now() - started).toBeLessThan(250);
    await waitFor(() => expect(languageQaWordsAdd).toHaveBeenCalledWith("/p", ["यीशु"], "book"));

    cleanup();
    languageQaFindingsByVerse.set({ "1:6": [{ ...typo, id: "m1", category: "unicode", ruleId: "ta-irv/indicqa.shape.malformed" }] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="m1"]') as HTMLElement);
    expect(screen.queryByRole("menuitem", { name: /to dictionary/ })).toBeNull();
  });
});

describe("VerseList right-click, ring and notices (#236)", () => {
  afterEach(() => {
    vi.useRealTimers();
    focusedFindingId.set(null);
  });

  /** seed() plus a second verse, 7, carrying one underlined finding. */
  function seedTwoVerses(): void {
    seed("alpha beta");
    chapterVerseNums.set({ "1": ["6", "7"] });
    verseTexts.update((texts) => ({ ...texts, [verseKey("1", "7")]: "gamma delta" }));
    verseDisplay.update((display) => ({ ...display, [verseKey("1", "7")]: displayFor("gamma delta") }));
    findingsByVerse.update((map) => ({ ...map, [verseKey("1", "7")]: [
      finding({ id: "f7", verse: 7, start_offset: 0, end_offset: 5, original_text: "gamma" })] }));
  }

  it("does not scroll a verse to the top when one of its underlined words is right-clicked", async () => {
    seedTwoVerses();
    const scrollTo = vi.spyOn(Element.prototype, "scrollTo");
    try {
      render(VerseList, { props: { onSelect: (verse: string) => selectedVerse.set(verse) } });
      // Navigation that is not a click (Go to, a report row) still scrolls.
      selectedVerse.set("6");
      await waitFor(() => expect(scrollTo).toHaveBeenCalled());
      scrollTo.mockClear();

      await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="f7"]') as HTMLElement);
      expect(get(selectedVerse)).toBe("7");
      expect(screen.getByRole("menu")).toBeInTheDocument();
      await tick();
      await tick();
      expect(scrollTo).not.toHaveBeenCalled();
    } finally {
      scrollTo.mockRestore();
    }
  });

  it("a right-click on an underlined word clears the panel's F8 ring, as a left click does", async () => {
    seed("alpha beta", [
      finding({ id: "f1", start_offset: 0, end_offset: 5, original_text: "alpha" }),
      finding({ id: "f2", start_offset: 6, end_offset: 10, original_text: "beta" }),
    ]);
    focusedFindingId.set("f1");
    render(VerseList, { props: { onSelect: (verse: string) => selectedVerse.set(verse) } });
    expect(document.querySelector("mark.panel-ring")?.textContent).toBe("alpha");
    await fireEvent.contextMenu(document.querySelector('[data-finding-ids~="f2"]') as HTMLElement);
    expect(get(focusedFindingId)).toBeNull();
    expect(document.querySelector("mark.panel-ring")).toBeNull();
  });

  it("clears an error notice by itself, and sooner from its close button", async () => {
    vi.useFakeTimers();
    seed("alpha beta", [finding({
      start_offset: 0, end_offset: 5, original_text: "moved", suggested_replacement: "omega",
    })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    await fireEvent.contextMenu(document.querySelector("mark") as HTMLElement);
    await fireEvent.click(screen.getByRole("menuitem", { name: "Accept finding" }));
    const notice = () => document.querySelector(".context-notice");
    expect(notice()?.textContent).toMatch(/stale/i);

    // An error stays long enough to read, then goes.
    vi.advanceTimersByTime(9_000);
    await tick();
    expect(notice()).not.toBeNull();
    vi.advanceTimersByTime(1_500);
    await tick();
    expect(notice()).toBeNull();

    // Shown again, the close button clears it at once.
    await fireEvent.click(screen.getByRole("menuitem", { name: "Accept finding" }));
    expect(notice()).not.toBeNull();
    await fireEvent.click(within(notice() as HTMLElement).getByRole("button", { name: "Dismiss" }));
    expect(notice()).toBeNull();
  });
});

describe("VerseList open-issue pill (#383)", () => {
  // seed() leaves the Language QA store alone; these tests fill it.
  beforeEach(() => languageQaFindingsByVerse.set({}));
  afterEach(() => { languageQaFindingsByVerse.set({}); reviewTabRequest.set(null); });
  const pill = () => screen.queryByTestId("open-issue-pill");
  // 2026-11-15: an instant hint (use:tooltip), not a native title.
  const hintOf = async (el: HTMLElement): Promise<string | null> => {
    await fireEvent.mouseEnter(el);
    const text = screen.getByRole("tooltip").textContent;
    await fireEvent.mouseLeave(el);
    return text;
  };
  const gr = (id: string, severity: QaFinding["severity"] = "low") =>
    finding({ id, engine: "wildebeest", check_type: "wildebeest.script.mixed", category: "unicode", severity });

  it("shows the count with a breakdown in its title, coloured by the worst open severity", async () => {
    seed("alpha beta", [gr("g1", "low"), finding({ id: "a1", engine: "local", category: "alignment", severity: "medium" })]);
    languageQaFindingsByVerse.set({ [verseKey("1", "6")]: [lqaFinding({ id: "l1", severity: "high" })] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    const badge = pill() as HTMLElement;
    expect(badge).toHaveTextContent("3");
    expect(badge).not.toHaveAttribute("title");
    expect(await hintOf(badge)).toBe("3 open findings · 1 Greek Room, 1 alignment, 1 Language QA. Click to review");
    // A raised, coloured number beside the verse number, not a chip.
    const css: string = readFileSync(resolve("src/lib/components/VerseList.svelte"), "utf8");
    expect(css).toMatch(/\.issue-pill \{[^}]*background: transparent; color: var\(--danger\)/);
    expect(css).toMatch(/\.vnum-mark, \.issue-pill \{ position: relative; top: -\.5em;/);
    expect(badge).toHaveClass("sev-high");
    expect(verseRow().querySelector(".vnum")?.textContent).not.toContain("✓");
  });

  it("counts down as findings are decided and disappears at zero, when ✓ takes over", async () => {
    const two = [gr("g1"), gr("g2", "medium")];
    seed("alpha beta", two);
    checkStatusByVerse.set({ [verseKey("1", "6")]: "succeeded" });
    alignmentStatusByVerse.set({ [verseKey("1", "6")]: "complete" });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(pill()).toHaveTextContent("2");
    expect(pill()).toHaveClass("sev-medium");

    findingsByVerse.set({ [verseKey("1", "6")]: [two[0], { ...two[1], status: "ignored" }] });
    await tick();
    expect(pill()).toHaveTextContent("1");
    expect(pill()).toHaveClass("sev-low");

    findingsByVerse.set({ [verseKey("1", "6")]: two.map((f) => ({ ...f, status: "ignored" as const })) });
    await tick();
    expect(pill()).toBeNull();
    expect(verseRow().querySelector(".vnum")?.textContent).toContain("✓");
  });

  it("keeps the ⚠ of a failed check beside the pill", async () => {
    seed("alpha beta", [gr("g1")]);
    checkStatusByVerse.set({ [verseKey("1", "6")]: "failed" });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(verseRow().querySelector(".vnum")?.textContent).toContain("⚠");
    expect(pill()).toHaveTextContent("1");
  });

  it("a click selects the verse and reveals the Review panel on the first open finding's tab", async () => {
    setSidePanel("review", { open: false });
    seed("alpha beta", [finding({ id: "t1", engine: "local", category: "translation_note" }), gr("g1")]);
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(pill() as HTMLElement);
    expect(onSelect).toHaveBeenCalledWith("6");
    expect(get(sidePanels).review.open).toBe(true);
    expect(get(reviewTabRequest)).toBe("tntw");

    cleanup();
    reviewTabRequest.set(null);
    seed("alpha beta", []);
    languageQaFindingsByVerse.set({ [verseKey("1", "6")]: [lqaFinding({ id: "l1" })] });
    render(VerseList, { props: { onSelect } });
    await fireEvent.click(pill() as HTMLElement);
    expect(get(reviewTabRequest)).toBe("lqa");
    reviewTabRequest.set(null);
  });
});

describe("VerseList ✓ and alignment glyph (Benz, 2026-10-09)", () => {
  function clearVerse(alignment: "complete" | "complete_cross_verse" | "partial" | "untouched" | "invalid", findings: QaFinding[] = []): void {
    seed("alpha beta", findings);
    checkStatusByVerse.set({ [verseKey("1", "6")]: "succeeded" });
    alignmentStatusByVerse.set({ [verseKey("1", "6")]: alignment });
  }
  const number = () => verseRow().querySelector(".vnum") as HTMLElement;
  // 2026-11-15: an instant hint on the number (use:tooltip), not a native title.
  const numberHint = async (): Promise<string | null> => {
    const main = number().querySelector(".vnum-main") as HTMLElement;
    expect(number()).not.toHaveAttribute("title");
    await fireEvent.mouseEnter(main);
    const text = screen.getByRole("tooltip").textContent;
    await fireEvent.mouseLeave(main);
    return text;
  };

  it("ticks a verse only when it is checked, has nothing open and its alignment is complete", async () => {
    clearVerse("complete");
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(number().textContent).toContain("✓");
    expect(await numberHint()).toBe("Checked: no open findings, alignment complete");
    expect(verseRow().classList.contains("approved")).toBe(true);
  });

  it("ticks a verse completed through a cross-verse link or a null decision, and says so (#228)", async () => {
    clearVerse("complete_cross_verse");
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(number().textContent).toContain("✓");
    expect(await numberHint()).toBe("Checked: no open findings, alignment complete (cross-verse)");
    expect(verseRow().classList.contains("approved")).toBe(true);
    const glyph = screen.getByLabelText(/Open Align Words/) as HTMLElement;
    expect(glyph).toHaveClass("complete_cross_verse");
    await fireEvent.mouseEnter(glyph);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Alignment: complete (cross-verse)");
    await fireEvent.mouseLeave(glyph);
  });

  it.each([
    ["partial", "Not clear: alignment partial"],
    ["untouched", "Not clear: not aligned"],
    ["invalid", "Not clear: alignment invalid"],
  ] as const)("does not tick a verse whose alignment is %s, and says why", async (alignment, title) => {
    clearVerse(alignment);
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(number().textContent).not.toContain("✓");
    expect(await numberHint()).toBe(title);
  });

  it("does not tick a verse with an open finding, even when aligned", async () => {
    clearVerse("complete", [finding({ start_offset: 0, end_offset: 5, original_text: "alpha" })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(number().textContent).not.toContain("✓");
    expect(await numberHint()).toBe("Not clear: 1 open finding");
  });

  it("colours the ⇄ by alignment state", async () => {
    clearVerse("partial");
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(screen.getByRole("button", { name: /Alignment partial for verse 6/ }).classList.contains("partial")).toBe(true);
  });
});

describe("finding numbers never split a word (#172)", () => {
  it("renders the number after the whole word, with the mark still on the matched letters", () => {
    const text = "அப்படி திரும்பினாள்.";
    seed(text, [finding({ id: "tw-1", start_offset: 0, end_offset: 4, category: "translation_word" })]);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const body = document.querySelector(".vbody") as HTMLElement;
    expect(body.querySelector("mark")?.textContent).toBe("அப்ப");
    const sup = body.querySelector("sup.finding-num") as HTMLElement;
    expect(sup.textContent).toBe("1");
    // The text before the number is the whole word, not its first four letters.
    expect(body.textContent?.startsWith("அப்படி1 ")).toBe(true);
    expect(body.querySelectorAll("sup.finding-num")).toHaveLength(1);
  });
});

describe("the verse container carries the project language (#286)", () => {
  beforeEach(() => seed(PHP_1_6));

  it("sets lang from the project's language code, so index.css can order the target face for it", () => {
    project.set({ path: "/p", bookId: "php", bookName: "Philippians", chapters: ["1"], targetLanguageId: "pan" } as never);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const container = document.querySelector(".editor-scroll") as HTMLElement;
    expect(container.getAttribute("lang")).toBe("pan");
    expect(verseRow().closest("[lang]")).toBe(container);
  });

  it("carries no lang when the import recorded no language code", () => {
    project.set({ path: "/p", bookId: "php", bookName: "Philippians", chapters: ["1"] } as never);
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect((document.querySelector(".editor-scroll") as HTMLElement).hasAttribute("lang")).toBe(false);
  });
});


// #357: the Paratext note badge, fed a chapter at a time by paratextNotes.ts.
describe("VerseList Paratext note badge (#357)", () => {
  beforeEach(() => {
    seed(PHP_1_6);
    paratextNoteCountsByVerse.set({});
    paratextNotesForChapter.mockReset();
  });
  afterEach(() => {
    project.set(null);
    setSidePanel("paratext", { open: false, width: 340 });
  });

  it("loads the chapter's counts and shows the open threads on the verse", async () => {
    paratextNotesForChapter.mockResolvedValue({
      state: "ready", book: "PHP", chapter: "1", verses: {}, counts: { "6": { open: 2, resolved: 1 } },
    });
    project.set({ path: "C:/p/php", bookId: "php", bookName: "Philippians", targetLanguage: "Hindi",
                  tcVersion: "", chapters: ["1"], checkTypes: {} });
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });

    const badge = await screen.findByRole("button", { name: "Paratext notes on verse 6: 2 open" });
    expect(badge).toHaveTextContent("PT 2");
    expect(paratextNotesForChapter).toHaveBeenCalledWith("1");
    expect(get(paratextNoteCountsByVerse)).toEqual({ [verseKey("1", "6")]: { open: 2, resolved: 1 } });

    await fireEvent.click(badge);
    expect(onSelect).toHaveBeenCalledWith("6");
    expect(get(sidePanels).paratext.open).toBe(true);
  });

  it("shows no badge without open threads, and the counts go with the book", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    paratextNoteCountsByVerse.set({ [verseKey("1", "6")]: { open: 0, resolved: 3 } });
    await tick();
    expect(screen.queryByTestId("paratext-note-badge")).toBeNull();
    paratextNoteCountsByVerse.set({ [verseKey("1", "6")]: { open: 1, resolved: 0 } });
    expect(await screen.findByTestId("paratext-note-badge")).toHaveTextContent("PT 1");
    resetBookState();
    expect(get(paratextNoteCountsByVerse)).toEqual({});
  });
});

describe("VerseList word.select mark (#260)", () => {
  const PLAIN = "மசீ யீசு கிறிஸ்து அடியான்";

  function selectInside(vtext: HTMLElement, from: number, to: number): () => void {
    // jsdom has no layout, so the browser selection is stood in for: a range
    // over the verse's own text node, as a drag across a word leaves it.
    const node = (vtext.querySelector(".vbody") as HTMLElement).firstChild as Text;
    const range = { startContainer: node, endContainer: node, startOffset: from, endOffset: to };
    const selection = { rangeCount: 1, isCollapsed: from === to, getRangeAt: () => range };
    const original = window.getSelection;
    window.getSelection = (() => selection) as unknown as typeof window.getSelection;
    return () => { window.getSelection = original; };
  }

  beforeEach(() => {
    seed(PLAIN);
    perfSamples.set([]);
  });

  it("records a word.select sample from the mousedown to the mouseup that leaves a selection in the verse", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    const vtext = verseRow().querySelector(".vtext") as HTMLElement;
    const restore = selectInside(vtext, 4, 8);
    try {
      await fireEvent.mouseDown(vtext);
      expect(perfInFlight("word.select")).toBe(true);
      await fireEvent.mouseUp(vtext);
      // Earlier tests' samples can still land at their paint: only this action counts.
      await waitFor(() => expect(get(perfSamples).filter((s) => s.action === "word.select")).toHaveLength(1));
      const sample = get(perfSamples).find((s) => s.action === "word.select")!;
      expect(sample.tier).toBe("A");
      expect(sample.detail).toBe("6");
      expect(sample.completeMs).toBeGreaterThanOrEqual(0);
    } finally {
      restore();
    }
  });

  it("drops the mark when the mouseup leaves no word and no selection", async () => {
    render(VerseList, { props: { onSelect: vi.fn() } });
    const vtext = verseRow().querySelector(".vtext") as HTMLElement;
    await fireEvent.mouseDown(vtext);
    await fireEvent.mouseUp(vtext);
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(perfInFlight("word.select")).toBe(false);
    expect(get(perfSamples).filter((s) => s.action === "word.select")).toEqual([]);
  });
});

// #426: the keyboard route to the verse menu's Paratext note command.
describe("VerseList Paratext note key (#426)", () => {
  beforeEach(() => {
    seed(PHP_1_6);
    paratextNotesForChapter.mockResolvedValue({ state: "ready", book: "PHP", chapter: "1", verses: {}, counts: {} });
    project.set({ path: "C:/p/php", bookId: "php", bookName: "Philippians", targetLanguage: "Hindi",
                  tcVersion: "", chapters: ["1"], checkTypes: {} });
  });
  afterEach(() => {
    project.set(null);
    paratextNoteRequest.set(null);
    setSidePanel("paratext", { open: false, width: 340 });
  });

  it("N on a focused verse asks the notes panel for a note on it and reveals the panel", async () => {
    const onSelect = vi.fn();
    render(VerseList, { props: { onSelect } });
    const row = await waitFor(() => document.querySelector('[data-verse-key="1:6"]') as HTMLElement);
    await fireEvent.keyDown(row, { key: "n" });
    expect(onSelect).toHaveBeenCalledWith("6");
    expect(get(paratextNoteRequest)).toEqual({ chapter: "1", verse: "6", selectedText: "", record: undefined });
    expect(get(sidePanels).paratext.open).toBe(true);
    // Ctrl+N is not the command (it stays the browser's / the app's).
    paratextNoteRequest.set(null);
    await fireEvent.keyDown(row, { key: "n", ctrlKey: true });
    expect(get(paratextNoteRequest)).toBeNull();
  });
});

// #507: paragraph and poetry lines, Selah, a psalm title inside a verse, and
// the reference line under a heading. jsdom does not lay out, so these check
// structure and classes; the indents themselves need the desktop app.
describe("VerseList paragraph and poetry lines (#507)", () => {
  // The engine's own displays for these strings (verseDisplayFixtures.ts).
  const PSALM_3_1 = "Lord, how\n\\q2 many are they \\qs Selah\\qs*\n\\q1";
  const WITH_NOTE = "But you\n\\q2 are a shield\\f + \\ft a note\\f*\n\\q1 my glory";
  const TITLE = "a\n\\d A Psalm of David\n\\q1";
  const key = verseKey("1", "6");

  afterEach(() => {
    paraOpenersByVerse.set({});
    historyCountByVerse.set({});
    headingsByVerse.set({});
    rawView.set(false);
  });

  /** The verse's own text as the selection helpers read it: no button labels. */
  function ownText(root: Element): string {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: (node) => (node.parentElement?.closest("button") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    let text = "";
    for (let node = walker.nextNode(); node; node = walker.nextNode()) text += node.nodeValue ?? "";
    return text;
  }

  /** Every offset into the verse counts characters from its start, so the
   *  text must begin with exactly the plain text. The template leaves one
   *  space after the last piece, as it did before there were lines. */
  function expectOwnText(plain: string): void {
    const text = ownText(verseRow().querySelector(".vtext") as HTMLElement);
    expect(text.slice(0, plain.length)).toBe(plain);
    expect(text.slice(plain.length).trim()).toBe("");
  }

  const lines = () => Array.from(verseRow().querySelectorAll<HTMLElement>(".vline"));

  it("draws each poetry line as its own line, classed by its marker", () => {
    seed(PSALM_3_1);
    paraOpenersByVerse.set({ [key]: "q1" });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(verseRow().querySelector(".vbody")?.classList.contains("structured")).toBe(true);
    expect(lines().map((line) => [line.classList.contains("pl-q1"), line.classList.contains("pl-q2"), line.textContent?.trim()]))
      .toEqual([[true, false, "Lord, how"], [false, true, "many are they Selah"]]);
    // No marker is shown, and Selah is styled inside its own line.
    expect(verseRow().querySelector(".vtext")?.textContent).not.toContain("\\");
    expect(lines()[1].querySelector(".st-qs")?.textContent).toBe("Selah");
  });

  it("adds, drops and moves no character: the text read back is the engine's plain text", () => {
    for (const raw of [PSALM_3_1, WITH_NOTE, TITLE]) {
      seed(raw);
      paraOpenersByVerse.set({ [key]: "q1" });
      render(VerseList, { props: { onSelect: vi.fn() } });
      expectOwnText(displayFor(raw).plain);
      cleanup();
    }
  });

  it("maps a selection on the second line to the same plain offsets as before", () => {
    seed(PSALM_3_1);
    paraOpenersByVerse.set({ [key]: "q1" });
    render(VerseList, { props: { onSelect: vi.fn() } });
    const vtext = verseRow().querySelector(".vtext") as HTMLElement;
    const walker = document.createTreeWalker(lines()[1], NodeFilter.SHOW_TEXT);
    const node = walker.nextNode() as Text;
    expect(node.nodeValue?.startsWith("many")).toBe(true);
    const range = { startContainer: node, endContainer: node, startOffset: 0, endOffset: 4 };
    const original = window.getSelection;
    window.getSelection = (() => ({ rangeCount: 1, isCollapsed: false, getRangeAt: () => range })) as unknown as typeof window.getSelection;
    try {
      const plain = displayFor(PSALM_3_1).plain;
      expect(selectionInVerse(vtext)).toEqual({ start: plain.indexOf("many"), end: plain.indexOf("many") + 4 });
    } finally {
      window.getSelection = original;
    }
  });

  it("keeps a footnote callout on its own line", () => {
    seed(WITH_NOTE);
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(lines().map((line) => line.querySelectorAll(".note-btn").length)).toEqual([0, 1, 0]);
    expect(lines().map((line) => line.className.split(" ").filter((name) => name.startsWith("pl-")))).toEqual([[], ["pl-q2"], ["pl-q1"]]);
  });

  it("draws a psalm title inside a verse as a title line", () => {
    seed(TITLE);
    render(VerseList, { props: { onSelect: vi.fn() } });
    const title = verseRow().querySelector(".vline.pl-d") as HTMLElement;
    expect(title.textContent?.trim()).toBe("A Psalm of David");
  });

  it("leaves a verse of ordinary prose exactly as it was: no line element at all", () => {
    seed("alpha beta");
    paraOpenersByVerse.set({ [key]: "p" });
    render(VerseList, { props: { onSelect: vi.fn() } });
    const body = verseRow().querySelector(".vbody") as HTMLElement;
    expect(body.classList.contains("structured")).toBe(false);
    expect(lines()).toHaveLength(0);
    expect((body.firstChild as Text).nodeValue).toBe("alpha beta");
  });

  it("opens a verse in the paragraph the verse before it ended with", () => {
    seed(PSALM_3_1);
    chapterVerseNums.set({ "1": ["6", "7"] });
    verseTexts.update((texts) => ({ ...texts, [verseKey("1", "7")]: "gamma delta" }));
    verseDisplay.update((display) => ({ ...display, [verseKey("1", "7")]: displayFor("gamma delta") }));
    render(VerseList, { props: { onSelect: vi.fn() } });
    // Verse 6 ends with \q1 and verse 7 has no marker of its own.
    const next = document.querySelector('[data-verse-key="1:7"]') as HTMLElement;
    const [line] = Array.from(next.querySelectorAll<HTMLElement>(".vline"));
    expect(line.classList.contains("pl-q1")).toBe(true);
    expect(line.textContent?.trim()).toBe("gamma delta");
  });

  it("shows the stored string with its markers in Raw view, as one block", () => {
    seed(PSALM_3_1);
    paraOpenersByVerse.set({ [key]: "q1" });
    rawView.set(true);
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(lines()).toHaveLength(0);
    expect(verseRow().querySelector(".vtext")?.textContent).toContain("\\q2 many are they \\qs Selah\\qs*");
  });

  it("keeps the change-history mark on the verse's last line, and where it was for prose", () => {
    seed(PSALM_3_1);
    paraOpenersByVerse.set({ [key]: "q1" });
    historyCountByVerse.set({ [key]: 2 });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(lines()[0].querySelector(".history-btn")).toBeNull();
    expect(lines()[1].querySelector(".history-btn")?.textContent).toBe("↺2");
    cleanup();

    seed("alpha beta");
    historyCountByVerse.set({ [key]: 1 });
    render(VerseList, { props: { onSelect: vi.fn() } });
    expect(verseRow().querySelectorAll(".vtext .history-btn")).toHaveLength(1);
    expectOwnText("alpha beta");
  });

  describe("the marker toolbar over the edit box", () => {
    async function openEditor(raw: string): Promise<HTMLTextAreaElement> {
      seed(raw);
      paraOpenersByVerse.set({ [key]: "q1" });
      render(VerseList, { props: { onSelect: vi.fn() } });
      await fireEvent.click(screen.getByLabelText("Edit verse 6"));
      return verseRow().querySelector("textarea") as HTMLTextAreaElement;
    }
    const tool = (name: string) => verseRow().querySelector(`.vedit-tools [data-markup="${name}"]`) as HTMLButtonElement;

    it("is shown only while a verse is edited, with a button for each marker edit", async () => {
      seed(PSALM_3_1);
      render(VerseList, { props: { onSelect: vi.fn() } });
      expect(document.querySelector(".vedit-tools")).toBeNull();
      await fireEvent.click(screen.getByLabelText("Edit verse 6"));
      const toolbar = screen.getByRole("toolbar", { name: "USFM markers for verse 6" });
      expect(Array.from(toolbar.querySelectorAll("button")).map((button) => button.textContent))
        .toEqual(["Keyword", "Selah", "\\q", "\\q1", "\\q2", "\\q3", "Break line", "Join line"]);
      // The edit box still holds the stored string, markers and all.
      expect((verseRow().querySelector("textarea") as HTMLTextAreaElement).value).toBe(PSALM_3_1);
    });

    it("sends the textarea's selection to the engine and shows the string it answers with", async () => {
      const raw = "Lord, how\n\\q2 many are they Selah";
      const area = await openEditor(raw);
      const from = raw.indexOf("Selah");
      area.setSelectionRange(from, from + 5);
      const marked = "Lord, how\n\\q2 many are they \\qs Selah\\qs*";
      verseMarkup.mockResolvedValue({ text: marked, start: from + 4, end: from + 9, changed: true, reason: "" });
      await fireEvent.click(tool("qs"));
      await waitFor(() => expect(area.value).toBe(marked));
      expect(verseMarkup).toHaveBeenCalledWith({ text: raw, action: "style", marker: "qs", start: from, end: from + 5, opening: "" });
      expect(area.value.slice(area.selectionStart, area.selectionEnd)).toBe("Selah");
      // Nothing is saved until the reviewer saves.
      expect(editVerse).not.toHaveBeenCalled();
    });

    it("sends a level with the cursor's place, and a break with the level the verse opens at", async () => {
      const raw = "Lord, how\n\\q2 many are they";
      const area = await openEditor(raw);
      area.setSelectionRange(raw.indexOf("many"), raw.indexOf("many"));
      verseMarkup.mockResolvedValue({ text: raw, start: 0, end: 0, changed: false, reason: "" });
      await fireEvent.click(tool("q3"));
      await waitFor(() => expect(verseMarkup).toHaveBeenCalledTimes(1));
      expect(verseMarkup).toHaveBeenLastCalledWith({ text: raw, action: "level", marker: "q3", start: raw.indexOf("many"), end: raw.indexOf("many"), opening: "" });
      area.setSelectionRange(5, 5);
      await fireEvent.click(tool("break"));
      await waitFor(() => expect(verseMarkup).toHaveBeenCalledTimes(2));
      expect(verseMarkup).toHaveBeenLastCalledWith({ text: raw, action: "break", marker: "", start: 5, end: 5, opening: "q1" });
      await fireEvent.click(tool("join"));
      await waitFor(() => expect(verseMarkup).toHaveBeenCalledTimes(3));
      expect(verseMarkup).toHaveBeenLastCalledWith({ text: raw, action: "join", marker: "", start: 5, end: 5, opening: "" });
    });

    it("says why when the engine changes nothing, and keeps the selection in the textarea on a press", async () => {
      const area = await openEditor("Lord, how\n\\q2 many");
      area.setSelectionRange(2, 2);
      verseMarkup.mockResolvedValue({ text: area.value, start: 2, end: 2, changed: false, reason: "The first line takes its level from the verse before it." });
      // A mouse press on a tool must not move focus out of the textarea.
      const press = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
      tool("q2").dispatchEvent(press);
      expect(press.defaultPrevented).toBe(true);
      await fireEvent.click(tool("q2"));
      expect(await screen.findByText("The first line takes its level from the verse before it.")).toBeInTheDocument();
      expect(area.value).toBe("Lord, how\n\\q2 many");
    });
  });

  describe("what stands outside the verses", () => {
    afterEach(() => project.set(null));

    it("draws a psalm title above verse 1 as a title, not as a verse line or a sticky heading", () => {
      seed(PSALM_3_1);
      headingsByVerse.set({ [key]: [{ tag: "d", text: "A Psalm of David, when he fled." }] });
      render(VerseList, { props: { onSelect: vi.fn() } });
      const title = screen.getByRole("heading", { name: "A Psalm of David, when he fled." });
      expect(title.classList.contains("title")).toBe(true);
      expect(title.classList.contains("unstuck")).toBe(true);
      // Above the verse row, and not in the verse's own text.
      expect(title.compareDocumentPosition(verseRow())).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
      expect(verseRow().textContent).not.toContain("A Psalm of David");
    });

    it("edits a heading in place and shows the headings the engine stored", async () => {
      seed("alpha beta");
      headingsByVerse.set({ [key]: [{ tag: "ms", text: "BOOK TWO" }, { tag: "s", text: "The Lord answers" }] });
      const onSelect = vi.fn();
      render(VerseList, { props: { onSelect } });
      await fireEvent.click(screen.getByLabelText("Edit the heading: The Lord answers"));
      const input = screen.getByLabelText("Text of the heading") as HTMLInputElement;
      editHeading.mockResolvedValue({ chapter: "1", verse: "6", index: 1, warnings: [],
        headings: [{ tag: "ms", text: "BOOK TWO" }, { tag: "s", text: "The Lord replies" }] });
      await fireEvent.input(input, { target: { value: "The Lord replies" } });
      await fireEvent.keyDown(input, { key: "Enter" });
      expect(await screen.findByRole("heading", { name: "The Lord replies" })).toBeInTheDocument();
      // The chapter and verse the list is showing, and this heading's place among that verse's headings.
      expect(editHeading).toHaveBeenCalledWith("1", "6", 1, "The Lord replies", "The Lord answers");
      // The major heading beside it is untouched, and editing a heading selects no verse.
      expect(screen.getByRole("heading", { name: "BOOK TWO" }).classList.contains("major")).toBe(true);
      expect(onSelect).not.toHaveBeenCalled();
    });

    it("shows the book's introduction above the first chapter's verses", async () => {
      seed("alpha beta");
      bookIntroduction.mockResolvedValue({ bookId: "psa", entries: [
        { index: 4, tag: "is", text: "Introduction", display: displayFor("Introduction") },
        { index: 5, tag: "ip", text: "About the book.", display: displayFor("About the book.") },
      ] });
      project.set({ path: "C:/p/psa", bookId: "psa", bookName: "Psalms", targetLanguage: "English",
                    tcVersion: "", chapters: ["1", "2"], checkTypes: {} });
      render(VerseList, { props: { onSelect: vi.fn() } });
      const intro = await screen.findByRole("region", { name: "Book introduction" });
      expect(Array.from(intro.querySelectorAll(".intro-text")).map((line) => line.textContent)).toEqual(["Introduction", "About the book."]);
      expect(intro.compareDocumentPosition(verseRow())).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
      // Not on a later chapter.
      cleanup();
      currentChapter.set("2");
      chapterVerseNums.set({ "2": ["6"] });
      render(VerseList, { props: { onSelect: vi.fn() } });
      await waitFor(() => expect(bookIntroduction).toHaveBeenCalledTimes(2));
      expect(screen.queryByRole("region", { name: "Book introduction" })).toBeNull();
    });
  });

  it("marks a reference line (\\r) under a heading, and only it", () => {
    seed("alpha beta");
    headingsByVerse.set({ [key]: [{ tag: "s", text: "John the Baptist" }, { tag: "r", text: "(Mark 1:1-8)" }, { tag: "ms", text: "Book Two" }] });
    render(VerseList, { props: { onSelect: vi.fn() } });
    const classOf = (name: string) => screen.getByRole("heading", { name }).classList;
    expect(classOf("(Mark 1:1-8)").contains("reference")).toBe(true);
    expect(classOf("John the Baptist").contains("reference")).toBe(false);
    expect(classOf("Book Two").contains("reference")).toBe(false);
    expect(classOf("Book Two").contains("major")).toBe(true);
  });
});
