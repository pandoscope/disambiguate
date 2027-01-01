/**
 * Client-side renderer of the grilling artifact page. Runs inside the
 * pre-built template: reads the injected grilling-session JSON from the
 * data script tag and builds the interactive DOM from the view model —
 * next/previous navigation across questions, clickable answers whose
 * state persists while navigating, the chosen option's reason apart from
 * the others' rejection reasons, an amend field, a free-text box, a skip
 * control, the agenda still to come, and a JSON export of the answers new
 * since the last copy (or of the whole session) that the user pastes back
 * into chat (and into decision memory).
 *
 * Compiled and inlined into template.html by build.ts — the template is
 * static; data arrives only as JSON, never as concatenated HTML.
 */

import { buildViewModel } from "./view-model.ts";
import type { QuestionViewModel } from "./view-model.ts";
import { reasonPrompts, exportAnswer, answersSince } from "./answers.ts";
import type { ExportedAnswers } from "./answers.ts";
import type { GrillingSession, AnswerState } from "./decision-context.ts";

/**
 * Create an element with a class and optional text.
 *
 * @param tag - Element tag name.
 * @param className - CSS class to set.
 * @param text - Text content (set via textContent; data is never markup).
 * @returns The created element.
 */
function el(tag: string, className: string, text?: string): HTMLElement {
  const node = document.createElement(tag);
  node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/**
 * Build the segmented-donut score marker: one arc segment per
 * contribution, sized by its share of THIS option's score (purple for
 * the user's preferences, the second accent for agent judgment), with
 * the option's share of the question total in the center.
 *
 * @param score - The option's score view (pct + breakdown).
 * @returns An inline SVG element.
 */
function scoreDonut(score: {
  pct: number;
  breakdown: { label: string; pct: number; ofOptionPct: number; source: "preference" | "agent" }[];
}): SVGSVGElement {
  const NS = "http://www.w3.org/2000/svg";
  const size = 34;
  const c = size / 2;
  const r = 14;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  svg.setAttribute("class", "score-donut");

  const colorFor = (source: "preference" | "agent") =>
    source === "preference" ? "var(--accent)" : "var(--accent2)";
  const shares = score.breakdown.filter((b) => b.ofOptionPct > 0);
  if (shares.length === 1) {
    const ring = document.createElementNS(NS, "circle");
    ring.setAttribute("cx", String(c));
    ring.setAttribute("cy", String(c));
    ring.setAttribute("r", String(r));
    ring.setAttribute("fill", "none");
    ring.setAttribute("stroke", colorFor(shares[0].source));
    ring.setAttribute("stroke-width", "3.5");
    svg.append(ring);
  } else {
    // Segmented ring: proportional arcs with a fixed gap between them.
    const totalShare = shares.reduce((sum, b) => sum + b.ofOptionPct, 0);
    const gap = 0.16;
    const available = 2 * Math.PI - gap * shares.length;
    let angle = -Math.PI / 2;
    for (const share of shares) {
      const sweep = (share.ofOptionPct / totalShare) * available;
      const x0 = c + r * Math.cos(angle);
      const y0 = c + r * Math.sin(angle);
      const x1 = c + r * Math.cos(angle + sweep);
      const y1 = c + r * Math.sin(angle + sweep);
      const path = document.createElementNS(NS, "path");
      path.setAttribute("d", `M ${x0} ${y0} A ${r} ${r} 0 ${sweep > Math.PI ? 1 : 0} 1 ${x1} ${y1}`);
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", colorFor(share.source));
      path.setAttribute("stroke-width", "3.5");
      svg.append(path);
      angle += sweep + gap;
    }
  }

  const text = document.createElementNS(NS, "text");
  text.setAttribute("x", String(c));
  text.setAttribute("y", String(c));
  text.setAttribute("class", "score-donut-text");
  text.setAttribute("text-anchor", "middle");
  text.setAttribute("dominant-baseline", "central");
  text.textContent = `${score.pct}`;
  svg.append(text);
  return svg;
}

/**
 * Build the corner marker for the free-text slot — a muted ringed "+"
 * occupying the same corner slot a scored option's donut sits in, so the
 * "Something else…" card is not left visually bare.
 *
 * @returns An inline SVG element.
 */
function writeMarker(): SVGSVGElement {
  const NS = "http://www.w3.org/2000/svg";
  const size = 34;
  const c = size / 2;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`);
  svg.setAttribute("class", "write-marker");
  // Same geometry and stroke weight as the score donut, dotted, in the
  // soft secondary accent; the + uses the donut's own text style so the
  // two corner marks read as one family.
  const ring = document.createElementNS(NS, "circle");
  ring.setAttribute("cx", String(c));
  ring.setAttribute("cy", String(c));
  ring.setAttribute("r", "14");
  ring.setAttribute("fill", "none");
  ring.setAttribute("stroke", "var(--accent-soft)");
  ring.setAttribute("stroke-width", "3.5");
  ring.setAttribute("stroke-dasharray", "1 4");
  ring.setAttribute("stroke-linecap", "round");
  svg.append(ring);
  const plus = document.createElementNS(NS, "text");
  plus.setAttribute("x", String(c));
  plus.setAttribute("y", String(c));
  plus.setAttribute("class", "score-donut-text");
  plus.setAttribute("text-anchor", "middle");
  plus.setAttribute("dominant-baseline", "central");
  plus.textContent = "+";
  svg.append(plus);
  return svg;
}

/**
 * Append text that may carry `backtick` spans, rendering them as <code>.
 *
 * @param parent - Element to append into.
 * @param text - The text, with backticks delimiting verbatim rules.
 */
function appendWithInlineCode(parent: HTMLElement, text: string): void {
  text.split("`").forEach((part, i) => {
    if (i % 2 === 0) {
      parent.append(document.createTextNode(part));
    } else {
      const code = document.createElement("code");
      code.textContent = part;
      parent.append(code);
    }
  });
}

