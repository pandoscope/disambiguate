"""The ruff configuration, applied to the scripts the template stamps."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# One violation each of D213 and D413.
VIOLATIONS = '''\
def probe() -> int:
    """Return a number.

    Returns:
        A number.
    """
    return 1
'''


def test_the_scripts_outside_scripts_ci_pass_ruff_check() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-fix",
            # The prek config keeps scripts/ci from the ruff hook.
            "--extend-exclude=scripts/ci",
            "scripts",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.xfail(strict=True)
def test_the_stamped_glossary_check_gets_the_docstring_layout_rules() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--output-format=concise",
            "--stdin-filename=scripts/check_shared_glossary.py",
            "-",
        ],
        cwd=ROOT,
        input=VIOLATIONS,
        capture_output=True,
        text=True,
        check=False,
    )

    for code in ("D213", "D413"):
        assert f" {code} " in result.stdout, result.stdout + result.stderr
