"""
Render the glossary's terms as a linked index.

Callers write the output into files that are linted and diffed, so the
line format stays the same from release to release.
"""

from __future__ import annotations

import os
from pathlib import Path

from .glossary import Glossary


def render_index(glossary: Glossary) -> str:
    """
    Render one Markdown list item per term, sorted by slug.

    glossary: the loaded glossary.

    Returns
    -------
    One `- [<canonical name>](<path>)` line per term, each ending in a
    newline, the path relative to the current directory with `/` as its
    separator. The empty string for a glossary without terms.

    """
    lines = []
    for slug in sorted(glossary.terms):
        term = glossary.terms[slug]
        path = Path(os.path.relpath(term.path)).as_posix()
        lines.append(f"- [{term.canonical_name}]({path})\n")
    return "".join(lines)