/** The whole interactive page: state, navigation, and rendering. */
class GrillingPage {
  private readonly session: GrillingSession;
  private readonly vm: ReturnType<typeof buildViewModel>;
  /** Answer state per question seq — the single mutable state store. */
  private readonly answers: Map<number, AnswerState>;
  private current = 0;
  private readonly root: HTMLElement;
  /**
   * The answers as the last copy carried them. Starts as the answers the
   * session JSON already holds: the agent has those, so the first copy
   * carries only what the decider adds.
   */
  private copied: ExportedAnswers;

  /**
   * @param session - The injected grilling session.
   * @param root - Container element to render into.
   */
  constructor(session: GrillingSession, root: HTMLElement) {
    this.session = session;
    this.vm = buildViewModel(session);
    this.root = root;
    this.answers = new Map(session.questions.flatMap((q) => (q.answer ? [[q.seq, { ...q.answer }]] : [])));
    const firstOpen = session.questions.findIndex((q) => !q.answer);
    this.current = firstOpen === -1 ? session.questions.length - 1 : firstOpen;
    this.copied = this.exportAll();
    this.render();
  }

  /** Answer state of the question at the current index, created lazily. */
  private answerAt(index: number): AnswerState {
    const seq = this.session.questions[index].seq;
    let state = this.answers.get(seq);
    if (!state) {
      state = {};
      this.answers.set(seq, state);
    }
    return state;
  }

  /** Re-render the whole page from state. */
  private render(): void {
    this.root.replaceChildren();
    this.renderHeader();
    this.renderQuestion(this.vm.questions[this.current], this.answerAt(this.current));
    this.renderAgenda();
    this.renderFooter();
  }

  /** Session title plus previous/next navigation. */
  private renderHeader(): void {
    const header = el("header", "session-header");
    header.append(el("span", "session-title", this.vm.title));

    const nav = el("nav", "question-nav");
    const prev = el("button", "nav-button", "‹ Previous");
    prev.onclick = () => this.goto(this.current - 1);
    if (this.current === 0) prev.setAttribute("disabled", "");
    const next = el("button", "nav-button", "Next ›");
    next.onclick = () => this.goto(this.current + 1);
    if (this.current === this.vm.questions.length - 1) next.setAttribute("disabled", "");
    nav.append(prev, el("span", "nav-position", `${this.current + 1} / ${this.vm.questions.length}`), next);
    header.append(nav);
    this.root.append(header);
  }

  /**
   * Move to another question. State needs no saving here — every control
   * writes into the answers map as it is used.
   */
  private goto(index: number): void {
    this.current = Math.min(Math.max(index, 0), this.vm.questions.length - 1);
    this.render();
  }

