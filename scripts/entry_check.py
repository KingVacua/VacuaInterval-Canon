#!/usr/bin/env python3
"""Check canon entries under characters/, factions/, places/ and timeline/.

Characters use the required fields from characters/_TEMPLATE.md and a unique
Canon ID like CHR-001. Factions use the fields from templates/faction.md and a
unique Canon ID like FCT-001. Places use the fields from
templates/place.md and a unique Canon ID like PLC-001. Timeline events use the
fields from templates/timeline-event.md and a unique Canon ID like EVT-001;
optional Date, Order and Caused by fields are checked when present.
Every entry must be recorded in CANON-CHANGELOG.md. Template files and README
files are skipped.
"""
import datetime as dt
import re
import sys
from pathlib import Path

CHARACTER_SECTIONS = (
    "## Story",
    "## Visual direction",
    "## Game mapping",
    "## Continuity notes",
)
CHARACTER_FIELDS = (
    "Status",
    "Canon ID",
    "Scope",
    "Reveal",
    "Alt-continuity",
    "Alias / title",
    "Role in the story",
    "Origin",
    "Motivation",
    "Flaw",
    "Key relationships",
    "First appearance (issue / page)",
    "Silhouette and palette",
    "Signature props / costume",
    "Expressions to maintain",
    "Reference art path",
    "Playable class (if any)",
    "Core abilities (names only, stats live in the game repo)",
    "Playstyle in one line",
    "Voice / sound cues",
    "Must never",
    "Open questions",
    "Spoiler-sensitive facts (what must not be revealed before the Reveal date)",
)
FACTION_FIELDS = (
    "Canon ID",
    "Name",
    "Ideology",
    "Leadership",
    "Territory",
    "Allies",
    "Enemies",
    "Characters that belong to it",
)
PLACE_FIELDS = (
    "Status",
    "Canon ID",
    "Scope",
    "Reveal",
    "Alt-continuity",
    "Alias / title",
    "Role in the story",
    "Origin",
    "Key relationships",
    "Territory",
    "First appearance (issue / page)",
    "Silhouette and palette",
    "Signature props / costume",
    "Reference art path",
    "Voice / sound cues",
    "Must never",
    "Open questions",
    "Spoiler-sensitive facts (what must not be revealed before the Reveal date)",
)
TIMELINE_EVENT_FIELDS = (
    "Status",
    "Canon ID",
    "Scope",
    "Reveal",
    "Alt-continuity",
    "Alias / title",
    "Role in the story",
    "Origin",
    "Motivation",
    "Key relationships",
    "First appearance (issue / page)",
    "Reference art path",
    "Voice / sound cues",
    "Must never",
    "Open questions",
    "Spoiler-sensitive facts (what must not be revealed before the Reveal date)",
)
STATUSES = {"draft", "approved", "retired"}
SCOPES = {"shared", "book-only", "game-only"}
CLASSES = {"Vanguard", "Weaver", "Sentinel", "Cipher", "none"}
FIELD_RE = re.compile(r"^\s*(?:[-*]\s*)?([A-Za-z][A-Za-z0-9 /(),.\-]*?):\s*(.*?)\s*$")
H1_RE = re.compile(r"^#\s+(.+?)\s*$")
EVENT_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EVENT_YEAR_RE = re.compile(r"^\d{4}$")
EVENT_ORDER_RE = re.compile(r"^\d+$")
EVENT_ID_RE = re.compile(r"^EVT-\d{3}$")


def valid_event_date(value):
    text = (value or "").strip()
    if EVENT_DATE_RE.fullmatch(text):
        try:
            dt.date.fromisoformat(text)
        except ValueError:
            return False
        return True
    if EVENT_YEAR_RE.fullmatch(text):
        return int(text) >= 1
    return False


def valid_event_order(value):
    text = (value or "").strip()
    return bool(EVENT_ORDER_RE.fullmatch(text)) and int(text) >= 1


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


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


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


def check_required_fields(fields, rel, labels, errors):
    for label in labels:
        if not field_value(fields, label):
            errors.append(f"{rel}: field '{label}' is missing or blank")


def check_changelog(rel, stem, canon_id, changelog_text, errors):
    candidates = [rel, stem]
    if canon_id:
        candidates.insert(1, canon_id)
    for candidate in candidates:
        if not candidate:
            continue
        pattern = (
            r"(?<![A-Za-z0-9_-])" + re.escape(candidate) + r"(?![A-Za-z0-9_-])"
        )
        if re.search(pattern, changelog_text):
            return
    errors.append(f"{rel}: entry is not recorded in CANON-CHANGELOG.md")


def check_file_name(rel, path, title, canon_id, errors):
    if not title:
        errors.append(f"{rel}: field 'title heading' is missing or blank")
        return
    stem = path.stem
    matches_id = bool(canon_id) and stem == canon_id
    matches_title = stem == slug(title)
    if matches_id or matches_title:
        return
    if canon_id:
        errors.append(
            f"{rel}: field 'File name' value '{path.name}' must match "
            f"Canon ID '{canon_id}' or title '{title}'"
        )
    else:
        errors.append(
            f"{rel}: field 'File name' value '{path.name}' must match title '{title}'"
        )


