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

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import safe_files
from safe_files import CheckError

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
        try:
            subprocess.check_output(
                ["git", "rev-parse", "--is-inside-work-tree"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (subprocess.CalledProcessError, OSError) as exc:
            raise CheckError("git: not a git repository") from exc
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


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    safe_files.reject_unexpected_args(args, "Usage: pairing_check.py")
    root = Path(".")
    try:
        root_abs = safe_files.resolved_root(root)
        safe_files.read_text_file(
            root_abs, root_abs / "CANON-CHANGELOG.md", "CANON-CHANGELOG.md"
        )
        changed = changed_files()
    except CheckError as exc:
        safe_files.plain_error(str(exc))
        return 1

    entries = [path for path in changed if is_entry_file(path)]
    if entries and "CANON-CHANGELOG.md" not in changed:
        print(f"{len(entries)} problem(s):")
        for entry in entries:
            print(
                " -",
                f"{entry}: changed without a CANON-CHANGELOG.md change",
            )
        return 1
    print("OK: canon entry changes are paired with CANON-CHANGELOG.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
