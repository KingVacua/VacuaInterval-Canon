#!/usr/bin/env python3
"""Cross-check canon entries for disagreements between two files.

Reads every entry file under characters/, factions/, places/ and timeline/ and
reports these kinds of finding, each with the file, the line and the words
involved:

- missing ID: an ID written in an entry's text that no entry owns;
- duplicate name: the same entry name, written the same way, with two or more
  different Canon IDs;
- duplicate order: two timeline events with the same `Order:` number;
- out of order event: a timeline event with a date or order that cannot be true,
  such as an event dated before the event in its `Caused by:` line, an invalid
  date or order, or a cause chain that loops back;
- looping place chain: a place named in a place entry that is itself, or a chain
  of places that loops back.

Timeline fields are read only from these field lines: `Date:` (YYYY-MM-DD or a
year), `Order:` (a whole number) and `Caused by:` (an `EVT-###` of another
event). Free text is not read as a cause.

Findings are sorted by type, then by file. The script ends with one plain line:
`cross-check: N findings`. A missing ID, a duplicate name with two IDs and a
duplicate order exit 1. An out of order event and a looping place chain warn and
exit 0.

Plain Python 3, no third-party packages.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import entry_check
import safe_files
from safe_files import CheckError

ENTRY_FOLDERS = ("characters", "factions", "places", "timeline")
CANON_ID_RE = re.compile(r"(?<![A-Za-z0-9-])(?:CHR|FCT|PLC|EVT)-\d{3}(?![A-Za-z0-9-])")
TIMELINE_ID_RE = re.compile(r"(?<![A-Za-z0-9-])EVT-\d{3}(?![A-Za-z0-9-])")
LINE_FIELD_RE = re.compile(
    r"^\s*(?:[-*]\s*)?([A-Za-z][A-Za-z0-9 /(),.\-]*?):\s*(.*?)\s*$"
)
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YEAR_RE = re.compile(r"^\d{4}$")
ORDER_RE = re.compile(r"^(\d+)$")

TYPE_MISSING_ID = "missing ID"
TYPE_DUPLICATE_NAME = "duplicate name"
TYPE_DUPLICATE_ORDER = "duplicate order"
TYPE_OUT_OF_ORDER_EVENT = "out of order event"
TYPE_LOOPING_PLACE_CHAIN = "looping place chain"
HARD_TYPES = {TYPE_MISSING_ID, TYPE_DUPLICATE_NAME, TYPE_DUPLICATE_ORDER}

DATE_LABELS = {"date"}
ORDER_LABELS = {"order"}
CAUSE_LABELS = {"caused by"}
OPEN_VALUES = {"", "open", "tbd", "unknown", "none", "n/a", "unreleased"}

TITLE_RE = entry_check.H1_RE


@dataclass
class Entry:
    folder: str
    rel: str
    text: str
    lines: list[str]
    canon_id: str
    name: str
    name_line: int


@dataclass(frozen=True)
class Finding:
    kind: str
    file: str
    line: int
    message: str

    @property
    def severity(self):
        return "error" if self.kind in HARD_TYPES else "warning"

    def format(self):
        return (
            f"{self.file}:{self.line}: {self.severity}: "
            f"{self.kind}: {self.message}"
        )


@dataclass(frozen=True)
class EventDate:
    year: int
    month: int | None = None
    day: int | None = None

    def __str__(self):
        if self.month is None or self.day is None:
            return f"{self.year:04d}"
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"


@dataclass
class TimelineData:
    entry: Entry
    date: EventDate | None = None
    date_raw: str = ""
    date_line: int = 0
    date_seen: bool = False
    order: int | None = None
    order_raw: str = ""
    order_line: int = 0
    order_seen: bool = False
    causes: list[tuple[Entry, int]] | None = None


def load_entries(root):
    root = Path(root).resolve()
    entries = []
    seen_ids = {}
    for folder in ENTRY_FOLDERS:
        paths, errors = safe_files.scan_entries(root, folder)
        if errors:
            raise CheckError(errors[0])
        for path in paths:
            rel = path.relative_to(root).as_posix()
            text = safe_files.read_text_file(root, path, rel)
            lines = text.splitlines()
            field_errors = []
            fields = entry_check.parse_fields_checked(
                text,
                rel,
                entry_check.allowed_fields_for(folder),
                field_errors,
            )
            if field_errors:
                raise CheckError(field_errors[0])
            canon_id = entry_check.field_value(fields, "Canon ID").strip()
            if canon_id:
                prefix = {
                    "characters": "CHR",
                    "factions": "FCT",
                    "places": "PLC",
                    "timeline": "EVT",
                }[folder]
                if not entry_check.re.fullmatch(
                    rf"{prefix}-\d{{3}}", canon_id
                ) or canon_id == f"{prefix}-000":
                    raise CheckError(
                        f"{rel}: field 'Canon ID' value '{canon_id}' must "
                        f"look like {prefix}-001"
                    )
                if canon_id in seen_ids:
                    raise CheckError(
                        f"{rel}: field 'Canon ID' value '{canon_id}' is a "
                        f"duplicate (also in {seen_ids[canon_id]})"
                    )
                seen_ids[canon_id] = rel
            name = ""
            name_line = 0
            for number, line in enumerate(lines, start=1):
                match = TITLE_RE.match(line)
                if match:
                    name = match.group(1).strip()
                    name_line = number
                    break
            if not name:
                name = entry_check.field_value(fields, "Name").strip()
                if name:
                    for number, line in enumerate(lines, start=1):
                        match = LINE_FIELD_RE.match(line)
                        if (
                            match
                            and match.group(1).strip().casefold() == "name"
                        ):
                            name_line = number
                            break
            entries.append(
                Entry(
                    folder=folder,
                    rel=rel,
                    text=text,
                    lines=lines,
                    canon_id=canon_id,
                    name=name,
                    name_line=name_line,
                )
            )
    return entries


def find_name_mentions(line, names):
    # Exact-name rule: never treat a word as a name unless it matches an entry's
    # name exactly as written. Same letters, same case, whole name only, and
    # never inside a longer entry name. A common word that is not an entry's
    # exact name never raises a finding.
    occupied = []
    found = []
    ordered = sorted(set(names), key=lambda name: (-len(name), name))
    for name in ordered:
        if not name:
            continue
        pattern = re.compile(
            r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])"
        )
        for match in pattern.finditer(line):
            start, end = match.span()
            if any(not (end <= left or start >= right) for left, right in occupied):
                continue
            occupied.append((start, end))
            found.append((start, name))
    found.sort()
    return [name for _start, name in found]


def field_lines(entry):
    parsed = []
    for number, line in enumerate(entry.lines, start=1):
        match = LINE_FIELD_RE.match(line)
        if match:
            parsed.append((number, match.group(1).strip(), match.group(2).strip()))
    return parsed


def missing_id_findings(entries):
    findings = []
    owned_ids = {
        entry.canon_id
        for entry in entries
        if CANON_ID_RE.fullmatch(entry.canon_id or "")
    }
    for entry in entries:
        for number, line in enumerate(entry.lines, start=1):
            seen_on_line = set()
            for match in CANON_ID_RE.finditer(line):
                canon_id = match.group(0)
                if canon_id in owned_ids or canon_id in seen_on_line:
                    continue
                seen_on_line.add(canon_id)
                findings.append(
                    Finding(
                        TYPE_MISSING_ID,
                        entry.rel,
                        number,
                        f"ID '{canon_id}' is named here, but no entry owns it",
                    )
                )
    return findings


def duplicate_name_findings(entries):
    findings = []
    by_name = defaultdict(list)
    for entry in entries:
        if entry.name:
            by_name[entry.name].append(entry)
    for name in sorted(by_name):
        group = sorted(by_name[name], key=lambda item: (item.rel, item.name_line))
        if len(group) < 2:
            continue
        ids = sorted({entry.canon_id for entry in group if entry.canon_id})
        if len(ids) < 2:
            continue
        first = group[0]
        others = ", ".join(
            f"{entry.rel}:{entry.name_line} ({entry.canon_id or 'no ID'})"
            for entry in group[1:]
        )
        findings.append(
            Finding(
                TYPE_DUPLICATE_NAME,
                first.rel,
                first.name_line,
                f"name '{name}' is also used by {others}; "
                f"IDs {', '.join(ids)}",
            )
        )
    return findings


def place_loop_findings(entries):
    places = [entry for entry in entries if entry.folder == "places" and entry.name]
    by_rel = {entry.rel: entry for entry in places}
    by_name = defaultdict(list)
    for entry in places:
        by_name[entry.name].append(entry)
    names = set(by_name)
    findings = []
    edges = defaultdict(list)
    for entry in places:
        for number, line in enumerate(entry.lines, start=1):
            if number == entry.name_line:
                # The title line declares this place's name; it is not a
                # reference from the place to itself.
                continue
            for mentioned in find_name_mentions(line, names):
                for target in by_name[mentioned]:
                    if target.rel == entry.rel:
                        findings.append(
                            Finding(
                                TYPE_LOOPING_PLACE_CHAIN,
                                entry.rel,
                                number,
                                f"place '{entry.name}' names itself",
                            )
                        )
                    else:
                        edges[entry.rel].append((target.rel, number))
    findings.extend(
        cycle_findings(
            by_rel,
            edges,
            TYPE_LOOPING_PLACE_CHAIN,
            lambda nodes: "place chain loops back: "
            + " -> ".join(
                f"'{by_rel[rel].name}' ({by_rel[rel].canon_id or 'no ID'})"
                for rel in nodes
            ),
        )
    )
    return findings


def cycle_findings(by_rel, edges, kind, describe):
    findings = []
    state = {}
    stack = []
    stack_edges = []
    seen_cycles = set()

    def visit(node):
        state[node] = 1
        stack.append(node)
        for target, line in sorted(
            edges.get(node, []), key=lambda item: (item[0], item[1])
        ):
            status = state.get(target, 0)
            if status == 0:
                stack_edges.append((node, target, line))
                visit(target)
                stack_edges.pop()
            elif status == 1:
                index = stack.index(target)
                cycle = stack[index:] + [target]
                ring = cycle[:-1]
                rotations = [
                    tuple(ring[offset:] + ring[:offset])
                    for offset in range(len(ring))
                ]
                key = min(rotations)
                if key in seen_cycles:
                    continue
                seen_cycles.add(key)
                source = by_rel[node]
                findings.append(
                    Finding(kind, source.rel, line, describe(cycle))
                )
        stack.pop()
        state[node] = 2

    for rel in sorted(by_rel):
        if state.get(rel, 0) == 0:
            visit(rel)
    return findings


def parse_date(raw):
    text = raw.strip()
    if YEAR_RE.fullmatch(text):
        year = int(text)
        return EventDate(year) if year >= 1 else None
    if not ISO_DATE_RE.fullmatch(text):
        return None
    try:
        value = dt.date.fromisoformat(text)
    except ValueError:
        return None
    return EventDate(value.year, value.month, value.day)


def date_is_before(left, right):
    if left.month is not None and right.month is not None:
        return (left.year, left.month, left.day) < (
            right.year,
            right.month,
            right.day,
        )
    return left.year < right.year


def timeline_data(entries):
    timeline = [entry for entry in entries if entry.folder == "timeline"]
    by_rel = {entry.rel: entry for entry in timeline}
    by_id = defaultdict(list)
    for entry in timeline:
        if entry.canon_id:
            by_id[entry.canon_id].append(entry)
    data = {}
    for entry in timeline:
        info = TimelineData(entry=entry)
        causes = []
        for number, label, value in field_lines(entry):
            key = label.casefold()
            if key in DATE_LABELS and not info.date_seen:
                if value.strip().casefold() in OPEN_VALUES:
                    continue
                info.date_seen = True
                info.date_raw = value
                info.date_line = number
                info.date = parse_date(value)
            elif key in ORDER_LABELS and not info.order_seen:
                if value.strip().casefold() in OPEN_VALUES:
                    continue
                info.order_seen = True
                info.order_raw = value
                info.order_line = number
                match = ORDER_RE.fullmatch(value.strip())
                if match:
                    order = int(match.group(1))
                    info.order = order if order >= 1 else None
                else:
                    info.order = None
            elif key in CAUSE_LABELS:
                for match in TIMELINE_ID_RE.finditer(value):
                    for target in by_id.get(match.group(0), []):
                        if all(
                            not (target.rel == item.rel and number == line)
                            for item, line in causes
                        ):
                            causes.append((target, number))
        info.causes = causes
        data[entry.rel] = info
    return data, by_rel


def event_label(entry):
    if entry.canon_id and entry.name:
        return f"{entry.canon_id} ('{entry.name}')"
    if entry.canon_id:
        return entry.canon_id
    if entry.name:
        return f"'{entry.name}'"
    return entry.rel


def timeline_findings(entries):
    data, by_rel = timeline_data(entries)
    findings = []
    cause_edges = defaultdict(list)
    by_order = defaultdict(list)
    for entry in sorted(by_rel.values(), key=lambda item: item.rel):
        info = data[entry.rel]
        if info.date_seen and info.date is None:
            findings.append(
                Finding(
                    TYPE_OUT_OF_ORDER_EVENT,
                    entry.rel,
                    info.date_line,
                    f"date '{info.date_raw}' is not a date like YYYY-MM-DD or "
                    "a year",
                )
            )
        if info.order_seen and info.order is None:
            findings.append(
                Finding(
                    TYPE_OUT_OF_ORDER_EVENT,
                    entry.rel,
                    info.order_line,
                    f"order '{info.order_raw}' is not a whole number greater "
                    "than 0",
                )
            )
        if info.order is not None:
            by_order[info.order].append(info)
        for target, cause_line in info.causes or []:
            if target.rel == entry.rel:
                findings.append(
                    Finding(
                        TYPE_OUT_OF_ORDER_EVENT,
                        entry.rel,
                        cause_line,
                        f"{event_label(entry)} names itself as its cause",
                    )
                )
                continue
            cause_edges[entry.rel].append((target.rel, cause_line))
            target_info = data[target.rel]
            if (
                info.date is not None
                and target_info.date is not None
                and date_is_before(info.date, target_info.date)
            ):
                findings.append(
                    Finding(
                        TYPE_OUT_OF_ORDER_EVENT,
                        entry.rel,
                        info.date_line,
                        f"{event_label(entry)} is dated {info.date} before its "
                        f"cause {event_label(target)} dated {target_info.date}",
                    )
                )
            if (
                info.order is not None
                and target_info.order is not None
                and info.order <= target_info.order
            ):
                findings.append(
                    Finding(
                        TYPE_OUT_OF_ORDER_EVENT,
                        entry.rel,
                        info.order_line,
                        f"{event_label(entry)} has order {info.order}, before "
                        f"or at its cause {event_label(target)} order "
                        f"{target_info.order}",
                    )
                )
    for order in sorted(by_order):
        group = sorted(
            by_order[order], key=lambda info: (info.entry.rel, info.order_line)
        )
        if len(group) < 2:
            continue
        first = group[0]
        others = ", ".join(
            f"{info.entry.rel}:{info.order_line} "
            f"({info.entry.canon_id or 'no ID'})"
            for info in group[1:]
        )
        findings.append(
            Finding(
                TYPE_DUPLICATE_ORDER,
                first.entry.rel,
                first.order_line,
                f"order {order} is also used by {others}",
            )
        )
    findings.extend(
        cycle_findings(
            by_rel,
            cause_edges,
            TYPE_OUT_OF_ORDER_EVENT,
            lambda nodes: "cause chain loops back: "
            + " -> ".join(event_label(by_rel[rel]) for rel in nodes),
        )
    )
    return findings


def build_findings(root):
    entries = load_entries(root)
    findings = []
    findings.extend(missing_id_findings(entries))
    findings.extend(duplicate_name_findings(entries))
    findings.extend(timeline_findings(entries))
    findings.extend(place_loop_findings(entries))
    findings.sort(key=lambda item: (item.kind, item.file, item.line, item.message))
    return findings


def report_text(findings):
    lines = [
        "# Canon Cross-check",
        "",
        f"cross-check: {len(findings)} findings",
    ]
    if findings:
        lines.append("")
        lines.extend(f"- {finding.format()}" for finding in findings)
    return "\n".join(lines).rstrip("\n") + "\n"


def summary_text(findings):
    lines = [
        "## Canon cross-check",
        "",
        f"cross-check: {len(findings)} findings",
    ]
    if findings:
        lines.append("")
        lines.extend(f"- {finding.format()}" for finding in findings[:5])
    else:
        lines.extend(["", "No findings."])
    return "\n".join(lines).rstrip("\n") + "\n"


def main(argv=None):
    parser = safe_files.PlainArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument(
        "--output",
        default=None,
        help=(
            "write the whole finding list to this path, relative to the root "
            "when not absolute (for example docs/CROSS-CHECK.md)"
        ),
    )
    parser.add_argument(
        "--summary",
        default=None,
        help=(
            "append the count and first five findings to this GitHub step "
            "summary path"
        ),
    )
    args = parser.parse_args(argv)
    try:
        root_abs = safe_files.resolved_root(args.root)
        findings = build_findings(root_abs)
        output_target = None
        if args.output:
            target = Path(args.output)
            if not target.is_absolute():
                target = root_abs / target
            shown = safe_files.display_label(root_abs, target)
            output_target = safe_files.checked_write_target(
                root_abs, target, shown, allow_outside=False
            )
        summary_target = None
        summary = args.summary or os.environ.get("GITHUB_STEP_SUMMARY", "")
        if summary:
            target = Path(summary)
            if not target.is_absolute():
                target = root_abs / target
            shown = safe_files.display_label(root_abs, target)
            summary_target = safe_files.checked_write_target(
                root_abs, target, shown, allow_outside=True
            )
        for finding in findings:
            print(finding.format())
        print(f"cross-check: {len(findings)} findings")
        if output_target is not None:
            safe_files.write_text_file(
                root_abs,
                output_target,
                safe_files.display_label(root_abs, output_target),
                report_text(findings),
                allow_outside=False,
            )
        if summary_target is not None:
            safe_files.append_text_file(
                root_abs,
                summary_target,
                safe_files.display_label(root_abs, summary_target),
                summary_text(findings),
                allow_outside=True,
            )
    except CheckError as exc:
        safe_files.plain_error(str(exc))
        return 1

    return 1 if any(finding.kind in HARD_TYPES for finding in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
