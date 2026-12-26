"""
Suppression surfaces for drift-checks.

Three ways to silence a drift finding, coarsest first:

- config-level ignore: a rule-code disabled repo-wide (optionally per
  path) under `[tool.disambiguate]`.
- file-level opt-out: an ignore-hint disabling a rule-code for the whole
  document, e.g. `<!-- d10e: ignore-file[unlinked-term] -->`.
- inline ignore-hint: an HTML comment on the finding's line or the line
  directly above, e.g. `<!-- d10e: ignore[unlinked-term] widget -->`.

Hints live inside HTML comments so they are invisible in rendered
markdown. The hint keyword is `d10e` (numeronym of `disambiguate`);
`disambiguate` is accepted as a long-form alias.

DECISION:IFACE — config schema is `drift-ignore` (list of rule-codes) and
`drift-ignore-paths` (glob -> rule-codes) under `[tool.disambiguate]`;
inline hints cover their own line and the one below; the stale finding's
rule-code is `stale-suppression`. None of these names were pinned by the
ticket.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from .finding import DriftFinding
from .parser import _FENCED_CODE_RE, _INLINE_CODE_RE

# One regex per hint form. The keyword is `d10e` or `disambiguate`; the
# rule-code is bracketed; an inline hint may carry a target term after the
# brackets.
_INLINE_HINT_RE = re.compile(
    r"<!--\s*(?:d10e|disambiguate):\s*ignore\[(?P<rule>[a-z0-9-]+)\]"
    r"(?:\s+(?P<target>[^>\s]+))?\s*-->"
)

_FILE_HINT_RE = re.compile(
    r"<!--\s*(?:d10e|disambiguate):\s*ignore-file\[(?P<rule>[a-z0-9-]+)\]\s*-->"
)


@dataclass(frozen=True)
class InlineHint:
    """
    One inline ignore-hint parsed from a document.

    line: 1-based line the hint sits on. The hint suppresses findings on
        this line and the line directly below (hint-above placement).
    rule_code: the rule-code the hint silences.
    target: term slug the hint is scoped to, or None for any term.
    """

    line: int
    rule_code: str
    target: str | None


def parse_inline_hints(text: str) -> list[InlineHint]:
    """
    Parse every inline ignore-hint in `text`, in document order.

    text: full markdown source of a document.

    Returns
    -------
    A list of InlineHint objects; empty list when the document carries no
    hints.

    """
    code_spans = _code_spans(text)
    hints: list[InlineHint] = []
    for match in _INLINE_HINT_RE.finditer(text):
        if _in_spans(match.start(), match.end(), code_spans):
            continue
        line = 1 + text.count("\n", 0, match.start())
        hints.append(
            InlineHint(
                line=line,
                rule_code=match.group("rule"),
                target=match.group("target"),
            )
        )
    return hints


def _code_spans(text: str) -> list[tuple[int, int]]:
    """Return spans of fenced code blocks and inline code spans in `text`."""
    spans: list[tuple[int, int]] = []
    for pattern in (_FENCED_CODE_RE, _INLINE_CODE_RE):
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end()))
    return spans


def _in_spans(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    """Return True when [start, end) intersects any span."""
    return any(start < span_end and end > span_start for span_start, span_end in spans)


@dataclass(frozen=True)
class DriftConfig:
    """
    Config-level suppression settings from `[tool.disambiguate]`.

    ignore: rule-codes disabled repo-wide.
    ignore_paths: path glob (relative to `root`) -> rule-codes disabled
        under that glob.
    root: directory the globs are relative to (the pyproject.toml's
        directory); None when the config was built without one.
    """

    ignore: list[str] = field(default_factory=list)
    ignore_paths: dict[str, list[str]] = field(default_factory=dict)
    root: Path | None = None

    def covers(self, rule_code: str, path: Path) -> bool:
        """Return True when this config silences `rule_code` for `path`."""
        if rule_code in self.ignore:
            return True
        for pattern, rules in self.ignore_paths.items():
            if rule_code not in rules:
                continue
            if glob_covers(pattern, path, self.root):
                return True
        return False


def glob_covers(pattern: str, path: Path, root: Path | None) -> bool:
    """Match `path` against a config glob relative to `root` (or absolute)."""
    if root is not None:
        try:
            relative = path.resolve().relative_to(root.resolve())
        except ValueError:
            return False
        return fnmatch(relative.as_posix(), pattern)
    return fnmatch(path.as_posix(), pattern)


def load_drift_config(start: Path) -> DriftConfig | None:
    """
    Load `[tool.disambiguate]` from the nearest pyproject.toml.

    start: directory to walk up from.

    Returns
    -------
    A DriftConfig when a pyproject.toml with a `[tool.disambiguate]`
    section is found; None when no pyproject.toml exists on the walk-up
    path or the section is absent.

    """
    for directory in [start.resolve(), *start.resolve().parents]:
        pyproject = directory / "pyproject.toml"
        if not pyproject.is_file():
            continue
        with pyproject.open("rb") as handle:
            data = tomllib.load(handle)
        section = data.get("tool", {}).get("disambiguate")
        if section is None:
            return None
        return DriftConfig(
            ignore=list(section.get("drift-ignore", [])),
            ignore_paths={
                pattern: list(rules)
                for pattern, rules in section.get("drift-ignore-paths", {}).items()
            },
            root=directory,
        )
    return None


@dataclass(frozen=True)
class FileHint:
    """
    One file-level opt-out parsed from a document.

    line: 1-based line the hint sits on (used only for reporting).
    rule_code: the rule-code disabled for the whole document.
    """

    line: int
    rule_code: str


def parse_file_hints(text: str) -> list[FileHint]:
    """
    Parse every file-level ignore-file hint in `text`, in document order.

    text: full markdown source of a document.

    Returns
    -------
    A list of FileHint objects; empty list when the document carries no
    file-level opt-outs.

    """
    code_spans = _code_spans(text)
    hints: list[FileHint] = []
    for match in _FILE_HINT_RE.finditer(text):
        if _in_spans(match.start(), match.end(), code_spans):
            continue
        line = 1 + text.count("\n", 0, match.start())
        hints.append(FileHint(line=line, rule_code=match.group("rule")))
    return hints


def inline_hint_covers(hint: InlineHint, rule_code: str, line: int, term: str) -> bool:
    """
    Return True when `hint` suppresses a finding of `rule_code` at `line`.

    A hint covers its own line and the line directly below it. A hint with
    a target only covers findings about that term.
    """
    if hint.rule_code != rule_code:
        return False
    if line not in (hint.line, hint.line + 1):
        return False
    return hint.target is None or hint.target == term


def apply_suppressions(
    findings: list[DriftFinding],
    corpus: dict[Path, str],
    config: DriftConfig | None = None,
) -> list[DriftFinding]:
    """
    Drop findings covered by a suppression; report stale suppressions.

    Precedence is config, then file, then inline — coarsest wins. A
    suppression that covers no raw finding is itself reported as a fatal
    `stale-suppression` finding, unless a coarser suppression of the same
    rule-code shadows it (an inline hint under a file-level opt-out, or
    either under a config ignore, must not be reported stale).
    """
    inline_by_path = {path: parse_inline_hints(text) for path, text in corpus.items()}
    file_hints_by_path = {path: parse_file_hints(text) for path, text in corpus.items()}
    kept: list[DriftFinding] = []
    for finding in findings:
        file_rules = {hint.rule_code for hint in file_hints_by_path[finding.path]}
        if config is not None and config.covers(finding.rule_code, finding.path):
            continue
        if finding.rule_code in file_rules:
            continue
        hints = inline_by_path[finding.path]
        if any(
            inline_hint_covers(hint, finding.rule_code, finding.line, finding.term)
            for hint in hints
        ):
            continue
        kept.append(finding)

    kept.extend(
        _stale_suppression_findings(
            findings, inline_by_path, file_hints_by_path, config
        )
    )
    return kept


def _stale_suppression_findings(
    raw_findings: list[DriftFinding],
    inline_by_path: dict[Path, list[InlineHint]],
    file_hints_by_path: dict[Path, list[FileHint]],
    config: DriftConfig | None,
) -> list[DriftFinding]:
    """
    Report each suppression that matches no raw finding and is unshadowed.

    Matching is computed against the raw (pre-suppression) findings so a
    hint is "used" even when a coarser surface also covers its finding.
    """
    stale: list[DriftFinding] = []

    def config_covers(rule_code: str, path: Path) -> bool:
        return config is not None and config.covers(rule_code, path)

    for path in sorted(file_hints_by_path):
        raw_here = [f for f in raw_findings if f.path == path]
        file_rules = {hint.rule_code for hint in file_hints_by_path[path]}

        for hint in file_hints_by_path[path]:
            matches = any(f.rule_code == hint.rule_code for f in raw_here)
            shadowed = config_covers(hint.rule_code, path)
            if not matches and not shadowed:
                stale.append(
                    DriftFinding(
                        rule_code="stale-suppression",
                        path=path,
                        line=hint.line,
                        term="",
                        message=(
                            f"ignore-file[{hint.rule_code}] opt-out matches "
                            f"no finding in this document; remove it"
                        ),
                    )
                )

        for inline in inline_by_path[path]:
            matches = any(
                inline_hint_covers(inline, f.rule_code, f.line, f.term)
                for f in raw_here
            )
            shadowed = inline.rule_code in file_rules or config_covers(
                inline.rule_code, path
            )
            if not matches and not shadowed:
                stale.append(
                    DriftFinding(
                        rule_code="stale-suppression",
                        path=path,
                        line=inline.line,
                        term=inline.target or "",
                        message=(
                            f"ignore[{inline.rule_code}] hint matches no "
                            f"finding on its line or the line below; "
                            f"remove it"
                        ),
                    )
                )

    if config is not None:
        config_path = (
            config.root / "pyproject.toml" if config.root else Path("pyproject.toml")
        )
        for rule_code in config.ignore:
            if not any(f.rule_code == rule_code for f in raw_findings):
                stale.append(
                    DriftFinding(
                        rule_code="stale-suppression",
                        path=config_path,
                        line=1,
                        term="",
                        message=(
                            f"config drift-ignore entry {rule_code!r} "
                            f"matches no finding in the corpus; remove it"
                        ),
                    )
                )
        for pattern, rules in config.ignore_paths.items():
            for rule_code in rules:
                if not any(
                    f.rule_code == rule_code
                    and glob_covers(pattern, f.path, config.root)
                    for f in raw_findings
                ):
                    stale.append(
                        DriftFinding(
                            rule_code="stale-suppression",
                            path=config_path,
                            line=1,
                            term="",
                            message=(
                                f"config drift-ignore-paths entry "
                                f"{pattern!r}: {rule_code!r} matches no "
                                f"finding in the corpus; remove it"
                            ),
                        )
                    )
    return stale
