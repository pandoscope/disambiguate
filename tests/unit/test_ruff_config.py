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


def ruff_check(*arguments: str) -> subprocess.CompletedProcess[str]:
    """
    Run the locked `ruff check` from the repository root.

    Args:
        arguments: Options and paths to put after `check`.

    Returns:
        The finished run, whatever its exit code.

    """
    return subprocess.run(  # noqa: S603 - the test's own interpreter
        [sys.executable, "-m", "ruff", "check", "--no-fix", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.xfail(strict=True)
def test_ruff_check_passes_on_the_whole_tree() -> None:
    result = ruff_check(".")

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.xfail(strict=True)
def test_ruff_check_skips_the_python_files_in_scripts_ci_alone() -> None:
    listing = subprocess.run(
        ["git", "ls-files", "*.py"],  # noqa: S607 - git comes from PATH
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = {ROOT / line for line in listing.stdout.splitlines()}
    stamped = {path for path in tracked if path.is_relative_to(ROOT / "scripts/ci")}

    result = ruff_check("--show-files", ".")

    assert result.returncode == 0, result.stdout + result.stderr
    checked = {Path(line) for line in result.stdout.splitlines()}
    assert stamped
    assert tracked - checked == stamped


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


def test_pyproject_has_no_comment_about_the_vendored_tools() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "agentic-engineering-template#55" not in text
