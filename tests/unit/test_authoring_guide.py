"""Tests for the guide "Authoring a glossary" and the entries that point to it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from disambiguate.glossary import load_glossary
from disambiguate.lint import lint_glossary
from disambiguate.mentions import find_mentions

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "docs" / "authoring-a-glossary.md"
GUIDE_URL = (
    "https://github.com/pandoscope/disambiguate/blob/main/docs/authoring-a-glossary.md"
)


def _prose(text: str) -> str:
    """Return `text` without link targets and bold marks, on one line."""
    unlinked = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return " ".join(unlinked.replace("**", "").split())


def _section(heading: str) -> str:
    """Return the guide's text from `## <heading>` up to the next `## ` outside code."""
    guide = GUIDE.read_text(encoding="utf-8")
    fenced = False
    lines: list[str] = []
    inside = False
    for line in guide.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            inside = line == f"## {heading}"
            continue
        if inside:
            lines.append(line)
    assert lines, f"{GUIDE} has no section {heading!r}"
    return "\n".join(lines)


def _examples(section: str) -> list[str]:
    """Return the content of every markdown code block in `section`, in order."""
    return re.findall(r"^```markdown\n(.*?)^```$", section, re.MULTILINE | re.DOTALL)


def test_dependency_entry_and_readme_link_the_guide() -> None:
    """A reader reaches the guide from `dependency.md` and from the README."""
    assert GUIDE.is_file()
    dependency = (ROOT / "docs/glossary/dependency.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert GUIDE.read_text(encoding="utf-8").startswith("# Authoring a glossary\n")
    assert f"]({GUIDE_URL})" in dependency
    assert "](docs/authoring-a-glossary.md)" in readme


def test_guide_explains_the_reading_model() -> None:
    """An entry may only assume what the entries above it have taught."""
    section = _prose(_section("The reading model"))

    assert "curriculum" in section
    assert "may only assume what the entries above it have taught" in section


def test_guide_grounds_entries_in_everyday_english() -> None:
    """The glossary is not closed, so circular dictionaries force no cycle."""
    section = _prose(_section("Everyday English is the ground"))

    assert "A glossary is not closed" in section
    assert "never forces a cycle" in section


@pytest.mark.xfail(strict=True)
def test_guide_merges_or_orients_a_pair_of_terms() -> None:
    """A pair is one concept, or one direction of it is the definition."""
    section = _prose(_section("Terms that refer to each other"))

    assert "never need a cycle" in section
    assert "Merge them" in section
    assert "The derived entry links the basic one" in section


@pytest.mark.xfail(strict=True)
def test_guide_bars_a_basic_entry_from_naming_a_derived_term() -> None:
    """The ruling holds for a linked and for an unlinked mention."""
    section = _prose(_section("Terms that refer to each other"))

    assert (
        "The basic entry does not mention a term that is built on it, linked or not"
        in section
    )
    assert "No ignore-hint makes such a mention right" in section


@pytest.mark.xfail(strict=True)
def test_guide_example_pair_follows_the_ruling(tmp_path: Path) -> None:
    """The corrected example pair is acyclic, and its basic entry names no agent."""
    wrong, basic, derived = _examples(_section("Terms that refer to each other"))
    (tmp_path / "model.md").write_text(basic, encoding="utf-8")
    (tmp_path / "agent.md").write_text(derived, encoding="utf-8")

    glossary = load_glossary(tmp_path)

    assert lint_glossary(glossary, [tmp_path / "agent.md"]) == []
    assert glossary.terms["agent"].link_slugs == ["model"]
    assert find_mentions(wrong, ["agent"]) != []
    assert find_mentions(basic, ["agent"]) == []
