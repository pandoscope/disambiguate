"""
Term-mention matching: find occurrences of a term's name in prose.

A term-mention is an occurrence of a term's canonical name or slug (or an
avoided-term) in a document's prose. Matching is case-insensitive and
word-boundaried, where a hyphen counts as a word character: `term` does not
match inside `unlinked-term`, so a mention of a compound term never doubles
as a mention of its parts.
Every letter or digit counts as a word character too, ASCII or not:
`tour` does not match inside `détour`.
An underscore with a letter or digit on both sides joins its neighbours too:
`review` does not match inside `snake_review`.
Any other underscore is a boundary, so `_review_` mentions `review`.

DECISION:SCOPE — "word boundary" is interpreted hyphen-aware; compound-term
mentions are not mentions of their parts (avoids false positives between
e.g. `drift` and `drift-check`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .parser import _FENCED_CODE_RE, _INLINE_CODE_RE

# Whole-link spans to exclude from mention matching: a mention inside an
# existing cross-reference (or any link's display text) is already linked
# prose, not drift. Images (`![...](...)`) are covered by the same pattern.
_MD_LINK_SPAN_RE = re.compile(r"!?\[[^\]]*\]\([^)]*\)")
_WIKILINK_SPAN_RE = re.compile(r"!?\[\[[^\]]*\]\]")

# HTML comments carry ignore-hints (which name the very terms they
# silence) and are invisible in rendered markdown — never a term-mention.
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

# ATX heading lines. A heading names its subject rather than discussing
# it: requiring it to carry the document's one link, or to lower-case a
# term mid-title, is not a rule anyone would write. Only the findings are
# suppressed — link extraction reads the whole document, so a term linked
# solely from a heading still satisfies the unlinked-term rule.
#
# Setext headings are NOT recognised: no corpus measured uses them (the
# `---` runs are all horizontal rules, blank-line separated), and telling
# a setext underline from a rule needs lookahead this mask cannot do.
_ATX_HEADING_RE = re.compile(r"^[ \t]*#{1,6}[ \t].*$", re.MULTILINE)

# A letter or digit of any script.
#
# DECISION:SCOPE — the ticket names letters and digits, so a combining mark
# is neither: an accent written as its own code point still ends a word.
_LETTER_OR_DIGIT = r"[^\W_]"

# What a variant never matches right beside.
_WORD_CHARACTER = rf"(?:{_LETTER_OR_DIGIT}|-)"

# The positions just after and just before an underscore that joins one word,
# which takes a letter or digit on both sides.
# An underscore with one on a single side is a markdown emphasis delimiter.
_AFTER_JOINING_UNDERSCORE = rf"(?<={_LETTER_OR_DIGIT}_)(?={_LETTER_OR_DIGIT})"
_BEFORE_JOINING_UNDERSCORE = rf"(?<={_LETTER_OR_DIGIT})(?=_{_LETTER_OR_DIGIT})"


@dataclass(frozen=True)
class Mention:
    """
    One matched term-mention in a document.

    offset: 0-based character offset of the match start.
    line: 1-based line number of the match start.
    matched: the exact text as it appears in the document.
    """

    offset: int
    line: int
    matched: str


def _variant_pattern(variants: list[str]) -> re.Pattern[str]:
    """
    Compile a case-insensitive pattern matching any of `variants` whole.

    At a boundary, a letter, a digit and a hyphen are word characters,
    and so is an underscore between two letters or digits.
    A variant therefore never matches inside a larger word,
    hyphenated compound or identifier.
    """
    alternation = "|".join(
        re.escape(v) for v in sorted(variants, key=len, reverse=True)
    )
    return re.compile(
        rf"(?<!{_WORD_CHARACTER})(?!{_AFTER_JOINING_UNDERSCORE})"
        rf"(?:{alternation})"
        rf"(?!{_BEFORE_JOINING_UNDERSCORE})(?!{_WORD_CHARACTER})",
        re.IGNORECASE,
    )


def masked_spans(text: str) -> list[tuple[int, int]]:
    """
    Return the (start, end) spans of `text` excluded from mention matching.

    Excluded regions: fenced code blocks, inline code spans, whole links
    of either syntax (markdown and wiki-style) including their display
    text, HTML comments, and ATX heading lines. Spans are in document
    order and may touch but not nest.
    """
    spans: list[tuple[int, int]] = []
    for pattern in (
        _FENCED_CODE_RE,
        _INLINE_CODE_RE,
        _MD_LINK_SPAN_RE,
        _WIKILINK_SPAN_RE,
        _HTML_COMMENT_RE,
        _ATX_HEADING_RE,
    ):
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end()))
    return sorted(spans)


def _is_masked(offset: int, end: int, spans: list[tuple[int, int]]) -> bool:
    """Return True when [offset, end) intersects any masked span."""
    return any(offset < span_end and end > span_start for span_start, span_end in spans)


def find_mentions(text: str, variants: list[str]) -> list[Mention]:
    """
    Find every prose mention of any variant in `text`, in document order.

    text: full markdown source of a document.
    variants: non-empty spellings to match (canonical name, slug, ...).

    Returns
    -------
    A list of Mention objects ordered by offset; empty list when nothing
    matches. Matches inside code fences, inline code spans, or links
    (either syntax, display text included) are excluded.

    """
    pattern = _variant_pattern([v for v in variants if v])
    spans = masked_spans(text)
    mentions: list[Mention] = []
    for match in pattern.finditer(text):
        if _is_masked(match.start(), match.end(), spans):
            continue
        line = 1 + text.count("\n", 0, match.start())
        mentions.append(
            Mention(offset=match.start(), line=line, matched=match.group(0))
        )
    return mentions
