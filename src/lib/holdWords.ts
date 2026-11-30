// What a held control says while something runs (#528).
//
// Editing, aligning and the checks are held while a check job runs, and since
// #505 while a proofreading run does, through the same flag
// (checkingProgress.running). Every such control said "Wait for background
// checking to finish", which is not what a proofreading run is, and testers
// took it for a fault. While a proofreading run is active the hint names it
// and says there are two ways out; otherwise it is what it was.
//
// This is wording only: what is held, and for how long, is unchanged.
import { derived } from "svelte/store";
import { proofreadingRunning } from "./proofreading";

/** The words for a control held by a proofreading run. */
export const PROOFREADING_HOLD = "A proofreading run is in progress: wait for it or cancel it";

/** The opening of a hint on a held control, to be followed by " before
 *  editing", " before aligning" and the like, or used alone. */
export const waitWords = derived(proofreadingRunning, ($running) =>
  $running ? PROOFREADING_HOLD : "Wait for background checking to finish");
