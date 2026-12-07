"""Tests for the `bare-term` drift-check: a one-word glossary term (#105)."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.drift import DriftFinding, run_drift_checks
from disambiguate.glossary import load_glossary
from disambiguate.suppressions import DriftConfig


def _project(tmp_path: Path, widget_body: str = "## Widget\n\nA thing.\n") -> Path:
    """
    Build a repo whose glossary holds `widget` and `blue-widget`.

    The README links both terms, so both files are in the drift corpus.
    Returns the README path, the root of the corpus walk.
    """
    (tmp_path / ".git").mkdir()
    glossary = tmp_path / "docs" / "glossary"
    glossary.mkdir(parents=True)
    (glossary / "widget.md").write_text(widget_body, encoding="utf-8")
    (glossary / "blue-widget.md").write_text(
        "## Blue Widget\n\nA [widget](widget.md) painted blue.\n",
        encoding="utf-8",
    )
    readme = tmp_path / "README.md"
    readme.write_text(
        "[widget](docs/glossary/widget.md) "
        "[blue widget](docs/glossary/blue-widget.md)\n",
        encoding="utf-8",
    )
    return readme


def _drift(tmp_path: Path, config: DriftConfig | None = None) -> list[DriftFinding]:
    glossary = load_glossary(tmp_path / "docs" / "glossary")
    return run_drift_checks(glossary, roots=[tmp_path / "README.md"], config=config)


def _bare(findings: list[DriftFinding]) -> list[DriftFinding]:
    return [f for f in findings if f.rule_code == "bare-term"]


@pytest.mark.xfail(strict=True)
def test_one_word_term_gives_one_bare_term_finding_on_its_file(
    tmp_path: Path,
) -> None:
    _project(tmp_path)
    bare = _bare(_drift(tmp_path))
    assert [f.term for f in bare] == ["widget"]
    assert bare[0].path == (tmp_path / "docs" / "glossary" / "widget.md").resolve()
    assert bare[0].line == 1
    assert "'widget'" in bare[0].message


@pytest.mark.xfail(strict=True)
def test_bare_term_message_says_what_to_do(tmp_path: Path) -> None:
    _project(tmp_path)
    message = _bare(_drift(tmp_path))[0].message
    assert "add a word that says which widget is meant" in message
    assert "<!-- d10e: ignore-file[bare-term] <reason> -->" in message


@pytest.mark.xfail(strict=True)
def test_bare_term_finding_sits_on_the_heading_line(tmp_path: Path) -> None:
    _project(tmp_path, widget_body="<!-- d10e: auto-prune -->\n\n## Widget\n\nA.\n")
    assert [f.line for f in _bare(_drift(tmp_path))] == [3]


@pytest.mark.xfail(strict=True)
def test_bare_term_outside_the_corpus_is_still_reported(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "README.md").write_text(
        "[blue widget](docs/glossary/blue-widget.md)\n", encoding="utf-8"
    )
    (tmp_path / "docs" / "glossary" / "blue-widget.md").write_text(
        "## Blue Widget\n\nPainted blue.\n", encoding="utf-8"
    )
    assert [f.term for f in _bare(_drift(tmp_path))] == ["widget"]


@pytest.mark.xfail(strict=True)
def test_file_hint_with_a_reason_suppresses_bare_term(tmp_path: Path) -> None:
    _project(tmp_path)
    assert [f.term for f in _bare(_drift(tmp_path))] == ["widget"]

    (tmp_path / "docs" / "glossary" / "widget.md").write_text(
        "## Widget\n\n"
        "<!-- d10e: ignore-file[bare-term] the only widget in this domain -->\n\n"
        "A thing.\n",
        encoding="utf-8",
    )
    findings = _drift(tmp_path)
    assert _bare(findings) == []
    assert [f for f in findings if f.rule_code == "stale-suppression"] == []


@pytest.mark.xfail(strict=True)
def test_file_hint_without_a_reason_keeps_bare_term_and_names_it(
    tmp_path: Path,
) -> None:
    _project(
        tmp_path,
        widget_body="## Widget\n\n<!-- d10e: ignore-file[bare-term] -->\n\nA thing.\n",
    )
    findings = _drift(tmp_path)
    bare = _bare(findings)
    assert [f.term for f in bare] == ["widget"]
    assert "states no reason" in bare[0].message
    assert "<!-- d10e: ignore-file[bare-term] <reason> -->" in bare[0].message
    assert [f for f in findings if f.rule_code == "stale-suppression"] == []


@pytest.mark.xfail(strict=True)
def test_inline_hint_cannot_carry_a_reason_and_keeps_bare_term(
    tmp_path: Path,
) -> None:
    _project(
        tmp_path,
        widget_body="<!-- d10e: ignore[bare-term] widget -->\n## Widget\n\nA thing.\n",
    )
    findings = _drift(tmp_path)
    bare = _bare(findings)
    assert [f.term for f in bare] == ["widget"]
    assert "states no reason" in bare[0].message
    assert [f for f in findings if f.rule_code == "stale-suppression"] == []


@pytest.mark.xfail(strict=True)
def test_bare_term_hint_in_a_hyphenated_term_file_is_stale(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "docs" / "glossary" / "blue-widget.md").write_text(
        "## Blue Widget\n\n"
        "<!-- d10e: ignore-file[bare-term] painted, not plain -->\n\n"
        "A [widget](widget.md) painted blue.\n",
        encoding="utf-8",
    )
    stale = [f for f in _drift(tmp_path) if f.rule_code == "stale-suppression"]
    assert len(stale) == 1
    assert stale[0].path.name == "blue-widget.md"
    assert "ignore-file[bare-term]" in stale[0].message


def test_file_hint_of_another_rule_needs_no_reason(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "README.md").write_text(
        "[blue widget](docs/glossary/blue-widget.md) [guide](guide.md)\n",
        encoding="utf-8",
    )
    (tmp_path / "guide.md").write_text(
        "<!-- d10e: ignore-file[unlinked-term] -->\n\nThe widget spins.\n",
        encoding="utf-8",
    )
    findings = _drift(tmp_path)
    assert [f for f in findings if f.rule_code == "unlinked-term"] == []
    assert [f for f in findings if f.rule_code == "stale-suppression"] == []


@pytest.mark.xfail(strict=True)
def test_file_hint_of_another_rule_may_carry_a_reason(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "README.md").write_text(
        "[blue widget](docs/glossary/blue-widget.md) [guide](guide.md)\n",
        encoding="utf-8",
    )
    (tmp_path / "guide.md").write_text(
        "<!-- d10e: ignore-file[unlinked-term] a changelog quoting old prose -->\n"
        "\nThe widget spins.\n",
        encoding="utf-8",
    )
    findings = _drift(tmp_path)
    assert [f for f in findings if f.rule_code == "unlinked-term"] == []


@pytest.mark.xfail(strict=True)
def test_config_ignore_covers_bare_term(tmp_path: Path) -> None:
    _project(tmp_path)
    config = DriftConfig(ignore=["bare-term"], ignore_paths={}, root=tmp_path)
    findings = _drift(tmp_path, config)
    assert _bare(findings) == []
    assert [f for f in findings if f.rule_code == "stale-suppression"] == []


@pytest.mark.xfail(strict=True)
def test_config_ignore_paths_covers_bare_term(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "docs" / "glossary" / "gadget.md").write_text(
        "## Gadget\n\nAnother thing.\n", encoding="utf-8"
    )
    config = DriftConfig(
        ignore=[],
        ignore_paths={"docs/glossary/widget.md": ["bare-term"]},
        root=tmp_path,
    )
    findings = _drift(tmp_path, config)
    assert [f.term for f in _bare(findings)] == ["gadget"]
    assert [f for f in findings if f.rule_code == "stale-suppression"] == []
