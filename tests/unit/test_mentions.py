"""Tests for disambiguate.mentions — where a term-mention starts and ends."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.cli import main
from disambiguate.mentions import find_mentions

_REVIEW_ENTRY = "## Review\n\nA verdict on a change.\n"


def _drift_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    document: str,
    slug: str = "review",
    entry: str = _REVIEW_ENTRY,
) -> int:
    """
    Run `--drift` over a README holding `document`, beside one term.

    slug: file name of the term, without `.md`.
    entry: content of the term's file.

    Returns the exit code of the CLI.
    """
    glossary = tmp_path / "glossary"
    glossary.mkdir()
    (glossary / f"{slug}.md").write_text(entry, encoding="utf-8")
    (tmp_path / "README.md").write_text(document, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return main(["--drift", "--glossary", "glossary", "--roots", "README.md"])


def test_drift_reports_a_term_inside_underscore_emphasis(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _drift_project(
        tmp_path, monkeypatch, "# Demo\n\nEvery change needs a _review_.\n"
    )
    assert code == 1
    assert "unlinked-term: 'review'" in capsys.readouterr().err


@pytest.mark.parametrize("text", ["__review__", "_review_,", "_review", "review_"])
def test_an_underscore_with_a_letter_on_one_side_is_a_boundary(text: str) -> None:
    assert [m.matched for m in find_mentions(text, ["review"])] == ["review"]


def test_an_underscore_next_to_punctuation_is_a_boundary() -> None:
    assert [m.matched for m in find_mentions("foo_.env", [".env"])] == [".env"]


@pytest.mark.parametrize(
    "text", ["«review»", "“review”", "—review", "review…", "review\u00a0"]
)
def test_punctuation_and_space_outside_ascii_are_boundaries(text: str) -> None:
    assert [m.matched for m in find_mentions(text, ["review"])] == ["review"]


@pytest.mark.parametrize(
    "text",
    [
        "snake_review",
        "review_count",
        "PASS_WITHOUT_PRINCIPAL_REVIEW",
        "review_2",
        "2_review",
        "café_review",
    ],
)
def test_an_underscore_between_letters_or_digits_joins_one_word(text: str) -> None:
    assert find_mentions(text, ["review"]) == []


def test_drift_passes_on_a_term_inside_an_underscore_identifier(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _drift_project(
        tmp_path,
        monkeypatch,
        "# Demo\n\nThe gate returns PASS_WITHOUT_PRINCIPAL_REVIEW.\n",
    )
    assert code == 0
    assert capsys.readouterr().err == ""


def _word_boundary_paragraph() -> str:
    """Return the paragraph of the term-mention entry that states the hyphen rule."""
    entry = Path(__file__).resolve().parents[2] / "docs/glossary/term-mention.md"
    paragraphs = [
        " ".join(paragraph.split())
        for paragraph in entry.read_text(encoding="utf-8").split("\n\n")
    ]
    return next(p for p in paragraphs if "a hyphen counts" in p)


def test_the_term_mention_entry_states_the_underscore_rule() -> None:
    """The underscore rule stands in the paragraph that states the hyphen rule."""
    assert (
        "underscore with a letter or digit on both sides" in _word_boundary_paragraph()
    )


@pytest.mark.xfail(strict=True)
def test_the_term_mention_entry_states_the_letter_or_digit_rule() -> None:
    assert (
        "Every letter or digit counts as a word character too, "
        "whether it is ASCII or not" in _word_boundary_paragraph()
    )


@pytest.mark.xfail(strict=True)
@pytest.mark.parametrize(
    "text",
    ["éreview", "reviewé", "Éreview", "reviewß", "Ωreview", "review٣", "\uff13review"],
)
def test_a_letter_or_digit_outside_ascii_is_a_word_character(text: str) -> None:
    assert find_mentions(text, ["review"]) == []


@pytest.mark.xfail(strict=True)
def test_drift_passes_on_a_term_that_ends_an_accented_word(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _drift_project(
        tmp_path,
        monkeypatch,
        "# Demo\n\nTake the détour.\n",
        slug="tour",
        entry="## Tour\n\nA guided walk.\n",
    )
    assert code == 0
    assert capsys.readouterr().err == ""
