"""Tests for scripts/changelog_check.py, the changelog soundness check."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "changelog_check.py"

GOOD_CHANGELOG = """# Canon Changelog

## 2026-11-14
- Change: Updated characters/_TEMPLATE.md and BOUNDARIES.md.
- Affects comic (issue / page): none yet
- Affects game (class / level / ability): none yet
- Approved by: KingVacua

## 2026-11-11
- Change: Added characters/entry-one.md for CHR-001.
- Affects comic: none yet
- Affects game: none yet
- Approved by: KingVacua
"""


class TestChangelogCheck(unittest.TestCase):
    def make_repo(self, changelog=GOOD_CHANGELOG, with_files=True):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "characters").mkdir()
        (root / "factions").mkdir()
        (root / "places").mkdir()
        (root / "timeline").mkdir()
        if with_files:
            (root / "characters" / "_TEMPLATE.md").write_text(
                "# Character Name\n\nCanon ID: CHR-000\n", encoding="utf-8"
            )
            (root / "characters" / "entry-one.md").write_text(
                "# Entry One\n\nCanon ID: CHR-001\n", encoding="utf-8"
            )
            (root / "factions" / "FCT-001.md").write_text(
                "# Faction One\n\nCanon ID: FCT-001\n", encoding="utf-8"
            )
            (root / "places" / "PLC-001.md").write_text(
                "# Place One\n\nCanon ID: PLC-001\n", encoding="utf-8"
            )
            (root / "timeline" / "EVT-001.md").write_text(
                "# Event One\n\nCanon ID: EVT-001\n", encoding="utf-8"
            )
            (root / "BOUNDARIES.md").write_text(
                "# Boundaries\n", encoding="utf-8"
            )
        if changelog is not None:
            (root / "CANON-CHANGELOG.md").write_text(
                changelog, encoding="utf-8"
            )
        return root

    @staticmethod
    def run_check(root):
        return subprocess.run(
            [sys.executable, str(CHECK)],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_good_changelog_passes(self):
        result = self.run_check(self.make_repo())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("passed all checks", result.stdout)

    def test_missing_field_fails_with_date_and_field(self):
        changelog = GOOD_CHANGELOG.replace(
            "- Approved by: KingVacua\n\n## 2026-11-11",
            "\n## 2026-11-11",
        )
        result = self.run_check(self.make_repo(changelog))
        self.assertEqual(result.returncode, 1)
        self.assertIn("2026-11-14", result.stdout)
        self.assertIn("Approved by", result.stdout)
        self.assertIn("missing or blank", result.stdout)

    def test_out_of_order_dates_fail(self):
        changelog = """# Canon Changelog

## 2026-11-11
- Change: Canon repo created.
- Affects comic: none yet
- Affects game: none yet
- Approved by: KingVacua

## 2026-11-14
- Change: BOUNDARIES.md added.
- Affects comic: none yet
- Affects game: none yet
- Approved by: KingVacua
"""
        result = self.run_check(self.make_repo(changelog))
        self.assertEqual(result.returncode, 1)
        self.assertIn("out of order", result.stdout)
        self.assertIn("2026-11-14", result.stdout)
        self.assertIn("2026-11-11", result.stdout)

    def test_named_path_that_does_not_exist_fails(self):
        changelog = GOOD_CHANGELOG.replace(
            "Updated characters/_TEMPLATE.md and BOUNDARIES.md.",
            "Updated characters/missing.md.",
        )
        result = self.run_check(self.make_repo(changelog))
        self.assertEqual(result.returncode, 1)
        self.assertIn("2026-11-14", result.stdout)
        self.assertIn("Change", result.stdout)
        self.assertIn("characters/missing.md", result.stdout)

    def test_named_canon_id_and_file_name_must_exist(self):
        cases = (
            ("Added CHR-999.", "CHR-999"),
            ("Added missing.md.", "missing.md"),
        )
        for change, token in cases:
            with self.subTest(token=token):
                changelog = GOOD_CHANGELOG.replace(
                    "Updated characters/_TEMPLATE.md and BOUNDARIES.md.",
                    change,
                )
                result = self.run_check(self.make_repo(changelog))
                self.assertEqual(result.returncode, 1)
                self.assertIn(token, result.stdout)
                self.assertIn("Change", result.stdout)

    def test_invalid_date_fails(self):
        changelog = GOOD_CHANGELOG.replace("## 2026-11-14", "## 2026-02-30")
        result = self.run_check(self.make_repo(changelog))
        self.assertEqual(result.returncode, 1)
        self.assertIn("2026-02-30", result.stdout)
        self.assertIn("Date", result.stdout)

    def test_place_and_timeline_event_ids_pass_and_are_checked(self):
        good = GOOD_CHANGELOG.replace(
            "Added characters/entry-one.md for CHR-001.",
            "Added places/PLC-001.md for PLC-001 and timeline/EVT-001.md for EVT-001.",
        )
        result = self.run_check(self.make_repo(good))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for missing in ("PLC-999", "EVT-999"):
            with self.subTest(missing=missing):
                bad = GOOD_CHANGELOG.replace(
                    "Added characters/entry-one.md for CHR-001.",
                    f"Added places/PLC-001.md for {missing}.",
                )
                result = self.run_check(self.make_repo(bad))
                self.assertEqual(result.returncode, 1)
                self.assertIn(missing, result.stdout)
                self.assertIn("has no entry", result.stdout)

    def test_faction_id_passes_and_is_checked(self):
        good = GOOD_CHANGELOG.replace(
            "Added characters/entry-one.md for CHR-001.",
            "Added factions/FCT-001.md for FCT-001.",
        )
        result = self.run_check(self.make_repo(good))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        bad = GOOD_CHANGELOG.replace(
            "Added characters/entry-one.md for CHR-001.",
            "Added factions/FCT-001.md for FCT-999.",
        )
        result = self.run_check(self.make_repo(bad))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FCT-999", result.stdout)
        self.assertIn("has no entry", result.stdout)

    def test_empty_repo_and_template_pass(self):
        root = self.make_repo(
            changelog="# Canon Changelog\n\n", with_files=False
        )
        (root / "characters" / "_TEMPLATE.md").write_text(
            "# Character Name\n\nCanon ID: CHR-000\n", encoding="utf-8"
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_changelog_fails_with_one_plain_line(self):
        root = self.make_repo(changelog=None)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, result.stdout)
        self.assertIn("CANON-CHANGELOG.md", lines[0])
        self.assertIn("missing", lines[0])


if __name__ == "__main__":
    unittest.main()
