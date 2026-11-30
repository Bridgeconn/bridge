// What a held control says while something runs (#528).
//
// Editing, aligning and the checks are held while a check job runs, and since
// #505 while a proofreading run has the open book still to read, through the
// same flag (checkingProgress.running). Every such control said "Wait for
// background checking to finish", which is not what a proofreading run is,
// and testers took it for a fault. While a run holds the book the hint names
// it and says there are two ways out; otherwise it is what it was.
//
// A run holds only the books it has still to read: a control on any other
// book is not held by it and never shows these words.
import { derived } from "svelte/store";
import { proofreadingHoldsOpenBook } from "./proofreading";

/** The words for a control held by a proofreading run. */
export const PROOFREADING_HOLD = "This book is still to be read by the proofreading run: wait for it or cancel the run";

/** Why an AI review cannot be started while a proofreading run goes on, in
 *  any book: the two would draw on the same provider and allowance, and the
 *  engine refuses it. Said by every control that starts one. */
export const AI_WAITS = "A proofreading run is using the AI. Wait for it, or cancel it, before starting an AI review";

/** The opening of a hint on a held control, to be followed by " before
 *  editing", " before aligning" and the like, or used alone. */
export const waitWords = derived(proofreadingHoldsOpenBook, ($held) =>
  $held ? PROOFREADING_HOLD : "Wait for background checking to finish");
