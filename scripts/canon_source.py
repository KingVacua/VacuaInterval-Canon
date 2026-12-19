#!/usr/bin/env python3
"""Strict reader, writer and safe report for the shared canon source.

The source is either a JSON document or a Markdown document with JSON front
matter and explicit section markers. Reads are bounded. Writes are atomic and
refuse any change to a LOCKED section. Reports contain only safe identifiers,
counts and a digest, never titles, bodies, paths, tokens or email addresses.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import safe_files  # noqa: E402

MARKER = "VACUA-CANON-SOURCE"
MAX_SOURCE_BYTES = 1_048_576
MAX_SECTIONS = 1000
MAX_TITLE_CHARS = 200
MAX_OWNER_CHARS = 200
MAX_BODY_CHARS = 100_000
MAX_SOURCE_LINE = 4096

ID_RE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+")
SECTION_MARKER_RE = re.compile(
    r"<!-- canon-section id=([A-Z0-9-]+) status=(OPEN|LOCKED) -->"
)
BREAK_RE = re.compile(r"[\r\n]")

FIELDS = ("id", "title", "status", "owner_note", "body")


@dataclass
class Source:
    fmt: str
    sections: list
    newline: str = "\n"
    bom: bool = False
    final_newline: bool = True
    marker: str = MARKER
    version: int = 1


def _safe_label(path, label=None):
    raw = str(label if label is not None else path)
    raw = raw.replace("\\", "/").split("/")[-1] or "source"
    raw = re.sub(r"github_pat_[A-Za-z0-9_]+|gh[pousr]_[A-Za-z0-9_]+", "token", raw)
    raw = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+", "email", raw)
    raw = "".join(
        char
        if 32 <= ord(char) < 127 and char not in "<>\"'`$()[]"
        else "?"
        for char in raw
    )
    return raw[:80] or "source"


def _safe_key(key):
    if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", key):
        return key
    return "unknown"


def _blocked_text(value, allow_newline):
    for char in value:
        if allow_newline and char == "\n":
            continue
        if unicodedata.category(char) in safe_files.BLOCKED_CATEGORIES:
            return True
    return False


def _no_duplicates(label):
    def hook(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise safe_files.CheckError(
                    f"{label}: duplicate field '{_safe_key(key)}'"
                )
            result[key] = value
        return result

    return hook


def _detect_format(text):
    stripped = text.lstrip(" \t\r\n")
    if stripped.startswith("{"):
        return "json"
    if stripped.startswith("---"):
        return "markdown"
    return None


def _validate_sections(raw_sections, label):
    if len(raw_sections) > MAX_SECTIONS:
        raise safe_files.CheckError(
            f"{label}: too many sections ({len(raw_sections)}; "
            f"limit {MAX_SECTIONS})"
        )
    sections = []
    seen = {}
    for index, raw in enumerate(raw_sections, start=1):
        where = f"section {index}"
        if type(raw) is not dict:
            raise safe_files.CheckError(
                f"{label}: {where} must be an object"
            )
        for key in raw:
            if key not in FIELDS:
                raise safe_files.CheckError(
                    f"{label}: {where}: unknown field '{_safe_key(key)}'"
                )
        for key in FIELDS:
            if key not in raw:
                raise safe_files.CheckError(
                    f"{label}: {where}: missing required field '{key}'"
                )
            if type(raw[key]) is not str:
                raise safe_files.CheckError(
                    f"{label}: {where}: field '{key}' must be a string"
                )
        ident = raw["id"]
        if not ID_RE.fullmatch(ident) or len(ident) > 64:
            raise safe_files.CheckError(f"{label}: {where}: id is invalid")
        if ident in seen:
            raise safe_files.CheckError(
                f"{label}: duplicate id '{ident}'"
            )
        seen[ident] = index
        title = raw["title"]
        if not title.strip():
            raise safe_files.CheckError(
                f"{label}: section {ident}: title is blank"
            )
        if len(title) > MAX_TITLE_CHARS:
            raise safe_files.CheckError(
                f"{label}: section {ident}: title is too long "
                f"(limit {MAX_TITLE_CHARS} chars)"
            )
        if BREAK_RE.search(title):
            raise safe_files.CheckError(
                f"{label}: section {ident}: title must be one line"
            )
        if _blocked_text(title, allow_newline=False):
            raise safe_files.CheckError(
                f"{label}: section {ident}: title contains a control or "
                "invisible character"
            )
        status = raw["status"]
        if status not in ("OPEN", "LOCKED"):
            raise safe_files.CheckError(
                f"{label}: section {ident}: status must be OPEN or LOCKED"
            )
        owner_note = raw["owner_note"]
        if len(owner_note) > MAX_OWNER_CHARS:
            raise safe_files.CheckError(
                f"{label}: section {ident}: owner_note is too long "
                f"(limit {MAX_OWNER_CHARS} chars)"
            )
        if BREAK_RE.search(owner_note):
            raise safe_files.CheckError(
                f"{label}: section {ident}: owner_note must be one line"
            )
        if _blocked_text(owner_note, allow_newline=False):
            raise safe_files.CheckError(
                f"{label}: section {ident}: owner_note contains a control "
                "or invisible character"
            )
        if status == "LOCKED" and not owner_note.strip():
            raise safe_files.CheckError(
                f"{label}: section {ident}: LOCKED section needs an owner_note"
            )
        body = raw["body"]
        if len(body) > MAX_BODY_CHARS:
            raise safe_files.CheckError(
                f"{label}: section {ident}: body is too long "
                f"(limit {MAX_BODY_CHARS} chars)"
            )
        if _blocked_text(body, allow_newline=True):
            raise safe_files.CheckError(
                f"{label}: section {ident}: body contains a control or "
                "invisible character"
            )
        sections.append(
            {
                "id": ident,
                "title": title,
                "status": status,
                "owner_note": owner_note,
                "body": body,
            }
        )
    return sections


def _parse_json(normalized, label):
    try:
        data = json.loads(normalized, object_pairs_hook=_no_duplicates(label))
    except safe_files.CheckError:
        raise
    except (json.JSONDecodeError, ValueError, TypeError, RecursionError):
        raise safe_files.CheckError(f"{label}: bad JSON") from None
    if type(data) is not dict:
        raise safe_files.CheckError(
            f"{label}: source must be a JSON object"
        )
    allowed = {"marker", "version", "sections"}
    for key in data:
        if key not in allowed:
            raise safe_files.CheckError(
                f"{label}: unknown field '{_safe_key(key)}'"
            )
    if "marker" not in data:
        raise safe_files.CheckError(f"{label}: document marker is missing")
    if data["marker"] != MARKER:
        raise safe_files.CheckError(f"{label}: document marker is invalid")
    if "version" not in data:
        raise safe_files.CheckError(
            f"{label}: missing required field 'version'"
        )
    if type(data["version"]) is not int or data["version"] != 1:
        raise safe_files.CheckError(
            f"{label}: field 'version' must be 1"
        )
    if "sections" not in data:
        raise safe_files.CheckError(
            f"{label}: missing required field 'sections'"
        )
    if type(data["sections"]) is not list:
        raise safe_files.CheckError(
            f"{label}: field 'sections' must be a list"
        )
    return _validate_sections(data["sections"], label)


def _parse_markdown(normalized, label):
    lines = normalized.split("\n")
    if not lines or lines[0] != "---":
        raise safe_files.CheckError(
            f"{label}: bad Markdown front matter"
        )
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise safe_files.CheckError(
            f"{label}: bad Markdown front matter"
        ) from None
    front = "\n".join(lines[1:end])
    if not front.strip():
        raise safe_files.CheckError(
            f"{label}: bad Markdown front matter"
        )
    try:
        data = json.loads(front, object_pairs_hook=_no_duplicates(label))
    except safe_files.CheckError:
        raise
    except (json.JSONDecodeError, ValueError, TypeError, RecursionError):
        raise safe_files.CheckError(
            f"{label}: bad Markdown front matter"
        ) from None
    if type(data) is not dict:
        raise safe_files.CheckError(
            f"{label}: bad Markdown front matter"
        )
    for key in data:
        if key not in {"marker", "version"}:
            raise safe_files.CheckError(
                f"{label}: unknown front matter field '{_safe_key(key)}'"
            )
    if "marker" not in data:
        raise safe_files.CheckError(f"{label}: document marker is missing")
    if data["marker"] != MARKER:
        raise safe_files.CheckError(f"{label}: document marker is invalid")
    if "version" not in data:
        raise safe_files.CheckError(
            f"{label}: missing required field 'version'"
        )
    if type(data["version"]) is not int or data["version"] != 1:
        raise safe_files.CheckError(
            f"{label}: field 'version' must be 1"
        )
    body_lines = lines[end + 1:]
    starts = []
    for index, line in enumerate(body_lines):
        if "<!-- canon-section" in line:
            if not SECTION_MARKER_RE.fullmatch(line):
                raise safe_files.CheckError(
                    f"{label}: malformed section marker on line "
                    f"{end + 2 + index}"
                )
            starts.append(index)
    for line in body_lines[: starts[0] if starts else len(body_lines)]:
        if line.strip():
            raise safe_files.CheckError(
                f"{label}: unexpected text before first section"
            )
    raw_sections = []
    for position, start in enumerate(starts):
        match = SECTION_MARKER_RE.fullmatch(body_lines[start])
        ident = match.group(1)
        status = match.group(2)
        stop = starts[position + 1] if position + 1 < len(starts) else len(body_lines)
        if start + 1 >= stop or not body_lines[start + 1].startswith("# "):
            raise safe_files.CheckError(
                f"{label}: section {ident}: title line is missing"
            )
        title = body_lines[start + 1][2:]
        if start + 2 >= stop or not body_lines[start + 2].startswith(
            "owner_note:"
        ):
            raise safe_files.CheckError(
                f"{label}: section {ident}: owner_note line is missing"
            )
        owner_note = body_lines[start + 2][len("owner_note:"):].strip()
        body = "\n".join(body_lines[start + 3:stop])
        if body.endswith("\n"):
            body = body[:-1]
        raw_sections.append(
            {
                "id": ident,
                "title": title,
                "status": status,
                "owner_note": owner_note,
                "body": body,
            }
        )
    return _validate_sections(raw_sections, label)


def parse_text(text, label="source", expected_fmt=None):
    """Parse source text into a Source after all bounded checks."""
    label = _safe_label(label)
    if not isinstance(text, str):
        raise safe_files.CheckError(f"{label}: source is not text")
    bom = text.startswith("\ufeff")
    if bom:
        text = text[1:]
    crlf = text.count("\r\n")
    cr = text.count("\r") - crlf
    lf = text.count("\n") - crlf
    if cr:
        raise safe_files.CheckError(
            f"{label}: line endings use a lone carriage return"
        )
    if crlf and lf:
        raise safe_files.CheckError(f"{label}: mixed line endings")
    newline = "\r\n" if crlf else "\n"
    final_newline = text.endswith("\n")
    normalized = text.replace("\r\n", "\n") if crlf else text
    problem = safe_files.text_safety_error(
        normalized, label, max_line=MAX_SOURCE_LINE
    )
    if problem:
        raise safe_files.CheckError(problem)
    fmt = _detect_format(normalized)
    if fmt is None:
        raise safe_files.CheckError(f"{label}: unrecognised source format")
    if expected_fmt is not None and fmt != expected_fmt:
        raise safe_files.CheckError(
            f"{label}: expected {expected_fmt} source"
        )
    if fmt == "json":
        sections = _parse_json(normalized, label)
    else:
        sections = _parse_markdown(normalized, label)
    return Source(
        fmt=fmt,
        sections=sections,
        newline=newline,
        bom=bom,
        final_newline=final_newline,
    )


def load_source(root, path, label=None):
    """Read and parse one bounded source file inside root."""
    label = _safe_label(path, label)
    suffix = Path(str(path)).suffix.lower()
    expected = {".json": "json", ".md": "markdown"}.get(suffix)
    text = safe_files.read_text_file(
        root,
        path,
        label,
        max_bytes=MAX_SOURCE_BYTES,
        check_text=False,
    )
    return parse_text(text, label, expected_fmt=expected)


def render_text(source):
    """Render a Source deterministically in its recorded encoding style."""
    sections = [
        {
            "id": section["id"],
            "title": section["title"],
            "status": section["status"],
            "owner_note": section["owner_note"],
            "body": section["body"],
        }
        for section in source.sections
    ]
    if source.fmt == "json":
        document = {"marker": MARKER, "version": 1, "sections": sections}
        text = json.dumps(document, indent=2, ensure_ascii=True) + "\n"
    else:
        front = json.dumps(
            {"marker": MARKER, "version": 1}, separators=(",", ":")
        )
        lines = ["---", front, "---"]
        for section in sections:
            lines.append(
                f"<!-- canon-section id={section['id']} "
                f"status={section['status']} -->"
            )
            lines.append(f"# {section['title']}")
            lines.append(f"owner_note: {section['owner_note']}")
            lines.extend(section["body"].split("\n"))
        text = "\n".join(lines) + "\n"
    if not source.final_newline and text.endswith("\n"):
        text = text[:-1]
    if source.newline == "\r\n":
        text = text.replace("\n", "\r\n")
    return text


def _assert_locked_unchanged(old_doc, new_doc, label):
    old_map = {section["id"]: section for section in old_doc.sections}
    new_map = {section["id"]: section for section in new_doc.sections}
    for ident, old_section in old_map.items():
        if old_section["status"] != "LOCKED":
            continue
        if ident not in new_map:
            raise safe_files.CheckError(
                f"{label}: LOCKED section {ident} cannot be removed"
            )
        if new_map[ident] != old_section:
            raise safe_files.CheckError(
                f"{label}: LOCKED section {ident} cannot be changed"
            )
    for ident, new_section in new_map.items():
        old_section = old_map.get(ident)
        if new_section["status"] == "LOCKED" and (
            old_section is None or old_section["status"] != "LOCKED"
        ):
            raise safe_files.CheckError(
                f"{label}: only the owner locks canon; cannot set LOCKED "
                f"on {ident}"
            )


def save_source(root, path, new_doc, label=None):
    """Atomically write new_doc over an existing source, guarding LOCKED."""
    label = _safe_label(path, label)
    old_doc = load_source(root, path, label)
    if old_doc.fmt != new_doc.fmt:
        raise safe_files.CheckError(
            f"{label}: source format cannot change"
        )
    _assert_locked_unchanged(old_doc, new_doc, label)
    merged = Source(
        fmt=old_doc.fmt,
        sections=new_doc.sections,
        newline=old_doc.newline,
        bom=old_doc.bom,
        final_newline=old_doc.final_newline,
    )
    text = render_text(merged)
    safe_files.write_text_file(
        root,
        path,
        label,
        text,
        encoding="utf-8-sig" if old_doc.bom else "utf-8",
    )
    return Path(path)


def report_text(source):
    """Return one deterministic safe report line; no content or paths."""
    ordered = sorted(source.sections, key=lambda section: section["id"])
    logical = json.dumps(
        ordered,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    report = {
        "format": "vacua-canon-source",
        "marker": MARKER,
        "section_count": len(ordered),
        "sections": [
            {"id": section["id"], "status": section["status"]}
            for section in ordered
        ],
        "sha256": hashlib.sha256(logical).hexdigest(),
        "version": 1,
    }
    return json.dumps(
        report,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ) + "\n"


def main(argv=None):
    parser = safe_files.PlainArgumentParser(prog="canon_source.py")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check")
    check_parser.add_argument("path")
    write_parser = subparsers.add_parser("write")
    write_parser.add_argument("target")
    write_parser.add_argument("--from", dest="source", required=True)
    args = parser.parse_args(argv)
    root = Path.cwd().resolve()
    try:
        if args.command == "check":
            document = load_source(root, args.path)
            print(report_text(document), end="")
            return 0
        new_doc = load_source(root, args.source)
        old_doc = load_source(root, args.target)
        save_source(root, args.target, new_doc)
        print(report_text(new_doc), end="")
        return 0
    except safe_files.CheckError as exc:
        safe_files.plain_error(exc)
        return 1
    except Exception:
        safe_files.plain_error("source check failed")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
