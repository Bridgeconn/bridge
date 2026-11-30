import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { get } from "svelte/store";

const api = vi.hoisted(() => ({ editVerse: vi.fn() }));
vi.mock("../api/bridgeClient", () => ({ bridge: api }));

import {
  PROPOSAL_ATTRIBUTE, acceptKind, chapterHeadings, isVerseTextFinding, lineProposalRequest, openProofreadingProposal,
  placeProposal, proposalState, verseTextFor,
} from "../proofreadingAccept";
import { checkingProgress, currentChapter, headingsByVerse, selectedVerse, verseTexts } from "../stores";
import { cancelVerseEdit, editText, editingChapter, editingVerse, startVerseEdit } from "../verseEditor";
import type { ProofreadingRow } from "../types/proofreading";

function finding(overrides: Partial<ProofreadingRow> = {}): ProofreadingRow {
  return { id: "f1", book: "TIT", chapter: "1", verse: "7", issueType: "Possible typo", category: "Typo",
    severity: "Low", confidence: "Medium", original: "blamless", suggested: "blameless", explanation: "",
    referenceNote: "", decisionNeeded: "No", location: "Verse text", anchor: "", ...overrides };
}

const VERSE = "For an overseer must be blamless, as God's steward.";
const idle = { running: false, percent: 0, label: "", jobId: "", state: "idle", error: "", scope: "chapter" } as never;

