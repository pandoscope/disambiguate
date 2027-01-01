"""
Parse a single glossary term file.

A term is a markdown file. The first H2 heading outside fenced code blocks is
the canonical name; the file basename (with `.md` stripped) is the slug; the
full text is the body; markdown and wikilink cross-references resolve to slugs
by basename.

Code blocks (fenced ``` or ~~~) and inline code spans (single backticks) are
stripped before link extraction so that example link syntax in code never
counts as a real cross-reference.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedTerm:
    """
    The result of parsing a single term file.

    slug: stable identifier (file basename without `.md`).
    canonical_name: text of the first H2 heading outside fenced code blocks;
        None when there is no such heading or it is empty.
    body: the full original markdown text, returned verbatim for rendering.
    link_slugs: cross-reference targets, in document order, duplicates preserved.
        External URLs, non-`.md` links, and links inside any kind of code are
        excluded.
    auto_prune: the term declares that it may be removed once nothing
        links it. Absent marker means no consent.
    declared_case: the casing the term declares for mid-sentence prose,
        overriding the one derived from its H2; None when undeclared.
    """

    slug: str
    canonical_name: str | None
    body: str
    link_slugs: list[str]
    auto_prune: bool = False
    declared_case: str | None = None


_FENCED_CODE_RE = re.compile(
    r"^(?P<fence>```+|~~~+)[^\n]*\n.*?^(?P=fence)\s*$",
    re.MULTILINE | re.DOTALL,
)

# Inline code: a run of one-or-more backticks, then content, then the same
# count of backticks. Match shortest content. Does not span multiple lines —
# fenced blocks handle that.
_INLINE_CODE_RE = re.compile(r"(?P<ticks>`+)(?!`).*?(?P=ticks)")

# A line that is a second-level heading:
# `##`, then its text after a space or tab, if any.
# `term_name` in scripts/check_shared_glossary.py, a template-owned file,
# copies how a heading names a term. This module is the authority;
# agentic-engineering-template#505 brings the copy up to date.
_H2_RE = re.compile(r"^##(?:[ \t](?P<content>.*))?$")

# The run of `#` that may close a heading. A space or tab separates it from
# the text, so the `#` of "F#" stays in the name.
_CLOSING_RUN_RE = re.compile(r"(?:^|[ \t])#+$")

# A line that can open or close a fenced code block, as CommonMark reads it:
# up to three spaces, three or more backticks or tildes, then the rest.
#
# DECISION:SCOPE — the heading reads code fences line by line.
# `_FENCED_CODE_RE` above misses a fence that is indented, left open or closed
# by a longer fence. Link extraction and mention masking keep it
# until disambiguate#147 gives both one definition.
_CODE_FENCE_RE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})(?P<rest>.*)$")

# The `d10e` annotation surface: an HTML comment carrying a
# comma-separated list of annotations for the term it sits in. Invisible
# in rendered markdown, and outside the H2-first invariant the lint and
# the MD041 override rely on.
_D10E_ANNOTATION_RE = re.compile(r"<!--\s*d10e:\s*(?P<annotations>[^>]*?)\s*-->")

AUTO_PRUNE = "auto-prune"
PROPER_NOUN = "proper-noun"
COMMON_NOUN = "common-noun"

# Avoided-terms line (ADR 0001): literal `_Avoid_:` prefix, then
# comma-separated aliases on the same line.
_AVOID_LINE_RE = re.compile(r"^_Avoid_:\s*(?P<aliases>.+?)\s*$", re.MULTILINE)

# Standard markdown link to an .md file: [text](path/to/foo.md), with an
# optional #fragment after the path — the fragment is stripped, only the
# path is captured. `#` is excluded from path characters so the greedy path
# match can never swallow a fragment that itself ends in `.md`.
# The label admits `[` only behind a backslash,
# so a stray `[` earlier in the paragraph never starts the link.
_MD_LINK_RE = re.compile(
    r"\[(?P<label>(?:[^\[\]]|(?<=\\)\[)*)\]"
    r"\((?P<path>[^)\s#]+\.md)(?:#[^)\s]*)?(?:\s+\"[^\"]*\")?\)"
)

# Wikilink: [[slug]], [[slug|display text]], [[slug#fragment]], or any
# combination (no spaces inside the slug, conservative). A `#fragment`
# (heading or ^block target, spaces allowed) is stripped — only the slug
# resolves. Everything after the first pipe is display text — Obsidian
# treats it as resolver-irrelevant even when empty or containing more pipes,
# so the lenient tail `[^\[\]]*` matches [[slug|]] and [[a|b|c]] too. An
# empty target ([[|text]]) never matches. Lint flags malformed pipe forms.
_WIKILINK_RE = re.compile(
    r"\[\[(?P<slug>[^\[\]|\s#]+)(?:#[^\[\]|]*)?(?:\|(?P<label>[^\[\]]*))?\]\]"
)

# Any bracketed [[...]] span containing a pipe, well-formed or not. Used to
# detect malformed pipe forms for lint; validation happens in code, not in
# the regex.
_PIPED_WIKILINK_RE = re.compile(r"\[\[([^\[\]]*\|[^\[\]]*)\]\]")


def _strip_code(text: str) -> str:
    """
    Remove fenced code blocks and inline code spans from `text`.

    Fenced code blocks are removed first (they may contain backticks); inline
    code spans afterwards. The returned string is not valid markdown — its
    only purpose is link extraction.
    """
    without_fenced = _FENCED_CODE_RE.sub("", text)
    return _INLINE_CODE_RE.sub("", without_fenced)


def _lines_outside_fenced_code(text: str) -> Iterator[str]:
    """
    Yield each line of `text` that is outside every fenced code block.

    text: raw markdown contents.

    Yields
    ------
    The lines in document order, without their line endings.
    A fence line and the lines it encloses are left out.
    A fence left open encloses every line to the end of `text`,
    a fence inside a list item included.

    """
    open_fence = ""
    for line in text.splitlines():
        match = _CODE_FENCE_RE.match(line)
        if open_fence:
            # The closing fence repeats the opening one, at least as long,
            # and only whitespace follows it.
            closes = (
                match is not None
                and match["fence"].startswith(open_fence)
                and not match["rest"].strip()
            )
            if closes:
                open_fence = ""
            continue
        # A backtick after a backtick fence makes the line an inline code span.
        if match and not (match["fence"].startswith("`") and "`" in match["rest"]):
            open_fence = match["fence"]
            continue
        yield line


def _extract_canonical_name(text: str) -> str | None:
    """
    Return the text of the first H2 heading outside fenced code blocks.

    text: raw markdown contents.

    Returns
    -------
    The heading's text without the surrounding whitespace
    and without a closing run of `#`;
    None when there is no such heading or the first one is empty.

    DECISION:SCOPE — the first H2 heading names the term,
    so an empty one leaves the term without a name
    and no later heading stands in for it.

    """
    for line in _lines_outside_fenced_code(text):
        match = _H2_RE.match(line)
        if match is None:
            continue
        content = (match.group("content") or "").strip()
        name = _CLOSING_RUN_RE.sub("", content).rstrip()
        return name or None
    return None


def _is_url(path: str) -> bool:
    """A markdown link path is a URL if it contains a scheme separator `://`."""
    return "://" in path


def _path_basename_slug(path: str) -> str:
    """Strip directory components and the `.md` suffix from a markdown link path."""
    basename = path.rsplit("/", 1)[-1]
    return basename[: -len(".md")]


def extract_md_link_paths(text: str) -> list[str]:
    """
    Return the raw `.md` paths from standard markdown links, in document order.

    Code blocks and inline code spans are excluded. URLs are excluded as well
    — a `https://example.com/foo.md` link is a web reference, not a glossary
    cross-reference. Paths are returned verbatim; basename resolution is the
    caller's job.
    """
    code_stripped = _strip_code(text)
    return [
        match.group("path")
        for match in _MD_LINK_RE.finditer(code_stripped)
        if not _is_url(match.group("path"))
    ]


def extract_wikilink_slugs(text: str) -> list[str]:
    """
    Return the slugs of every wiki-style `[[slug]]` link in document order.

    Code blocks and inline code spans are excluded.
    """
    code_stripped = _strip_code(text)
    return [match.group("slug") for match in _WIKILINK_RE.finditer(code_stripped)]


def extract_malformed_wikilinks(text: str) -> list[str]:
    """
    Return the raw text of every malformed piped wikilink, in document order.

    A piped wikilink is malformed when its target (before the first pipe,
    fragment stripped) is empty, its display text is empty, or it contains
    more than one pipe. Such links still resolve leniently on their first
    segment (Obsidian semantics); this function only reports them so lint
    can flag sloppy authoring. Code blocks and inline code spans are excluded.
    """
    code_stripped = _strip_code(text)
    malformed: list[str] = []
    for match in _PIPED_WIKILINK_RE.finditer(code_stripped):
        target, *display = match.group(1).split("|")
        target = target.split("#", 1)[0]
        if target == "" or len(display) != 1 or display[0] == "":
            malformed.append(match.group(0))
    return malformed


@dataclass(frozen=True)
class Link:
    """
    One cross-reference in a document.

    offset: 0-based character offset of the link's opening bracket.
    label: the text the link shows; None for a wikilink without display text.
    slug: basename the link resolves by.
    path: the verbatim target of a markdown link; None for a wikilink,
        which addresses a term by slug.
    """

    offset: int
    label: str | None
    slug: str
    path: str | None


def find_links(text: str) -> list[Link]:
    """
    Find every cross-reference in `text`, in document order.

    text: markdown source.
        The caller removes or masks the code in it,
        because a link inside code is an example.

    Returns
    -------
    A list of Link objects ordered by offset, duplicates preserved;
    empty list when there is no link. URLs are excluded.

    """
    links: list[Link] = []
    for match in _MD_LINK_RE.finditer(text):
        path = match.group("path")
        if _is_url(path):
            continue
        slug = _path_basename_slug(path)
        links.append(Link(match.start(), match.group("label"), slug, path))
    for match in _WIKILINK_RE.finditer(text):
        links.append(
            Link(match.start(), match.group("label"), match.group("slug"), None)
        )
    return sorted(links, key=lambda link: link.offset)


def extract_all_link_refs(text: str) -> list[tuple[str, str | None]]:
    """
    Return every cross-reference in document order as (slug, path) pairs.

    Both standard markdown links to `.md` files (basename-resolved) and
    wiki-style `[[slug]]` links are collected. URLs and code-block contents
    are excluded. Duplicates are preserved — callers de-duplicate where
    they need to.

    Returns
    -------
    Pairs of (slug, raw link path). The path is the verbatim markdown link
    target for standard links, and None for wikilinks — wikilinks address
    terms by slug and carry no filesystem path.

    """
    return [(link.slug, link.path) for link in find_links(_strip_code(text))]


def extract_all_link_slugs(text: str) -> list[str]:
    """
    Return the slugs of every cross-reference in document order.

    Path-free view of `extract_all_link_refs` — same extraction, same
    ordering and duplicate semantics.
    """
    return [slug for slug, _ in extract_all_link_refs(text)]


def extract_d10e_annotations(text: str) -> set[str]:
    """
    Return every `d10e` annotation declared in `text`.

    Annotations live in HTML comments of the form
    `<!-- d10e: one, two -->`, so they stay invisible in rendered
    markdown. Multiple comments accumulate; unknown names are returned
    as-is for callers to ignore. Code blocks and inline code spans are
    excluded, so a comment shown as an example never counts.
    """
    code_stripped = _strip_code(text)
    annotations: set[str] = set()
    for match in _D10E_ANNOTATION_RE.finditer(code_stripped):
        for name in match.group("annotations").split(","):
            if name.strip():
                annotations.add(name.strip())
    return annotations


def _declared_case(slug: str, annotations: set[str]) -> str | None:
    """
    Return the casing a term declares among its `d10e` annotations.

    slug: the term's slug, named in the error.
    annotations: the term's `d10e` annotations.

    Returns
    -------
    PROPER_NOUN or COMMON_NOUN when the term declares that casing;
    None when it declares neither.

    Raises
    ------
    ValueError: the term declares both casings.

    DECISION:SCOPE — a term declaring both casings is an error at load
    time rather than a lint finding: no casing can be picked for it, and
    the ticket asks for the declaration only, not a lint check.

    """
    declared = [case for case in (PROPER_NOUN, COMMON_NOUN) if case in annotations]
    if len(declared) > 1:
        raise ValueError(
            f"Term slug={slug!r} declares both {PROPER_NOUN!r} and "
            f"{COMMON_NOUN!r}; keep the one casing it takes in prose"
        )
    if declared:
        return declared[0]
    return None


def parse_term_text(slug: str, text: str) -> ParsedTerm:
    """
    Parse the contents of a single term file.

    slug: stable identifier, supplied by the caller (typically the file basename).
    text: raw markdown contents.

    Returns
    -------
    ParsedTerm with canonical_name, body, and link_slugs populated.
    canonical_name is None when no H2 heading names the term — the lint reports
    that as a fatal error elsewhere; the parser does not raise.

    Raises
    ------
    ValueError: the term declares both proper-noun and common-noun casing.

    """
    canonical_name = _extract_canonical_name(text)
    link_slugs = extract_all_link_slugs(text)
    annotations = extract_d10e_annotations(text)
    return ParsedTerm(
        slug=slug,
        canonical_name=canonical_name,
        body=text,
        link_slugs=link_slugs,
        auto_prune=AUTO_PRUNE in annotations,
        declared_case=_declared_case(slug, annotations),
    )


def extract_avoided_terms(text: str) -> list[str]:
    """
    Return the avoided-terms declared on a term file's `_Avoid_:` line.

    The grammar (ADR 0001): a single line starting with the literal
    `_Avoid_:` prefix, followed by comma-separated aliases.

    A line inside a code fence or span is an example, not a declaration —
    documenting the grammar must not enrol the document in it.

    text: raw markdown contents of a term file.

    Returns
    -------
    The aliases in declaration order; empty list when no `_Avoid_:` line
    is present.

    """
    match = _AVOID_LINE_RE.search(_strip_code(text))
    if match is None:
        return []
    return [
        alias.strip() for alias in match.group("aliases").split(",") if alias.strip()
    ]
