"""
Render the glossary's terms as a linked index.

Callers write the output into files that are linted and diffed, so the
line format stays the same from release to release.
"""

from __future__ import annotations

import os
from pathlib import Path

from .glossary import Glossary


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
    empty string for a glossary without terms.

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
    lines = []
    for term in terms:
        path = Path(os.path.relpath(term.path, real_base)).as_posix()
        lines.append(f"- [{term.canonical_name}]({path})\n")
    return "".join(lines)
