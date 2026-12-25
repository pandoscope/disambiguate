"""The prose that tells a reader to give roots outside a git repository."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from disambiguate import cli

LINT_ENTRY = Path(__file__).resolve().parents[2] / "docs" / "glossary" / "lint.md"


def _one_line(text: str) -> str:
    """Collapse every run of whitespace, so line breaks do not matter."""
    return " ".join(text.split())


@pytest.mark.xfail(strict=True)
def test_lint_entry_states_roots_must_be_given_outside_a_repository() -> None:
    entry = _one_line(LINT_ENTRY.read_text(encoding="utf-8"))
    assert "Outside a git repository no default exists" in entry
    assert "the roots must be given" in entry


@pytest.mark.xfail(strict=True)
def test_prune_scan_root_comment_states_a_vault_prunes_once_roots_are_given() -> None:
    source_lines = inspect.getsource(cli._run_prune).splitlines()
    comment = _one_line(
        " ".join(
            line.strip().removeprefix("#")
            for line in source_lines
            if line.strip().startswith("#")
        )
    )
    assert "a vault or an unpacked copy prunes once roots are given" in comment
