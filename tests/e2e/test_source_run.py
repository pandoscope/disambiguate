"""
End-to-end tests for a source run: the command of `uv sync` in a checkout.

`uv sync` installs this repository editable, so the `disambiguate` command
imports the package from `src/`, where the build hook's generated files
never exist (#116).
"""

from __future__ import annotations

import os
import shutil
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


def _run_package(
    package_parent: Path, args: list[str]
) -> subprocess.CompletedProcess[str]:
    """
    Run `python -m disambiguate` on the package under `package_parent` only.

    `-S` keeps this environment's site-packages, and with them the editable
    install of `src/`, off the path. The run's working directory is this
    checkout, so a `docs/glossary/` sits right beside it.

    package_parent: directory holding the `disambiguate/` package to run.
    args: arguments after `-m disambiguate`.

    Returns
    -------
    The completed process, its output captured as text.

    """
    env = {**os.environ, "PYTHONPATH": str(package_parent)}
    return subprocess.run(  # noqa: S603 - commands are controlled test data.
        [sys.executable, "-S", "-m", "disambiguate", *args],
        capture_output=True,
        check=False,
        cwd=ROOT,
        env=env,
        text=True,
    )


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


def test_wheel_without_generated_terms_fails_loudly(
    wheel_package: Path, tmp_path: Path
) -> None:
    """A wheel lacking `_terms.py` fails, never reading the checkout around it."""
    site_packages = tmp_path / "site-packages"
    shutil.copytree(wheel_package, site_packages / "disambiguate")
    (site_packages / "disambiguate" / "_terms.py").unlink()

    result = _run_package(site_packages, ["--help"])

    assert result.returncode == 1, result.stdout
    assert "No module named 'disambiguate._terms'" in result.stderr


def test_wheel_without_generated_glossary_fails_loudly(
    wheel_package: Path, tmp_path: Path
) -> None:
    """A wheel lacking `_glossary/` fails, never reading the checkout around it."""
    site_packages = tmp_path / "site-packages"
    shutil.copytree(wheel_package, site_packages / "disambiguate")
    shutil.rmtree(site_packages / "disambiguate" / "_glossary")

    result = _run_package(site_packages, ["--explain", "term"])

    assert result.returncode == 1, result.stdout
    assert "Bundled glossary directory not found" in result.stderr


def test_src_tree_without_the_build_hook_is_no_source_run(tmp_path: Path) -> None:
    """A `src/disambiguate/` with no `hatch_build.py` beside it fails as a wheel."""
    (tmp_path / "docs" / "glossary").mkdir(parents=True)
    (tmp_path / "docs" / "glossary" / "term.md").write_text("## Term\n")
    shutil.copytree(ROOT / "src" / "disambiguate", tmp_path / "src" / "disambiguate")

    result = _run_package(tmp_path / "src", ["--help"])

    assert result.returncode == 1, result.stdout
    assert "No module named 'disambiguate._terms'" in result.stderr


def test_source_run_without_docs_glossary_fails_loudly(tmp_path: Path) -> None:
    """A source tree with no `docs/glossary/` names the missing directory."""
    (tmp_path / "hatch_build.py").write_text("")
    shutil.copytree(ROOT / "src" / "disambiguate", tmp_path / "src" / "disambiguate")

    result = _run_package(tmp_path / "src", ["--help"])

    assert result.returncode == 1, result.stdout
    assert f"{tmp_path / 'docs' / 'glossary'}" in result.stderr


@pytest.mark.parametrize(
    ("generated", "args", "error"),
    [
        ("_terms.py", ["--help"], "No module named 'disambiguate._terms'"),
        ("_glossary", ["--explain", "term"], "Bundled glossary directory not found"),
    ],
)
def test_wheel_unpacked_into_a_checkout_src_fails_loudly(
    wheel_package: Path, tmp_path: Path, generated: str, args: list[str], error: str
) -> None:
    """A wheel unpacked into a checkout's `src/` never reads its `docs/glossary/`."""
    (tmp_path / "hatch_build.py").write_text("")
    (tmp_path / "docs" / "glossary").mkdir(parents=True)
    (tmp_path / "docs" / "glossary" / "term.md").write_text("## Term\n")
    shutil.copytree(wheel_package.parent, tmp_path / "src")
    missing = tmp_path / "src" / "disambiguate" / generated
    if missing.is_dir():
        shutil.rmtree(missing)
    else:
        missing.unlink()

    result = _run_package(tmp_path / "src", args)

    assert result.returncode == 1, result.stdout
    assert error in result.stderr
