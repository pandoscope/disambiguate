"""Every release surface carries one version (docs/releasing.md)."""

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

MODULE = Path("src/disambiguate/__init__.py")


def _pyproject_version(root: Path) -> str:
    """
    Read `project.version` from `pyproject.toml`.

    Args:
        root: The repository root that holds `pyproject.toml`.

    Returns:
        The version string, e.g. "0.5.0".

    """
    pyproject = tomllib.loads((root / "pyproject.toml").read_text())
    version: str = pyproject["project"]["version"]
    return version


def _module_version(root: Path) -> str:
    """
    Read `__version__` from the module, as the release workflow's gate does.

    Args:
        root: The repository root that holds the module.

    Returns:
        The version string, e.g. "0.5.0".

    Raises:
        AssertionError: The module assigns no `__version__`.

    """
    module = root / MODULE
    match = re.search(r'__version__ = "(.+)"', module.read_text())
    if match is None:
        raise AssertionError(f"{module} assigns no __version__")
    return match.group(1)


def _lockfile_version(root: Path) -> str:
    """
    Read the version `uv.lock` records for the disambiguate package itself.

    Args:
        root: The repository root that holds `uv.lock`.

    Returns:
        The version string, e.g. "0.5.0".

    Raises:
        AssertionError: `uv.lock` has no package named disambiguate.

    """
    lockfile = tomllib.loads((root / "uv.lock").read_text())
    for package in lockfile["package"]:
        if package["name"] == "disambiguate":
            version: str = package["version"]
            return version
    raise AssertionError(f"{root / 'uv.lock'} has no package named disambiguate")


def _assert_one_version(root: Path) -> None:
    """
    Assert that every release surface under `root` names the same version.

    Args:
        root: The repository root that holds the release surfaces.

    Raises:
        AssertionError: Two surfaces name different versions;
            the message lists the version of each surface.

    """
    versions = {
        "pyproject.toml": _pyproject_version(root),
        str(MODULE): _module_version(root),
        "uv.lock": _lockfile_version(root),
    }
    assert len(set(versions.values())) == 1, (
        f"release surfaces under {root} name different versions: {versions}"
    )


def _write_release_surfaces(
    root: Path, pyproject: str, module: str, lockfile: str
) -> None:
    """
    Write the three release surfaces of a repository under `root`.

    Args:
        root: The directory to write into.
        pyproject: The version `pyproject.toml` names.
        module: The version the module names.
        lockfile: The version `uv.lock` records for disambiguate.

    """
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "disambiguate"\nversion = "{pyproject}"\n'
    )
    (root / MODULE).parent.mkdir(parents=True)
    (root / MODULE).write_text(f'__version__ = "{module}"\n')
    (root / "uv.lock").write_text(
        f'[[package]]\nname = "disambiguate"\nversion = "{lockfile}"\n'
    )


def test_release_surfaces_carry_one_version() -> None:
    _assert_one_version(ROOT)


def test_one_version_check_passes_surfaces_in_lockstep(tmp_path: Path) -> None:
    _write_release_surfaces(
        tmp_path, pyproject="0.6.0", module="0.6.0", lockfile="0.6.0"
    )
    _assert_one_version(tmp_path)


@pytest.mark.parametrize(
    "pyproject, module, lockfile",
    [
        pytest.param("0.6.0", "0.6.0", "0.5.0", id="bump without uv lock"),
        pytest.param("0.6.0", "0.5.0", "0.6.0", id="module left behind"),
        pytest.param("0.5.0", "0.6.0", "0.6.0", id="pyproject left behind"),
    ],
)
def test_one_version_check_rejects_a_lagging_surface(
    tmp_path: Path, pyproject: str, module: str, lockfile: str
) -> None:
    _write_release_surfaces(
        tmp_path, pyproject=pyproject, module=module, lockfile=lockfile
    )
    with pytest.raises(AssertionError, match="name different versions"):
        _assert_one_version(tmp_path)


def test_module_without_version_fails(tmp_path: Path) -> None:
    _write_release_surfaces(
        tmp_path, pyproject="0.6.0", module="0.6.0", lockfile="0.6.0"
    )
    (tmp_path / MODULE).write_text('"""No version here."""\n')
    with pytest.raises(AssertionError, match="assigns no __version__"):
        _assert_one_version(tmp_path)


def test_lockfile_without_disambiguate_fails(tmp_path: Path) -> None:
    _write_release_surfaces(
        tmp_path, pyproject="0.6.0", module="0.6.0", lockfile="0.6.0"
    )
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "other"\nversion = "1.0.0"\n'
    )
    with pytest.raises(AssertionError, match="has no package named disambiguate"):
        _assert_one_version(tmp_path)
