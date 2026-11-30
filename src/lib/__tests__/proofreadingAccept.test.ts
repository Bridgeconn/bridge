import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { get } from "svelte/store";

const api = vi.hoisted(() => ({ editVerse: vi.fn() }));
vi.mock("../api/bridgeClient", () => ({ bridge: api }));

import {
  PROPOSAL_ATTRIBUTE, isVerseTextFinding, openProofreadingProposal, proposalState, verseTextFor,
} from "../proofreadingAccept";
import { checkingProgress, currentChapter, selectedVerse, verseTexts } from "../stores";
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

  it("offers only a finding in a verse's own words", () => {
    expect(isVerseTextFinding(finding())).toBe(true);
    expect(isVerseTextFinding(finding({ location: "" }))).toBe(true);
    expect(isVerseTextFinding(finding({ location: "Heading" }))).toBe(false);
    expect(isVerseTextFinding(finding({ location: "Footnote" }))).toBe(false);
    expect(isVerseTextFinding(finding({ chapter: "Intro", verse: "", location: "Introduction" }))).toBe(false);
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
    expect(proposalState(finding({ location: "Heading" }), { "1:7": VERSE })).toBe("unknown");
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

  it("refuses where it has no business: another verse, an edit in hand, a run, no proposal, a heading", async () => {
    expect((await openProofreadingProposal(finding({ verse: "9" }))).message).toBe("The editor is not on this verse.");
    expect((await openProofreadingProposal(finding({ suggested: "" }))).opened).toBe(false);
    expect((await openProofreadingProposal(finding({ location: "Heading" }))).opened).toBe(false);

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
