"""The finding that every drift-check reports."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DriftFinding:
    """
    A single drift violation.

    rule_code: stable identifier of the drift-check, e.g. "unlinked-term".
    path: document the drift occurs in.
    line: 1-based line of the offending term-mention.
    term: slug of the glossary term the finding is about.
    message: human-readable description, used directly in error output.
    """

    rule_code: str
    path: Path
    line: int
    term: str
    message: str
