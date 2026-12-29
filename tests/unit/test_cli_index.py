"""Tests for `--index`, the glossary's terms as a linked list."""

from __future__ import annotations

from pathlib import Path

import pytest

from disambiguate.cli import main


def _index_project(tmp_path: Path) -> Path:
    """
    A repo whose slug order differs from every other order of its terms.

    By path `banana` precedes `fruit/apple`, by dependency it precedes
    `apple`, and by canonical name "Decision log" comes last.
    """
    (tmp_path / ".git").mkdir()
    glossary = tmp_path / "docs" / "glossary"
    (glossary / "fruit").mkdir(parents=True)
    (glossary / "adr.md").write_text("## Decision log\n", encoding="utf-8")
    (glossary / "banana.md").write_text("## Banana\n", encoding="utf-8")
    (glossary / "fruit" / "apple.md").write_text(
        "## Apple\n\n[banana](../banana.md)\n", encoding="utf-8"
    )
    return tmp_path


def test_index_lists_every_term_linked_and_sorted_by_slug(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_index_project(tmp_path))
    assert main(["--index"]) == 0
    stdout, stderr = capsys.readouterr()
    assert stdout == (
        "- [Decision log](docs/glossary/adr.md)\n"
        "- [Apple](docs/glossary/fruit/apple.md)\n"
        "- [Banana](docs/glossary/banana.md)\n"
    )
    assert stderr == ""


def test_index_paths_are_relative_to_the_current_directory_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_index_project(tmp_path) / "docs")
    assert main(["--index"]) == 0
    assert capsys.readouterr().out.startswith("- [Decision log](glossary/adr.md)\n")


def test_index_reads_the_glossary_named_by_the_flag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "words").mkdir()
    (tmp_path / "words" / "x.md").write_text("## X\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["--index", "--glossary", "words"]) == 0
    assert capsys.readouterr().out == "- [X](words/x.md)\n"


def test_index_of_a_glossary_without_terms_is_empty(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "docs" / "glossary").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert main(["--index"]) == 0
    assert capsys.readouterr().out == ""


def test_readme_holding_the_index_reaches_every_term(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _index_project(tmp_path)
    monkeypatch.chdir(project)
    main(["--index"])
    index = capsys.readouterr().out
    (project / "README.md").write_text(f"# Terms\n\n{index}", encoding="utf-8")
    assert main(["--lint"]) == 0, capsys.readouterr().err


@pytest.mark.parametrize(
    ("cwd", "base", "first_path"),
    [
        (".", "docs", "glossary/adr.md"),
        (".", "notes/drafts", "../../docs/glossary/adr.md"),
        ("docs", ".", "glossary/adr.md"),
        ("docs", "..", "docs/glossary/adr.md"),
        ("docs", "../root-link", "docs/glossary/adr.md"),
    ],
)
def test_index_paths_are_relative_to_the_named_base(
    cwd: str,
    base: str,
    first_path: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _index_project(tmp_path)
    (project / "notes" / "drafts").mkdir(parents=True)
    (project / "root-link").symlink_to(project, target_is_directory=True)
    monkeypatch.chdir(project / cwd)
    assert main(["--index", base]) == 0
    assert capsys.readouterr().out.startswith(f"- [Decision log]({first_path})\n")


def test_index_names_every_file_without_a_canonical_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _index_project(tmp_path)
    glossary = project / "docs" / "glossary"
    (glossary / "nameless.md").write_text("No heading.\n", encoding="utf-8")
    (glossary / "fruit" / "unnamed.md").write_text(
        "# A first-level heading\n", encoding="utf-8"
    )
    monkeypatch.chdir(project)
    assert main(["--index"]) == 1
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert str(glossary / "nameless.md") in stderr
    assert str(glossary / "fruit" / "unnamed.md") in stderr


@pytest.mark.parametrize("base", ["nowhere", "docs/glossary/adr.md"])
def test_index_refuses_a_base_that_is_no_directory(
    base: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_index_project(tmp_path))
    assert main(["--index", base]) == 1
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert base in stderr


def test_index_refuses_an_empty_base(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(_index_project(tmp_path) / "docs")
    assert main(["--index", ""]) == 1
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert "Index base is empty" in stderr


@pytest.mark.parametrize(
    "argv", [["--index", "--roots", "README.md"], ["banana", "--index"]]
)
def test_index_refuses_an_argument_that_asks_for_part_of_the_glossary(
    argv: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    project = _index_project(tmp_path)
    (project / "README.md").write_text("# Terms\n", encoding="utf-8")
    monkeypatch.chdir(project)
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 2
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert "--index lists the whole glossary" in stderr


@pytest.mark.parametrize(
    ("directory", "name", "line"),
    [
        ("data types", "Array", "- [Array](docs/glossary/data%20types/array.md)\n"),
        ("types", "Array [T", "- [Array \\[T](docs/glossary/types/array.md)\n"),
        ("types", "T] array", "- [T\\] array](docs/glossary/types/array.md)\n"),
        ("types", "T\\] array", "- [T\\] array](docs/glossary/types/array.md)\n"),
        ("types", "T\\\\] array", "- [T\\\\\\] array](docs/glossary/types/array.md)\n"),
        ("types", "C:\\", "- [C:\\\\](docs/glossary/types/array.md)\n"),
        ("types", "C:\\\\", "- [C:\\\\](docs/glossary/types/array.md)\n"),
        (
            "types",
            "The `argv[0]` value",
            "- [The `argv[0]` value](docs/glossary/types/array.md)\n",
        ),
        ("types", "``a`]b``", "- [``a`]b``](docs/glossary/types/array.md)\n"),
        ("types", "`a` ] `b`", "- [`a` \\] `b`](docs/glossary/types/array.md)\n"),
        ("types", "``a] `", "- [``a\\] `](docs/glossary/types/array.md)\n"),
        ("types", "\\`a]`", "- [\\`a\\]`](docs/glossary/types/array.md)\n"),
    ],
)
def test_index_line_stays_one_link(
    directory: str,
    name: str,
    line: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    glossary = tmp_path / "docs" / "glossary" / directory
    glossary.mkdir(parents=True)
    (glossary / "array.md").write_text(f"## {name}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["--index"]) == 0
    assert capsys.readouterr().out == line
