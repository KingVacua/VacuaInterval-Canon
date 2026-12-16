#!/usr/bin/env python3
"""Write docs/CANON-INDEX.md from canon entry files and the changelog.

Reads every entry file under characters/, factions/, places/ and timeline/ and
reads CANON-CHANGELOG.md. It writes one plain index page with a heading and
count for each type, one line per entry with its Canon ID, name, status and the
first line of its summary, and the totals and generated date at the top.

It reads only what is in the files. A missing summary prints 'no summary' and
is counted at the bottom as a line to fill. A missing or malformed Canon ID is
listed at the bottom as needs attention with the file name and the reason, and
is never repaired.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

INDEX_REL = Path("docs/CANON-INDEX.md")
CHANGELOG_NAME = "CANON-CHANGELOG.md"
SUMMARY_LIMIT = 90
MISSING_SUMMARY = "no summary"
TYPE_SPECS = (
    ("Characters", "characters", "CHR"),
    ("Factions", "factions", "FCT"),
    ("Places", "places", "PLC"),
    ("Timeline events", "timeline", "EVT"),
)
FIELD_RE = re.compile(
    r"^\s*(?:[-*]\s*)?([A-Za-z][A-Za-z0-9 /(),.\-]*?):\s*(.*?)\s*$"
)
H1_RE = re.compile(r"^#\s+(.+?)\s*$")
SUMMARY_HEADING_RE = re.compile(r"^##\s+Summary\s*$", re.I)
CANON_ID_RE = re.compile(r"\b(?:CHR|FCT|PLC|EVT)-\d{3}\b")


def parse_fields(text):
    fields = {}
    for line in text.splitlines():
        match = FIELD_RE.match(line)
        if match:
            fields[match.group(1).strip().casefold()] = match.group(2).strip()
    return fields


def field_value(fields, label):
    return fields.get(label.casefold(), "")


def title_of(text):
    for line in text.splitlines():
        match = H1_RE.match(line)
        if match:
            return match.group(1).strip()
    return ""


def entry_files(root, folder):
    base = root / folder
    if not base.is_dir():
        return []
    found = []
    for path in sorted(base.rglob("*.md")):
        if not path.is_file():
            continue
        if path.name.startswith("_") or path.name.casefold() == "readme.md":
            continue
        found.append(path)
    return found


def read_changelog(root):
    path = root / CHANGELOG_NAME
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def first_line(value):
    for line in (value or "").splitlines():
        text = line.strip()
        if text:
            return text
    return ""


def summary_of(text, fields):
    value = first_line(field_value(fields, "Summary"))
    if value:
        return value
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not SUMMARY_HEADING_RE.match(line):
            continue
        for raw in lines[index + 1 :]:
            stripped = raw.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                break
            if stripped.startswith("- "):
                stripped = stripped[2:].strip()
            if stripped:
                return stripped
    return ""


def is_valid_id(canon_id, prefix):
    if not re.fullmatch(rf"{prefix}-\d{{3}}", canon_id or ""):
        return False
    return canon_id != f"{prefix}-000"


def cap_summary(summary):
    if len(summary) > SUMMARY_LIMIT:
        return summary[:SUMMARY_LIMIT] + "..."
    return summary


def collect_entries(root):
    root = Path(root)
    entries = []
    for label, folder, prefix in TYPE_SPECS:
        for path in entry_files(root, folder):
            rel = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8", errors="replace")
            fields = parse_fields(text)
            canon_id = field_value(fields, "Canon ID")
            name = (
                title_of(text)
                or field_value(fields, "Name")
                or "no name"
            )
            status = field_value(fields, "Status") or "no status"
            summary = summary_of(text, fields)
            missing = not summary
            entries.append(
                {
                    "label": label,
                    "folder": folder,
                    "prefix": prefix,
                    "rel": rel,
                    "id": canon_id,
                    "valid_id": is_valid_id(canon_id, prefix),
                    "name": name,
                    "status": status,
                    "summary": cap_summary(summary) if summary else MISSING_SUMMARY,
                    "missing_summary": missing,
                }
            )
    return entries


def sorted_type_entries(entries, label):
    items = [entry for entry in entries if entry["label"] == label]
    return sorted(
        items,
        key=lambda entry: (
            0 if entry["valid_id"] else 1,
            entry["id"] if entry["valid_id"] else entry["rel"],
        ),
    )


def generated_date(today=None):
    if today is None:
        return dt.datetime.now(dt.timezone.utc).date().isoformat()
    return dt.date.fromisoformat(today).isoformat()


def build_index_text(root, today=None):
    root = Path(root)
    read_changelog(root)
    date_text = generated_date(today)
    entries = collect_entries(root)
    lines = [
        "# Canon Index",
        "",
        f"Generated: {date_text}",
        f"Total entries: {len(entries)}",
        "",
    ]
    for label, _folder, _prefix in TYPE_SPECS:
        items = sorted_type_entries(entries, label)
        lines.append(f"## {label} ({len(items)})")
        for entry in items:
            id_text = entry["id"] or "no id"
            lines.append(
                f"- {id_text} | {entry['name']} | {entry['status']} | "
                f"{entry['summary']}"
            )
        lines.append("")
    missing = sorted(
        (entry for entry in entries if entry["missing_summary"]),
        key=lambda entry: entry["rel"],
    )
    lines.append(f"## Lines to fill ({len(missing)})")
    for entry in missing:
        id_text = entry["id"] or "no id"
        lines.append(f"- {id_text} | {entry['rel']} | {MISSING_SUMMARY}")
    lines.append("")
    attention = sorted(
        (entry for entry in entries if not entry["valid_id"]),
        key=lambda entry: entry["rel"],
    )
    lines.append(f"## Needs attention ({len(attention)})")
    for entry in attention:
        if not entry["id"]:
            lines.append(
                f"- needs attention: {entry['rel']} (no Canon ID)"
            )
        else:
            lines.append(
                f"- needs attention: {entry['rel']} (Canon ID: {entry['id']})"
            )
    return "\n".join(lines).rstrip("\n") + "\n"


def write_index(root, output=None, today=None):
    root = Path(root)
    target = Path(output) if output is not None else root / INDEX_REL
    if not target.is_absolute() and output is not None:
        target = root / target
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build_index_text(root, today), encoding="utf-8")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument(
        "--output",
        default=None,
        help="output file (default docs/CANON-INDEX.md under the root)",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="generated date in YYYY-MM-DD form",
    )
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        target = write_index(root, args.output, args.date)
    except ValueError:
        print("Error: the date is not a real date.", file=sys.stderr)
        return 1
    shown = target.relative_to(root).as_posix() if target.is_relative_to(root) else str(target)
    print(f"OK: wrote {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
