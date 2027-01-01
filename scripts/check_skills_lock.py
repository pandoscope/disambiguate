#!/usr/bin/env python3
"""
Fail when a vendored skill differs from its lock entry (AET#328).

`skills-lock.json` records a hash of each skill's folder. A folder under
`.agents/skills/` with another hash, or none at all, is a skill the
repository runs in another version than its lock names. The skills
installer puts every folder back.

A repository where none of the locked skills has a folder passes: it has
a lock and installs no skill, as the source of the skills does. One that
lost all of its installed skills looks the same and passes too.

The lint workflow's drift job runs this from the repository's root, and
the template-update workflow puts its output into the pull request. It
needs neither the network nor Node, so a runner that cannot run the
installer still names the skills it left stale.
"""

from __future__ import annotations

import hashlib
import json
import os
import string
import sys
from pathlib import Path

LOCK = Path("skills-lock.json")
SKILLS = Path(".agents/skills")

# Printable ASCII but for the letters, in the order of JavaScript's
# localeCompare.
CHARACTERS = " _-,;:!?.'\"()[]{}@*/\\&#%`^+<=>|~$" + string.digits


def order(path: str) -> tuple[list[int], list[bool]]:
    """
    The sort key that puts paths in the order of JavaScript's localeCompare.

    Args:
        path: a path of printable ASCII characters.

    Returns:
        The characters' ranks without case, then their case: a lower-case
        letter precedes its capital only where the paths are else equal.

    Raises:
        ValueError: the path holds a character whose place is not known here.

    """
    ranks = CHARACTERS + string.ascii_lowercase
    try:
        return [ranks.index(char) for char in path.lower()], [
            char.isupper() for char in path
        ]
    except ValueError as error:
        msg = f"no known sort order for the file name {path!r}"
        raise ValueError(msg) from error


def folder_hash(folder: Path) -> str:
    """
    The hash that the `skills` CLI records for a skill's folder.

    Mirrors `computeSkillFolderHash` in the CLI's `dist/cli.mjs`, at the
    version the template pins, which is the authority: a sha256 over every
    regular file outside `.git` and `node_modules`, each file's path
    followed by its content.

    Args:
        folder: the skill's folder.

    Returns:
        The hash as hexadecimal digits.

    Raises:
        ValueError: a file name holds a character `order` does not know.

    """
    files = {}
    for parent, folders, names in os.walk(folder):
        folders[:] = [name for name in folders if name not in {".git", "node_modules"}]
        for path in (Path(parent, name) for name in names):
            if path.is_file() and not path.is_symlink():
                files[path.relative_to(folder).as_posix().replace("\\", "/")] = path
    digest = hashlib.sha256()
    for name in sorted(files, key=order):
        digest.update(name.encode())
        digest.update(files[name].read_bytes())
    return digest.hexdigest()


def main() -> int:
    """
    Compare every skill the lock names with its vendored folder.

    A folder the lock does not name is the repository's own and is not
    judged.

    Returns:
        0 when every skill matches, or when none has a folder. 1 when one
        does not match; stdout then has a line for each.

    Raises:
        SystemExit: the lock is missing or is not JSON, as after an update
            that left conflict markers in it.

    """
    try:
        entries = json.loads(LOCK.read_text(encoding="utf-8"))["skills"]
    except (OSError, json.JSONDecodeError) as error:
        sys.exit(f"check_skills_lock: cannot read {LOCK}: {error}")
    if not any((SKILLS / name).is_dir() for name in entries):
        return 0
    stale = False
    for name, entry in entries.items():
        folder = SKILLS / name
        if not folder.is_dir():
            print(f"{name}: {folder} is missing")
        elif folder_hash(folder) != entry["computedHash"]:
            print(f"{name}: {folder} differs from {LOCK}")
        else:
            continue
        stale = True
    return int(stale)


if __name__ == "__main__":
    sys.exit(main())
