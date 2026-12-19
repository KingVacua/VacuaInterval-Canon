#!/usr/bin/env python3
"""Turn a New canon entry issue form into a draft entry and a pull request.

The workflow `.github/workflows/canon-from-issue.yml` runs this script when an
issue form is opened or the `canon-entry` label is added. It reads the issue
body, checks the answers, builds one new entry file from the repo template,
adds one CANON-CHANGELOG.md section, runs the existing checks on a local
commit, then creates a branch named for the issue, opens a pull request and
comments on the issue.

Hard rules:
- the entry status is always draft and never LOCKED;
- an answer left empty is written as OPEN and listed in the pull request,
  except timeline Date, Order and Caused by fields, which are left out;
- an existing entry file is never changed;
- a missing required value, an existing name or a failed check gets one plain
  comment on the issue and opens nothing.

Plain Python 3, no third-party packages.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import canon_index
import entry_check
import safe_files
from safe_files import CheckError

OWNER = "KingVacua"
BOT_ACTOR = "github-actions[bot]"
BRANCH_PREFIX = "canon-entry-issue-"
FORM_LABEL = "canon-entry"
BASE_BRANCH = "main"
STATUS_DRAFT = "draft"
OPEN = "OPEN"
CHANGELOG_NAME = "CANON-CHANGELOG.md"
API = "https://api.github.com"
MAX_FIELD_LENGTH = 4000

TYPE_CHOICES = ("character", "faction", "place", "timeline event")
SCOPES = ("shared", "book-only", "game-only")
CLASSES = ("Vanguard", "Weaver", "Sentinel", "Cipher", "none")
ENTRY_SPECS = {
    "character": {
        "template": Path("characters/_TEMPLATE.md"),
        "template_label": "characters/_TEMPLATE.md",
        "folder": "characters",
        "prefix": "CHR",
        "fields": entry_check.CHARACTER_FIELDS,
        "answer_keys": {
            "scope": "scope",
            "alias / title": "alias",
            "role in the story": "role",
            "playable class (if any)": "playable_class",
        },
    },
    "faction": {
        "template": Path("templates/faction.md"),
        "template_label": "templates/faction.md",
        "folder": "factions",
        "prefix": "FCT",
        "fields": entry_check.FACTION_FIELDS,
        "answer_keys": {
            "ideology": "ideology",
            "leadership": "leadership",
            "territory": "territory",
            "allies": "allies",
            "enemies": "enemies",
            "characters that belong to it": "characters_belong",
        },
    },
    "place": {
        "template": Path("templates/place.md"),
        "template_label": "templates/place.md",
        "folder": "places",
        "prefix": "PLC",
        "fields": entry_check.PLACE_FIELDS,
        "answer_keys": {
            "scope": "scope",
            "alias / title": "alias",
            "role in the story": "role",
            "territory": "territory",
        },
    },
    "timeline event": {
        "template": Path("templates/timeline-event.md"),
        "template_label": "templates/timeline-event.md",
        "folder": "timeline",
        "prefix": "EVT",
        "fields": entry_check.TIMELINE_EVENT_FIELDS,
        "answer_keys": {
            "scope": "scope",
            "alias / title": "alias",
            "role in the story": "role",
            "date": "date",
            "order": "order",
            "caused by": "caused_by",
        },
        "omit_blank": ("date", "order", "caused_by"),
    },
}
MISSING_FIELD_NOTES = {
    "place": "The repo has no field yet for place type or size. That "
    "information is marked OPEN until a field exists.",
}

FORM_HEADINGS = {
    "type": "type",
    "name": "name",
    "summary": "summary",
    "scope": "scope",
    "playable class (if any)": "playable_class",
    "alias / title": "alias",
    "role in the story": "role",
    "date": "date",
    "order": "order",
    "caused by": "caused_by",
    "ideology": "ideology",
    "leadership": "leadership",
    "territory": "territory",
    "allies": "allies",
    "enemies": "enemies",
    "characters that belong to it": "characters_belong",
    "draft": "draft",
}

FIELD_LABELS = {
    "type": "Type",
    "name": "Name",
    "summary": "Summary",
    "scope": "Scope",
    "playable_class": "Playable class (if any)",
    "alias": "Alias / title",
    "role": "Role in the story",
    "date": "Date",
    "order": "Order",
    "caused_by": "Caused by",
    "ideology": "Ideology",
    "leadership": "Leadership",
    "territory": "Territory",
    "allies": "Allies",
    "enemies": "Enemies",
    "characters_belong": "Characters that belong to it",
    "draft": "Draft",
}

FACTION_ANSWER_KEYS = {
    "ideology": "ideology",
    "leadership": "leadership",
    "territory": "territory",
    "allies": "allies",
    "enemies": "enemies",
    "characters that belong to it": "characters_belong",
}

FIELD_RE = re.compile(
    r"^(\s*(?:[-*]\s*)?)([A-Za-z][A-Za-z0-9 /(),.\-]*?):\s*(.*?)\s*$"
)
HEADING_RE = re.compile(r"^###\s+(.+?)\s*$")
DATED_HEADING_RE = re.compile(r"^##\s+\d{4}-\d{2}-\d{2}(?:\s.*)?$")
STEP_FILES = (
    ("entry check", "scripts/entry_check.py", False),
    ("changelog check", "scripts/changelog_check.py", False),
    ("canon index check", "scripts/canon_index_check.py", False),
    ("pairing check", "scripts/pairing_check.py", True),
    ("role check", "scripts/roles_check.py", True),
    ("ci check", "scripts/ci_check.py", True),
)


class Refusal(Exception):
    """The form cannot be used; the issue gets one plain comment."""


def parse_form_body(body):
    """Return (is_form, answers) for an issue form body."""
    if not isinstance(body, str) or not body.strip():
        return False, {}
    sections = []
    heading = None
    lines = []
    for line in body.splitlines():
        match = HEADING_RE.match(line)
        if match:
            if heading is not None:
                sections.append((heading, lines))
            heading = match.group(1).strip()
            lines = []
        elif heading is not None:
            lines.append(line)
    if heading is not None:
        sections.append((heading, lines))
    known = {
        heading.casefold()
        for heading, _ in sections
        if heading.casefold() in FORM_HEADINGS
    }
    if len(known) < 2:
        return False, {}
    answers = {}
    for heading, lines in sections:
        key = FORM_HEADINGS.get(heading.casefold())
        if not key:
            continue
        raw = "\n".join(lines).strip()
        if raw.casefold() == "_no response_":
            raw = ""
        if key in answers:
            answers["__duplicate__"] = FIELD_LABELS.get(key, key)
            continue
        answers[key] = raw
    return True, answers


def draft_ticked(raw):
    return bool(re.search(r"(?m)^\s*-\s*\[[xX]\]\s+", raw or ""))


def _safe_entry_text(root_abs, path):
    rel = path.relative_to(root_abs).as_posix()
    try:
        return safe_files.read_text_file(root_abs, path, rel)
    except CheckError as exc:
        raise Refusal(str(exc)) from exc


def _entry_paths(root_abs, folder):
    try:
        paths, errors = safe_files.scan_entries(root_abs, folder)
    except CheckError as exc:
        raise Refusal(str(exc)) from exc
    if errors:
        raise Refusal(errors[0])
    return paths


def existing_entries(root):
    root_abs = Path(root).resolve()
    found = []
    for folder in ("characters", "factions", "places", "timeline"):
        for path in _entry_paths(root_abs, folder):
            text = _safe_entry_text(root_abs, path)
            title = entry_check.title_of(text).strip() or path.stem
            found.append(
                (path.relative_to(root_abs).as_posix(), title, path.stem)
            )
    return found


def find_duplicate(root, name):
    target_slug = entry_check.slug(name)
    for rel, title, stem in existing_entries(root):
        if name.casefold() == title.casefold():
            return rel
        if target_slug and (
            target_slug == entry_check.slug(title)
            or target_slug == stem.casefold()
        ):
            return rel
    return None


def next_canon_id(root, prefix, folder_name):
    root_abs = Path(root).resolve()
    folder = root_abs / folder_name
    used = set()
    id_re = re.compile(rf"^Canon ID:\s*{prefix}-(\d{{3}})\s*$", re.M)
    for path in _entry_paths(root_abs, folder_name):
        text = _safe_entry_text(root_abs, path)
        for match in id_re.finditer(text):
            number = int(match.group(1))
            if number > 0:
                used.add(number)
        stem_match = re.fullmatch(rf"{prefix}-(\d{{3}})", path.stem)
        if stem_match:
            used.add(int(stem_match.group(1)))
    number = max(used) + 1 if used else 1
    while number <= 999 and (
        number in used
        or (folder / f"{prefix}-{number:03d}.md").exists()
        or (folder / f"{prefix}-{number:03d}.md").is_symlink()
    ):
        number += 1
    if number > 999:
        raise Refusal(
            f"no free Canon ID is left ({prefix}-001 to {prefix}-999 are used)."
        )
    return f"{prefix}-{number:03d}"


def render_from_template(
    template_text,
    name,
    canon_id,
    fields,
    allowed_labels,
    answer_keys,
    omit_blank=(),
):
    lines = []
    empty = []
    known = (
        {label.casefold() for label in allowed_labels}
        | {key.casefold() for key in answer_keys}
        | {"name", "status", "canon id"}
    )
    for raw_line in template_text.splitlines():
        if raw_line.startswith("# "):
            lines.append(f"# {name}")
            continue
        if raw_line.startswith("## "):
            lines.append(raw_line)
            continue
        match = FIELD_RE.match(raw_line)
        if match:
            prefix, label, _old = match.groups()
            label = label.strip()
            key = label.casefold()
            if key not in known:
                continue
            if key == "name":
                value = name
            elif key == "status":
                value = STATUS_DRAFT
            elif key == "canon id":
                value = canon_id
            else:
                answer_key = answer_keys.get(key)
                answer = fields.get(answer_key, "").strip() if answer_key else ""
                if answer:
                    value = answer
                elif answer_key in omit_blank:
                    continue
                else:
                    value = OPEN
                    empty.append(label)
            lines.append(f"{prefix}{label}: {value}")
            continue
        if raw_line.strip() == "":
            lines.append("")
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n", empty


def timeline_ids(root):
    root_abs = Path(root).resolve()
    ids = set()
    for path in _entry_paths(root_abs, "timeline"):
        text = _safe_entry_text(root_abs, path)
        fields = entry_check.parse_fields(text)
        canon_id = entry_check.field_value(fields, "Canon ID").strip()
        if canon_id and canon_id != "EVT-000":
            ids.add(canon_id)
    return ids


def plan_changelog(text, today, entry_path, canon_id, entry_type):
    if canon_id:
        change = f"Added {entry_path} for {canon_id}."
    else:
        change = f"Added {entry_path}."
    section = "\n".join(
        [
            f"## {today}",
            f"- Date: {today}",
            f"- Change: {change}",
            "- Affects comic: none yet",
            "- Affects game: none yet",
            "- Approved by: pending review",
        ]
    )
    out = []
    inserted = False
    for line in text.splitlines():
        if not inserted and DATED_HEADING_RE.match(line):
            out.extend(section.splitlines())
            out.append("")
            inserted = True
        out.append(line)
    if not inserted:
        while out and out[-1].strip() == "":
            out.pop()
        if out:
            out.append("")
        out.extend(section.splitlines())
    return "\n".join(out).rstrip("\n") + "\n"


def value_of(answers, key):
    return (answers.get(key) or "").strip()


def value_error(value, label):
    if "\n" in value or "\r" in value:
        return f"field '{label}' must be one line."
    if len(value) > MAX_FIELD_LENGTH:
        return (
            f"field '{label}' is too long "
            f"(limit {MAX_FIELD_LENGTH} characters)."
        )
    for ch in value:
        if unicodedata.category(ch) in safe_files.BLOCKED_CATEGORIES:
            return (
                f"field '{label}' contains a control or invisible character."
            )
    return None


def required_text(answers, key):
    label = FIELD_LABELS[key]
    value = value_of(answers, key)
    if not value:
        raise Refusal(f"required field '{label}' is missing or empty.")
    problem = value_error(value, label)
    if problem:
        raise Refusal(problem)
    return value


def plan_entry(root, answers, today=None):
    root = Path(root)
    entry_type = value_of(answers, "type").casefold()
    if not entry_type:
        raise Refusal("required field 'Type' is missing or empty.")
    if "\n" in entry_type or "\r" in entry_type:
        raise Refusal("field 'Type' must be one line.")
    if entry_type not in TYPE_CHOICES:
        raise Refusal(
            "field 'Type' must be character, faction, place or timeline event."
        )
    name = required_text(answers, "name")
    summary = required_text(answers, "summary")
    if not draft_ticked(answers.get("draft")):
        raise Refusal(
            "tick the draft checkbox to confirm this entry is a draft."
        )
    name_slug = entry_check.slug(name)
    if not name_slug:
        raise Refusal("field 'Name' must contain at least one letter or number.")

    if entry_type == "faction":
        for key in FACTION_ANSWER_KEYS.values():
            value = value_of(answers, key)
            if value:
                problem = value_error(value, FIELD_LABELS[key])
                if problem:
                    raise Refusal(problem)
    else:
        scope = value_of(answers, "scope")
        if not scope:
            raise Refusal("required field 'Scope' is missing or empty.")
        problem = value_error(scope, "Scope")
        if problem:
            raise Refusal(problem)
        if scope not in SCOPES:
            raise Refusal(
                "field 'Scope' must be shared, book-only or game-only."
            )
        if entry_type == "character":
            playable = value_of(answers, "playable_class")
            if not playable:
                raise Refusal(
                    "required field 'Playable class (if any)' is missing or "
                    "empty."
                )
            problem = value_error(playable, "Playable class (if any)")
            if problem:
                raise Refusal(problem)
            if playable not in CLASSES:
                raise Refusal(
                    "field 'Playable class (if any)' must be Vanguard, Weaver, "
                    "Sentinel, Cipher or none."
                )
        optional_keys = {
            "character": ("alias", "role"),
            "place": ("alias", "role", "territory"),
            "timeline event": (
                "alias",
                "role",
                "date",
                "order",
                "caused_by",
            ),
        }[entry_type]
        for key in optional_keys:
            value = value_of(answers, key)
            if value:
                problem = value_error(value, FIELD_LABELS[key])
                if problem:
                    raise Refusal(problem)

    duplicate = find_duplicate(root, name)
    if duplicate:
        raise Refusal(f"the name '{name}' already exists ({duplicate}).")

    if today is None:
        today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    try:
        today = dt.date.fromisoformat(today).isoformat()
    except (TypeError, ValueError):
        raise Refusal("the date is not a real date.")

    spec = ENTRY_SPECS[entry_type]
    root_abs = root.resolve()
    template_path = root_abs / spec["template"]
    if not template_path.is_file():
        raise Refusal(f"{spec['template_label']} is missing.")
    try:
        template_text = safe_files.read_text_file(
            root_abs, template_path, spec["template_label"]
        )
    except CheckError as exc:
        raise Refusal(str(exc)) from exc
    canon_id = next_canon_id(root_abs, spec["prefix"], spec["folder"])
    if entry_type == "faction" and not re.fullmatch(r"FCT-(?!000)\d{3}", canon_id):
        raise Refusal(
            "a faction draft needs a valid Canon ID like FCT-001."
        )
    if entry_type == "timeline event":
        event_date = value_of(answers, "date")
        if event_date and not entry_check.valid_event_date(event_date):
            raise Refusal(
                "field 'Date' must be a date as YYYY-MM-DD or a year "
                f"(got '{event_date}')."
            )
        event_order = value_of(answers, "order")
        if event_order and not entry_check.valid_event_order(event_order):
            raise Refusal(
                f"field 'Order' must be a whole number (got '{event_order}')."
            )
        caused_by = value_of(answers, "caused_by")
        if caused_by:
            if (
                not entry_check.EVENT_ID_RE.fullmatch(caused_by)
                or caused_by == "EVT-000"
            ):
                raise Refusal(
                    "field 'Caused by' must be an EVT-### of another event "
                    f"(got '{caused_by}')."
                )
            if caused_by == canon_id:
                raise Refusal(
                    "field 'Caused by' must name another event, not "
                    f"{caused_by}."
                )
            if caused_by not in timeline_ids(root):
                raise Refusal(
                    f"field 'Caused by' names {caused_by}, which is not an "
                    "existing timeline event."
                )
    entry_path = Path(spec["folder"]) / f"{canon_id}.md"
    if (root_abs / entry_path).exists() or (root_abs / entry_path).is_symlink():
        raise Refusal(
            f"the entry file '{entry_path.as_posix()}' already exists."
        )
    fields = {
        key: value_of(answers, key)
        for key in spec["answer_keys"].values()
    }
    entry_text, empty_fields = render_from_template(
        template_text,
        name,
        canon_id,
        fields,
        spec["fields"],
        spec["answer_keys"],
        omit_blank=spec.get("omit_blank", ()),
    )
    if entry_type == "faction":
        id_match = re.search(r"^Canon ID:\s*(\S+)\s*$", entry_text, re.M)
        if (
            not id_match
            or id_match.group(1) != canon_id
            or not re.fullmatch(r"FCT-(?!000)\d{3}", id_match.group(1))
        ):
            raise Refusal(
                "a faction draft needs a valid Canon ID like FCT-001 "
                "(add Canon ID: FCT-### to templates/faction.md)."
            )

    if len(entry_text.encode("utf-8")) > safe_files.MAX_FILE_BYTES:
        raise Refusal("the generated entry is too large.")
    changelog_path = root_abs / CHANGELOG_NAME
    if not changelog_path.is_file():
        raise Refusal("CANON-CHANGELOG.md is missing.")
    try:
        existing_changelog = safe_files.read_text_file(
            root_abs, changelog_path, CHANGELOG_NAME
        )
    except CheckError as exc:
        raise Refusal(str(exc)) from exc
    changelog_text = plan_changelog(
        existing_changelog,
        today,
        entry_path.as_posix(),
        canon_id,
        entry_type,
    )
    return {
        "type": entry_type,
        "name": name,
        "summary": summary,
        "path": entry_path.as_posix(),
        "entry_text": entry_text,
        "changelog_text": changelog_text,
        "empty_fields": empty_fields,
        "canon_id": canon_id,
        "today": today,
    }


def pull_request_body(plan, issue_number, check_names):
    lines = [
        f"Draft canon entry from issue #{issue_number}.",
        "",
        f"- Type: {plan['type']}",
        f"- Name: {plan['name']}",
        f"- File: {plan['path']}",
        f"- Changelog: {CHANGELOG_NAME}",
        f"- Summary: {plan['summary']}",
        "- Status: draft",
        "",
    ]
    empty = plan["empty_fields"]
    if empty:
        lines.append("Fields left empty and written as OPEN:")
        lines.extend(f"- {label}" for label in empty)
    else:
        lines.append("Fields left empty: none.")
    note = MISSING_FIELD_NOTES.get(plan["type"])
    if note:
        lines.append("")
        lines.append("Note: " + note)
    lines.append("")
    lines.append("Checks passed: " + ", ".join(check_names) + ".")
    return "\n".join(lines) + "\n"


def git(root, *args):
    command = [
        "git",
        "-c",
        "user.name=canon-form-bot",
        "-c",
        "user.email=canon-form-bot@invalid",
        *args,
    ]
    result = subprocess.run(
        command,
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            "git failed: " + (detail or f"exit {result.returncode}")
        )
    return result.stdout.strip()


def local_commit(root, plan, issue_number):
    base_sha = git(root, "rev-parse", "HEAD")
    git(
        root,
        "add",
        "--",
        plan["path"],
        CHANGELOG_NAME,
        canon_index.INDEX_REL.as_posix(),
    )
    git(
        root,
        "commit",
        "-q",
        "-m",
        f"Add canon entry from issue #{issue_number}",
    )
    return base_sha


def compact(text, limit=1200):
    text = " ".join(
        line.strip() for line in (text or "").splitlines() if line.strip()
    )
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text


def run_checks(root, base_sha):
    for name, script, needs_base in STEP_FILES:
        if not (root / script).is_file():
            return name, f"{script} is missing"
        env = os.environ.copy()
        command = [sys.executable, script]
        if name == "role check":
            command.extend(["--actor", BOT_ACTOR])
            env["ACTOR"] = BOT_ACTOR
        if needs_base:
            env["BASE_SHA"] = base_sha
        else:
            env.pop("BASE_SHA", None)
        result = subprocess.run(
            command,
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            output = (result.stdout or result.stderr or "").strip()
            if not output:
                output = f"exit {result.returncode}"
            return name, output
    return None, ""


class GitHubError(RuntimeError):
    """A GitHub API call failed."""


class GitHub:
    """Small GitHub API client. The token stays in a header, never in argv."""

    def __init__(self, token, base=API):
        if not token:
            raise ValueError("token is missing")
        self.token = token
        self.base = base.rstrip("/")

    def request(self, method, path, data=None):
        body = None if data is None else json.dumps(data).encode("utf-8")
        request = urllib.request.Request(
            self.base + path,
            data=body,
            method=method,
            headers={
                "Authorization": "Bearer " + self.token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "kingvacua-canon-form",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as error:
            if error.code == 404 and method == "GET":
                return None
            detail = ""
            try:
                detail = error.read().decode("utf-8", "replace")
            except OSError:
                pass
            raise GitHubError(
                f"HTTP {error.code} on {method} {path}: {detail}"
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise GitHubError(
                f"network error on {method} {path}: {error}"
            ) from error

    def branch_exists(self, repo, branch):
        ref = urllib.parse.quote(branch, safe="")
        return (
            self.request("GET", f"/repos/{repo}/git/ref/heads/{ref}")
            is not None
        )

    def commit_files(self, repo, branch, base_sha, files, message):
        commit = self.request("GET", f"/repos/{repo}/git/commits/{base_sha}")
        if not isinstance(commit, dict) or "tree" not in commit:
            raise GitHubError("base commit not found: " + base_sha)
        base_tree = commit["tree"]["sha"]
        entries = []
        for path in sorted(files):
            blob = self.request(
                "POST",
                f"/repos/{repo}/git/blobs",
                {"content": files[path], "encoding": "utf-8"},
            )
            entries.append(
                {
                    "path": path,
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob["sha"],
                }
            )
        tree = self.request(
            "POST",
            f"/repos/{repo}/git/trees",
            {"base_tree": base_tree, "tree": entries},
        )
        new_commit = self.request(
            "POST",
            f"/repos/{repo}/git/commits",
            {
                "message": message,
                "tree": tree["sha"],
                "parents": [base_sha],
            },
        )
        self.request(
            "POST",
            f"/repos/{repo}/git/refs",
            {"ref": "refs/heads/" + branch, "sha": new_commit["sha"]},
        )
        return new_commit

    def open_pull_request(self, repo, head, base, title, body):
        return self.request(
            "POST",
            f"/repos/{repo}/pulls",
            {"head": head, "base": base, "title": title, "body": body},
        )

    def comment_issue(self, repo, number, body):
        return self.request(
            "POST",
            f"/repos/{repo}/issues/{number}/comments",
            {"body": body},
        )


def _restore_bytes(path, data):
    try:
        if data is None:
            if path.exists() or path.is_symlink():
                path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    except OSError:
        pass


def _rollback(
    root_abs,
    entry_path,
    changelog_path,
    changelog_bytes,
    index_path,
    index_bytes,
    head_before,
):
    try:
        current = git(root_abs, "rev-parse", "HEAD")
    except RuntimeError:
        current = head_before
    if current != head_before:
        subprocess.run(
            ["git", "reset", "--mixed", "--quiet", head_before],
            cwd=root_abs,
            capture_output=True,
            text=True,
            check=False,
        )
    _restore_bytes(entry_path, None)
    _restore_bytes(changelog_path, changelog_bytes)
    _restore_bytes(index_path, index_bytes)


def process_issue(root, event, github, repo=None, owner=OWNER, today=None):
    root = Path(root)
    if not isinstance(event, dict):
        return "ignored: event is not an object"
    action = event.get("action")
    if action not in ("opened", "labeled"):
        return "ignored: action is not opened or labeled"
    issue = event.get("issue")
    if not isinstance(issue, dict):
        return "ignored: no issue in event"
    if action == "labeled":
        label = event.get("label")
        label_name = label.get("name") if isinstance(label, dict) else None
        if label_name != FORM_LABEL:
            return "ignored: label is not canon-entry"
    is_form, answers = parse_form_body(issue.get("body"))
    if not is_form:
        return "ignored: issue body is not the canon entry form"
    number = issue.get("number")
    if not isinstance(number, int) or isinstance(number, bool) or number <= 0:
        return "ignored: issue number is missing"
    if repo is None:
        repository = event.get("repository")
        event_repo = (
            repository.get("full_name")
            if isinstance(repository, dict)
            else ""
        )
        if not isinstance(event_repo, str):
            event_repo = ""
        repo = event_repo or os.environ.get("GITHUB_REPOSITORY", "")
    if not isinstance(repo, str) or not repo.strip():
        raise RuntimeError("repository name is missing")
    repo = repo.strip()
    user = issue.get("user")
    login = user.get("login") if isinstance(user, dict) else ""
    if not isinstance(login, str):
        login = ""
    login = login.strip()
    owner_name = owner.strip() if isinstance(owner, str) else OWNER
    if not owner_name or login.casefold() != owner_name.casefold():
        github.comment_issue(
            repo,
            number,
            f"Cannot add canon entry: only {owner_name} can add canon entries "
            "with this form.",
        )
        return "refused: not the owner"
    if answers.get("__duplicate__"):
        label = answers["__duplicate__"]
        github.comment_issue(
            repo,
            number,
            f"Cannot add canon entry: field '{label}' appears more than once.",
        )
        return "refused: duplicate field"
    try:
        plan = plan_entry(root, answers, today)
    except Refusal as error:
        github.comment_issue(
            repo, number, f"Cannot add canon entry: {error}"
        )
        return f"refused: {error}"
    branch = f"{BRANCH_PREFIX}{number}"
    if github.branch_exists(repo, branch):
        github.comment_issue(
            repo,
            number,
            "Cannot add canon entry: a pull request already exists for this "
            "issue.",
        )
        return "refused: branch already exists"
    root_abs = root.resolve()
    entry_file = root_abs / plan["path"]
    if entry_file.exists() or entry_file.is_symlink():
        github.comment_issue(
            repo,
            number,
            f"Cannot add canon entry: the name '{plan['name']}' already exists.",
        )
        return "refused: entry file exists"
    changelog_path = root_abs / CHANGELOG_NAME
    index_path = root_abs / canon_index.INDEX_REL
    try:
        safe_files.checked_write_target(
            root_abs, entry_file, plan["path"], allow_outside=False
        )
        safe_files.checked_write_target(
            root_abs, changelog_path, CHANGELOG_NAME, allow_outside=False
        )
        safe_files.checked_write_target(
            root_abs, index_path, canon_index.INDEX_REL.as_posix(), allow_outside=False
        )
        if index_path.exists() or index_path.is_symlink():
            safe_files.read_text_file(
                root_abs, index_path, canon_index.INDEX_REL.as_posix()
            )
        head_before = git(root_abs, "rev-parse", "HEAD")
        changelog_bytes = changelog_path.read_bytes()
        index_bytes = (
            index_path.read_bytes() if index_path.exists() else None
        )
    except (CheckError, OSError, RuntimeError) as error:
        github.comment_issue(
            repo, number, f"Cannot add canon entry: {error}"
        )
        return f"refused: {error}"
    try:
        entry_file.parent.mkdir(parents=True, exist_ok=True)
        with entry_file.open("x", encoding="utf-8") as handle:
            handle.write(plan["entry_text"])
    except FileExistsError:
        github.comment_issue(
            repo,
            number,
            f"Cannot add canon entry: the name '{plan['name']}' already exists.",
        )
        return "refused: entry file exists"
    except OSError as error:
        _rollback(
            root_abs,
            entry_file,
            changelog_path,
            changelog_bytes,
            index_path,
            index_bytes,
            head_before,
        )
        github.comment_issue(
            repo, number, f"Cannot add canon entry: {error}"
        )
        return f"refused: {error}"
    try:
        changelog_path.write_text(plan["changelog_text"], encoding="utf-8")
        index_text = canon_index.build_index_text(root_abs, plan["today"])
        safe_files.write_text_file(
            root_abs,
            index_path,
            canon_index.INDEX_REL.as_posix(),
            index_text,
            allow_outside=False,
        )
    except (CheckError, OSError, ValueError) as error:
        _rollback(
            root_abs,
            entry_file,
            changelog_path,
            changelog_bytes,
            index_path,
            index_bytes,
            head_before,
        )
        github.comment_issue(
            repo, number, f"Cannot add canon entry: {error}"
        )
        return f"refused: {error}"
    try:
        base_sha = local_commit(root_abs, plan, number)
    except RuntimeError as error:
        _rollback(
            root_abs,
            entry_file,
            changelog_path,
            changelog_bytes,
            index_path,
            index_bytes,
            head_before,
        )
        github.comment_issue(
            repo, number, f"Cannot add canon entry: {error}"
        )
        return f"refused: {error}"
    check_name, reason = run_checks(root_abs, base_sha)
    if check_name:
        _rollback(
            root_abs,
            entry_file,
            changelog_path,
            changelog_bytes,
            index_path,
            index_bytes,
            head_before,
        )
        message = (
            f"Cannot add canon entry: {check_name} failed: {compact(reason)}"
        )
        github.comment_issue(repo, number, message)
        return f"refused: {check_name} failed"
    check_names = [name for name, _script, _base in STEP_FILES]
    files = {
        plan["path"]: plan["entry_text"],
        CHANGELOG_NAME: plan["changelog_text"],
        canon_index.INDEX_REL.as_posix(): index_text,
    }
    try:
        github.commit_files(
            repo,
            branch,
            base_sha,
            files,
            f"Add canon entry from issue #{number}",
        )
        pr_title = f"Draft canon entry: {plan['name']} (issue #{number})"
        pr = github.open_pull_request(
            repo,
            head=branch,
            base=BASE_BRANCH,
            title=pr_title,
            body=pull_request_body(plan, number, check_names),
        )
    except Exception as error:  # noqa: BLE001 - keep the local repo untouched
        _rollback(
            root_abs,
            entry_file,
            changelog_path,
            changelog_bytes,
            index_path,
            index_bytes,
            head_before,
        )
        github.comment_issue(
            repo, number, f"Cannot add canon entry: {compact(str(error))}"
        )
        return f"refused: {error}"
    link = ""
    if isinstance(pr, dict):
        link = pr.get("html_url") or pr.get("url") or ""
    github.comment_issue(
        repo, number, f"Draft pull request ready: {link}"
    )
    return f"opened: {link}"


def main(argv=None):
    parser = safe_files.PlainArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument(
        "--event",
        default=os.environ.get("GITHUB_EVENT_PATH", ""),
        help="path to the GitHub event JSON file",
    )
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY", ""),
        help="repository owner/name",
    )
    parser.add_argument(
        "--date",
        default=None,
        help="changelog date in YYYY-MM-DD form",
    )
    args = parser.parse_args(argv)
    if not args.event:
        safe_files.plain_error("GITHUB_EVENT_PATH is not set.")
        return 1
    try:
        event_path = Path(args.event)
        if not event_path.exists():
            raise OSError("file is missing")
        if not event_path.is_file():
            raise OSError("is not a regular file")
        if event_path.stat().st_size > safe_files.MAX_FILE_BYTES:
            raise OSError("file is too large")
        event = json.loads(event_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        safe_files.plain_error(f"cannot read event file: {error}")
        return 1
    if not Path(args.root).is_dir():
        safe_files.plain_error(f"repository root {args.root} does not exist")
        return 1
    if args.date is not None:
        try:
            dt.date.fromisoformat(args.date)
        except (TypeError, ValueError):
            safe_files.plain_error("the date is not a real date.")
            return 1
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if not token:
        safe_files.plain_error("GH_TOKEN is not set.")
        return 1
    try:
        result = process_issue(
            Path(args.root),
            event,
            GitHub(token),
            repo=args.repo or None,
            today=args.date,
        )
    except Exception as error:  # noqa: BLE001 - report the failure plainly
        safe_files.plain_error(str(error))
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    main()
