"""Tests for the term-case check honoring a term's declared casing."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.drift import DriftFinding, run_drift_checks
from disambiguate.glossary import load_glossary


def _project(tmp_path: Path, slug: str, term_text: str, guide_text: str) -> Path:
    """Write a one-term glossary and a guide linked from a README; return it."""
    glossary_dir = tmp_path / "glossary"
    glossary_dir.mkdir()
    (glossary_dir / f"{slug}.md").write_text(term_text, encoding="utf-8")
    (tmp_path / "guide.md").write_text(guide_text, encoding="utf-8")
    root = tmp_path / "README.md"
    root.write_text(f"[t](glossary/{slug}.md) [g](guide.md)\n", encoding="utf-8")
    return root


def _term_case_findings(tmp_path: Path, root: Path) -> list[DriftFinding]:
    """Run the drift-checks from `root` and keep the term-case findings."""
    glossary = load_glossary(tmp_path / "glossary")
    findings = run_drift_checks(glossary, roots=[root])
    return [f for f in findings if f.rule_code == "term-case"]


def test_proper_noun_declaration_overrides_heading_derived_casing(
    tmp_path: Path,
) -> None:
    root = _project(
        tmp_path,
        "pando",
        "## Pando\n\n<!-- d10e: proper-noun -->\n\nThe agent.\n",
        "See [Pando](glossary/pando.md). Then ask Pando today.\n",
    )
    assert _term_case_findings(tmp_path, root) == []

    (tmp_path / "guide.md").write_text(
        "See [Pando](glossary/pando.md). Then ask pando today.\n",
        encoding="utf-8",
    )
    case = _term_case_findings(tmp_path, root)
    assert len(case) == 1
    assert case[0].term == "pando"
    assert "'Pando'" in case[0].message


def test_common_noun_declaration_overrides_heading_derived_casing(
    tmp_path: Path,
) -> None:
    root = _project(
        tmp_path,
        "rule-set",
        "## Rule Set\n\n<!-- d10e: common-noun -->\n\nA set of rules.\n",
        "See the [rule set](glossary/rule-set.md). Then load the rule set.\n",
    )
    assert _term_case_findings(tmp_path, root) == []

    (tmp_path / "guide.md").write_text(
        "See the [rule set](glossary/rule-set.md). Then load the Rule Set.\n",
        encoding="utf-8",
    )
    case = _term_case_findings(tmp_path, root)
    assert len(case) == 1
    assert "'rule set'" in case[0].message


@pytest.mark.xfail(strict=True)
def test_term_case_finding_names_a_declared_casing_as_its_source(
    tmp_path: Path,
) -> None:
    root = _project(
        tmp_path,
        "pando",
        "## Pando\n\n<!-- d10e: proper-noun -->\n\nThe agent.\n",
        "See [Pando](glossary/pando.md). Then ask pando today.\n",
    )
    case = _term_case_findings(tmp_path, root)
    assert len(case) == 1
    assert "the casing the term declares" in case[0].message
    assert "heading" not in case[0].message
