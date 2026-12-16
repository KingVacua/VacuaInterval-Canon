"""Tests for scripts/pairing_check.py, the entry pairing check."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "pairing_check.py"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]


def git(repo, *args):
    subprocess.run(
        GIT + list(args),
        cwd=repo,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def run_check(repo, base_sha=""):
    env = dict(os.environ)
    env["BASE_SHA"] = base_sha
    return subprocess.run(
        [sys.executable, str(CHECK)],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


class TestPairingCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="canon-pairing-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = Path(self.tmp)
        (self.repo / "characters").mkdir()
        (self.repo / "factions").mkdir()
        (self.repo / "places").mkdir()
        (self.repo / "timeline").mkdir()
        (self.repo / "characters" / "_TEMPLATE.md").write_text(
            "# Character Name\n\nCanon ID: CHR-000\n", encoding="utf-8"
        )
        (self.repo / "CANON-CHANGELOG.md").write_text(
            "# Canon Changelog\n", encoding="utf-8"
        )
        git(self.repo, "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, text=True
        ).strip()

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def test_entry_change_without_changelog_fails(self):
        (self.repo / "characters" / "entry-one.md").write_text(
            "# Entry One\n", encoding="utf-8"
        )
        self.commit("add entry")
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("characters/entry-one.md", result.stdout)
        self.assertIn("CANON-CHANGELOG.md", result.stdout)

    def test_entry_change_with_changelog_passes(self):
        (self.repo / "characters" / "entry-one.md").write_text(
            "# Entry One\n", encoding="utf-8"
        )
        with (self.repo / "CANON-CHANGELOG.md").open(
            "a", encoding="utf-8"
        ) as handle:
            handle.write("\n- Change: Added characters/entry-one.md.\n")
        self.commit("add entry and changelog")
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_place_and_timeline_entry_changes_need_changelog(self):
        cases = ("places/PLC-001.md", "timeline/EVT-001.md")
        for rel in cases:
            (self.repo / rel).write_text("# Entry\n", encoding="utf-8")
        self.commit("add entries")
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 1)
        for rel in cases:
            self.assertIn(rel, result.stdout)
        self.assertIn("CANON-CHANGELOG.md", result.stdout)

    def test_template_change_does_not_need_changelog(self):
        (self.repo / "characters" / "_TEMPLATE.md").write_text(
            "# Character Name\n\nCanon ID: CHR-000\n\nMore.\n",
            encoding="utf-8",
        )
        self.commit("edit template")
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_empty_repo_passes(self):
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_changelog_fails_with_one_plain_line(self):
        (self.repo / "CANON-CHANGELOG.md").unlink()
        result = run_check(self.repo, self.base)
        self.assertEqual(result.returncode, 1)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, result.stdout)
        self.assertIn("CANON-CHANGELOG.md", lines[0])
        self.assertIn("missing", lines[0])


if __name__ == "__main__":
    unittest.main()
