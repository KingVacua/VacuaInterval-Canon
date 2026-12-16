"""End-to-end tests for the phone canon form path in scripts/canon_from_issue.py."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "canon_from_issue.py"
FORM_TEMPLATE = REPO / ".github" / "ISSUE_TEMPLATE" / "new-canon-entry.yml"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]
REPO_NAME = "KingVacua/VacuaInterval-Canon"
DATE = "2026-12-16"
DRAFT_TICK = "- [X] This entry is a draft, not LOCKED."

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


def form_template_labels():
    labels = []
    in_attributes = False
    for line in FORM_TEMPLATE.read_text(encoding="utf-8").splitlines():
        if line.startswith("  - type:"):
            in_attributes = False
            continue
        if line.strip() == "attributes:":
            in_attributes = True
            continue
        if in_attributes and line.startswith("      label:"):
            value = line.split("label:", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            labels.append(value)
    return labels


def template_body(values):
    labels = form_template_labels()
    unknown = [label for label in values if label not in labels]
    if unknown:
        raise AssertionError(
            f"labels not in .github/ISSUE_TEMPLATE/new-canon-entry.yml: {unknown}"
        )
    data = {"Draft": DRAFT_TICK}
    data.update(values)
    lines = []
    for label in labels:
        value = data.get(label, "")
        lines.extend([f"### {label}", value if value else "_No response_", ""])
    return "\n".join(lines)


def make_event(body, number=7, login="KingVacua"):
    return {
        "action": "opened",
        "issue": {
            "number": number,
            "body": body,
            "user": {"login": login},
        },
        "repository": {"full_name": REPO_NAME},
    }


class TestPhoneFormE2E(unittest.TestCase):
    def copy_repo(self):
        temp = tempfile.mkdtemp(prefix="canon-form-e2e-")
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
        return root, git(root, "rev-parse", "HEAD")

    def run_script_main(self, root, github, event):
        number = event["issue"]["number"]
        event_path = root.parent / f"event-{number}.json"
        event_path.write_text(json.dumps(event), encoding="utf-8")
        original_github = canon_from_issue.GitHub
        canon_from_issue.GitHub = lambda token: github
        previous_token = os.environ.get("GH_TOKEN")
        os.environ["GH_TOKEN"] = "test-token"
        output = io.StringIO()
        try:
            with contextlib.redirect_stdout(output):
                code = canon_from_issue.main(
                    [
                        "--root",
                        str(root),
                        "--event",
                        str(event_path),
                        "--repo",
                        REPO_NAME,
                        "--date",
                        DATE,
                    ]
                )
        finally:
            canon_from_issue.GitHub = original_github
            if previous_token is None:
                os.environ.pop("GH_TOKEN", None)
            else:
                os.environ["GH_TOKEN"] = previous_token
        return code, output.getvalue()

    @staticmethod
    def snapshot_files(root):
        return {
            path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob("*"))
            if path.is_file()
            and ".git" not in path.relative_to(root).parts
        }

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

    def assert_checks_pass(self, root, base):
        for script in (
            "entry_check.py",
            "changelog_check.py",
            "canon_index_check.py",
            "canon_cross_check.py",
        ):
            check = self.run_script(root, script, base=base)
            self.assertEqual(
                check.returncode, 0, check.stdout + check.stderr
            )
        pairing = self.run_script(root, "pairing_check.py", base=base)
        self.assertEqual(
            pairing.returncode, 0, pairing.stdout + pairing.stderr
        )
        roles = self.run_script(
            root,
            "roles_check.py",
            base=base,
            actor="github-actions[bot]",
        )
        self.assertEqual(roles.returncode, 0, roles.stdout + roles.stderr)

    def test_phone_form_end_to_end_for_all_four_types(self):
        root, base = self.copy_repo()
        github = FakeGitHub()
        samples = [
            {
                "number": 101,
                "path": "characters/CHR-001.md",
                "id": "CHR-001",
                "name": "Sample Character",
                "changelog": "Added characters/CHR-001.md for CHR-001.",
                "values": {
                    "Type": "character",
                    "Name": "Sample Character",
                    "Summary": "Sample character summary",
                    "Scope": "shared",
                    "Playable class (if any)": "none",
                    "Alias / title": "Sample alias",
                    "Role in the story": "Sample role",
                },
            },
            {
                "number": 102,
                "path": "factions/FCT-001.md",
                "id": "FCT-001",
                "name": "Sample Faction",
                "changelog": "Added factions/FCT-001.md for FCT-001.",
                "values": {
                    "Type": "faction",
                    "Name": "Sample Faction",
                    "Summary": "Sample faction summary",
                    "Ideology": "Sample ideology",
                    "Leadership": "Sample leadership",
                    "Territory": "Sample territory",
                    "Allies": "Sample allies",
                    "Enemies": "Sample enemies",
                    "Characters that belong to it": "Sample characters",
                },
            },
            {
                "number": 103,
                "path": "places/PLC-001.md",
                "id": "PLC-001",
                "name": "Sample Place",
                "changelog": "Added places/PLC-001.md for PLC-001.",
                "values": {
                    "Type": "place",
                    "Name": "Sample Place",
                    "Summary": "Sample place summary",
                    "Scope": "shared",
                    "Alias / title": "Sample alias",
                    "Role in the story": "Sample role",
                    "Territory": "Sample territory",
                },
            },
            {
                "number": 104,
                "path": "timeline/EVT-001.md",
                "id": "EVT-001",
                "name": "Sample Event",
                "changelog": "Added timeline/EVT-001.md for EVT-001.",
                "values": {
                    "Type": "timeline event",
                    "Name": "Sample Event",
                    "Summary": "Sample event summary",
                    "Scope": "shared",
                    "Alias / title": "Sample alias",
                    "Role in the story": "Sample role",
                    "Date": "2021-07-04",
                    "Order": "1",
                },
            },
        ]
        for sample in samples:
            with self.subTest(entry=sample["id"]):
                body = template_body(sample["values"])
                code, output = self.run_script_main(
                    root, github, make_event(body, number=sample["number"])
                )
                self.assertEqual(code, 0, output)
                self.assertIn("opened:", output)
                entry_path = root / sample["path"]
                self.assertTrue(entry_path.is_file(), sample["path"])
                entry_text = entry_path.read_text(encoding="utf-8")
                self.assertIn(f"# {sample['name']}", entry_text)
                self.assertIn(f"Canon ID: {sample['id']}", entry_text)
                self.assertIn("Status: draft", entry_text)
        self.assertEqual(len(github.commits), 4)
        self.assertEqual(len(github.pull_requests), 4)
        self.assertEqual(len(github.comments), 4)
        for sample, commit in zip(samples, github.commits):
            self.assertIn(sample["path"], commit["files"])
            self.assertIn("CANON-CHANGELOG.md", commit["files"])
            self.assertIn("docs/CANON-INDEX.md", commit["files"])
        changelog = (root / "CANON-CHANGELOG.md").read_text(encoding="utf-8")
        index = (root / "docs" / "CANON-INDEX.md").read_text(
            encoding="utf-8"
        )
        self.assertIn(f"Generated: {DATE}", index)
        self.assertIn("Total entries: 4", index)
        for sample in samples:
            self.assertIn(sample["changelog"], changelog)
            self.assertIn(
                f"- {sample['id']} | {sample['name']} | draft |", index
            )
        self.assert_checks_pass(root, base)

    def test_form_template_fields_match_script(self):
        labels = form_template_labels()
        label_keys = {label.casefold() for label in labels}
        self.assertEqual(
            len(label_keys),
            len(labels),
            f"duplicate field labels in the form: {labels}",
        )
        self.assertEqual(
            label_keys,
            set(canon_from_issue.FORM_HEADINGS),
            "the issue form and scripts/canon_from_issue.py read different "
            "field labels",
        )
        self.assertEqual(
            set(canon_from_issue.FORM_HEADINGS.values()),
            set(canon_from_issue.FIELD_LABELS),
            "every form heading must map to a script field label",
        )
        self.assertEqual(
            label_keys,
            {
                label.casefold()
                for label in canon_from_issue.FIELD_LABELS.values()
            },
            "the script field labels must match the issue form labels",
        )

    def test_bad_issue_body_is_refused_and_changes_no_file(self):
        def missing_required(root):
            return template_body(
                {
                    "Type": "character",
                    "Name": "",
                    "Summary": "Sample summary",
                    "Scope": "shared",
                    "Playable class (if any)": "none",
                }
            )

        def unknown_type(root):
            return template_body(
                {
                    "Type": "monster",
                    "Name": "Bad Entry",
                    "Summary": "Sample summary",
                    "Scope": "shared",
                    "Playable class (if any)": "none",
                }
            )

        def existing_entry(root):
            (root / "characters" / "CHR-001.md").write_text(
                "# Sample Character\n\n"
                "Status: draft\n"
                "Canon ID: CHR-001\n",
                encoding="utf-8",
            )
            return template_body(
                {
                    "Type": "character",
                    "Name": "Sample Character",
                    "Summary": "Sample summary",
                    "Scope": "shared",
                    "Playable class (if any)": "none",
                }
            )

        cases = (
            ("missing required field", missing_required, ("Name",)),
            ("unknown type", unknown_type, ("Type",)),
            (
                "existing ID",
                existing_entry,
                ("already exists", "CHR-001"),
            ),
        )
        for label, prepare_body, expected in cases:
            with self.subTest(case=label):
                root, _base = self.copy_repo()
                github = FakeGitHub()
                body = prepare_body(root)
                before_files = self.snapshot_files(root)
                before_head = git(root, "rev-parse", "HEAD")
                result = canon_from_issue.process_issue(
                    root, make_event(body, number=50), github, today=DATE
                )
                self.assertTrue(result.startswith("refused:"), result)
                self.assertEqual(len(github.comments), 1)
                message = github.comments[0]["body"]
                self.assertTrue(
                    message.startswith("Cannot add canon entry: "), message
                )
                self.assertEqual(len(message.splitlines()), 1, message)
                for text in expected:
                    self.assertIn(text, message)
                self.assertEqual(github.commits, [])
                self.assertEqual(github.pull_requests, [])
                self.assertEqual(self.snapshot_files(root), before_files)
                self.assertEqual(git(root, "rev-parse", "HEAD"), before_head)


if __name__ == "__main__":
    unittest.main()
