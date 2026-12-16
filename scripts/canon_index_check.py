#!/usr/bin/env python3
"""Check that docs/CANON-INDEX.md matches the canon entry files.

Fails when the committed index does not match what the entries produce, when
an entry in a folder is missing from the index, and when the index lists an ID
that no longer exists. It never repairs the index.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import canon_index

DATE_LINE_RE = re.compile(r"^Generated:\s*(\d{4}-\d{2}-\d{2})\s*$", re.M)


def generated_date_in(text):
    match = DATE_LINE_RE.search(text)
    if not match:
        return None
    raw = match.group(1)
    try:
        return dt.date.fromisoformat(raw).isoformat()
    except ValueError:
        return None


def index_ids(text):
    ids = set()
    for line in text.splitlines():
        if "needs attention" in line.casefold():
            continue
        for match in canon_index.CANON_ID_RE.finditer(line):
            ids.add(match.group(0))
    return ids


def check_index(root):
    root = Path(root)
    index_path = root / canon_index.INDEX_REL
    if not index_path.is_file():
        return ["docs/CANON-INDEX.md: file is missing"]
    text = index_path.read_text(encoding="utf-8", errors="replace")
    errors = []
    date_text = generated_date_in(text)
    if date_text is None:
        errors.append(
            "docs/CANON-INDEX.md: generated date is missing or not a real date"
        )
    else:
        expected = canon_index.build_index_text(root, date_text)
        if text != expected:
            errors.append(
                "docs/CANON-INDEX.md: does not match the entries; "
                "regenerate it with scripts/canon_index.py"
            )
    entries = canon_index.collect_entries(root)
    for entry in entries:
        if entry["valid_id"]:
            pattern = (
                r"(?<![A-Za-z0-9_-])"
                + re.escape(entry["id"])
                + r"(?![A-Za-z0-9_-])"
            )
            present = bool(re.search(pattern, text))
        else:
            present = entry["rel"] in text
        if not present:
            errors.append(
                f"{entry['rel']}: entry is missing from docs/CANON-INDEX.md"
            )
    file_ids = {entry["id"] for entry in entries if entry["id"]}
    for extra in sorted(index_ids(text) - file_ids):
        errors.append(
            f"docs/CANON-INDEX.md: lists ID '{extra}' that no longer exists"
        )
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="repository root")
    args = parser.parse_args(argv)
    errors = check_index(args.root)
    if errors:
        print(f"{len(errors)} problem(s):")
        for error in errors:
            print(" -", error)
        return 1
    print("OK: canon index passed all checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
