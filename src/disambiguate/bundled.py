"""
Load Disambiguate's generated bundled package data.

The build hook stages `disambiguate/_glossary/` and `disambiguate/_terms.py`
into built artifacts. A built artifact assumes those generated files exist.
A source run (`uv sync` in a checkout, then `uv run disambiguate`) imports
the package from `src/`, where they never exist; it reads the checkout's
`docs/glossary/` instead, the directory the build hook stages from.
"""

from __future__ import annotations

import importlib
from importlib import resources
from pathlib import Path

from .glossary import Glossary, load_glossary

# DECISION:ARCH — A source run reads `docs/glossary/` rather than an editable
# install carrying the generated files (#116): hatchling's editable install
# stages them in `site-packages/disambiguate/`, which the `src/` package on
# the path shadows, and a staged copy goes stale on every glossary edit.
_PACKAGE_DIR = Path(__file__).resolve().parent


def _source_checkout_root() -> Path | None:
    """
    Return the checkout root when the package runs from a source tree.

    A source tree is `<root>/src/disambiguate/` beside the build hook
    `<root>/hatch_build.py`, with no `disambiguate-*.dist-info/` in `src/`.
    A wheel always installs or unpacks its `.dist-info/` beside the package,
    so it never matches, wherever it sits, and never reads the file system
    around it.

    Returns
    -------
    The checkout root for a source run; None for an installed artifact.

    """
    src_dir = _PACKAGE_DIR.parent
    if src_dir.name != "src":
        return None
    if any(src_dir.glob("disambiguate-*.dist-info")):
        return None
    root = src_dir.parent
    if not (root / "hatch_build.py").is_file():
        return None
    return root


def _source_term_slugs(root: Path) -> tuple[str, ...]:
    """
    Return the slugs the build hook would stage from a checkout.

    Mirrored pair: `hatch_build.py` writes the same list into `_terms.py`
    and is the authoritative side; change both together.

    root: checkout root holding `docs/glossary/`.

    Returns
    -------
    Alphabetically ordered stems of the top-level `*.md` files.

    Raises
    ------
    FileNotFoundError: the checkout has no `docs/glossary/` directory.

    """
    glossary_dir = root / "docs" / "glossary"
    if not glossary_dir.is_dir():
        raise FileNotFoundError(
            f"Source run without its bundled glossary source: {glossary_dir}"
        )
    return tuple(sorted(md.stem for md in glossary_dir.glob("*.md")))


def bundled_term_slugs() -> tuple[str, ...]:
    """
    Return bundled glossary slugs for the help epilog.

    Returns
    -------
    Alphabetically ordered slugs from generated `disambiguate/_terms.py`;
    in a source run without it, the slugs of the checkout's `docs/glossary/`.

    Raises
    ------
    ModuleNotFoundError: generated `_terms.py` is missing outside a source run.
    FileNotFoundError: a source run's checkout has no `docs/glossary/`.

    """
    # DECISION:FALLBACK — Missing: the generated `_terms.py`, which only a
    # build writes. In its place, in a source run only, the slugs of the
    # checkout's `docs/glossary/`, the very list the build hook would write.
    # The session is not told: the list equals a wheel's, so nothing
    # degrades. Covered by tests/e2e/test_source_run.py.
    try:
        terms_module = importlib.import_module("disambiguate._terms")
    except ModuleNotFoundError as error:
        root = _source_checkout_root()
        if error.name != "disambiguate._terms" or root is None:
            raise
        return _source_term_slugs(root)
    terms: tuple[str, ...] = terms_module.TERMS
    return terms


def load_bundled_glossary() -> Glossary:
    """
    Load Disambiguate's own bundled glossary.

    Returns
    -------
    Glossary loaded from generated `disambiguate/_glossary/` package data;
    in a source run without it, from the checkout's `docs/glossary/`.

    Raises
    ------
    FileNotFoundError: generated package data is missing outside a source run,
        or cannot be read.
    DuplicateSlugError: generated glossary contains duplicate slugs.

    """
    glossary_resource = resources.files("disambiguate") / "_glossary"
    if not glossary_resource.is_dir():
        # DECISION:FALLBACK — Missing: the generated `_glossary/`, which only
        # a build writes. In its place, in a source run only, the checkout's
        # `docs/glossary/`, the directory the build hook copies. The session
        # is not told: the glossary equals a wheel's, so nothing degrades.
        # Covered by tests/e2e/test_source_run.py.
        root = _source_checkout_root()
        if root is not None:
            return load_glossary(root / "docs" / "glossary")
        raise FileNotFoundError(
            f"Bundled glossary directory not found: {glossary_resource}"
        )

    # resources.files returns a Traversable; as_file materializes a real path
    # for zipped distributions while staying cheap for unpacked installs.
    with resources.as_file(glossary_resource) as glossary_dir:
        return load_glossary(Path(glossary_dir))
