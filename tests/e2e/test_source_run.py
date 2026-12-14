"""
End-to-end tests for a source run: the command of `uv sync` in a checkout.

`uv sync` installs this repository editable, so the `disambiguate` command
imports the package from `src/`, where the build hook's generated files
never exist (#116).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _source_command() -> Path:
    """
    Return the `disambiguate` command `uv sync` installed beside this Python.

    Returns
    -------
    The console script in the environment's `bin/` directory.

    Raises
    ------
    FileNotFoundError: the environment has no `disambiguate` command.

    """
    command = Path(sys.executable).parent / "disambiguate"
    if not command.is_file():
        raise FileNotFoundError(
            f"No disambiguate command beside sys.executable={sys.executable}; "
            "run `uv sync` first"
        )
    return command


@pytest.mark.xfail(strict=True, reason="red: #116")
@pytest.mark.parametrize("mode", ["--lint", "--drift"])
def test_source_run_judges_the_repository_glossary(mode: str) -> None:
    """`uv run disambiguate --lint|--drift` judges this checkout's glossary."""
    assert not (ROOT / "src" / "disambiguate" / "_terms.py").exists()

    result = subprocess.run(  # noqa: S603 - the command is this env's own script.
        [str(_source_command()), mode],
        capture_output=True,
        check=False,
        cwd=ROOT,
        text=True,
    )

    assert "Traceback" not in result.stderr, result.stderr
    assert result.returncode == 0, result.stdout + result.stderr
