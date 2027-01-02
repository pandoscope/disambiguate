"""Tests for disambiguate.parser."""

from __future__ import annotations

import pytest

from disambiguate.parser import ParsedTerm, parse_term_text


def test_parses_h2_heading() -> None:
    text = "## Term\n\nA unit of vocabulary.\n"
    parsed = parse_term_text("term", text)
    assert parsed == ParsedTerm(
        slug="term",
        canonical_name="Term",
        body=text,
        link_slugs=[],
    )


def test_first_h2_is_canonical_name() -> None:
    text = "# Title\n\n## First\n\nbody\n\n## Second\n"
    parsed = parse_term_text("foo", text)
    assert parsed.canonical_name == "First"


def test_missing_h2_returns_none_canonical() -> None:
    text = "# Only an H1\n\nbody\n"
    parsed = parse_term_text("foo", text)
    assert parsed.canonical_name is None


@pytest.mark.parametrize(
    "text",
    [
        "##\n\nThe first body line.\n",
        "##  \n\nThe first body line.\n",
        "##\t\n\nThe first body line.\n",
    ],
)
def test_empty_h2_gives_no_canonical_name(text: str) -> None:
    assert parse_term_text("foo", text).canonical_name is None


def test_empty_first_h2_is_not_replaced_by_a_later_h2() -> None:
    parsed = parse_term_text("foo", "##\n\nbody\n\n## Later\n")
    assert parsed.canonical_name is None


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("```\ncode\n```\n\n## Real\n", "Real"),
        ("``` `x` ``` is inline code.\n\n## Real\n", "Real"),
        ("## The `--index` mode\n", "The `--index` mode"),
        ("## Real\r\n\r\nbody\r\n", "Real"),
    ],
)
def test_h2_outside_a_code_block_is_the_canonical_name(text: str, name: str) -> None:
    assert parse_term_text("foo", text).canonical_name == name


@pytest.mark.parametrize(
    "text",
    [
        "```markdown\n## Example\n```\n",
        "~~~\n## Example\n~~~\n",
        "  ```\n## Example\n  ```\n",
        "```\n## Example\n````\n",
        "````\n```\n## Example\n```\n````\n",
        "```\n~~~\n## Example\n```\n",
        "```\n```python\n## Example\n```\n",
        "```\n## Example\n",
        "Write:\n\n    ## Example\n",
    ],
    ids=[
        "backtick-fence",
        "tilde-fence",
        "indented-fence",
        "longer-closing-fence",
        "shorter-fence-inside",
        "other-fence-inside",
        "fence-with-info-inside",
        "fence-left-open",
        "indented-code-block",
    ],
)
def test_h2_inside_a_code_block_gives_no_canonical_name(text: str) -> None:
    assert parse_term_text("foo", text).canonical_name is None


def test_h2_after_a_code_block_that_holds_one_is_the_canonical_name() -> None:
    parsed = parse_term_text("foo", "```\n## Example\n```\n\n## Real\n")
    assert parsed.canonical_name == "Real"


@pytest.mark.parametrize(
    ("heading", "name"),
    [
        ("## F#", "F#"),
        ("## C# and F#", "C# and F#"),
        ("## Ticket #1", "Ticket #1"),
        ("## Before ## after", "Before ## after"),
        ("## Escaped \\#", "Escaped \\#"),
    ],
)
def test_a_hash_that_belongs_to_the_heading_stays_in_the_name(
    heading: str,
    name: str,
) -> None:
    assert parse_term_text("foo", f"{heading}\n").canonical_name == name


@pytest.mark.parametrize(
    ("heading", "name"),
    [
        ("## Decision record ##", "Decision record"),
        ("## Decision record #", "Decision record"),
        ("## Decision record ########  ", "Decision record"),
        ("## Decision record\t##", "Decision record"),
        ("## F# ##", "F#"),
    ],
)
def test_a_closing_run_of_hashes_is_no_part_of_the_name(
    heading: str,
    name: str,
) -> None:
    assert parse_term_text("foo", f"{heading}\n").canonical_name == name


@pytest.mark.parametrize("heading", ["## ##", "## #"])
def test_h2_of_a_closing_run_alone_gives_no_canonical_name(heading: str) -> None:
    assert parse_term_text("foo", f"{heading}\n").canonical_name is None


def test_extracts_markdown_link_basenames() -> None:
    text = "## Foo\n\nSee [bar](bar.md) and [baz](path/to/baz.md).\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar", "baz"]


def test_extracts_wikilink_basenames() -> None:
    text = "## Foo\n\nSee [[bar]] and [[baz]].\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar", "baz"]