  /** One question: options, why-block, skip, near-tie, lineage. */
  private renderQuestion(q: QuestionViewModel, state: AnswerState): void {
    const header = el("div", "question-header");
    header.append(el("span", "question-seq", q.id + (state.skipped ? " — skipped" : "")));
    header.append(el("h1", "question-text", q.question));
    this.root.append(header);

    if (q.context) {
      const context = el("section", "context");
      context.append(el("h2", "section-heading", "Context"));
      context.append(el("p", "context-text", q.context));
      this.root.append(context);
    }

    const list = el("ol", "options");
    for (const option of q.options) {
      const item = el("li", "option" + (state.chosen === option.number ? " selected" : ""));
      item.onclick = () => {
        // A confirmed reason and an amendment belong to the option they
        // were given for, so any change of choice drops them.
        delete state.chosenBecause;
        delete state.amendment;
        // Clicking the selected option again unselects it.
        if (state.chosen === option.number) {
          delete state.chosen;
        } else {
          state.chosen = option.number;
          delete state.skipped;
        }
        this.render();
      };
      // Row 1: the slot id and its tags sit together, closest to the eye;
      // the title drops onto its own line underneath.
      const head = el("div", "option-head");
      head.append(el("span", "option-number", option.id));
      if (option.badges.length) {
        const tags = el("div", "option-tags");
        for (const badge of option.badges) tags.append(el("span", "option-badge", badge));
        head.append(tags);
      }
      item.append(head);
      item.append(el("div", "option-label", option.label));
      // Corner marker: the score donut for scored slots, else a "write
      // your own" ring on the free-text slot so it is never left bare.
      if (option.score) {
        const chip = el("span", "option-mark", "");
        // Hover still reveals each contribution as percent of the
        // QUESTION total; the donut segments show each contribution's
        // share of THIS option's score.
        chip.title = option.score.breakdown.map((b) => `${b.label}: ${b.pct}% of total`).join("\n");
        chip.append(scoreDonut(option.score));
        item.append(chip);
      } else if (option.freeText) {
        const chip = el("span", "option-mark", "");
        chip.title = "Write your own answer";
        chip.append(writeMarker());
        item.append(chip);
      }
      if (option.ifClause) item.append(el("p", "option-if", `if ${option.ifClause}`));
      const entails = el("p", "option-entails");
      appendWithInlineCode(entails, option.entails);
      for (const note of option.footnotes) {
        const sup = document.createElement("sup");
        const link = document.createElement("a");
        link.href = `#${note.anchorId}`;
        link.textContent = `[${note.marker}]`;
        link.onclick = (e) => e.stopPropagation();
        sup.append(link);
        entails.append(" ", sup);
      }
      item.append(entails);
      for (const proposed of option.proposedPreferences) {
        item.append(el("p", "option-proposed", `proposed preference: ${proposed}`));
      }
      if (option.whyNotRecommended) {
        item.append(el("p", "option-why-not", `why not recommended: ${option.whyNotRecommended}`));
      }
      if (option.freeText && state.chosen === option.number) {
        const input = document.createElement("textarea");
        input.className = "free-text-input";
        input.placeholder = "Your choice or reasoning …";
        input.value = state.freeText ?? "";
        input.onclick = (e) => e.stopPropagation();
        input.oninput = () => {
          state.freeText = input.value || undefined;
        };
        item.append(input);
      }
      list.append(item);
    }
    this.root.append(list);

    if (state.chosen !== undefined) this.renderWhyBlock(q, state, state.chosen);

    const controls = el("div", "question-controls");
    const skip = el("button", "skip-button", state.skipped ? "Skipped — undo" : "Skip this question");
    skip.onclick = () => {
      if (state.skipped) {
        delete state.skipped;
        this.render();
      } else {
        state.skipped = true;
        delete state.chosen;
        // Skipping moves straight on to the next question.
        this.goto(this.current + 1);
      }
    };
    controls.append(skip);
    this.root.append(controls);

    if (q.nearTieNote) this.root.append(el("p", "near-tie", q.nearTieNote));

    const lineage = el("section", "lineage");
    lineage.append(el("h2", "section-heading", "Lineage"));
    if (q.lineage.coldNote) lineage.append(el("p", "lineage-cold", q.lineage.coldNote));
    const rules = el("ul", "lineage-rules");
    for (const note of q.lineage.footnotes) {
      const item = el("li", "lineage-rule");
      item.id = note.anchorId;
      item.append(el("span", "lineage-rule-marker", `[${note.marker}] `));
      if (note.url) {
        const link = document.createElement("a");
        link.className = "lineage-rule-name";
        link.href = note.url;
        link.target = "_blank";
        link.rel = "noopener";
        link.textContent = note.label;
        item.append(link);
      } else {
        item.append(el("span", "lineage-rule-name", note.label));
      }
      item.append(el("span", "lineage-rule-weight", ` (rank ${note.rank}, weight ${note.weightPct}%)`));
      if (note.disposition) item.append(el("span", "lineage-rule-disposition", ` — ${note.disposition}`));
      item.append(this.disconfirmToggle(note.name, state));
      rules.append(item);
    }
    for (const rule of q.lineage.rules) {
      const item = el("li", "lineage-rule");
      item.append(el("span", "lineage-rule-name", rule.label));
      item.append(el("span", "lineage-rule-disposition", ` — ${rule.disposition}`));
      item.append(this.disconfirmToggle(rule.name, state));
      rules.append(item);
    }
    lineage.append(rules);
    this.root.append(lineage);
  }

