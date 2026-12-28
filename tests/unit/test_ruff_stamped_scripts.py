"""The ruff configuration, applied to the scripts the template stamps."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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
