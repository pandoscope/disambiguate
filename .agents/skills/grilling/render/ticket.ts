/**
 * The rulings section of a finished grilling session, as the agent posts
 * or merges it into the session's target ticket (recording.md,
 * "Artifact embedding").
 *
 * The wording comes from the session, never retyped: the chosen option
 * as entailed, the principal's own words quoted, and the considered
 * alternatives with their rejection reasons. Personal-preference framing
 * (rule matches, scores, disconfirmations) goes only to the store, so
 * none of it appears here.
 *
 * Tracker form: one paragraph or list item per line, never hard-wrapped
 * (AGENTS.md, "Tracker Content Formatting").
 */

import type { AnswerState, DecisionOption, DecisionQuestion, GrillingSession } from "./decision-context.ts";

/**
 * Render a finished session's rulings as tracker markdown.
 *
 * @param session - A validated grilling session whose every question is
 *   answered or skipped.
 * @returns The rulings section, ending in a newline: a heading naming
 *   the session, then per question its heading, its ruling, a near-tie
 *   revisit condition when the ruling broke one, and the considered
 *   alternatives with their rejection reasons.
 * @throws Error naming the first question still open.
 */
export function renderRulings(session: GrillingSession): string {
  const lines: string[] = [`## Rulings of grilling session S${session.session}`, ""];
  for (const question of session.questions) {
    const id = `S${session.session}Q${question.seq}`;
    if (question.answer === undefined) {
      throw new Error(
        `${id} is still open — the rulings come from a finished session: answer or skip every question first (question: ${JSON.stringify(question.question)})`,
      );
    }
    lines.push(`### ${id} — ${question.question}`, "", ...rulingLines(question, question.answer));
  }
  return lines.join("\n");
}

/**
 * The ruling of one answered question, and what it was chosen over.
 *
 * @param question - The question.
 * @param answer - Its answer: a chosen slot or a skip.
 * @returns Lines ending in a blank line.
 */
function rulingLines(question: DecisionQuestion, answer: AnswerState): string[] {
  if (answer.chosen === undefined) {
    return ["**Ruling:** none; the question was skipped.", ""];
  }
  const lines = [`**Ruling:** ${chosenText(question, answer)}`, ""];
  const tie = nearTieLine(question, answer.chosen);
  if (tie) lines.push(tie, "");
  const alternatives = alternativeLines(question, answer);
  if (alternatives.length) lines.push("Considered alternatives:", "", ...alternatives, "");
  return lines;
}

/**
 * The text of the ruling itself.
 *
 * @param question - The question.
 * @param answer - Its answer, with a chosen slot.
 * @returns The chosen option as entailed, followed by its amendment and
 *   its reason (a correction in the principal's words, or the confirmed
 *   if-clause); or the free-text ruling quoted.
 */
function chosenText(question: DecisionQuestion, answer: AnswerState): string {
  const chosen = answer.chosen as number;
  const option = question.options[chosen - 1];
  if (option === undefined) {
    // The free-text slot: validation guarantees freeText is present.
    return `A${chosen}, in the principal's words: ${quote(answer.freeText as string)}`;
  }
  const parts = [sentence(optionText(option, chosen))];
  if (answer.amendment) parts.push(`Amended, in the principal's words: ${quote(answer.amendment)}.`);
  // A correction overrides the stated reason, so it takes the place of
  // chosenBecause rather than standing beside it.
  if (answer.correction) {
    parts.push(`Chosen because, in the principal's words: ${quote(answer.correction)}.`);
  } else if (answer.chosenBecause) {
    parts.push(`Chosen because ${answer.chosenBecause}.`);
  }
  return parts.join(" ");
}

/**
 * The revisit condition of a near tie the ruling broke (recording.md,
 * "Near-ties").
 *
 * @param question - The question.
 * @param chosen - The chosen slot number.
 * @returns The line naming the other tied slots and what they differ
 *   on; undefined when the question has no near tie or the chosen slot
 *   is not part of it.
 */
function nearTieLine(question: DecisionQuestion, chosen: number): string | undefined {
  if (!question.nearTie || !question.nearTie.slots.includes(chosen)) return undefined;
  const others = question.nearTie.slots
    .filter((slot) => slot !== chosen)
    .map((slot) => optionName(question.options[slot - 1], slot));
  return `Near tie with ${others.join(" and ")} on ${question.nearTie.differsOn}; revisit if that changes.`;
}

/**
 * The listed options not chosen, each with its rejection reason, then
 * the confirmed rejection reasons that name no listed option.
 *
 * @param question - The question.
 * @param answer - Its answer, with a chosen slot.
 * @returns One list item per line; empty when nothing was passed over.
 */
function alternativeLines(question: DecisionQuestion, answer: AnswerState): string[] {
  const confirmed = answer.rejectionReasons ?? [];
  const lines = question.options.flatMap((option, i) => {
    if (i + 1 === answer.chosen) return [];
    return [`- ${sentence(optionText(option, i + 1))} ${rejectionText(option, confirmed)}`];
  });
  const ifClauses = question.options.map((option) => option.ifClause);
  for (const reason of confirmed) {
    if (!ifClauses.includes(reason)) lines.push(`- Further rejection reason the principal confirmed: ${quote(reason)}`);
  }
  return lines;
}

/**
 * Why one option lost. Per reading.md, a non-chosen option's if-clause
 * is presumed false unless the principal ticked it as a rejection reason.
 *
 * @param option - A listed option not chosen.
 * @param confirmed - The answer's confirmed rejection reasons.
 * @returns "No rejection reason stated." for an option without an
 *   if-clause; otherwise its if-clause, marked confirmed or not.
 */
function rejectionText(option: DecisionOption, confirmed: string[]): string {
  if (option.ifClause === undefined) return "No rejection reason stated.";
  if (confirmed.includes(option.ifClause)) {
    return `Would win if ${option.ifClause}; the principal confirmed that as why it lost.`;
  }
  return `Would win if ${option.ifClause}; not confirmed as why it lost.`;
}

/**
 * A listed option with what it entails, e.g. "A1 · Postgres: reuse …".
 *
 * @param option - The option.
 * @param slot - Its 1-based slot number.
 * @returns The option's name and entails, without a closing period.
 */
function optionText(option: DecisionOption, slot: number): string {
  return `${optionName(option, slot)}: ${option.entails}`;
}

/**
 * A listed option's name, e.g. "A2 · SQLite".
 *
 * @param option - The option.
 * @param slot - Its 1-based slot number.
 * @returns The slot id and label.
 */
function optionName(option: DecisionOption, slot: number): string {
  return `A${slot} · ${option.label}`;
}

/**
 * Close a text as a sentence.
 *
 * @param text - Text that may or may not end in a full stop.
 * @returns The text unchanged when it ends in ".", "!" or "?"; else the
 *   text with "." appended.
 */
function sentence(text: string): string {
  const closed = text.endsWith(".") || text.endsWith("!") || text.endsWith("?");
  return closed ? text : `${text}.`;
}

/**
 * Quote the principal's own words verbatim.
 *
 * @param words - The text as given.
 * @returns The text between typographic quotes.
 */
function quote(words: string): string {
  return `“${words}”`;
}
