"""Tests for disambiguate.mentions — where a term-mention starts and ends."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.cli import main
from disambiguate.mentions import find_mentions


def _drift_review_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, document: str
) -> int:
    """
    Run `--drift` over a README holding `document`, beside a `review` term.

    Returns the exit code of the CLI.
    """
    glossary = tmp_path / "glossary"
    glossary.mkdir()
    (glossary / "review.md").write_text(
        "## Review\n\nA verdict on a change.\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text(document, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return main(["--drift", "--glossary", "glossary", "--roots", "README.md"])


def test_drift_reports_a_term_inside_underscore_emphasis(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = _drift_review_project(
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
    code = _drift_review_project(
        tmp_path,
        monkeypatch,
        "# Demo\n\nThe gate returns PASS_WITHOUT_PRINCIPAL_REVIEW.\n",
    )
    assert code == 0
    assert capsys.readouterr().err == ""


def test_the_term_mention_entry_states_the_underscore_rule() -> None:
    """The underscore rule stands in the paragraph that states the hyphen rule."""
    entry = Path(__file__).resolve().parents[2] / "docs/glossary/term-mention.md"
    paragraphs = [
        " ".join(paragraph.split())
        for paragraph in entry.read_text(encoding="utf-8").split("\n\n")
    ]
    hyphen_rule = next(p for p in paragraphs if "a hyphen counts" in p)
    assert "underscore with a letter or digit on both sides" in hyphen_rule