  /**
   * "Not relevant here" toggle for a presented rule — records the rule as
   * disconfirmed: it counts as neither a win nor a loss in extraction.
   *
   * @param name - The rule's id, as the answer state records it.
   * @param state - The current question's answer state.
   * @returns The toggle element.
   */
  private disconfirmToggle(name: string, state: AnswerState): HTMLElement {
    const label = el("label", "disconfirm-toggle");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = (state.disconfirmedPreferences ?? []).includes(name);
    box.onchange = () => {
      const names = new Set(state.disconfirmedPreferences ?? []);
      if (box.checked) {
        names.add(name);
      } else {
        names.delete(name);
      }
      state.disconfirmedPreferences = names.size ? [...names] : undefined;
    };
    label.append(box, el("span", "disconfirm-text", "not relevant here"));
    return label;
  }

  /**
   * The reasons block, once a slot is chosen. For a chosen listed option
   * it asks why this one — its if-clause as the confirmed reason, the
   * correction, and the amend field; for every other option it asks why
   * not, with its if-clause as the rejection reason. Several rejection
   * reasons may apply; each checked one is recorded verbatim.
   *
   * @param q - The current question's view model.
   * @param state - The current question's answer state.
   * @param chosen - The chosen slot number, free-text slot included.
   */
  private renderWhyBlock(q: QuestionViewModel, state: AnswerState, chosen: number): void {
    const block = el("section", "why-block");
    const prompts = reasonPrompts(q, chosen);
    const option = q.options[chosen - 1];
    if (!option.freeText) {
      block.append(el("h2", "section-heading", `Why ${option.id}?`));
      const because = prompts.chosenBecause;
      if (because) {
        block.append(
          this.reasonBox(because.reason, state.chosenBecause === because.reason, (checked) => {
            state.chosenBecause = checked ? because.reason : undefined;
          }),
        );
      }
      block.append(this.textField("correction-input", "but actually because … (overrides the stated reason)", state.correction, (text) => {
        state.correction = text;
      }));
      block.append(this.textField("amend-input", `amend: ${option.id}, but … (changes what it entails)`, state.amendment, (text) => {
        state.amendment = text;
      }));
    }
    if (prompts.whyNot.length) {
      block.append(el("h2", "section-heading", "Why not the others? (check all that apply)"));
      for (const candidate of prompts.whyNot) {
        const checked = (state.rejectionReasons ?? []).includes(candidate.reason);
        block.append(
          this.reasonBox(`${candidate.slot}: ${candidate.reason}`, checked, (isChecked) => {
            const reasons = new Set(state.rejectionReasons ?? []);
            if (isChecked) {
              reasons.add(candidate.reason);
            } else {
              reasons.delete(candidate.reason);
            }
            state.rejectionReasons = reasons.size ? [...reasons] : undefined;
          }),
        );
      }
    }
    if (block.childElementCount) this.root.append(block);
  }

