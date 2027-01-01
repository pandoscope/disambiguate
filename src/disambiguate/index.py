"""
Render the glossary's terms as a linked index.

Callers write the output into files that are linted and diffed, so the
line format stays the same from release to release.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import quote

from .glossary import Glossary, Term

# What decides where the text of a link ends, read from the left as Markdown does,
# so that a backslash or a code span claims its characters before they count.
# A run of backticks opens a code span only if a run of the same length closes it.
_NAME_PART_RE = re.compile(
    r"(?P<escape>\\.)"
    r"|(?P<code_span>(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`))"
    r"|(?P<literal_ticks>`+)"
    r"|(?P<bracket>[\[\]])"
    r"|(?P<last_backslash>\\\Z)"
)


class MissingCanonicalNameError(Exception):
    """A term file has no canonical name, so the index cannot name the term."""


class IndexBaseNotFoundError(Exception):
    """The directory that the index paths are relative to does not exist."""


def render_index(glossary: Glossary, base: Path) -> str:
    """
    Render one Markdown list item per term, sorted by slug.

    glossary: the loaded glossary.
    base: existing directory the link paths are relative to.

    Returns
    -------
    One `- [<canonical name>](<path>)` line per term, each ending in a
    newline, the path relative to `base` with `/` as its separator. The
    empty string for a glossary without terms. A name is written as
    `_link_text` returns it and the path is percent-encoded.

    Raises
    ------
    IndexBaseNotFoundError: `base` is not an existing directory.
    MissingCanonicalNameError: a term has no `## ` heading; the message
        names every such file.

    """
    if not base.is_dir():
        raise IndexBaseNotFoundError(f"Index base is not a directory: {str(base)!r}")
    # The glossary's paths are resolved,
    # so a base reached through a symlink has to be resolved to share their prefix.
    real_base = base.resolve()
    terms = [glossary.terms[slug] for slug in sorted(glossary.terms)]
    nameless = [str(term.path) for term in terms if term.canonical_name is None]
    if nameless:
        raise MissingCanonicalNameError(
            f"Term files without a canonical name (a `## ` heading): {nameless}"
        )
    # DECISION:SCOPE — there is no JSON form (#102 leaves this open):
    # no caller needs one, and adding one later changes no line of this output.
    return "".join(_index_line(term, real_base) for term in terms)


def _index_line(term: Term, base: Path) -> str:
    """
    Render the list item of one term that has a canonical name.

    term: the term to link.
    base: resolved directory the link path is relative to.

    Returns
    -------
    `- [<canonical name>](<path>)` and a newline.

    """
    # DECISION:IFACE — callers write these lines into files, so their form is fixed.
    # A bare `]` outside a code span or a space in a path would end the link early,
    # hence the escaping and the percent-encoding.
    name = _link_text(str(term.canonical_name))
    path = quote(Path(os.path.relpath(term.path, base)).as_posix())
    return f"- [{name}]({path})\n"


def _link_text(name: str) -> str:
    """
    Write a name as the text of a link that renders like the name's heading.

    name: the canonical name, in the Markdown of its heading.

    Returns
    -------
    `name` with a backslash before each square bracket that no backslash
    escapes and no code span holds, and with a last backslash that escapes
    nothing doubled.

    """
    return _NAME_PART_RE.sub(_link_text_part, name)


def _link_text_part(part: re.Match[str]) -> str:
    """
    Return the text that one match of `_NAME_PART_RE` stands for in a link.

    part: the match.

    Returns
    -------
    The matched text, behind a backslash for a bare bracket or a last
    backslash.

    """
    if part["bracket"] or part["last_backslash"]:
        return "\\" + part[0]
    return part[0]
