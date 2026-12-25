"""Tests for the labels of links into the glossary (disambiguate#91)."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.drift import DriftFinding, run_drift_checks
from disambiguate.glossary import load_glossary

_TERMS = {
    "harness": "## Harness\n\nThe program that runs a model.\n",
    "reinset": "## Reinset\n\nHolds the reins.\n\n_Avoid_: guardrail set, bridle\n",
}


def _drift(
    tmp_path: Path, document: str, terms: dict[str, str] | None = None
) -> list[DriftFinding]:
    """
    Run the drift-checks over `document` and return every finding.

    terms maps each slug of the glossary to the markdown of its term file;
    None takes `_TERMS`.
    """
    glossary_dir = tmp_path / "glossary"
    glossary_dir.mkdir()
    for slug, body in (terms or _TERMS).items():
        (glossary_dir / f"{slug}.md").write_text(body, encoding="utf-8")
    readme = tmp_path / "README.md"
    readme.write_text(document, encoding="utf-8")
    return run_drift_checks(load_glossary(glossary_dir), roots=[readme])


@pytest.mark.parametrize(
    "link",
    [
        "[harness](glossary/reinset.md)",
        "[HARNESS](glossary/reinset.md#reins)",
        "[**harness**](glossary/reinset.md)",
        "[[reinset|harness]]",
    ],
)
def test_a_label_that_names_another_term_is_a_link_label_finding(
    tmp_path: Path, link: str
) -> None:
    findings = _drift(tmp_path, f"# Doc\n\nThe {link} runs it.\n")
    assert [(f.rule_code, f.term, f.line) for f in findings] == [
        ("link-label", "reinset", 3)
    ]
    assert "names Harness, but links Reinset" in findings[0].message


def test_each_other_term_named_for_one_target_gets_its_first_finding(
    tmp_path: Path,
) -> None:
    terms = {**_TERMS, "driver": "## Driver\n\nRuns an order.\n"}
    document = (
        "The [harness](glossary/reinset.md) runs.\n"
        "The [harness](glossary/reinset.md) stops.\n"
        "The [driver](glossary/reinset.md) runs.\n"
    )
    findings = _drift(tmp_path, document, terms)
    assert [(f.rule_code, f.line) for f in findings] == [
        ("link-label", 1),
        ("link-label", 3),
    ]


def test_a_label_broken_across_lines_still_names_the_other_term(
    tmp_path: Path,
) -> None:
    terms = {**_TERMS, "llm-harness": "## LLM harness\n\nRuns a model.\n"}
    findings = _drift(tmp_path, "The [LLM\nharness](glossary/reinset.md).\n", terms)
    assert [(f.rule_code, f.line) for f in findings] == [("link-label", 1)]


@pytest.mark.xfail(strict=True)
@pytest.mark.parametrize(
    "link",
    [
        "[guardrail set](glossary/reinset.md)",
        "[Guardrail Set](glossary/reinset.md)",
        "[_guardrail set_](glossary/reinset.md)",
        "[[reinset|guardrail set]]",
    ],
)
def test_an_avoided_term_as_the_label_is_the_wrong_alias_of_plain_text(
    tmp_path: Path, link: str
) -> None:
    findings = _drift(tmp_path, f"# Doc\n\nThe {link} holds.\n")
    assert [(f.rule_code, f.term, f.line) for f in findings] == [
        ("wrong-alias", "reinset", 3)
    ]
    assert "is an avoided-term for 'Reinset'" in findings[0].message


@pytest.mark.xfail(strict=True)
def test_the_first_avoided_term_is_reported_whether_label_or_prose(
    tmp_path: Path,
) -> None:
    document = (
        "The [reinset](glossary/reinset.md) holds.\n"
        "The [bridle](glossary/reinset.md) holds.\n"
        "The guardrail set holds.\n"
    )
    findings = _drift(tmp_path, document)
    assert [(f.rule_code, f.line) for f in findings] == [("wrong-alias", 2)]
