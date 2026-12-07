## Drift-check

One named, coded rule detecting a class of [drift](drift.md). Every
drift-check has a stable [rule-code](rule-code.md), reports offending
[term-mentions](term-mention.md) as fatal findings, and exits the `--drift`
run non-zero when any finding survives.

Shipped drift-checks:

- `unlinked-term`: a document mentions a [term](term.md) in plain prose but
  never links it. Linking the term once anywhere in the document satisfies
  the rule for every mention in that document — first-occurrence linking is
  the convention, later plain mentions are fine. A term used with a
  non-glossary (colloquial) meaning is intentionally the same finding: an
  unlinked mention either should be linked or should be reworded.
- `wrong-alias`: prose uses an [avoided-term](avoided-term.md) — a
  forbidden synonym — where the canonical term is meant. The finding names
  the canonical term to use instead.
- `term-case`: a mid-sentence term-mention written with casing
  that disagrees with the casing the term expects.
  A term can declare that casing on the `d10e` annotation surface.
  `<!-- d10e: proper-noun -->` expects the H2 name verbatim,
  and `<!-- d10e: common-noun -->` expects it lowercased.
  A term that declares both fails to load.
  Without a declaration, the H2 decides.
  An internal capital (`GitHub`) or a capitalized non-first word (`Term Case`)
  marks a proper noun, kept verbatim.
  Any other H2 is a common noun whose leading capital is heading style,
  so prose expects it lowercased.
  This derivation reads a single-word proper noun such as `Disambiguate` as a common noun,
  so such a term declares `proper-noun`.
  Sentence-initial mentions are always skipped:
  a capital there is grammar.
- `bare-term`: a [glossary](glossary.md) term whose [slug](slug.md) holds no hyphen.
  A single general word clashes later with another meaning of that word,
  and its bare use in prose cannot be told from the everyday word.
  The finding sits on the term's own file and asks for a word that says which one is meant,
  or for the reason the term stays a single word.
  That reason goes on an `ignore-file[bare-term]` hint in the term's file;
  see [ignore-hint](ignore-hint.md).