// #528, Joel for the team 2026-11-30: Accept opens the verse in the editor it
// already has, with the proposal in place and selected. It saves nothing.
describe("proofreadingAccept", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    cancelVerseEdit();
    checkingProgress.set(idle);
    currentChapter.set("1");
    selectedVerse.set("7");
    verseTexts.set({ "1:7": VERSE, "1:8": "but hospitable" });
    document.body.innerHTML = '<div data-verse-key="1:7"><textarea></textarea></div>';
  });
  afterEach(() => {
    cancelVerseEdit();
    selectedVerse.set(null);
    verseTexts.set({});
    document.body.innerHTML = "";
  });

  // Joel for the team, 2026-12-01: Accept for every finding whose text has an
  // editor. Which editor depends on where the finding is.
  it("knows which editor a finding's proposal goes into", () => {
    expect(acceptKind(finding())).toBe("verse");
    expect(acceptKind(finding({ location: "" }))).toBe("verse");
    // A footnote and a cross-reference are part of the verse's stored string.
    expect(acceptKind(finding({ location: "Footnote" }))).toBe("verse");
    expect(acceptKind(finding({ location: "Cross-reference" }))).toBe("verse");
    expect(acceptKind(finding({ location: "Heading" }))).toBe("heading");
    expect(acceptKind(finding({ chapter: "Intro", verse: "", location: "Introduction" }))).toBe("introduction");
    expect(acceptKind(finding({ chapter: "1", verse: "", location: "Introduction" }))).toBe("introduction");
    expect(acceptKind(finding({ verse: "", location: "" }))).toBeNull();
    expect(isVerseTextFinding(finding({ location: "Footnote" }))).toBe(true);
    expect(isVerseTextFinding(finding({ location: "Heading" }))).toBe(false);
  });

  it("places a proposal only where the quoted words stand once", () => {
    expect(placeProposal("a blamless man", finding())).toEqual({ at: 2, count: 1, next: "a blameless man" });
    expect(placeProposal("blamless, blamless", finding())).toEqual({ at: -1, count: 2, next: "blamless, blamless" });
    expect(placeProposal("above reproach", finding())).toEqual({ at: -1, count: 0, next: "above reproach" });
  });

  it("counts a place that overlaps another as a second place", () => {
    const row = finding({ original: "aa", suggested: "b" });
    expect(placeProposal("xaaay", row)).toEqual({ at: -1, count: 2, next: "xaaay" });
    expect(placeProposal("xaay", row)).toEqual({ at: 1, count: 1, next: "xby" });
  });

  it("finds the verse a finding is on, by its id or the bridge that holds its number", () => {
    expect(verseTextFor(finding(), { "1:7": "seven" })).toEqual({ key: "1:7", verse: "7", text: "seven" });
    expect(verseTextFor(finding(), { "1:6-8": "bridge", "2:7": "other chapter" })).toEqual({ key: "1:6-8", verse: "6-8", text: "bridge" });
    expect(verseTextFor(finding(), { "2:7": "other chapter" })).toBeNull();
  });

  it("reads where a proposal stands off the verse's text, and keeps nothing", () => {
    expect(proposalState(finding(), { "1:7": VERSE })).toBe("open");
    expect(proposalState(finding(), { "1:7": VERSE.replace("blamless", "blameless") })).toBe("applied");
    expect(proposalState(finding(), { "1:7": "For an overseer must be above reproach." })).toBe("changed");
    expect(proposalState(finding(), {})).toBe("unknown");
    // A heading's and the introduction's are read from their own text.
    const heading = finding({ location: "Heading" });
    expect(proposalState(heading, { "1:7": VERSE })).toBe("unknown");
    expect(proposalState(heading, {}, { "1:5": [{ tag: "s", text: "A blamless elder" }] })).toBe("open");
    expect(proposalState(heading, {}, { "1:5": [{ tag: "s", text: "A blameless elder" }] })).toBe("applied");
    // Neither the words nor the proposal: the reading's "heading" may not be one of Bridge's.
    expect(proposalState(heading, {}, { "1:5": [{ tag: "s", text: "Elders" }] })).toBe("unknown");
    expect(proposalState(heading, {}, { "2:1": [{ tag: "s", text: "A blamless elder" }] })).toBe("unknown");
    const intro = finding({ chapter: "Intro", verse: "", location: "Introduction" });
    expect(proposalState(intro, {}, {}, null)).toBe("unknown");
    expect(proposalState(intro, {}, {}, ["Paul wrote", "to a blamless man"])).toBe("open");
    expect(proposalState(intro, {}, {}, ["Paul wrote", "to a blameless man"])).toBe("applied");
    expect(proposalState(intro, {}, {}, ["Paul wrote"])).toBe("unknown");
    // A proposal that adds to the quoted words still holds them.
    const adds = finding({ original: "God", suggested: "the God" });
    expect(proposalState(adds, { "1:7": "as God's steward" })).toBe("open");
    expect(proposalState(adds, { "1:7": "as the God's steward" })).toBe("applied");
  });

  it("opens the verse in the editor with the proposal in place and selected, and saves nothing", async () => {
    const outcome = await openProofreadingProposal(finding());
    expect(outcome).toMatchObject({ opened: true, replaced: true });
    expect(outcome.message).toMatch(/selected.*save the verse; cancel leaves the verse as it was/);
    expect(get(editingChapter)).toBe("1");
    expect(get(editingVerse)).toBe("7");
    expect(get(editText)).toBe("For an overseer must be blameless, as God's steward.");
    // The stored text is untouched and nothing went to the engine.
    expect(get(verseTexts)["1:7"]).toBe(VERSE);
    expect(api.editVerse).not.toHaveBeenCalled();
    // The editor's textarea is marked, so the selected proposal is drawn in green.
    expect(document.querySelector("textarea")?.hasAttribute(PROPOSAL_ATTRIBUTE)).toBe(true);
    // Cancel leaves the verse as it was.
    cancelVerseEdit();
    expect(get(verseTexts)["1:7"]).toBe(VERSE);
  });

  it("selects exactly the proposal's words in the editor", async () => {
    const area = document.querySelector("textarea") as HTMLTextAreaElement;
    const unsubscribe = editText.subscribe((text) => { area.value = text; });  // as the verse list binds it
    try {
      await openProofreadingProposal(finding({ original: "blamless", suggested: "above reproach" }));
      await new Promise((resolve) => setTimeout(resolve, 0));
      expect(area.value.slice(area.selectionStart, area.selectionEnd)).toBe("above reproach");
    } finally {
      unsubscribe();
    }
  });

  it("opens the bridge that holds the finding's verse", async () => {
    selectedVerse.set("6-8");
    verseTexts.set({ "1:6-8": VERSE });
    const outcome = await openProofreadingProposal(finding());
    expect(outcome.replaced).toBe(true);
    expect(get(editingVerse)).toBe("6-8");
  });

  it("does not guess: words that stand twice, or not as stored, open the verse unchanged", async () => {
    verseTexts.set({ "1:7": "blamless and blamless" });
    const twice = await openProofreadingProposal(finding());
    expect(twice).toMatchObject({ opened: true, replaced: false });
    expect(twice.message).toMatch(/stand 2 times in the verse.*make the change by hand/);
    expect(get(editText)).toBe("blamless and blamless");
    expect(document.querySelector("textarea")?.hasAttribute(PROPOSAL_ATTRIBUTE)).toBe(false);
    cancelVerseEdit();

    verseTexts.set({ "1:7": "must be \\w blam\\w*less" });
    const behind = await openProofreadingProposal(finding());
    expect(behind).toMatchObject({ opened: true, replaced: false });
    expect(behind.message).toMatch(/not in the verse as it is stored/);
    expect(get(editText)).toBe("must be \\w blam\\w*less");
  });

  it("puts a footnote's proposal into the verse's stored string, where the note is", async () => {
    verseTexts.set({ "1:7": "For an overseer\\f + \\ft a blamless note\\f* must be above reproach." });
    const outcome = await openProofreadingProposal(finding({ location: "Footnote" }));
    expect(outcome).toMatchObject({ opened: true, replaced: true });
    expect(get(editText)).toBe("For an overseer\\f + \\ft a blameless note\\f* must be above reproach.");
  });

  describe("a heading's and the introduction's", () => {
    beforeEach(() => { vi.useFakeTimers(); headingsByVerse.set({}); lineProposalRequest.set(null); });
    afterEach(() => { vi.useRealTimers(); headingsByVerse.set({}); lineProposalRequest.set(null); });
    const heading = () => finding({ location: "Heading", verse: "4" });

    it("lists a chapter's headings with the verse each introduces", () => {
      expect(chapterHeadings("1", { "1:5": [{ tag: "s", text: "Elders" }, { tag: "r", text: "(1 Tim 3)" }],
        "2:1": [{ tag: "s", text: "Other" }] })).toEqual([
        { verse: "5", index: 0, heading: { tag: "s", text: "Elders" } },
        { verse: "5", index: 1, heading: { tag: "r", text: "(1 Tim 3)" } },
      ]);
    });

    it("asks the heading that holds the words, found by its words and not by the reading's verse", async () => {
      // The reading put the heading on verse 4; Bridge keeps it with verse 5, which it introduces.
      headingsByVerse.set({ "1:5": [{ tag: "s", text: "Elders" }, { tag: "s", text: "A blamless elder" }] });
      const asked: unknown[] = [];
      const stop = lineProposalRequest.subscribe((request) => {
        if (!request) return;
        asked.push({ kind: request.kind, chapter: request.chapter, verse: request.verse, index: request.index });
        lineProposalRequest.set(null);
        request.answer({ opened: true, replaced: true, message: "in" });
      });
      try {
        expect(await openProofreadingProposal(heading())).toEqual({ opened: true, replaced: true, message: "in" });
        expect(asked).toEqual([{ kind: "heading", chapter: "1", verse: "5", index: 1 }]);
        // Nothing of a verse was opened.
        expect(get(editingVerse)).toBe("");
      } finally {
        stop();
      }
    });

    it("does not guess between two headings, and says so when none holds the words or it is another chapter", async () => {
      headingsByVerse.set({ "1:5": [{ tag: "s", text: "blamless" }], "1:9": [{ tag: "s", text: "blamless again" }] });
      expect((await openProofreadingProposal(heading())).message).toMatch(/stand in 2 headings of this chapter/);
      headingsByVerse.set({ "1:5": [{ tag: "s", text: "Elders" }] });
      expect((await openProofreadingProposal(heading())).message).toMatch(/not in a heading of this chapter/);
      expect((await openProofreadingProposal(finding({ location: "Heading", chapter: "2" }))).message)
        .toBe("The editor is not on this chapter.");
      expect(get(lineProposalRequest)).toBeNull();
    });

    it("asks the introduction, and says it is not on screen when nothing answers", async () => {
      const pending = openProofreadingProposal(finding({ chapter: "Intro", verse: "", location: "Introduction" }));
      await Promise.resolve();
      expect(get(lineProposalRequest)?.kind).toBe("introduction");
      await vi.advanceTimersByTimeAsync(2000);
      expect(await pending).toMatchObject({ opened: false, replaced: false });
      expect((await pending).message).toMatch(/introduction is not on screen/);
      // The request is not left lying for a component that mounts later.
      expect(get(lineProposalRequest)).toBeNull();
    });
  });

  it("refuses where it has no business: another verse, an edit in hand, a run, no proposal, nowhere to put it", async () => {
    expect((await openProofreadingProposal(finding({ verse: "9" }))).message).toBe("The editor is not on this verse.");
    expect((await openProofreadingProposal(finding({ suggested: "" }))).opened).toBe(false);
    expect((await openProofreadingProposal(finding({ verse: "", location: "" }))).opened).toBe(false);

    checkingProgress.set({ ...(idle as object), running: true } as never);
    expect((await openProofreadingProposal(finding())).message).toMatch(/in progress/);
    checkingProgress.set(idle);

    selectedVerse.set("8");
    expect(startVerseEdit("1", "8")).toBe(true);
    editText.set("an edit in hand");
    selectedVerse.set("7");
    const blocked = await openProofreadingProposal(finding());
    expect(blocked).toMatchObject({ opened: false, replaced: false });
    expect(blocked.message).toBe("Save or cancel the verse you are editing first.");
    // The edit in hand is not thrown away.
    expect(get(editingVerse)).toBe("8");
    expect(get(editText)).toBe("an edit in hand");
  });
});