def check_canon_id(rel, canon_id, prefix, template_id, seen_ids, errors):
    if not canon_id:
        return
    if canon_id == template_id:
        errors.append(
            f"{rel}: field 'Canon ID' must not be {template_id} (template placeholder)"
        )
    elif not re.fullmatch(rf"{prefix}-\d{{3}}", canon_id):
        errors.append(
            f"{rel}: field 'Canon ID' value '{canon_id}' must look like {prefix}-001"
        )
    elif canon_id in seen_ids:
        errors.append(
            f"{rel}: field 'Canon ID' value '{canon_id}' is a duplicate "
            f"(also in {seen_ids[canon_id]})"
        )
    else:
        seen_ids[canon_id] = rel


def check_status_scope(fields, rel, errors):
    status = field_value(fields, "Status")
    if status and status not in STATUSES:
        errors.append(
            f"{rel}: field 'Status' value '{status}' must be draft, approved or retired"
        )
    scope = field_value(fields, "Scope")
    if scope and scope not in SCOPES:
        errors.append(
            f"{rel}: field 'Scope' value '{scope}' must be shared, book-only or game-only"
        )


def check_typed_entry(root, path, changelog_text, seen_ids, fields, prefix, template_id, errors):
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_fields(text)
    for section in CHARACTER_SECTIONS:
        if not re.search(rf"^{re.escape(section)}\s*$", text, re.M):
            errors.append(f"{rel}: section '{section}' is missing")
    check_required_fields(parsed, rel, fields, errors)
    check_status_scope(parsed, rel, errors)
    canon_id = field_value(parsed, "Canon ID")
    check_canon_id(rel, canon_id, prefix, template_id, seen_ids, errors)
    title = title_of(text)
    check_file_name(rel, path, title, canon_id, errors)
    check_changelog(rel, path.stem, canon_id, changelog_text, errors)
    return parsed


def check_character(root, path, changelog_text, seen_ids, errors):
    parsed = check_typed_entry(
        root, path, changelog_text, seen_ids, CHARACTER_FIELDS, "CHR", "CHR-000", errors
    )
    playable = field_value(parsed, "Playable class (if any)")
    if playable and playable not in CLASSES:
        rel = path.relative_to(root).as_posix()
        errors.append(
            f"{rel}: field 'Playable class (if any)' value '{playable}' must be "
            "Vanguard, Weaver, Sentinel, Cipher or none"
        )


def check_place(root, path, changelog_text, seen_ids, errors):
    check_typed_entry(
        root, path, changelog_text, seen_ids, PLACE_FIELDS, "PLC", "PLC-000", errors
    )


def check_timeline_event(
    root, path, changelog_text, seen_ids, timeline_ids, errors
):
    rel = path.relative_to(root).as_posix()
    parsed = check_typed_entry(
        root,
        path,
        changelog_text,
        seen_ids,
        TIMELINE_EVENT_FIELDS,
        "EVT",
        "EVT-000",
        errors,
    )
    date_value = field_value(parsed, "Date")
    if date_value and not valid_event_date(date_value):
        errors.append(
            f"{rel}: field 'Date' value '{date_value}' must be a date as "
            "YYYY-MM-DD or a year"
        )
    order_value = field_value(parsed, "Order")
    if order_value and not valid_event_order(order_value):
        errors.append(
            f"{rel}: field 'Order' value '{order_value}' must be a whole number"
        )
    caused_by = field_value(parsed, "Caused by")
    if caused_by:
        if not EVENT_ID_RE.fullmatch(caused_by) or caused_by == "EVT-000":
            errors.append(
                f"{rel}: field 'Caused by' value '{caused_by}' must be an "
                "EVT-### of another event"
            )
        elif caused_by not in timeline_ids:
            errors.append(
                f"{rel}: field 'Caused by' value '{caused_by}' is not an "
                "existing timeline event"
            )


def check_faction(root, path, changelog_text, seen_ids, errors):
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    fields = parse_fields(text)
    required = [label for label in FACTION_FIELDS if label != "Canon ID"]
    check_required_fields(fields, rel, required, errors)
    check_status_scope(fields, rel, errors)
    canon_id = field_value(fields, "Canon ID")
    if not canon_id:
        errors.append(f"{rel}: no Canon ID")
    else:
        check_canon_id(rel, canon_id, "FCT", "FCT-000", seen_ids, errors)
        title = title_of(text)
        check_file_name(rel, path, title, canon_id, errors)
    check_changelog(rel, path.stem, canon_id, changelog_text, errors)


def main():
    root = Path(".")
    errors = []
    changelog_path = root / "CANON-CHANGELOG.md"
    changelog_text = ""
    if not changelog_path.is_file():
        errors.append("CANON-CHANGELOG.md: file is missing")
    else:
        changelog_text = changelog_path.read_text(
            encoding="utf-8", errors="replace"
        )

    seen_ids = {}
    for path in entry_files(root, "characters"):
        check_character(root, path, changelog_text, seen_ids, errors)
    for path in entry_files(root, "factions"):
        check_faction(root, path, changelog_text, seen_ids, errors)
    for path in entry_files(root, "places"):
        check_place(root, path, changelog_text, seen_ids, errors)
    timeline_ids = set()
    for path in entry_files(root, "timeline"):
        text = path.read_text(encoding="utf-8", errors="replace")
        fields = parse_fields(text)
        canon_id = field_value(fields, "Canon ID")
        if canon_id and canon_id != "EVT-000":
            timeline_ids.add(canon_id)
    for path in entry_files(root, "timeline"):
        check_timeline_event(
            root, path, changelog_text, seen_ids, timeline_ids, errors
        )

    if errors:
        print(f"{len(errors)} problem(s):")
        for error in errors:
            print(" -", error)
        sys.exit(1)
    print("OK: canon entries passed all checks")


if __name__ == "__main__":
    main()
