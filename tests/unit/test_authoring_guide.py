"""Tests for the guide "Authoring a glossary" and the entries that point to it."""

from __future__ import annotations

import re
from pathlib import Path

from disambiguate.drift import DriftFinding, run_drift_checks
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


def test_guide_merges_or_orients_a_pair_of_terms() -> None:
    """A pair is one concept, or one direction of it is the definition."""
    section = _prose(_section("Terms that refer to each other"))

    assert "never need a cycle" in section
    assert "Merge them" in section
    assert "The derived entry links the basic one" in section


def test_guide_bars_a_basic_entry_from_naming_a_derived_term() -> None:
    """The ruling holds for a linked and for an unlinked mention."""
    section = _prose(_section("Terms that refer to each other"))

    assert (
        "The basic entry does not mention a term that is built on it, linked or not"
        in section
    )
    assert "No ignore-hint makes such a mention right" in section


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


def _drift_of(tmp_path: Path, document: str) -> list[DriftFinding]:
    """Return the drift of `document` against a glossary that defines `model`."""
    terms = tmp_path / "glossary"
    terms.mkdir(exist_ok=True)
    (terms / "model.md").write_text("## Model\n\nA network.\n", encoding="utf-8")
    page = tmp_path / "page.md"
    page.write_text(document, encoding="utf-8")
    return run_drift_checks(load_glossary(terms), [page])


def test_guide_states_the_marking_rule() -> None:
    """Link the first mention, bold every later one, leave the everyday word."""
    section = _prose(_section("Marking a mention"))

    assert "The first mention that means the glossary term is a link" in section
    assert "Every later mention that means it is bold" in section
    assert "An unmarked word has its everyday meaning" in section


def test_guide_says_that_an_entry_bolds_its_own_term_and_never_links_it() -> None:
    """An entry never links itself, so each mention of its term is bold."""
    section = _prose(_section("Marking a mention"))

    assert "An entry never links its own term" in section
    assert "every mention that means the term is bold, the first one too" in section


def test_guide_example_entries_mark_their_own_term_as_the_rule_says() -> None:
    """No example entry links its own term or names it unmarked."""
    for entry in _examples(_section("Terms that refer to each other")):
        heading, body = entry.split("\n", 1)
        slug = heading.removeprefix("## ").lower()
        without_bold = re.sub(r"\*\*[^*]*\*\*", "", body)

        assert f"]({slug}.md)" not in body
        assert find_mentions(without_bold, [slug]) == []


def test_guide_says_that_no_check_enforces_later_mentions(tmp_path: Path) -> None:
    """The guide names the gap, and the drift-check has it."""
    section = _prose(_section("Marking a mention"))

    assert "accepts a plain later mention once the document links the term" in section
    assert _drift_of(tmp_path, "A [model](model.md) runs. The model stops.\n") == []


def test_guide_hint_example_covers_its_line_and_the_next(tmp_path: Path) -> None:
    """The hint silences its own line and the line directly below, no further."""
    prose = _prose(_section("Marking a mention"))
    hint, sentence = _examples(_section("Marking a mention"))[0].splitlines()

    assert "covers its own line and the line directly below" in prose
    assert _drift_of(tmp_path, f"{sentence} {hint}\n") == []
    assert _drift_of(tmp_path, f"{hint}\n{sentence}\n") == []
    too_far = _drift_of(tmp_path, f"{hint}\n\n{sentence}\n")
    assert "unlinked-term" in {finding.rule_code for finding in too_far}


def test_guide_says_that_the_slug_of_a_hint_is_optional(tmp_path: Path) -> None:
    """A hint without a slug silences the rule for every term on both lines."""
    prose = _prose(_section("Marking a mention"))
    (tmp_path / "glossary").mkdir()
    (tmp_path / "glossary/widget.md").write_text("## Widget\n\nA thing.\n", "utf-8")
    hint = "<!-- d10e: ignore[unlinked-term] -->"

    assert "The slug is optional" in prose
    assert "silences the rule-code for every term on both lines" in prose
    assert _drift_of(tmp_path, f"A widget {hint}\nand a model.\n") == []
    unhinted = _drift_of(tmp_path, "A widget\nand a model.\n")
    assert sorted(finding.term for finding in unhinted) == ["model", "widget"]


def test_guide_says_that_text_after_the_term_name_disables_a_hint(
    tmp_path: Path,
) -> None:
    """The disabled example leaves the finding and reports nothing about the hint."""
    section = _section("Marking a mention")
    _, disabled, _ = _examples(section)

    assert "Text after the slug disables the hint" in _prose(section)
    assert [finding.rule_code for finding in _drift_of(tmp_path, disabled)] == [
        "unlinked-term"
    ]


def test_guide_says_that_punctuation_on_the_slug_makes_a_hint_stale(
    tmp_path: Path,
) -> None:
    """Punctuation joins the slug, so the run reports the hint as well."""
    section = _section("Marking a mention")
    *_, punctuated = _examples(section)

    assert "it counts as part of the slug" in _prose(section)
    assert "reports the hint as `stale-suppression` next to the finding" in _prose(
        section
    )
    assert sorted(finding.rule_code for finding in _drift_of(tmp_path, punctuated)) == [
        "stale-suppression",
        "unlinked-term",
    ]


def test_ignore_hint_entry_allows_no_hint_for_a_cycle() -> None:
    """A hint never justifies a cycle; the sentence leaves the basic entry."""
    entry = _prose((ROOT / "docs/glossary/ignore-hint.md").read_text(encoding="utf-8"))

    assert "survives" not in entry
    assert "A cycle never justifies an ignore-hint" in entry
    assert "does not mention a term that is built on it, linked or not" in entry
