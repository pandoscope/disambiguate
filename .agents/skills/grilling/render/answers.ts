/**
 * Answer export of the grilling page: which reasons the page offers for
 * a choice, what one answer exports as, and which answers a copy carries.
 * Pure functions with no DOM, so the export is testable outside a
 * browser; page.ts only lays out what these return.
 *
 * Compiled and inlined into template.html with page.ts by build.ts.
 */

import type { AnswerState } from "./decision-context.ts";
import type { QuestionViewModel } from "./view-model.ts";

/**
 * One question's answer as the page exports it for pasting into chat.
 * An empty one, `{}`, says that an answer copied before was cleared.
 */
export interface ExportedAnswer {
  /** Chosen slot id, e.g. "A2"; absent when skipped. */
  answer?: string;
  /** The free-text ruling, when the free-text slot was chosen. */
  freeText?: string;
  /** The chosen option's if-clause, confirmed as why it was chosen. */
  chosenBecause?: string;
  /** What changes in what the chosen option entails. */
  amendment?: string;
  /** If-clauses confirmed as why the other options lost. */
  rejectionReasons?: string[];
  /** The text that overrides the chosen option's stated reason. */
  correction?: string;
  /** Cited preferences the decider says do not apply here. */
  disconfirmedPreferences?: string[];
  /** True when the question was skipped. */
  skipped?: true;
}

/** Exported answers keyed by question id, e.g. "S1Q2". */
export type ExportedAnswers = Record<string, ExportedAnswer>;

/** One reason the page offers, with the slot it belongs to. */
export interface OfferedReason {
  /** Slot id, e.g. "A2". */
  slot: string;
  /** The slot's if-clause. */
  reason: string;
}

/** The reasons the page offers once a slot is chosen. */
export interface ReasonPrompts {
  /** The chosen option's if-clause, offered as why this one; absent when it has none. */
  chosenBecause?: OfferedReason;
  /** Every other listed option's if-clause, offered as why not that one. */
  whyNot: OfferedReason[];
}

/**
 * The reasons to offer for a choice.
 *
 * @param q - The question's view model.
 * @param chosen - The chosen slot number, free-text slot included.
 * @returns The chosen option's if-clause apart from the other options'.
 */
export function reasonPrompts(q: QuestionViewModel, chosen: number): ReasonPrompts {
  const chosenId = `A${chosen}`;
  return {
    chosenBecause: q.candidateReasons.find((candidate) => candidate.slot === chosenId),
    whyNot: q.candidateReasons.filter((candidate) => candidate.slot !== chosenId),
  };
}

/**
 * What one question's answer exports as.
 *
 * @param q - The question's view model.
 * @param state - The answer state the page holds for it.
 * @returns The exported answer, or undefined while the question is
 *   neither answered nor skipped.
 */
export function exportAnswer(q: QuestionViewModel, state: AnswerState): ExportedAnswer | undefined {
  const disconfirmed = state.disconfirmedPreferences?.length ? { disconfirmedPreferences: state.disconfirmedPreferences } : {};
  if (state.skipped) return { ...disconfirmed, skipped: true };
  if (state.chosen === undefined) return undefined;
  const prompts = reasonPrompts(q, state.chosen);
  const listedChosen = !q.options[state.chosen - 1].freeText;
  // A tick survives a change of choice in the page's state; only the
  // chosen option's own if-clause can travel as chosenBecause, and only
  // the other options' as rejection reasons. The state holds reason
  // text, not slots, so another option with the same if-clause as the
  // chosen one cannot carry that text out as a rejection either.
  const whyNot = new Set(prompts.whyNot.map((candidate) => candidate.reason));
  if (prompts.chosenBecause) whyNot.delete(prompts.chosenBecause.reason);
  const rejectionReasons = (state.rejectionReasons ?? []).filter((reason) => whyNot.has(reason));
  const confirmed = state.chosenBecause !== undefined && state.chosenBecause === prompts.chosenBecause?.reason;
  return {
    answer: `A${state.chosen}`,
    ...(state.freeText && { freeText: state.freeText }),
    ...(confirmed && { chosenBecause: state.chosenBecause }),
    ...(listedChosen && state.amendment && { amendment: state.amendment }),
    ...(rejectionReasons.length && { rejectionReasons }),
    ...(state.correction && { correction: state.correction }),
    ...disconfirmed,
  };
}

/**
 * The answers that are new or changed since the last copy.
 *
 * @param current - Every answer the page exports now.
 * @param copied - The answers as the last copy carried them.
 * @returns The entries of `current` that `copied` lacks or holds
 *   differently, plus an empty entry for each answer `copied` holds and
 *   `current` no longer has; empty when nothing changed.
 */
export function answersSince(current: ExportedAnswers, copied: ExportedAnswers): ExportedAnswers {
  // Both sides come from exportAnswer, which builds keys in one fixed
  // order, so equal answers serialize equally.
  const changed: ExportedAnswers = {};
  for (const [id, answer] of Object.entries(current)) {
    if (JSON.stringify(answer) !== JSON.stringify(copied[id])) changed[id] = answer;
  }
  // An answer cleared since the last copy still stands in the agent's
  // session JSON; the empty entry tells the agent to remove it.
  for (const id of Object.keys(copied)) {
    if (!(id in current)) changed[id] = {};
  }
  return changed;
}
