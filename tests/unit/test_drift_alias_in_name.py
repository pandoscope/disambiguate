"""Tests for wrong-alias beside the names of glossary terms (disambiguate#101)."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.drift import DriftFinding, run_drift_checks
from disambiguate.glossary import load_glossary


def _wrong_aliases(
    tmp_path: Path, terms: dict[str, str], document: str
) -> list[DriftFinding]:
    """
    Run the drift-checks over `document` and return the wrong-alias findings.

    terms maps each slug of the glossary to the markdown of its term file.
    """
    glossary_dir = tmp_path / "glossary"
    glossary_dir.mkdir()
    for slug, body in terms.items():
        (glossary_dir / f"{slug}.md").write_text(body, encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text(document, encoding="utf-8")
    glossary = load_glossary(glossary_dir)
    findings = run_drift_checks(glossary, roots=[readme])
    return [f for f in findings if f.rule_code == "wrong-alias"]


_TRANSCRIPT_SOURCE = {
    "transcript-source": (
        "## Transcript source\n\nThe agent a transcript comes from.\n\n"
        "_Avoid_: source\n"
    ),
}

_LINKED = "# Doc\n\nSee the [transcript source](glossary/transcript-source.md)."


@pytest.mark.xfail(strict=True)
@pytest.mark.parametrize(
    "sentence",
    [
        "Each transcript source has a token.",
        "Each **transcript source** has a token.",
        "Each Transcript Source has a token.",
    ],
)
def test_an_avoided_word_inside_the_terms_own_name_is_no_wrong_alias(
    tmp_path: Path, sentence: str
) -> None:
    document = f"{_LINKED} {sentence}\n"
    assert _wrong_aliases(tmp_path, _TRANSCRIPT_SOURCE, document) == []


@pytest.mark.xfail(strict=True)
def test_the_avoided_word_alone_is_found_after_a_mention_of_the_name(
    tmp_path: Path,
) -> None:
    document = f"{_LINKED}\nEach transcript source has a token.\nThe source of truth.\n"
    findings = _wrong_aliases(tmp_path, _TRANSCRIPT_SOURCE, document)
    assert [f.line for f in findings] == [5]
