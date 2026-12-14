"""
End-to-end tests for a source run: the command of `uv sync` in a checkout.

`uv sync` installs this repository editable, so the `disambiguate` command
imports the package from `src/`, where the build hook's generated files
never exist (#116).
"""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from disambiguate import bundled
from disambiguate.glossary import load_glossary

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def wheel_package(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build a wheel from this checkout and return its unpacked package."""
    out_dir = tmp_path_factory.mktemp("dist")
    subprocess.run(  # noqa: S603 - commands are controlled test data.
        ["uv", "build", "--wheel", "--out-dir", str(out_dir)],  # noqa: S607
        capture_output=True,
        check=True,
        cwd=ROOT,
        text=True,
    )
    (wheel,) = out_dir.glob("*.whl")
    site_packages = tmp_path_factory.mktemp("site-packages")
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(site_packages)
    return site_packages / "disambiguate"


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


@pytest.mark.xfail(strict=True, reason="red: #116")
def test_source_run_bundles_what_a_wheel_from_the_same_commit_bundles(
    wheel_package: Path,
) -> None:
    """A source run's term list and bundled glossary equal the wheel's."""
    wheel_terms: dict[str, object] = {}
    exec(  # noqa: S102 - the wheel's generated module is this build's output.
        (wheel_package / "_terms.py").read_text(encoding="utf-8"), wheel_terms
    )
    wheel_glossary = load_glossary(wheel_package / "_glossary")

    source_glossary = bundled.load_bundled_glossary()

    assert bundled.bundled_term_slugs() == wheel_terms["TERMS"]
    assert {slug: term.body for slug, term in source_glossary.terms.items()} == {
        slug: term.body for slug, term in wheel_glossary.terms.items()
    }
