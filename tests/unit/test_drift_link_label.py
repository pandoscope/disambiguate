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


@pytest.mark.parametrize(
    ("label", "rule_code"),
    [("harness", "link-label"), ("guardrail set", "wrong-alias")],
)
def test_a_stray_bracket_before_a_link_leaves_its_label(
    tmp_path: Path, label: str, rule_code: str
) -> None:
    document = f"Ranges are [0, 1). The [{label}](glossary/reinset.md) runs.\n"
    findings = _drift(tmp_path, document)
    assert [(f.rule_code, f.term, f.line) for f in findings] == [
        (rule_code, "reinset", 1)
    ]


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


@pytest.mark.parametrize(
    "link",
    [
        "[reinset](glossary/reinset.md)",
        "[Reinset](glossary/reinset.md)",
        "[REINSET](glossary/reinset.md)",
        "[[reinset]]",
        "[[reinset|Reinset]]",
        "[the harness it holds](glossary/reinset.md)",
        "[a guardrail set](glossary/reinset.md)",
        "[`harness`](glossary/reinset.md)",
        "[`the` harness](glossary/reinset.md)",
        r"[see \[harness](glossary/reinset.md)",
        "[harness](https://example.com/reinset.md)",
        "[harness](notes.md)",
    ],
)
def test_any_other_label_gives_no_finding(tmp_path: Path, link: str) -> None:
    assert _drift(tmp_path, f"# Doc\n\nThe {link} runs it.\n") == []


@pytest.mark.parametrize(
    "example",
    [
        "`[harness](glossary/reinset.md)`",
        "```markdown\n[harness](glossary/reinset.md)\n```",
        "<!-- [harness](glossary/reinset.md) -->",
    ],
)
def test_a_link_in_code_or_a_comment_gives_no_finding(
    tmp_path: Path, example: str
) -> None:
    assert _drift(tmp_path, f"# Doc\n\n{example}\n") == []


def test_a_link_label_in_a_heading_is_reported(tmp_path: Path) -> None:
    findings = _drift(tmp_path, "# The [harness](glossary/reinset.md)\n")
    assert [f.rule_code for f in findings] == ["link-label"]


def test_the_targets_own_name_passes_where_another_term_shares_it(
    tmp_path: Path,
) -> None:
    terms = {**_TERMS, "zz-reinset": "## reinset\n\nA second entry.\n"}
    assert _drift(tmp_path, "The [reinset](glossary/reinset.md).\n", terms) == []


def test_an_avoided_term_that_is_another_terms_name_is_a_link_label_finding(
    tmp_path: Path,
) -> None:
    terms = {
        "harness": "## Harness\n\nRuns a model.\n",
        "reinset": "## Reinset\n\nHolds the reins.\n\n_Avoid_: harness\n",
    }
    findings = _drift(tmp_path, "The [harness](glossary/reinset.md).\n", terms)
    in_document = [f.rule_code for f in findings if f.path.name == "README.md"]
    assert in_document == ["link-label"]


@pytest.mark.parametrize("hint", ["ignore[link-label] reinset", "ignore[link-label]"])
def test_an_ignore_hint_suppresses_the_link_label_finding(
    tmp_path: Path, hint: str
) -> None:
    document = f"The [harness](glossary/reinset.md). <!-- d10e: {hint} -->\n"
    assert _drift(tmp_path, document) == []


@pytest.mark.parametrize(
    "document",
    [
        "The [reinset](glossary/reinset.md). <!-- d10e: ignore[link-label] reinset -->",
        "<!-- d10e: ignore-file[link-label] -->\nThe [reinset](glossary/reinset.md).",
    ],
)
def test_a_link_label_hint_that_matches_nothing_is_stale(
    tmp_path: Path, document: str
) -> None:
    findings = _drift(tmp_path, f"{document}\n")
    assert [f.rule_code for f in findings] == ["stale-suppression"]


def test_the_drift_check_entry_lists_link_label() -> None:
    root = Path(__file__).resolve().parents[2]
    entry = (root / "docs/glossary/drift-check.md").read_text(encoding="utf-8")
    assert "\n- `link-label`: " in entry
