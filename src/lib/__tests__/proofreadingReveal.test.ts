import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { get } from "svelte/store";

import {
  HIGHLIGHT_NAME, clearProofreadingHighlight, revealProofreadingText, textRange,
} from "../proofreadingReveal";
import { introOpen } from "../editorPrefs";
import { currentChapter, selectedVerse } from "../stores";

function page(html: string): HTMLElement {
  document.body.innerHTML = html;
  return document.body;
}

// #528: a proofreading finding is not a mark in the verse text, so its words
// are found in what is on screen and lit from outside.
describe("textRange", () => {
  it("finds words that run through several elements, and passes over a footnote's caller", () => {
    const root = page('<div class="vtext">In the <span class="s">beginning</span> God<button>f</button> created <mark>the heavens</mark>.</div>');
    // The words are matched without the caller's "f"; the range that lights
    // them runs from the first word to the last, over the caller between.
    const range = textRange(root, "beginning God created the heavens");
    expect(range?.startContainer.textContent).toBe("beginning");
    expect(range?.startOffset).toBe(0);
    expect(range?.endContainer.textContent).toBe("the heavens");
    expect(range?.endOffset).toBe("the heavens".length);
    expect(textRange(root, "In the beginning")?.toString()).toBe("In the beginning");
    expect(textRange(root, "God f created")).toBeNull();
  });

  it("matches spaces loosely, and says so when the words are not there", () => {
    const root = page("<p>one  two\nthree</p>");
    expect(textRange(root, "one two three")?.toString()).toBe("one  two\nthree");
    expect(textRange(root, "four")).toBeNull();
    expect(textRange(root, "   ")).toBeNull();
  });

  it("takes a full stop or a bracket in the words as itself", () => {
    const root = page("<p>(a.b) axb</p>");
    expect(textRange(root, "(a.b)\naxb")?.toString()).toBe("(a.b) axb");
    expect(textRange(page("<p>axb</p>"), "a.b")).toBeNull();
  });
});

describe("revealProofreadingText", () => {
  const highlights = new Map<string, unknown>();
  class FakeHighlight { constructor(public range: Range) {} }

  beforeEach(() => {
    highlights.clear();
    vi.stubGlobal("CSS", { highlights, escape: (value: string) => value });
    vi.stubGlobal("Highlight", FakeHighlight);
    currentChapter.set("1");
    selectedVerse.set("7");
    introOpen.set(true);
  });
  afterEach(() => {
    clearProofreadingHighlight();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    selectedVerse.set(null);
  });

  const lit = () => (highlights.get(HIGHLIGHT_NAME) as FakeHighlight | undefined)?.range.toString();

  it("lights the quoted words in the selected verse and brings them into view", async () => {
    page('<div data-verse-key="1:6"><div class="vtext">a blameless man</div></div>'
      + '<div data-verse-key="1:7"><div class="vtext">For an overseer must be <i>blameless</i>, as God\'s steward.</div></div>');
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    expect(await revealProofreadingText({ chapter: "1", verse: "7", original: "must be blameless" })).toBe(true);
    expect(lit()).toBe("must be blameless");
    expect(scrolled).toHaveBeenCalledWith({ block: "center" });
  });

  it("lights a finding on verse 4 in the bridge that holds it", async () => {
    selectedVerse.set("3-5");
    page('<div data-verse-key="1:3-5"><div class="vtext">three four five</div></div>');
    expect(await revealProofreadingText({ chapter: "1", verse: "4", original: "four" })).toBe(true);
    expect(lit()).toBe("four");
  });

  it("lights nothing when the editor is on another verse, or the words are a heading's", async () => {
    page('<div data-verse-key="1:7"><div class="vtext">For an overseer</div></div>');
    expect(await revealProofreadingText({ chapter: "1", verse: "9", original: "overseer" })).toBe(false);
    expect(await revealProofreadingText({ chapter: "2", verse: "7", original: "overseer" })).toBe(false);
    expect(await revealProofreadingText({ chapter: "1", verse: "7", original: "A heading's words" })).toBe(false);
    expect(lit()).toBeUndefined();
  });

  it("takes the light off when the reader moves to another verse, and for the next finding", async () => {
    page('<div data-verse-key="1:7"><div class="vtext">For an overseer</div></div>');
    await revealProofreadingText({ chapter: "1", verse: "7", original: "overseer" });
    expect(lit()).toBe("overseer");
    selectedVerse.set("8");
    expect(lit()).toBeUndefined();
    selectedVerse.set("7");
    await revealProofreadingText({ chapter: "1", verse: "7", original: "For" });
    expect(lit()).toBe("For");
    await revealProofreadingText({ chapter: "1", verse: "7", original: "not here" });
    expect(lit()).toBeUndefined();
  });

  // Joel, 2026-11-30: Intro went to the first verse. It goes to the
  // introduction, opened if it was folded, with the words lit when they are there.
  it("opens a folded introduction and lights the words in it", async () => {
    introOpen.set(false);
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    const unsubscribe = introOpen.subscribe((open) => {
      // As BookIntroduction does: the lines are drawn once it is open.
      document.body.innerHTML = open
        ? '<section class="book-intro"><div class="intro-body"><div class="intro-line"><span class="intro-text">Paul wrote to Titus</span></div></div></section>'
        : '<section class="book-intro"></section>';
    });
    try {
      expect(await revealProofreadingText({ chapter: "Intro", verse: "", original: "wrote to Titus" })).toBe(true);
      expect(get(introOpen)).toBe(true);
      expect(lit()).toBe("wrote to Titus");
      expect(scrolled).toHaveBeenCalledWith({ block: "center" });
    } finally {
      unsubscribe();
    }
  });

  it("goes to the introduction itself when the quoted words are not in it as written", async () => {
    page('<section class="book-intro"><div class="intro-body"><span class="intro-text">Paul wrote</span></div></section>');
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    expect(await revealProofreadingText({ chapter: "Intro", verse: "", original: "something else" })).toBe(false);
    expect(scrolled).toHaveBeenCalledWith({ block: "start" });
    expect(lit()).toBeUndefined();
  });

  it("selects the words where the webview has no highlight registry", async () => {
    vi.stubGlobal("CSS", { escape: (value: string) => value });
    vi.stubGlobal("Highlight", undefined);
    page('<div data-verse-key="1:7"><div class="vtext">For an overseer</div></div>');
    expect(await revealProofreadingText({ chapter: "1", verse: "7", original: "an overseer" })).toBe(true);
    expect(window.getSelection()?.toString()).toBe("an overseer");
  });
});
