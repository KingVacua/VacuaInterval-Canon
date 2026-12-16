"""Tests for scripts/entry_check.py, the canon entry check."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "entry_check.py"

CHARACTER_ENTRY = """# Entry One

Status: draft
Canon ID: CHR-001
Scope: shared
Reveal: unreleased
Alt-continuity: none

## Story
- Alias / title: Placeholder alias
- Role in the story: Placeholder role
- Origin: Placeholder origin
- Motivation: Placeholder motivation
- Flaw: Placeholder flaw
- Key relationships: Placeholder relationships
- First appearance (issue / page): Placeholder first appearance

## Visual direction
- Silhouette and palette: Placeholder silhouette
- Signature props / costume: Placeholder props
- Expressions to maintain: Placeholder expressions
- Reference art path: Placeholder path

## Game mapping
- Playable class (if any): none
- Core abilities (names only, stats live in the game repo): Placeholder abilities
- Playstyle in one line: Placeholder playstyle
- Voice / sound cues: Placeholder voice

## Continuity notes
- Must never: Placeholder
- Open questions: Placeholder
- Spoiler-sensitive facts (what must not be revealed before the Reveal date): Placeholder
"""

FACTION_ENTRY = """# Faction One

Name: Placeholder faction
Ideology: Placeholder ideology
Leadership: Placeholder leadership
Territory: Placeholder territory
Allies: Placeholder allies
Enemies: Placeholder enemies
Characters that belong to it: Placeholder characters
"""


class TestEntryCheck(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "characters").mkdir()
        (root / "factions").mkdir()
        (root / "CANON-CHANGELOG.md").write_text(
            "# Canon Changelog\n\n", encoding="utf-8"
        )
        return root

    def add_entry(self, root, folder, filename, text, changelog=True):
        path = root / folder / filename
        path.write_text(text, encoding="utf-8")
        if changelog:
            changelog = root / "CANON-CHANGELOG.md"
            with changelog.open("a", encoding="utf-8") as handle:
                handle.write(f"- Change: Added {folder}/{filename}\n")
        return path

    @staticmethod
    def run_check(root):
        return subprocess.run(
            [sys.executable, str(CHECK)],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_good_character_passes(self):
        root = self.make_repo()
        self.add_entry(root, "characters", "entry-one.md", CHARACTER_ENTRY)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("passed all checks", result.stdout)

    def test_good_faction_passes(self):
        root = self.make_repo()
        self.add_entry(root, "factions", "faction-one.md", FACTION_ENTRY)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_duplicate_id_fails(self):
        root = self.make_repo()
        self.add_entry(root, "characters", "entry-one.md", CHARACTER_ENTRY)
        second = CHARACTER_ENTRY.replace("# Entry One", "# Entry Two")
        self.add_entry(root, "characters", "entry-two.md", second)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("characters/entry-two.md", result.stdout)
        self.assertIn("Canon ID", result.stdout)
        self.assertIn("duplicate", result.stdout)
        self.assertIn("CHR-001", result.stdout)

    def test_missing_field_fails(self):
        root = self.make_repo()
        missing = CHARACTER_ENTRY.replace("- Origin: Placeholder origin\n", "")
        self.add_entry(root, "characters", "entry-one.md", missing)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("characters/entry-one.md", result.stdout)
        self.assertIn("Origin", result.stdout)
        self.assertIn("missing or blank", result.stdout)

    def test_blank_field_fails(self):
        root = self.make_repo()
        blank = CHARACTER_ENTRY.replace(
            "- Origin: Placeholder origin", "- Origin:"
        )
        self.add_entry(root, "characters", "entry-one.md", blank)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("characters/entry-one.md", result.stdout)
        self.assertIn("Origin", result.stdout)
        self.assertIn("missing or blank", result.stdout)

    def test_faction_missing_field_fails(self):
        root = self.make_repo()
        missing = FACTION_ENTRY.replace("Ideology: Placeholder ideology\n", "")
        self.add_entry(root, "factions", "faction-one.md", missing)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("factions/faction-one.md", result.stdout)
        self.assertIn("Ideology", result.stdout)
        self.assertIn("missing or blank", result.stdout)

    def test_bad_id_fails(self):
        root = self.make_repo()
        for bad in ("CHR-12", "BAD-001", "CHR-000"):
            with self.subTest(bad=bad):
                repo = self.make_repo()
                text = CHARACTER_ENTRY.replace("Canon ID: CHR-001", f"Canon ID: {bad}")
                self.add_entry(repo, "characters", "entry-one.md", text)
                result = self.run_check(repo)
                self.assertEqual(result.returncode, 1)
                self.assertIn("characters/entry-one.md", result.stdout)
                self.assertIn("Canon ID", result.stdout)
                self.assertIn(bad, result.stdout)

    def test_entry_missing_from_changelog_fails(self):
        root = self.make_repo()
        self.add_entry(
            root, "characters", "entry-one.md", CHARACTER_ENTRY, changelog=False
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("characters/entry-one.md", result.stdout)
        self.assertIn("not recorded", result.stdout)
        self.assertIn("CANON-CHANGELOG.md", result.stdout)

    def test_bad_file_name_fails(self):
        root = self.make_repo()
        self.add_entry(root, "characters", "wrong-name.md", CHARACTER_ENTRY)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("characters/wrong-name.md", result.stdout)
        self.assertIn("File name", result.stdout)
        self.assertIn("Entry One", result.stdout)

    def test_faction_file_name_must_match_title(self):
        root = self.make_repo()
        self.add_entry(root, "factions", "wrong-name.md", FACTION_ENTRY)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("factions/wrong-name.md", result.stdout)
        self.assertIn("File name", result.stdout)

    def test_empty_folders_and_templates_pass(self):
        root = self.make_repo()
        template = REPO / "characters" / "_TEMPLATE.md"
        shutil.copyfile(template, root / "characters" / "_TEMPLATE.md")
        (root / "factions" / "README.md").write_text("# Factions\n", encoding="utf-8")
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