  /**
   * One reason checkbox with its text.
   *
   * @param text - The reason as shown.
   * @param checked - Whether the box starts checked.
   * @param onToggle - Receives the new checked state.
   * @returns The labeled checkbox.
   */
  private reasonBox(text: string, checked: boolean, onToggle: (checked: boolean) => void): HTMLElement {
    const label = el("label", "why-reason");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = checked;
    box.onchange = () => onToggle(box.checked);
    label.append(box, el("span", "why-reason-text", text));
    return label;
  }

  /**
   * One single-line text field writing into the answer state.
   *
   * @param className - CSS class of the field.
   * @param placeholder - Hint shown while it is empty.
   * @param value - Its current text, if any.
   * @param onInput - Receives the text, or undefined once emptied.
   * @returns The input element.
   */
  private textField(className: string, placeholder: string, value: string | undefined, onInput: (text: string | undefined) => void): HTMLElement {
    const input = document.createElement("input");
    input.type = "text";
    input.className = className;
    input.placeholder = placeholder;
    input.value = value ?? "";
    input.oninput = () => onInput(input.value || undefined);
    return input;
  }

  /** The topics still to come, below the current question. */
  private renderAgenda(): void {
    if (!this.vm.agenda.length) return;
    const agenda = el("section", "agenda");
    agenda.append(el("h2", "section-heading", "Still to come"));
    const list = el("ol", "agenda-topics");
    for (const topic of this.vm.agenda) list.append(el("li", "agenda-topic", topic));
    agenda.append(list);
    this.root.append(agenda);
  }

  /** The two copy actions, the export box, and the answer hint. */
  private renderFooter(): void {
    const footer = el("footer", "session-footer");
    const copyNew = el("button", "copy-button", "Copy new answers");
    const copyAll = el("button", "copy-all-button", "Copy whole session");
    const exportBox = document.createElement("textarea");
    exportBox.className = "export-box";
    exportBox.readOnly = true;
    exportBox.hidden = true;
    const note = el("p", "copy-note", "");
    note.hidden = true;
    const copy = (answers: ExportedAnswers) => {
      const json = JSON.stringify({ session: this.session.session, answers }, null, 2);
      exportBox.value = json;
      exportBox.hidden = false;
      // Shown in the box is as good as copied: the decider can take it
      // from there when the clipboard is blocked.
      this.copied = this.exportAll();
      navigator.clipboard.writeText(json).then(
        () => {
          note.textContent = "Copied — paste into chat (and decision memory).";
          note.hidden = false;
        },
        () => {
          // Clipboard access can be blocked in the sandbox; the failure
          // must be observable, never a silent no-op.
          note.textContent = "Clipboard blocked here — copy from the box below.";
          note.hidden = false;
          exportBox.select();
        },
      );
    };
    copyNew.onclick = () => {
      const fresh = answersSince(this.exportAll(), this.copied);
      if (Object.keys(fresh).length === 0) {
        note.textContent = "Nothing new or changed since the last copy — \"Copy whole session\" copies every answer.";
        note.hidden = false;
        exportBox.hidden = true;
        return;
      }
      copy(fresh);
    };
    copyAll.onclick = () => copy(this.exportAll());
    footer.append(copyNew, " ", copyAll, note, exportBox);
    footer.append(el("p", "answer-hint", this.vm.answerHint));
    this.root.append(footer);
  }

  /**
   * Every answer the page holds, as exported.
   *
   * @returns Exported answers keyed by question id, e.g.
   *   {"S1Q1": {"answer": "A3", ...}}; open questions are left out.
   */
  private exportAll(): ExportedAnswers {
    const answers: ExportedAnswers = {};
    this.vm.questions.forEach((q, i) => {
      const state = this.answers.get(this.session.questions[i].seq);
      const exported = state && exportAnswer(q, state);
      if (exported) answers[q.id] = exported;
    });
    return answers;
  }
}

const dataTag = document.getElementById("decision-context");
const rootNode = document.getElementById("app");
if (!dataTag || !rootNode) {
  throw new Error(`template is missing required nodes: decision-context=${!!dataTag}, app=${!!rootNode}`);
}
new GrillingPage(JSON.parse(dataTag.textContent ?? "") as GrillingSession, rootNode);
