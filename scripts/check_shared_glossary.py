#!/usr/bin/env python3
"""
Fail when a repository carries its own text for a term the template owns.

A glossary article exists once, in the template's
`template/docs/glossary/` (AET#427). A stamped repository carries the
template's file for a term, byte for byte, or no file for it. A changed
file, or the term under another file name, is a second text of one term.

`shared-glossary.json` beside this script names the terms and the hash of
each text. The template renders it from the glossary itself, so the check
runs offline, in the commit hook and in CI.

Run it from the repository's root. It reads `docs/glossary/` there.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

MANIFEST = Path(__file__).with_name("shared-glossary.json")
GLOSSARY = Path("docs/glossary")


def normalized(name: str) -> str:
    """`name` without case, spaces, hyphens and underscores."""
    return re.sub(r"[\s_-]+", "", name).casefold()


def term_name(text: str) -> str:
    """
    The name of the term that `text` defines, as disambiguate reads it.

    That is the first H2, whatever headings stand above it. The pattern
    mirrors `_H2_RE` in disambiguate's `src/disambiguate/parser.py`,
    which is the authority.

    Returns:
        The heading's text, or "" when the file has no H2.

    """
    match = re.search(r"^##\s+(?P<name>.+?)\s*$", text, re.MULTILINE)
    return match.group("name") if match else ""


def owned_slug(path: Path, text: str, terms: dict[str, dict[str, str]]) -> str | None:
    """
    The owned term that the glossary file at `path` defines.

    Args:
        path: the file, relative to the repository's root.
        text: the file's content.
        terms: the manifest's terms, from slug to name and hash.

    Returns:
        The term's slug, matched by the file's name or by its first H2, or
        None when the term is the repository's own.

    """
    defined = {normalized(path.stem), normalized(term_name(text))}
    for slug, term in terms.items():
        if defined & {normalized(slug), normalized(term["name"])}:
            return slug
    return None


def violations(terms: dict[str, dict[str, str]]) -> list[str]:
    """
    One line per glossary file that holds an own text of an owned term.

    Args:
        terms: the manifest's terms, from slug to name and hash.

    Returns:
        The lines in path order; empty when the repository defines no
        owned term, which includes a repository without a glossary.

    """
    found = []
    for path in sorted(GLOSSARY.rglob("*.md")):
        content = path.read_bytes()
        slug = owned_slug(path, content.decode("utf-8"), terms)
        if slug is None:
            continue
        home = GLOSSARY / f"{slug}.md"
        source = f"template/{home.as_posix()}"
        if path != home:
            found.append(
                f"{path.as_posix()} defines the term {slug}, which the template "
                f"owns: remove it and link {home.as_posix()}, a copy of {source}"
            )
        elif hashlib.sha256(content).hexdigest() != terms[slug]["sha256"]:
            found.append(f"{path.as_posix()} differs from the template's {source}")
    return found


def main() -> int:
    """
    Check docs/glossary/ of the current directory.

    Returns:
        0 when the repository defines no term the template owns, 1 otherwise.

    Raises:
        FileNotFoundError: the manifest is missing beside this script.

    """
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    found = violations(manifest["terms"])
    if not found:
        return 0
    print("OWN TEXT FOR A GLOSSARY TERM THE TEMPLATE OWNS", file=sys.stderr)
    for line in found:
        print(f"  {line}", file=sys.stderr)
    print(
        f"Change a shared term in {manifest['template']}, whose release brings "
        "it to every repository. To carry the term here, take the template's "
        "file unchanged, at the release that .copier-answers.agentic.yml names.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
