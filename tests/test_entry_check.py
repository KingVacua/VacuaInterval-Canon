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

Status: draft
Canon ID: FCT-001
Name: Placeholder faction
Ideology: Placeholder ideology
Leadership: Placeholder leadership
Territory: Placeholder territory
Allies: Placeholder allies
Enemies: Placeholder enemies
Characters that belong to it: Placeholder characters
"""

PLACE_ENTRY = """# Place One

Status: draft
Canon ID: PLC-001
Scope: shared
Reveal: unreleased
Alt-continuity: none

## Story
- Alias / title: Placeholder alias
- Role in the story: Placeholder role
- Origin: Placeholder origin
- Key relationships: Placeholder relationships
- Territory: Placeholder territory
- First appearance (issue / page): Placeholder first appearance

## Visual direction
- Silhouette and palette: Placeholder silhouette
- Signature props / costume: Placeholder props
- Reference art path: Placeholder path

## Game mapping
- Voice / sound cues: Placeholder voice

## Continuity notes
- Must never: Placeholder
- Open questions: Placeholder
- Spoiler-sensitive facts (what must not be revealed before the Reveal date): Placeholder
"""

TIMELINE_EVENT_ENTRY = """# Event One

Status: draft
Canon ID: EVT-001
Scope: shared
Reveal: unreleased
Alt-continuity: none

## Story
- Alias / title: Placeholder alias
- Role in the story: Placeholder role
- Origin: Placeholder origin
- Motivation: Placeholder motivation
- Key relationships: Placeholder relationships
- First appearance (issue / page): Placeholder first appearance

## Visual direction
- Reference art path: Placeholder path

## Game mapping
- Voice / sound cues: Placeholder voice

## Continuity notes
- Must never: Placeholder
- Open questions: Placeholder
- Spoiler-sensitive facts (what must not be revealed before the Reveal date): Placeholder
"""


class TestEntryCheck(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "characters").mkdir()
        (root / "factions").mkdir()
        (root / "places").mkdir()
        (root / "timeline").mkdir()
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
        self.assertIn("passed all checks", result.stdout)

    def test_faction_without_canon_id_fails_with_one_line(self):
        root = self.make_repo()
        no_id = "\n".join(
            line
            for line in FACTION_ENTRY.splitlines()
            if not line.startswith("Canon ID:")
        ) + "\n"
        self.add_entry(root, "factions", "faction-one.md", no_id)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        problem_lines = [
            line
            for line in result.stdout.splitlines()
            if "factions/faction-one.md" in line
        ]
        self.assertEqual(len(problem_lines), 1, result.stdout)
        self.assertIn("no Canon ID", problem_lines[0])

    def test_duplicate_faction_id_fails(self):
        root = self.make_repo()
        self.add_entry(root, "factions", "faction-one.md", FACTION_ENTRY)
        second = FACTION_ENTRY.replace("# Faction One", "# Faction Two")
        self.add_entry(root, "factions", "faction-two.md", second)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("factions/faction-two.md", result.stdout)
        self.assertIn("Canon ID", result.stdout)
        self.assertIn("duplicate", result.stdout)
        self.assertIn("FCT-001", result.stdout)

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

    def test_good_place_and_timeline_event_pass(self):
        root = self.make_repo()
        self.add_entry(root, "places", "PLC-001.md", PLACE_ENTRY)
        self.add_entry(root, "timeline", "EVT-001.md", TIMELINE_EVENT_ENTRY)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_timeline_event_without_optional_fields_still_passes(self):
        root = self.make_repo()
        self.add_entry(root, "timeline", "EVT-001.md", TIMELINE_EVENT_ENTRY)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_timeline_event_with_optional_fields_passes(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            TIMELINE_EVENT_ENTRY.replace(
                "Alt-continuity: none\n",
                "Alt-continuity: none\nDate: 2020\nOrder: 1\n",
            ),
        )
        second = (
            TIMELINE_EVENT_ENTRY.replace("# Event One", "# Event Two")
            .replace("Canon ID: EVT-001", "Canon ID: EVT-002")
            .replace(
                "Alt-continuity: none\n",
                "Alt-continuity: none\n"
                "Date: 2021-07-04\nOrder: 2\nCaused by: EVT-001\n",
            )
        )
        self.add_entry(root, "timeline", "EVT-002.md", second)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_timeline_event_bad_optional_fields_fail(self):
        cases = (
            ("Date: 2020-02-31", "Date"),
            ("Date: soon", "Date"),
            ("Order: two", "Order"),
            ("Order: 0", "Order"),
            ("Caused by: EVT-999", "Caused by"),
            ("Caused by: EVT-000", "Caused by"),
            ("Caused by: Event One", "Caused by"),
        )
        for extra, label in cases:
            with self.subTest(extra=extra):
                root = self.make_repo()
                text = TIMELINE_EVENT_ENTRY.replace(
                    "Alt-continuity: none\n",
                    f"Alt-continuity: none\n{extra}\n",
                )
                self.add_entry(root, "timeline", "EVT-001.md", text)
                result = self.run_check(root)
                self.assertEqual(
                    result.returncode, 1, result.stdout + result.stderr
                )
                self.assertIn("timeline/EVT-001.md", result.stdout)
                self.assertIn(label, result.stdout)

    def test_place_and_timeline_event_missing_field_fails(self):
        cases = (
            ("places", "PLC-001.md", PLACE_ENTRY, "Territory"),
            ("timeline", "EVT-001.md", TIMELINE_EVENT_ENTRY, "Motivation"),
        )
        for folder, filename, entry, label in cases:
            with self.subTest(folder=folder):
                root = self.make_repo()
                line = next(
                    line
                    for line in entry.splitlines()
                    if line.startswith(f"- {label}:")
                )
                self.add_entry(
                    root, folder, filename, entry.replace(line + "\n", "")
                )
                result = self.run_check(root)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"{folder}/{filename}", result.stdout)
                self.assertIn(label, result.stdout)
                self.assertIn("missing or blank", result.stdout)

    def test_place_and_timeline_event_bad_id_fails(self):
        cases = (
            ("places", "PLC-001.md", PLACE_ENTRY, "Canon ID: PLC-001", "PLACE-001"),
            ("timeline", "EVT-001.md", TIMELINE_EVENT_ENTRY, "Canon ID: EVT-001", "EVT-000"),
        )
        for folder, filename, entry, old, bad in cases:
            with self.subTest(folder=folder):
                root = self.make_repo()
                text = entry.replace(old, f"Canon ID: {bad}")
                self.add_entry(root, folder, filename, text)
                result = self.run_check(root)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"{folder}/{filename}", result.stdout)
                self.assertIn("Canon ID", result.stdout)

    def test_empty_folders_and_templates_pass(self):
        root = self.make_repo()
        template = REPO / "characters" / "_TEMPLATE.md"
        shutil.copyfile(template, root / "characters" / "_TEMPLATE.md")
        (root / "factions" / "README.md").write_text("# Factions\n", encoding="utf-8")
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
