## Ignore-hint

An author annotation that suppresses a [drift](drift.md) finding at a
location. Hints live in HTML comments, invisible in rendered markdown, and
carry the [rule-code](rule-code.md) they silence. Three surfaces exist,
coarsest first:

- config-level: a `drift-ignore` list under `[tool.disambiguate]` in
  `pyproject.toml` disables a rule-code repo-wide; `drift-ignore-paths`
  scopes it to path globs.
- file-level: `<!-- d10e: ignore-file[unlinked-term] -->` anywhere in a
  document disables the rule-code for the whole file.
- inline: `<!-- d10e: ignore[unlinked-term] widget -->` on the finding's
  line or the line directly above silences that finding only.

The hint keyword `d10e` is a numeronym of `disambiguate`, which is
accepted as a long-form alias. Precedence is config, then file, then
inline — the coarsest matching suppression wins.

A file-level hint may state its reason after the brackets:
`<!-- d10e: ignore-file[bare-term] a proper name, not a word of ordinary prose -->`.
For `bare-term` the reason is required:
a `bare-term` hint without one, and every inline `bare-term` hint,
leaves the finding standing, and its message says the reason is missing.
Hints for the other rule-codes work with or without a reason.

A suppression that matches no finding is itself reported as a fatal
`stale-suppression` finding, keeping the ignore-set honest. Stale
detection is shadowing-aware: an inline hint that matches nothing but sits
under a file-level or config suppression of the same rule-code is not
reported stale.

Suppression is the last resort, used only when the finding cannot be
avoided. Rewording the sentence so the [term](term.md) is not mentioned,
or linking the mention, is always preferred: an ignore-hint carries a
maintenance cost forever, while a reworded sentence costs once.

The one justification that demands extra scrutiny is "linking would make
the [dependency](dependency.md) graph cyclic". An agent reviewing a
[glossary](glossary.md) must check that claim critically rather than accept it: the
suppression silences exactly the mention through which the [resolver](resolver.md) would
have surfaced the cycle, so an ignore-hint resting on it can hide a
dependency structure that could genuinely be fixed — by rewording the
mention away, or by restructuring which term defines and which term
references. Only a cycle that survives that check justifies the hint, and
the hint's comment must then say so.
