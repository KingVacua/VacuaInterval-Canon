"""Tests for scripts/canon_from_issue.py, the phone canon entry form."""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "canon_from_issue.py"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]
REPO_NAME = "KingVacua/VacuaInterval-Canon"
DATE = "2026-12-16"

spec = importlib.util.spec_from_file_location("canon_from_issue", SCRIPT)
canon_from_issue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(canon_from_issue)


def git(repo, *args):
    result = subprocess.run(
        GIT + list(args),
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return result.stdout.strip()


class FakeGitHub:
    def __init__(self):
        self.existing_branches = set()
        self.commits = []
        self.pull_requests = []
        self.comments = []

    def branch_exists(self, repo, branch):
        return branch in self.existing_branches

    def commit_files(self, repo, branch, base_sha, files, message):
        self.commits.append(
            {
                "repo": repo,
                "branch": branch,
                "base_sha": base_sha,
                "files": dict(files),
                "message": message,
            }
        )
        self.existing_branches.add(branch)
        return {"sha": "fake-commit"}

    def open_pull_request(self, repo, head, base, title, body):
        self.pull_requests.append(
            {
                "repo": repo,
                "head": head,
                "base": base,
                "title": title,
                "body": body,
            }
        )
        number = len(self.pull_requests)
        return {
            "html_url": f"https://github.com/{repo}/pull/{number}",
            "number": number,
        }

    def comment_issue(self, repo, number, body):
        self.comments.append(
            {"repo": repo, "number": number, "body": body}
        )
        return {"id": len(self.comments)}


def form_body(**overrides):
    values = {
        "Type": "character",
        "Name": "Entry One",
        "Summary": "Placeholder summary",
        "Scope": "shared",
        "Playable class (if any)": "none",
        "Alias / title": "Placeholder alias",
        "Role in the story": "Placeholder role",
        "Date": "",
        "Order": "",
        "Caused by": "",
        "Ideology": "",
        "Leadership": "",
        "Territory": "",
        "Allies": "",
        "Enemies": "",
        "Characters that belong to it": "",
        "Draft": "- [X] This entry is a draft, not LOCKED.",
    }
    for key, value in overrides.items():
        label = key.replace("_", " ")
        for existing in list(values):
            if existing.casefold() == label.casefold():
                label = existing
                break
        values[label] = value
    lines = []
    for label, value in values.items():
        lines.extend([f"### {label}", value if value else "_No response_", ""])
    return "\n".join(lines)


def typed_form_body(entry_type, name, values=None):
    data = {
        "Type": entry_type,
        "Name": name,
        "Summary": "Placeholder summary",
        "Scope": "shared",
        "Playable class (if any)": "",
        "Alias / title": "",
        "Role in the story": "",
        "Ideology": "",
        "Leadership": "",
        "Territory": "",
        "Allies": "",
        "Enemies": "",
        "Characters that belong to it": "",
        "Draft": "- [X] This entry is a draft, not LOCKED.",
    }
    if values:
        data.update(values)
    return form_body(**data)


def make_event(body, number=7, login="KingVacua", action="opened", label=None):
    event = {
        "action": action,
        "issue": {
            "number": number,
            "body": body,
            "user": {"login": login},
        },
        "repository": {"full_name": REPO_NAME},
    }
    if label is not None:
        event["label"] = {"name": label}
    return event


class TestCanonFromIssue(unittest.TestCase):
    def copy_repo(self):
        temp = tempfile.mkdtemp(prefix="canon-form-")
        self.addCleanup(shutil.rmtree, temp, True)
        root = Path(temp) / "repo"
        shutil.copytree(
            REPO,
            root,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        git(root, "init", "-q")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "base")
        base = git(root, "rev-parse", "HEAD")
        return root, base

    @staticmethod
    def run_script(root, script, base=None, actor=None):
        env = os.environ.copy()
        if base is not None:
            env["BASE_SHA"] = base
        if actor is not None:
            env["ACTOR"] = actor
        return subprocess.run(
            [sys.executable, str(root / "scripts" / script)],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_complete_character_form_makes_entry_that_passes_checks(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        event = make_event(form_body())
        result = canon_from_issue.process_issue(
            root, event, github, today=DATE
        )
        self.assertTrue(result.startswith("opened:"), result)
        self.assertEqual(len(github.commits), 1)
        self.assertEqual(len(github.pull_requests), 1)
        self.assertEqual(len(github.comments), 1)
        comment = github.comments[0]["body"]
        self.assertEqual(len(comment.splitlines()), 1, comment)
        self.assertIn(
            "https://github.com/KingVacua/VacuaInterval-Canon/pull/1",
            comment,
        )
        self.assertEqual(
            github.pull_requests[0]["head"], "canon-entry-issue-7"
        )
        self.assertEqual(
            github.pull_requests[0]["base"], "main"
        )
        entry_path = root / "characters" / "CHR-001.md"
        self.assertTrue(entry_path.is_file())
        entry_text = entry_path.read_text(encoding="utf-8")
        self.assertIn("# Entry One", entry_text)
        self.assertIn("Status: draft", entry_text)
        self.assertNotIn("LOCKED", entry_text)
        self.assertIn("Canon ID: CHR-001", entry_text)
        self.assertIn("Scope: shared", entry_text)
        self.assertIn("Playable class (if any): none", entry_text)
        self.assertIn("- Alias / title: Placeholder alias", entry_text)
        self.assertIn("- Role in the story: Placeholder role", entry_text)
        self.assertIn("- Origin: OPEN", entry_text)
        pr_body = github.pull_requests[0]["body"]
        self.assertIn("Origin", pr_body)
        self.assertIn("Fields left empty and written as OPEN", pr_body)
        files = github.commits[0]["files"]
        self.assertIn("characters/CHR-001.md", files)
        self.assertIn("CANON-CHANGELOG.md", files)
        self.assertIn(
            "Added characters/CHR-001.md for CHR-001.",
            files["CANON-CHANGELOG.md"],
        )
        for script in (
            "entry_check.py",
            "changelog_check.py",
            "ci_check.py",
        ):
            check = self.run_script(root, script, base=base)
            self.assertEqual(
                check.returncode, 0, check.stdout + check.stderr
            )
        pairing = self.run_script(root, "pairing_check.py", base=base)
        self.assertEqual(pairing.returncode, 0, pairing.stdout + pairing.stderr)
        roles = self.run_script(
            root,
            "roles_check.py",
            base=base,
            actor="github-actions[bot]",
        )
        self.assertEqual(roles.returncode, 0, roles.stdout + roles.stderr)

    def test_missing_required_field_opens_nothing_and_comments_once(self):
        root, _base = self.copy_repo()
        github = FakeGitHub()
        event = make_event(form_body(Name=""))
        result = canon_from_issue.process_issue(
            root, event, github, today=DATE
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Name", github.comments[0]["body"])
        entries = [
            path
            for path in (root / "characters").glob("*.md")
            if path.name != "_TEMPLATE.md"
        ]
        self.assertEqual(entries, [])

    def test_duplicate_name_opens_nothing(self):
        root, _base = self.copy_repo()
        first = FakeGitHub()
        canon_from_issue.process_issue(
            root, make_event(form_body(), number=7), first, today=DATE
        )
        self.assertEqual(len(first.pull_requests), 1)
        existing = root / "characters" / "CHR-001.md"
        before = existing.read_text(encoding="utf-8")
        second = FakeGitHub()
        result = canon_from_issue.process_issue(
            root,
            make_event(form_body(Summary="Another placeholder"), number=8),
            second,
            today=DATE,
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(second.commits, [])
        self.assertEqual(second.pull_requests, [])
        self.assertEqual(len(second.comments), 1)
        self.assertIn("already exists", second.comments[0]["body"])
        self.assertEqual(existing.read_text(encoding="utf-8"), before)

    def test_faction_uses_its_own_fields(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        body = form_body(
            Type="faction",
            Name="Faction One",
            Summary="Placeholder summary",
            Scope="",
            **{
                "Playable class (if any)": "",
                "Alias / title": "",
                "Role in the story": "",
                "Ideology": "Placeholder ideology",
                "Leadership": "Placeholder leadership",
                "Territory": "Placeholder territory",
                "Allies": "Placeholder allies",
                "Enemies": "",
                "Characters that belong to it": "Placeholder characters",
            },
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=9), github, today=DATE
        )
        self.assertTrue(result.startswith("opened:"), result)
        entry = root / "factions" / "FCT-001.md"
        self.assertTrue(entry.is_file())
        self.assertFalse((root / "factions" / "faction-one.md").exists())
        text = entry.read_text(encoding="utf-8")
        self.assertIn("# Faction One", text)
        self.assertIn("Status: draft", text)
        self.assertIn("Canon ID: FCT-001", text)
        self.assertIn("Name: Faction One", text)
        self.assertIn("Ideology: Placeholder ideology", text)
        self.assertIn("Leadership: Placeholder leadership", text)
        self.assertIn("Territory: Placeholder territory", text)
        self.assertIn("Allies: Placeholder allies", text)
        self.assertIn("Enemies: OPEN", text)
        self.assertIn(
            "Characters that belong to it: Placeholder characters", text
        )
        self.assertNotIn("## Story", text)
        self.assertNotIn("LOCKED", text)
        self.assertIn("Enemies", github.pull_requests[0]["body"])
        self.assertIn(
            "Added factions/FCT-001.md for FCT-001.",
            github.commits[0]["files"]["CANON-CHANGELOG.md"],
        )
        index_text = (root / "docs" / "CANON-INDEX.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("FCT-001 | Faction One | draft", index_text)
        self.assertIn(
            "docs/CANON-INDEX.md", github.commits[0]["files"]
        )
        self.assert_checks_pass(root, base)

    def test_faction_form_without_canon_id_is_refused(self):
        root, _base = self.copy_repo()
        template = root / "templates" / "faction.md"
        no_id_template = "\n".join(
            line
            for line in template.read_text(encoding="utf-8").splitlines()
            if not line.startswith("Canon ID:")
        ) + "\n"
        template.write_text(no_id_template, encoding="utf-8")
        github = FakeGitHub()
        body = form_body(
            Type="faction",
            Name="Faction Two",
            Summary="Placeholder summary",
            Scope="",
            **{
                "Playable class (if any)": "",
                "Alias / title": "",
                "Role in the story": "",
                "Ideology": "Placeholder ideology",
                "Leadership": "",
                "Territory": "",
                "Allies": "",
                "Enemies": "",
                "Characters that belong to it": "",
            },
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=10), github, today=DATE
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Canon ID", github.comments[0]["body"])
        entries = [
            path
            for path in (root / "factions").glob("*.md")
            if path.name.casefold() != "readme.md"
        ]
        self.assertEqual(entries, [])

    def assert_checks_pass(self, root, base):
        for script in (
            "entry_check.py",
            "changelog_check.py",
            "canon_index_check.py",
            "ci_check.py",
        ):
            check = self.run_script(root, script, base=base)
            self.assertEqual(
                check.returncode, 0, check.stdout + check.stderr
            )
        pairing = self.run_script(root, "pairing_check.py", base=base)
        self.assertEqual(pairing.returncode, 0, pairing.stdout + pairing.stderr)
        roles = self.run_script(
            root,
            "roles_check.py",
            base=base,
            actor="github-actions[bot]",
        )
        self.assertEqual(roles.returncode, 0, roles.stdout + roles.stderr)

    def test_complete_place_form_makes_entry_that_passes_checks(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        body = typed_form_body(
            "place",
            "Place One",
            {
                "Alias / title": "Placeholder alias",
                "Role in the story": "Placeholder role",
                "Territory": "Placeholder territory",
            },
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=11), github, today=DATE
        )
        self.assertTrue(result.startswith("opened:"), result)
        entry_path = root / "places" / "PLC-001.md"
        self.assertTrue(entry_path.is_file())
        entry_text = entry_path.read_text(encoding="utf-8")
        self.assertIn("# Place One", entry_text)
        self.assertIn("Status: draft", entry_text)
        self.assertNotIn("LOCKED", entry_text)
        self.assertIn("Canon ID: PLC-001", entry_text)
        self.assertIn("Scope: shared", entry_text)
        self.assertIn("- Alias / title: Placeholder alias", entry_text)
        self.assertIn("- Role in the story: Placeholder role", entry_text)
        self.assertIn("- Territory: Placeholder territory", entry_text)
        self.assertIn("- Origin: OPEN", entry_text)
        for section in (
            "## Story",
            "## Visual direction",
            "## Game mapping",
            "## Continuity notes",
        ):
            self.assertIn(section, entry_text)
        pr_body = github.pull_requests[0]["body"]
        self.assertIn("Origin", pr_body)
        self.assertIn("Fields left empty and written as OPEN", pr_body)
        self.assertIn("place type or size", pr_body)
        files = github.commits[0]["files"]
        self.assertIn("places/PLC-001.md", files)
        self.assertIn(
            "Added places/PLC-001.md for PLC-001.",
            files["CANON-CHANGELOG.md"],
        )
        self.assert_checks_pass(root, base)

    def test_complete_timeline_event_form_makes_entry_that_passes_checks(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        body = typed_form_body(
            "timeline event",
            "Event One",
            {
                "Alias / title": "Placeholder alias",
                "Role in the story": "Placeholder role",
            },
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=12), github, today=DATE
        )
        self.assertTrue(result.startswith("opened:"), result)
        entry_path = root / "timeline" / "EVT-001.md"
        self.assertTrue(entry_path.is_file())
        entry_text = entry_path.read_text(encoding="utf-8")
        self.assertIn("# Event One", entry_text)
        self.assertIn("Status: draft", entry_text)
        self.assertNotIn("LOCKED", entry_text)
        self.assertIn("Canon ID: EVT-001", entry_text)
        self.assertIn("Scope: shared", entry_text)
        self.assertIn("- Alias / title: Placeholder alias", entry_text)
        self.assertIn("- Role in the story: Placeholder role", entry_text)
        self.assertIn("- Origin: OPEN", entry_text)
        self.assertNotIn("Territory", entry_text)
        for section in (
            "## Story",
            "## Visual direction",
            "## Game mapping",
            "## Continuity notes",
        ):
            self.assertIn(section, entry_text)
        self.assertNotIn("Date:", entry_text)
        self.assertNotIn("Order:", entry_text)
        self.assertNotIn("Caused by:", entry_text)
        pr_body = github.pull_requests[0]["body"]
        self.assertIn("Origin", pr_body)
        self.assertNotIn("Caused by", pr_body)
        files = github.commits[0]["files"]
        self.assertIn("timeline/EVT-001.md", files)
        self.assertIn(
            "Added timeline/EVT-001.md for EVT-001.",
            files["CANON-CHANGELOG.md"],
        )
        self.assert_checks_pass(root, base)

    def test_timeline_event_draft_keeps_date_order_and_caused_by(self):
        root, base = self.copy_repo()
        first = FakeGitHub()
        result = canon_from_issue.process_issue(
            root,
            make_event(
                typed_form_body("timeline event", "Event One"), number=21
            ),
            first,
            today=DATE,
        )
        self.assertTrue(result.startswith("opened:"), result)
        github = FakeGitHub()
        body = typed_form_body(
            "timeline event",
            "Event Two",
            {
                "Date": "2021-07-04",
                "Order": "2",
                "Caused by": "EVT-001",
            },
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=22), github, today=DATE
        )
        self.assertTrue(result.startswith("opened:"), result)
        entry_text = (root / "timeline" / "EVT-002.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Date: 2021-07-04", entry_text)
        self.assertIn("Order: 2", entry_text)
        self.assertIn("Caused by: EVT-001", entry_text)
        self.assertEqual(len(github.comments), 1)
        self.assert_checks_pass(root, base)

    def test_timeline_event_wrong_date_is_refused_once(self):
        root, _base = self.copy_repo()
        github = FakeGitHub()
        body = typed_form_body(
            "timeline event", "Event Bad Date", {"Date": "2021-13-40"}
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=23), github, today=DATE
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Date", github.comments[0]["body"])
        entries = [
            path
            for path in (root / "timeline").glob("*.md")
            if path.name.casefold() != "readme.md"
        ]
        self.assertEqual(entries, [])

    def test_timeline_event_wrong_caused_by_is_refused_once(self):
        for value in ("EVT-999", "Event One"):
            with self.subTest(value=value):
                root, _base = self.copy_repo()
                github = FakeGitHub()
                body = typed_form_body(
                    "timeline event",
                    "Event Bad Cause",
                    {"Caused by": value},
                )
                result = canon_from_issue.process_issue(
                    root, make_event(body, number=24), github, today=DATE
                )
                self.assertTrue(result.startswith("refused:"), result)
                self.assertEqual(github.commits, [])
                self.assertEqual(github.pull_requests, [])
                self.assertEqual(len(github.comments), 1)
                self.assertIn("Caused by", github.comments[0]["body"])
                entries = [
                    path
                    for path in (root / "timeline").glob("*.md")
                    if path.name.casefold() != "readme.md"
                ]
                self.assertEqual(entries, [])

    def test_timeline_event_wrong_order_is_refused_once(self):
        root, _base = self.copy_repo()
        github = FakeGitHub()
        body = typed_form_body(
            "timeline event", "Event Bad Order", {"Order": "two"}
        )
        result = canon_from_issue.process_issue(
            root, make_event(body, number=25), github, today=DATE
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Order", github.comments[0]["body"])

    def test_place_missing_scope_opens_nothing_and_comments_once(self):
        root, _base = self.copy_repo()
        github = FakeGitHub()
        body = typed_form_body("place", "Place One", {"Scope": ""})
        result = canon_from_issue.process_issue(
            root, make_event(body, number=13), github, today=DATE
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Scope", github.comments[0]["body"])
        entries = [
            path
            for path in (root / "places").glob("*.md")
            if path.name.casefold() != "readme.md"
        ]
        self.assertEqual(entries, [])

    def test_timeline_event_missing_scope_opens_nothing_and_comments_once(self):
        root, _base = self.copy_repo()
        github = FakeGitHub()
        body = typed_form_body("timeline event", "Event One", {"Scope": ""})
        result = canon_from_issue.process_issue(
            root, make_event(body, number=14), github, today=DATE
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(len(github.comments), 1)
        self.assertIn("Scope", github.comments[0]["body"])
        entries = [
            path
            for path in (root / "timeline").glob("*.md")
            if path.name.casefold() != "readme.md"
        ]
        self.assertEqual(entries, [])

    def test_place_with_all_optional_fields_empty_uses_open_and_passes(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        result = canon_from_issue.process_issue(
            root,
            make_event(typed_form_body("place", "Place Two"), number=15),
            github,
            today=DATE,
        )
        self.assertTrue(result.startswith("opened:"), result)
        entry_text = (root / "places" / "PLC-001.md").read_text(
            encoding="utf-8"
        )
        for label in (
            "Alias / title",
            "Role in the story",
            "Territory",
            "Origin",
            "Reference art path",
            "Must never",
        ):
            self.assertIn(f"- {label}: OPEN", entry_text)
        self.assertIn("Status: draft", entry_text)
        self.assertIn("Scope: shared", entry_text)
        pr_body = github.pull_requests[0]["body"]
        for label in ("Alias / title", "Role in the story", "Territory"):
            self.assertIn(label, pr_body)
        self.assert_checks_pass(root, base)

    def test_timeline_event_with_all_optional_fields_empty_uses_open_and_passes(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        result = canon_from_issue.process_issue(
            root,
            make_event(
                typed_form_body("timeline event", "Event Two"), number=16
            ),
            github,
            today=DATE,
        )
        self.assertTrue(result.startswith("opened:"), result)
        entry_text = (root / "timeline" / "EVT-001.md").read_text(
            encoding="utf-8"
        )
        for label in (
            "Alias / title",
            "Role in the story",
            "Motivation",
            "Origin",
            "Reference art path",
            "Must never",
        ):
            self.assertIn(f"- {label}: OPEN", entry_text)
        self.assertIn("Status: draft", entry_text)
        self.assertIn("Scope: shared", entry_text)
        self.assertNotIn("Date:", entry_text)
        self.assertNotIn("Order:", entry_text)
        self.assertNotIn("Caused by:", entry_text)
        pr_body = github.pull_requests[0]["body"]
        for label in ("Alias / title", "Role in the story"):
            self.assertIn(label, pr_body)
        for label in ("Date", "Order", "Caused by"):
            self.assertNotIn(label, pr_body)
        self.assert_checks_pass(root, base)

    def test_duplicate_place_name_opens_nothing(self):
        root, _base = self.copy_repo()
        first = FakeGitHub()
        canon_from_issue.process_issue(
            root,
            make_event(typed_form_body("place", "Place Three"), number=17),
            first,
            today=DATE,
        )
        self.assertEqual(len(first.pull_requests), 1)
        existing = root / "places" / "PLC-001.md"
        before = existing.read_text(encoding="utf-8")
        second = FakeGitHub()
        result = canon_from_issue.process_issue(
            root,
            make_event(
                typed_form_body(
                    "place",
                    "Place Three",
                    {"Summary": "Another placeholder summary"},
                ),
                number=18,
            ),
            second,
            today=DATE,
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(second.commits, [])
        self.assertEqual(second.pull_requests, [])
        self.assertEqual(len(second.comments), 1)
        self.assertIn("already exists", second.comments[0]["body"])
        self.assertEqual(existing.read_text(encoding="utf-8"), before)

    def test_duplicate_timeline_event_name_opens_nothing(self):
        root, _base = self.copy_repo()
        first = FakeGitHub()
        canon_from_issue.process_issue(
            root,
            make_event(
                typed_form_body("timeline event", "Event Three"), number=19
            ),
            first,
            today=DATE,
        )
        self.assertEqual(len(first.pull_requests), 1)
        existing = root / "timeline" / "EVT-001.md"
        before = existing.read_text(encoding="utf-8")
        second = FakeGitHub()
        result = canon_from_issue.process_issue(
            root,
            make_event(
                typed_form_body(
                    "timeline event",
                    "Event Three",
                    {"Summary": "Another placeholder summary"},
                ),
                number=20,
            ),
            second,
            today=DATE,
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(second.commits, [])
        self.assertEqual(second.pull_requests, [])
        self.assertEqual(len(second.comments), 1)
        self.assertIn("already exists", second.comments[0]["body"])
        self.assertEqual(existing.read_text(encoding="utf-8"), before)

    def test_non_issue_body_is_ignored(self):
        root, _base = self.copy_repo()
        for body in (None, "Just a normal note.", "### Other\nvalue"):
            with self.subTest(body=body):
                github = FakeGitHub()
                result = canon_from_issue.process_issue(
                    root, make_event(body), github, today=DATE
                )
                self.assertTrue(result.startswith("ignored:"), result)
                self.assertEqual(github.comments, [])
                self.assertEqual(github.commits, [])
                self.assertEqual(github.pull_requests, [])


if __name__ == "__main__":
    unittest.main()
