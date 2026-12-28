"""
Render the glossary's terms as a linked index.

Callers write the output into files that are linted and diffed, so the
line format stays the same from release to release.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

from .glossary import Glossary, Term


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
    empty string for a glossary without terms. Square brackets in a name
    are backslash-escaped and the path is percent-encoded.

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
    # A bare `]` in a name or a space in a path would end the link early,
    # hence the escaping and the percent-encoding.
    name = str(term.canonical_name).replace("[", "\\[").replace("]", "\\]")
    path = quote(Path(os.path.relpath(term.path, base)).as_posix())
    return f"- [{name}]({path})\n"
