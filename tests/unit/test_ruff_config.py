"""The ruff configuration in `pyproject.toml`, which lints this repository."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

# One violation each of B904, D103, S603 and S607.
VIOLATIONS = """\
import subprocess


def probe():
    try:
        subprocess.run(["git", input()])
    except ValueError:
        raise RuntimeError("probe")
"""


@pytest.mark.xfail(strict=True)
def test_a_file_under_tools_gets_the_lint_rules() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--output-format=concise",
            "--stdin-filename=tools/probe.py",
            "-",
        ],
        cwd=ROOT,
        input=VIOLATIONS,
        capture_output=True,
        text=True,
        check=False,
    )

    for code in ("B904", "D103", "S603", "S607"):
        assert f" {code} " in result.stdout, result.stdout + result.stderr


@pytest.mark.xfail(strict=True)
def test_pyproject_has_no_comment_about_the_vendored_tools() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "agentic-engineering-template#55" not in text
