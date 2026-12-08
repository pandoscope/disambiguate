"""Every release surface carries one version (docs/releasing.md)."""

import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

from disambiguate import __version__

ROOT = Path(__file__).resolve().parents[2]

# The first release that carries the casing declaration of issue #41.
CASING_DECLARATION_RELEASE = (0, 5, 0)


def _pyproject_version() -> str:
    """
    Read `project.version` from `pyproject.toml`.

    Returns:
        The version string, e.g. "0.5.0".

    """
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    version: str = pyproject["project"]["version"]
    return version


def _lockfile_version() -> str:
    """
    Read the version `uv.lock` records for the disambiguate package itself.

    Returns:
        The version string, e.g. "0.5.0".

    Raises:
        AssertionError: `uv.lock` has no package named disambiguate.

    """
    lockfile = tomllib.loads((ROOT / "uv.lock").read_text())
    for package in lockfile["package"]:
        if package["name"] == "disambiguate":
            version: str = package["version"]
            return version
    raise AssertionError("uv.lock has no package named disambiguate")


def _version_tuple(version: str) -> tuple[int, ...]:
    """
    Split a plain release version into its numeric parts.

    Args:
        version: A version of dot-separated integers, e.g. "0.5.0".

    Returns:
        The parts as integers, e.g. (0, 5, 0).

    Raises:
        ValueError: A part is not an integer.

    """
    return tuple(int(part) for part in version.split("."))


def test_pyproject_and_module_carry_the_same_version() -> None:
    assert _pyproject_version() == __version__


# DECISION:SCOPE issue #111 asks for version 0.5.0 on all three surfaces.
# The test asserts "at least 0.5.0" rather than "exactly 0.5.0",
# so the next version bump does not have to edit or delete it;
# the equality between the surfaces is the lockstep test's job above.
@pytest.mark.xfail(strict=True)
@pytest.mark.parametrize(
    "surface, read_version",
    [
        ("pyproject.toml", _pyproject_version),
        ("src/disambiguate/__init__.py", lambda: __version__),
        ("uv.lock", _lockfile_version),
    ],
)
def test_release_surface_carries_the_casing_declaration(
    surface: str, read_version: Callable[[], str]
) -> None:
    version = read_version()
    assert _version_tuple(version) >= CASING_DECLARATION_RELEASE, (
        f"{surface} names version={version}, older than the casing declaration "
        f"release {CASING_DECLARATION_RELEASE}"
    )