def test_mixed_link_syntaxes() -> None:
    text = "## Foo\n\nSee [bar](bar.md) and [[baz]].\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar", "baz"]


def test_ignores_links_inside_fenced_code_block() -> None:
    text = "## Foo\n\n```\n[bar](bar.md)\n[[baz]]\n```\nReal link: [qux](qux.md).\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["qux"]


def test_ignores_links_inside_tilde_fenced_code_block() -> None:
    text = "## Foo\n\n~~~\n[[bar]]\n~~~\n[real](real.md)\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["real"]


def test_ignores_links_inside_inline_code() -> None:
    text = (
        "## Foo\n\nUse `[[foo]]` syntax. Also `[label](foo.md)`. Real: [bar](bar.md).\n"
    )
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar"]


def test_ignores_external_urls_and_non_md_links() -> None:
    text = (
        "## Foo\n\n"
        "External: [link](https://example.com).\n"
        "Image: [pic](pic.png).\n"
        "Md link: [bar](bar.md).\n"
    )
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar"]


def test_link_basename_strips_path_components() -> None:
    text = "## Foo\n\n[a](a.md) [b](sub/b.md) [c](deep/sub/c.md)\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["a", "b", "c"]


def test_duplicate_links_preserved() -> None:
    text = "## Foo\n\n[a](a.md) [a](a.md) [a-other-text](a.md)\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["a", "a", "a"]


def test_body_includes_full_text() -> None:
    text = "## Foo\n\nFirst para.\n\nSecond para.\n"
    parsed = parse_term_text("foo", text)
    assert parsed.body == text


def test_wikilink_with_display_text_resolves_to_slug() -> None:
    text = "## Foo\n\nSee [[bar|the bar thing]].\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar"]


def test_malformed_pipe_wikilinks_resolve_on_first_segment() -> None:
    # Obsidian-lenient: everything after the first pipe is display text,
    # even when empty or containing further pipes. Empty target = no link.
    text = "## Foo\n\n[[bar|]] and [[baz|b|c]] and [[|only display]].\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar", "baz"]


def test_wikilink_fragment_targets_resolve_to_slug() -> None:
    text = "## Foo\n\n[[bar#My Heading]] and [[baz#^block-id|shown text]].\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar", "baz"]


def test_markdown_link_fragment_resolves_to_slug() -> None:
    text = "## Foo\n\nSee [detail](bar.md#some-section) and [b](sub/baz.md#x).\n"
    parsed = parse_term_text("foo", text)
    assert parsed.link_slugs == ["bar", "baz"]


def test_h2_with_extra_hashes_not_treated_as_h2() -> None:
    text = "### H3\n\nbody\n"
    parsed = parse_term_text("foo", text)
    assert parsed.canonical_name is None


def test_auto_prune_marker_is_parsed_as_consent() -> None:
    """
    A term consents to removal-when-orphaned via a d10e marker.

    The marker carries no provenance — only that this term may be
    removed once nothing links it.
    """
    consenting = parse_term_text(
        "grilling",
        "## Grilling\n\n<!-- d10e: auto-prune -->\n\nThe interview loop.\n",
    )
    assert consenting.auto_prune is True

    plain = parse_term_text("grilling", "## Grilling\n\nThe interview loop.\n")
    assert plain.auto_prune is False


def test_term_declaring_both_casings_is_an_error() -> None:
    text = "## Pando\n\n<!-- d10e: proper-noun, common-noun -->\n\nThe agent.\n"
    with pytest.raises(ValueError, match=r"slug='pando'.*proper-noun.*common-noun"):
        parse_term_text("pando", text)


def test_extract_avoided_terms_parses_comma_separated_line() -> None:
    from disambiguate.parser import extract_avoided_terms

    text = "## Widget\n\nA widget.\n\n_Avoid_: gadget, thing-a-majig\n"
    assert extract_avoided_terms(text) == ["gadget", "thing-a-majig"]


def test_extract_avoided_terms_absent_line_gives_empty_list() -> None:
    from disambiguate.parser import extract_avoided_terms

    assert extract_avoided_terms("## Widget\n\nA widget.\n") == []


def test_extract_avoided_terms_ignores_a_fenced_example() -> None:
    """An `_Avoid_:` line shown as a code example is not a declaration."""
    from disambiguate.parser import extract_avoided_terms

    text = (
        "## Avoided-term\n\nDeclared on the term file's `_Avoid_:` line:\n\n"
        "```markdown\n_Avoid_: gadget, doohickey\n```\n"
    )
    assert extract_avoided_terms(text) == []
