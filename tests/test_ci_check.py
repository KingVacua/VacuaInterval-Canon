#!/usr/bin/env python3
"""Tests for the changelog rule in ci_check.py, on a pull request and on a push."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "ci_check.py"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]


def git(repo, *args):
    subprocess.run(GIT + list(args), cwd=repo, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_check(repo, base_sha=""):
    env = dict(os.environ)
    env["BASE_SHA"] = base_sha
    return subprocess.run([sys.executable, "scripts/ci_check.py"], cwd=repo, env=env,
                          capture_output=True, text=True)


class ChangelogRuleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="canon-ci-")
        self.repo = Path(self.tmp)
        (self.repo / "scripts").mkdir()
        shutil.copy(SCRIPT, self.repo / "scripts" / "ci_check.py")
        (self.repo / "roles.json").write_text(
            '{"roles": {"founder": {"perms": ["*"]}}, "members": {"Vacua": {"role": "founder"}}}')
        (self.repo / "CANON-CHANGELOG.md").write_text("# Changelog\n")
        (self.repo / "factions").mkdir()
        (self.repo / "factions" / "README.md").write_text("# Factions\n")
        git(self.repo, "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.repo, text=True).strip()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def test_push_without_changelog_fails(self):
        (self.repo / "factions" / "ashen.md").write_text("# Ashen\n")
        self.commit("add faction")
        result = run_check(self.repo)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("CANON-CHANGELOG.md was not updated", result.stdout)

    def test_push_with_changelog_passes(self):
        (self.repo / "factions" / "ashen.md").write_text("# Ashen\n")
        (self.repo / "CANON-CHANGELOG.md").write_text("# Changelog\n\n- add Ashen\n")
        self.commit("add faction")
        result = run_check(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pull_request_without_changelog_fails(self):
        (self.repo / "factions" / "ashen.md").write_text("# Ashen\n")
        self.commit("add faction")
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("CANON-CHANGELOG.md was not updated", result.stdout)

    def test_unknown_base_falls_back_to_previous_commit(self):
        (self.repo / "factions" / "ashen.md").write_text("# Ashen\n")
        self.commit("add faction")
        result = run_check(self.repo, "0" * 40)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_readme_only_change_passes(self):
        (self.repo / "factions" / "README.md").write_text("# Factions\n\nMore.\n")
        self.commit("docs")
        result = run_check(self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
