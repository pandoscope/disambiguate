"""
Link labels: the text a document shows for a link into the glossary.

`mentions.py` masks links, so a label is never a term-mention.
The drift-checks read the labels from here instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .mentions import _HTML_COMMENT_RE
from .parser import _FENCED_CODE_RE, _INLINE_CODE_RE, find_links

# Stands for each masked character.
# No term's name and no avoided-term contains it,
# so a label with code in it equals neither.
_MASK = "\0"


@dataclass(frozen=True)
class LinkLabel:
    """
    The label of one link.

    offset: 0-based character offset of the link.
    line: 1-based line the link starts on.
    text: the label on one line, without the emphasis markers around it.
    target: slug the link resolves to; the glossary may not hold it.
    """

    offset: int
    line: int
    text: str
    target: str


def _mask_match(match: re.Match[str]) -> str:
    """Return the matched text with every character but the newlines masked."""
    return re.sub(r"[^\n]", _MASK, match.group(0))


def find_link_labels(text: str) -> list[LinkLabel]:
    """
    Find the label of every link in `text`, in document order.

    text: full markdown source of a document.

    DECISION:SCOPE — the label of a link in a heading counts,
    although a term-mention in a heading does not.
    A heading may name a term without linking it,
    but a link there still shows one term and leads to another.

    Returns
    -------
    A list of LinkLabel objects ordered by offset; empty list when there is
    no label. A wikilink without display text has none, and links inside
    code or an HTML comment are excluded.

    """
    masked = text
    for pattern in (_FENCED_CODE_RE, _INLINE_CODE_RE, _HTML_COMMENT_RE):
        masked = pattern.sub(_mask_match, masked)
    return [
        LinkLabel(
            offset=link.offset,
            line=1 + text.count("\n", 0, link.offset),
            text=" ".join(link.label.split()).strip("*_ "),
            target=link.slug,
        )
        for link in find_links(masked)
        if link.label is not None
    ]
