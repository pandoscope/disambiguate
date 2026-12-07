## Rule-code

The stable identifier of one [drift](drift.md) detection rule, e.g.
`unlinked-term`. Every drift finding names its rule-code in the output so
the finding can be silenced precisely rather than wholesale.

Most rule-codes judge the prose that uses the [glossary](glossary.md).
`bare-term` judges the glossary's own [slugs](slug.md):
a slug without a hyphen is one general word,
and the finding sits on that [term](term.md)'s file.
