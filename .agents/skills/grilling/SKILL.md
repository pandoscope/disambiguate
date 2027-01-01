---
name: grilling
description: >
  Grill the user about a plan, decision, or idea via scored
  multiple-choice questions. Use when the user wants to stress-test
  their thinking or uses any 'grill' trigger phrase.
metadata.derived-from: https://github.com/mattpocock/skills/blob/e9fcdf95b402d360f90f1db8d776d5dd450f9234/skills/productivity/grilling/SKILL.md
metadata.derivation-note: Adds scored multiple-choice format rendered from session JSON to an interactive page or text fallback, ruling + rejection-reason recording to a decision store, artifact embedding of alternatives. Detached from upstream — no sync.
---

# Grilling

Interview user until shared understanding. Walk every branch of decision tree, dependencies one by one. ONE question at a time — wait for answer before next. *Facts* findable in environment: look up, never ask. *Decisions* are user's — put each to user, wait. Do not act until user confirms.

Naming: question `S«s»Q«q»`, answer `S«s»Q«q»A«n»`.

## Steps

1. `resolve-store.sh mode` — state its report to the principal before the first question: the store mode, what is recorded where, whether unmerged records block. Exit 3 (mode none, or recording blocked) → principal decides: go on, fix the configuration, or clear the backlog. Wait for that ruling. Backlog: principal may override one session at a time by the principal's sentence in chat → `resolve-store.sh mode --override "<sentence>"`, word for word; session then records at once, on its own branch from `main`. Resolve the store, never clone it. Store URL lives in environment only — never hardcoded, never echoed into artifacts.
2. Unmerged backlog and principal goes on without the override → this session's records wait until the backlog merges, per [recording.md](recording.md). Store named but its clone does not resolve and principal goes on → mode none. Mode none → no records, no `preferences`, every prediction cold.
3. Mode repo: `resolve-store.sh preferences` — emits active set as JSON array of `{"id", "rule"}` for session's `preferences`: copied, never retyped. Each rule's text is required: lineage shows every rule as `id: text`. Cite each rule by its rule id everywhere else in session. Inject that set ONLY, never decision history.
4. Author every decision point as session JSON — whole session so far, answers included. Keep `agenda` current: topics not yet asked, one line each; topic leaves it when asked. Contract: `render/decision-context.ts` beside this file; semantics: [format.md](format.md). NEVER hand-format a question; renderer appends free-text slot itself.
5. Render both user-facing forms — validation failure names offending field; fix JSON, re-run:

   ```bash
   node --experimental-strip-types <skill-dir>/render/render.ts <session.json> --out <dir>
   ```

6. Publish `session.html` as artifact, redeploying same URL as session grows; unavailable → print `session.md` into chat verbatim — never as file attachment, never as timed dialog (dialogs close while user still typing).
7. Answers arrive as page's copied JSON pasted into chat, or as chat replies: answer id ("S1Q2A1" or "1"), correction via "N, but actually because …" — shorthand "N, BAB …". Paste carries only answers new or changed since the last copy (whole session when principal copies it) — merge into session JSON per [reading.md](reading.md). No live page-to-agent channel yet (pandoscope/skills#139). What answers mean: [reading.md](reading.md). Follow-ups: append new questions plus answers received, re-render; user may revisit earlier answers.
8. Session end, mode repo — five steps in order, per [recording.md](recording.md#session-end):
   - **Record**: record every ruling on a branch from `main`; open the session's pull request. Principal went on over an unmerged backlog without the override → keep session JSON, records wait until the backlog merges, then record.
   - **Extract** in one sub-agent: it runs the store's extraction skill on the session's branch and sees the records, never the conversation. It records nothing; you extract nothing. The sub-agent commits only: it pushes nothing and writes no description, and you tell it so. The session pushes the sub-agent's commits, without asking the principal, and writes the pull request description from the `pref-extract:` commit body, per [recording.md](recording.md#session-end).
   - **Ask** the candidates as ordinary grilling questions, in a session of their own with its own number, per [promoting.md](promoting.md).
   - **Promote**: one `pref-promote:` commit per promoted rule, on the session's pull request.
   - **Wait** for the principal's approving review. Never merge.

   Every mode: put output of `render.ts <session.json> --ticket` into session's target artifact, per [recording.md](recording.md).
9. `check.sh <session.json> [--override "<sentence>"]` — re-validates session, verifies every cited rule id is in store, fails while records stay unmerged unless the principal's override is passed, prints residue to verify by hand.

## Question rules

- Slot 1 carries prediction: preference-driven when active rules match (named in `matches`), else cold pick. Diverging recommendation sits at slot 2, if-clause arguing when it beats slot 1.
- Wildcard ONLY when genuinely plausible unexplored branch exists.
- If-clause = when option beats recommendation. Add "why not recommended" only when it differs from negated if-clause.
- Near-ties MUST be marked; never fabricate weaknesses for close calls, and never score them as misses.
- Correction ("N, but actually because …", shorthand "N, BAB …") accepts option, overrides its stated reason — highest-signal event; flag in record.
- Amendment accepts option, changes what it entails — on slot 1 an amended hit, counted apart from plain hits.
- Drill down with ONE follow-up (2-3 ranked guesses + free text) only when free-text answer leaves rejection reasons unstated. Guesses count as predictions.

## Non-goals

No preference rule enters the active set without the principal's approving review. No embedding/RAG tooling. No upstream sync.
