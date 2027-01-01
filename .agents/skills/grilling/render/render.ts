/**
 * Grilling question renderer CLI.
 *
 * Usage:
 *   node --experimental-strip-types render.ts <session.json> --out <dir>
 *   node --experimental-strip-types render.ts <session.json> --ticket
 *
 * Reads a grilling-session JSON file, validates it against the version-2
 * schema (see decision-context.ts), and writes:
 *   <dir>/session.html — the pre-built template with the JSON injected
 *                         (artifact form; rendering happens client-side)
 *   <dir>/session.md   — the pure-text fallback
 *
 * With `--ticket` instead of `--out <dir>`, it prints the rulings section
 * of a finished session to stdout, for the session's target ticket.
 *
 * Exits 0 on success. Exits 1 with a field-naming message on stderr when
 * the input violates the schema or cannot be read.
 *
 * DECISION:IFACE — this CLI is the enforcement point for the question
 * format: the model authors only the JSON; both user-facing forms are
 * derived here, so format drift is impossible rather than discouraged.
 */

import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { validateGrillingSession } from "./decision-context.ts";
import { buildViewModel } from "./view-model.ts";
import { renderMarkdown } from "./text.ts";
import { renderRulings } from "./ticket.ts";

const JSON_PLACEHOLDER = "__DECISION_CONTEXT_JSON__";

/**
 * Entry point.
 *
 * @param argv - Process arguments after the script name:
 *   [contextPath, "--out", outDir] or [contextPath, "--ticket"].
 * @throws Error on invalid usage, invalid input, or, with `--ticket`, a
 *   session with a question still open.
 */
function main(argv: string[]): void {
  const [contextPath, flag, outDir] = argv;
  const ticketMode = flag === "--ticket" && argv.length === 2;
  const outMode = flag === "--out" && Boolean(outDir) && argv.length === 3;
  if (!contextPath || (!ticketMode && !outMode)) {
    throw new Error(`usage: render.ts <session.json> --out <dir> | render.ts <session.json> --ticket (got: ${JSON.stringify(argv)})`);
  }
  const session = validateGrillingSession(JSON.parse(readFileSync(contextPath, "utf8")));
  if (ticketMode) {
    process.stdout.write(renderRulings(session));
    return;
  }

  const template = readFileSync(join(import.meta.dirname, "template.html"), "utf8");
  if (!template.includes(JSON_PLACEHOLDER)) {
    throw new Error(`template.html is missing the ${JSON_PLACEHOLDER} placeholder — rebuild via build.ts`);
  }
  // DECISION:SEC — `<` is escaped as its unicode escape sequence inside the injected JSON so
  // no context text can close the data script tag and become markup; the
  // function replacer keeps `$`-sequences in the data from being
  // interpreted as replacement patterns.
  const json = JSON.stringify(session).replace(/</g, "\\u003c");
  writeFileSync(join(outDir, "session.html"), template.replace(JSON_PLACEHOLDER, () => json));

  writeFileSync(join(outDir, "session.md"), renderMarkdown(buildViewModel(session)));
}

try {
  main(process.argv.slice(2));
} catch (e) {
  console.error(String(e instanceof Error ? e.message : e));
  process.exit(1);
}
