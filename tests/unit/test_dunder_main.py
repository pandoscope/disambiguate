"""Tests for `python -m disambiguate`."""

from __future__ import annotations

import subprocess
import sys

import pytest


def test_python_module_lists_bundled_terms_from_a_source_tree() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "disambiguate", "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "  * term\n" in result.stdout


@pytest.mark.xfail(strict=True, reason="red: #116")
def test_python_module_explains_a_bundled_term_from_a_source_tree() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "disambiguate", "--explain", "term"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "## Term\n" in result.stdout
