#!/usr/bin/env python3
"""Check CANON-CHANGELOG.md structure, dates and named references.

Every dated section must have a Date, Change, Affects comic, Affects game and
Approved by line. Dates must be real and run newest first. Paths, Canon IDs and
file names named in a Change line must exist in the repo.
"""
import re
import sys
from datetime import date
from pathlib import Path

CHANGELOG = Path("CANON-CHANGELOG.md")
SECTION_RE = re.compile(r"^##\s+(.*?)\s*$")
HEADING_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:\s+.*)?$")
FIELD_RE = re.compile(
    r"^\s*(?:[-*]\s*)?"
    r"(Date|Change|Affects comic(?:\s*\([^)]*\))?|"
    r"Affects game(?:\s*\([^)]*\))?|Approved by)"
    r"\s*:\s*(.*?)\s*$",
    re.I,
)
CANON_ID_RE = re.compile(r"\b(?:CHR|FCT|PLC|EVT)-\d{3}\b")
ID_FOLDERS = (
    ("characters", "CHR"),
    ("factions", "FCT"),
    ("places", "PLC"),
    ("timeline", "EVT"),
)
PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])(?:[A-Za-z0-9_.-]+/)+"
    r"[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,6}(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])"
)
FILE_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])"
    r"([A-Za-z0-9_.-]+\.(?:md|json|py|sh|ya?ml|txt|png|jpe?g|webp|svg|"
    r"html|css|js|toml|cfg|ini|csv))"
    r"(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])",
    re.I,
)
REQUIRED_FIELDS = ("Change", "Affects comic", "Affects game", "Approved by")


def normalize_label(raw):
    low = raw.strip().casefold()
    if low.startswith("date"):
        return "Date"
    if low.startswith("change"):
        return "Change"
    if low.startswith("affects comic"):
        return "Affects comic"
    if low.startswith("affects game"):
        return "Affects game"
    if low.startswith("approved by"):
        return "Approved by"
    return raw.strip()


def parse_sections(text):
    sections = []
    current = None
    for line in text.splitlines():
        match = SECTION_RE.match(line)
        if match:
            if current is not None:
                sections.append(current)
            current = {"heading": match.group(1).strip(), "lines": []}
        elif current is not None:
            current["lines"].append(line)
    if current is not None:
        sections.append(current)
    return sections


def repo_files(root):
    return [
        path
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.parts
    ]


def canon_ids(root):
    ids = set()
    for folder, prefix in ID_FOLDERS:
        base = root / folder
        if not base.is_dir():
            continue
        pattern = re.compile(rf"^Canon ID:\s*({prefix}-\d{{3}})\s*$", re.M)
        for path in base.rglob("*.md"):
            if not path.is_file():
                continue
            if path.name.startswith("_") or path.name.casefold() == "readme.md":
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for match in pattern.finditer(text):
                if match.group(1) != f"{prefix}-000":
                    ids.add(match.group(1))
    return ids


def change_references(value):
    paths = set(match.group(0) for match in PATH_RE.finditer(value))
    files = set()
    for match in FILE_RE.finditer(value):
        name = match.group(1)
        if any(name in path for path in paths):
            continue
        files.add(name)
    ids = set(CANON_ID_RE.findall(value))
    return paths, files, ids


def check_references(root, label, value, files, ids, errors):
    paths, names, named_ids = change_references(value)
    for path in sorted(paths):
        if not (root / path).is_file():
            errors.append(
                f"CANON-CHANGELOG.md: {label}: field 'Change' names path "
                f"'{path}', which does not exist"
            )
    known_names = {path.name for path in files}
    for name in sorted(names):
        if name not in known_names:
            errors.append(
                f"CANON-CHANGELOG.md: {label}: field 'Change' names file "
                f"'{name}', which does not exist"
            )
    for canon_id in sorted(named_ids):
        if canon_id not in ids:
            errors.append(
                f"CANON-CHANGELOG.md: {label}: field 'Change' names Canon ID "
                f"'{canon_id}', which has no entry"
            )


def main():
    if not CHANGELOG.is_file():
        print("Error: CANON-CHANGELOG.md is missing")
        sys.exit(1)

    root = Path(".")
    text = CHANGELOG.read_text(encoding="utf-8", errors="replace")
    files = repo_files(root)
    ids = canon_ids(root)
    errors = []
    previous_date = None
    previous_raw = None

    for section in parse_sections(text):
        heading = section["heading"]
        if heading.casefold() == "template":
            continue

        fields = {}
        for line in section["lines"]:
            match = FIELD_RE.match(line)
            if match:
                label = normalize_label(match.group(1))
                if label not in fields:
                    fields[label] = match.group(2).strip()

        heading_match = HEADING_DATE_RE.match(heading)
        heading_raw = heading_match.group(1) if heading_match else None
        heading_date = None
        heading_invalid = False
        if heading_raw is not None:
            try:
                heading_date = date.fromisoformat(heading_raw)
            except ValueError:
                heading_invalid = True

        label = heading_raw or f"section '{heading}'"
        section_date = None
        if heading_invalid:
            errors.append(
                f"CANON-CHANGELOG.md: {label}: field 'Date' value "
                f"'{heading_raw}' is not a real date"
            )
        elif heading_date is not None:
            section_date = heading_date
            if "Date" in fields:
                line_raw = fields["Date"]
                if not line_raw:
                    errors.append(
                        f"CANON-CHANGELOG.md: {label}: field 'Date' is "
                        "missing or blank"
                    )
                else:
                    try:
                        line_date = date.fromisoformat(line_raw)
                    except ValueError:
                        errors.append(
                            f"CANON-CHANGELOG.md: {label}: field 'Date' value "
                            f"'{line_raw}' is not a real date"
                        )
                    else:
                        if line_date != heading_date:
                            errors.append(
                                f"CANON-CHANGELOG.md: {label}: field 'Date' "
                                f"value '{line_raw}' does not match the "
                                "section date"
                            )
        else:
            line_raw = fields.get("Date", "")
            if not line_raw:
                errors.append(
                    f"CANON-CHANGELOG.md: {label}: field 'Date' is missing "
                    "or blank"
                )
            else:
                try:
                    section_date = date.fromisoformat(line_raw)
                except ValueError:
                    errors.append(
                        f"CANON-CHANGELOG.md: {label}: field 'Date' value "
                        f"'{line_raw}' is not a real date"
                    )

        for field in REQUIRED_FIELDS:
            if not fields.get(field):
                errors.append(
                    f"CANON-CHANGELOG.md: {label}: field '{field}' is "
                    "missing or blank"
                )

        if section_date is not None:
            if previous_date is not None and section_date > previous_date:
                errors.append(
                    f"CANON-CHANGELOG.md: {label}: field 'Date' value "
                    f"'{label}' is out of order (newest first; previous was "
                    f"{previous_raw})"
                )
            previous_date = section_date
            previous_raw = label

        if fields.get("Change"):
            check_references(
                root, label, fields["Change"], files, ids, errors
            )

    if errors:
        print(f"{len(errors)} problem(s):")
        for error in errors:
            print(" -", error)
        sys.exit(1)
    print("OK: changelog passed all checks")


if __name__ == "__main__":
    main()
