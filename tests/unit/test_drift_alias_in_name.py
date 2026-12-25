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


@pytest.mark.parametrize(
    ("sentence", "found"),
    [
        ("", []),
        ("Stored as `source:id`.", []),
        ("The source of truth.", ["transcript-source"]),
    ],
)
def test_the_name_leaves_the_other_uses_of_the_avoided_word_as_they_were(
    tmp_path: Path, sentence: str, found: list[str]
) -> None:
    document = f"{_LINKED} {sentence}\n"
    findings = _wrong_aliases(tmp_path, _TRANSCRIPT_SOURCE, document)
    assert [f.term for f in findings] == found


def test_an_avoided_phrase_that_reaches_past_a_name_is_still_found(
    tmp_path: Path,
) -> None:
    terms = {
        "term": "## Term\n\nA unit of vocabulary.\n",
        "slug": "## Slug\n\nAn identifier.\n\n_Avoid_: term id\n",
    }
    document = (
        "# Doc\n\n"
        "A [term](glossary/term.md) has a [slug](glossary/slug.md).\n"
        "Look up the term id.\n"
    )
    findings = _wrong_aliases(tmp_path, terms, document)
    assert [(f.term, f.line) for f in findings] == [("slug", 4)]


def test_the_avoided_word_alone_is_found_after_a_mention_of_the_name(
    tmp_path: Path,
) -> None:
    document = f"{_LINKED}\nEach transcript source has a token.\nThe source of truth.\n"
    findings = _wrong_aliases(tmp_path, _TRANSCRIPT_SOURCE, document)
    assert [f.line for f in findings] == [5]


_HARNESSES = {
    "llm-harness": "## LLM harness\n\nThe program that runs a model.\n",
    "reinset": "## Reinset\n\nHolds the reins.\n\n_Avoid_: harness\n",
}


def test_an_avoided_word_inside_another_terms_name_is_no_wrong_alias(
    tmp_path: Path,
) -> None:
    document = (
        "# Doc\n\n"
        "See [LLM harness](glossary/llm-harness.md) "
        "and [reinset](glossary/reinset.md).\n"
        "Each LLM harness runs it.\n"
        "The harness runs it.\n"
    )
    findings = _wrong_aliases(tmp_path, _HARNESSES, document)
    assert [(f.term, f.line) for f in findings] == [("reinset", 5)]


def test_each_of_two_overlapping_names_hides_its_avoided_words(
    tmp_path: Path,
) -> None:
    terms = {
        "transcript-source": "## Transcript source\n\nAn agent.\n",
        "source-file": "## Source file\n\nA document.\n",
        "record": "## Record\n\nAn entry.\n\n_Avoid_: file\n",
    }
    document = (
        "# Doc\n\n"
        "[a](glossary/transcript-source.md) [b](glossary/source-file.md) "
        "[c](glossary/record.md)\n\n"
        "Open the transcript source file.\n"
    )
    assert _wrong_aliases(tmp_path, terms, document) == []
