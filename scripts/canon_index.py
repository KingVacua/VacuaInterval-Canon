#!/usr/bin/env python3
"""Write docs/CANON-INDEX.md from canon entry files and the changelog.

Reads every entry file under characters/, factions/, places/ and timeline/ and
reads CANON-CHANGELOG.md. It writes one plain index page with a heading and
count for each type, one line per entry with its Canon ID, name, status and the
first line of its summary, and the totals and generated date at the top.

It reads only what is in the files. A missing summary prints 'no summary' and
is counted at the bottom as a line to fill. A missing or malformed Canon ID is
listed at the bottom as needs attention with the file name and the reason, and
is never repaired. Bad input is reported as one plain Error line and the index
is not changed.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import safe_files
from safe_files import CheckError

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


def parse_fields(text, rel=None):
    fields = {}
    first_seen = {}
    for number, line in enumerate(text.splitlines(), start=1):
        match = FIELD_RE.match(line)
        if match:
            raw = match.group(1).strip()
            key = raw.casefold()
            if key in first_seen:
                if rel is not None:
                    raise CheckError(
                        f"{rel}: line {number}: field '{raw}' appears more "
                        f"than once (first on line {first_seen[key]})"
                    )
                continue
            first_seen[key] = number
            fields[key] = match.group(2).strip()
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
    paths, _errors = safe_files.scan_entries(root, folder)
    return paths


def read_changelog(root):
    root_abs = Path(root).resolve()
    return safe_files.read_text_file(
        root_abs, root_abs / CHANGELOG_NAME, CHANGELOG_NAME
    )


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
    root_abs = Path(root).resolve()
    entries = []
    for label, folder, prefix in TYPE_SPECS:
        paths, errors = safe_files.scan_entries(root_abs, folder)
        if errors:
            raise CheckError(errors[0])
        for path in paths:
            rel = path.relative_to(root_abs).as_posix()
            text = safe_files.read_text_file(root_abs, path, rel)
            fields = parse_fields(text, rel)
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
    root_abs = Path(root).resolve()
    read_changelog(root_abs)
    date_text = generated_date(today)
    entries = collect_entries(root_abs)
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
    root_abs = safe_files.resolved_root(root)
    target = Path(output) if output is not None else root_abs / INDEX_REL
    if not target.is_absolute():
        target = root_abs / target
    text = build_index_text(root_abs, today)
    try:
        shown = target.resolve(strict=False).relative_to(root_abs).as_posix()
    except ValueError:
        shown = target.as_posix()
    return safe_files.write_text_file(
        root_abs, target, shown, text, allow_outside=False
    )


def main(argv=None):
    parser = safe_files.PlainArgumentParser(description=__doc__)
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
        root_abs = safe_files.resolved_root(root)
        target = write_index(root_abs, args.output, args.date)
    except CheckError as exc:
        safe_files.plain_error(str(exc))
        return 1
    except (TypeError, ValueError):
        safe_files.plain_error("the date is not a real date.")
        return 1
    try:
        shown = target.resolve(strict=False).relative_to(root_abs).as_posix()
    except ValueError:
        shown = str(target)
    print(f"OK: wrote {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
