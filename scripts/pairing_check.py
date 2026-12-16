#!/usr/bin/env python3
"""Require a CANON-CHANGELOG.md change when an entry file changes.

An entry file is a .md file under characters/, factions/, places/ or timeline/,
excluding template files and README files. Works for a pull request and for a direct push through
BASE_SHA, with a fallback to the previous commit.
"""
import os
import subprocess
import sys
from pathlib import Path

ZERO_SHA = "0" * 40


def changed_files():
    base = os.environ.get("BASE_SHA", "").strip()
    if base and base != ZERO_SHA:
        try:
            out = subprocess.check_output(
                ["git", "diff", "--name-only", f"{base}...HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return [line for line in out.splitlines() if line]
        except (subprocess.CalledProcessError, OSError):
            pass
    try:
        out = subprocess.check_output(
            ["git", "show", "--name-only", "--pretty=format:", "HEAD~1..HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return [line for line in out.splitlines() if line]
    except (subprocess.CalledProcessError, OSError):
        return []


def is_entry_file(path):
    parts = Path(path).parts
    if len(parts) < 2 or parts[0] not in (
        "characters",
        "factions",
        "places",
        "timeline",
    ):
        return False
    if not path.endswith(".md"):
        return False
    name = Path(path).name
    return not name.startswith("_") and name.casefold() != "readme.md"


def main():
    if not Path("CANON-CHANGELOG.md").is_file():
        print("Error: CANON-CHANGELOG.md is missing")
        sys.exit(1)

    changed = changed_files()
    entries = [path for path in changed if is_entry_file(path)]
    if entries and "CANON-CHANGELOG.md" not in changed:
        print(f"{len(entries)} problem(s):")
        for entry in entries:
            print(
                " -",
                f"{entry}: changed without a CANON-CHANGELOG.md change",
            )
        sys.exit(1)
    print("OK: canon entry changes are paired with CANON-CHANGELOG.md")


if __name__ == "__main__":
    main()
