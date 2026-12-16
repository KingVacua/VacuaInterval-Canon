#!/usr/bin/env python3
"""Check canon entries under characters/ and factions/. Exit 1 on failure.

Characters use the required fields from characters/_TEMPLATE.md and a unique
Canon ID like CHR-001. Factions use the fields listed in factions/README.md
and the file name without .md as the faction name. Every entry must be
recorded in CANON-CHANGELOG.md. Template files and README files are skipped.
"""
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
    "Name",
    "Ideology",
    "Leadership",
    "Territory",
    "Allies",
    "Enemies",
    "Characters that belong to it",
)
ID_RE = re.compile(r"^CHR-\d{3}$")
TEMPLATE_ID = "CHR-000"
STATUSES = {"draft", "approved", "retired"}
SCOPES = {"shared", "book-only", "game-only"}
CLASSES = {"Vanguard", "Weaver", "Sentinel", "Cipher", "none"}
FIELD_RE = re.compile(r"^\s*(?:[-*]\s*)?([A-Za-z][A-Za-z0-9 /(),.\-]*?):\s*(.*?)\s*$")
H1_RE = re.compile(r"^#\s+(.+?)\s*$")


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


def check_character(root, path, changelog_text, seen_ids, errors):
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    fields = parse_fields(text)
    for section in CHARACTER_SECTIONS:
        if not re.search(rf"^{re.escape(section)}\s*$", text, re.M):
            errors.append(f"{rel}: section '{section}' is missing")
    check_required_fields(fields, rel, CHARACTER_FIELDS, errors)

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
    playable = field_value(fields, "Playable class (if any)")
    if playable and playable not in CLASSES:
        errors.append(
            f"{rel}: field 'Playable class (if any)' value '{playable}' must be "
            "Vanguard, Weaver, Sentinel, Cipher or none"
        )

    canon_id = field_value(fields, "Canon ID")
    if canon_id:
        if canon_id == TEMPLATE_ID:
            errors.append(
                f"{rel}: field 'Canon ID' must not be CHR-000 (template placeholder)"
            )
        elif not ID_RE.fullmatch(canon_id):
            errors.append(
                f"{rel}: field 'Canon ID' value '{canon_id}' must look like CHR-001"
            )
        elif canon_id in seen_ids:
            errors.append(
                f"{rel}: field 'Canon ID' value '{canon_id}' is a duplicate "
                f"(also in {seen_ids[canon_id]})"
            )
        else:
            seen_ids[canon_id] = rel

    title = title_of(text)
    check_file_name(rel, path, title, canon_id, errors)
    check_changelog(rel, path.stem, canon_id, changelog_text, errors)


def check_faction(root, path, changelog_text, errors):
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    fields = parse_fields(text)
    check_required_fields(fields, rel, FACTION_FIELDS, errors)
    title = title_of(text)
    check_file_name(rel, path, title, "", errors)
    check_changelog(rel, path.stem, "", changelog_text, errors)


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
        check_faction(root, path, changelog_text, errors)

    if errors:
        print(f"{len(errors)} problem(s):")
        for error in errors:
            print(" -", error)
        sys.exit(1)
    print("OK: canon entries passed all checks")


if __name__ == "__main__":
    main()
