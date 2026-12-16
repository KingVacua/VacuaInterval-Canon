#!/usr/bin/env python3
"""Tests for scripts/canon_index.py and scripts/canon_index_check.py."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INDEX = REPO / "scripts" / "canon_index.py"
CHECK = REPO / "scripts" / "canon_index_check.py"


def entry_text(title, canon_id, status="draft", summary=None):
    lines = [
        f"# {title}",
        "",
        "Status: " + status,
    ]
    if canon_id is not None:
        lines.append(f"Canon ID: {canon_id}")
    lines.append("Scope: shared")
    if summary is not None:
        lines.append(f"Summary: {summary}")
    lines.extend(
        [
            "",
            "## Story",
            "- Origin: OPEN",
            "",
            "## Visual direction",
            "- Reference art path: OPEN",
            "",
            "## Game mapping",
            "- Voice / sound cues: OPEN",
            "",
            "## Continuity notes",
            "- Must never: OPEN",
            "",
        ]
    )
    return "\n".join(lines)


class TestCanonIndex(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for folder in ("characters", "factions", "places", "timeline", "docs"):
            (root / folder).mkdir()
        (root / "CANON-CHANGELOG.md").write_text(
            "# Canon Changelog\n", encoding="utf-8"
        )
        return root

    def add_entry(self, root, folder, filename, text):
        path = root / folder / filename
        path.write_text(text, encoding="utf-8")
        return path

    @staticmethod
    def run_script(root, script, *args):
        return subprocess.run(
            [sys.executable, str(script), *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )

    def build(self, root, *args):
        result = self.run_script(root, INDEX, *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return (root / "docs" / "CANON-INDEX.md").read_text(encoding="utf-8")

    def run_check(self, root):
        return self.run_script(root, CHECK, "--root", str(root))

    def test_two_entries_of_different_types_produce_order_and_counts(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "CHR-002.md",
            entry_text("Second Character", "CHR-002", "approved", "Second summary"),
        )
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            entry_text("First Character", "CHR-001", "draft", "First summary"),
        )
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            entry_text("Place One", "PLC-001", "draft", "Place summary"),
        )
        text = self.build(root, "--date", "2026-12-16")
        self.assertIn("Generated: 2026-12-16", text)
        self.assertIn("Total entries: 3", text)
        self.assertIn("## Characters (2)", text)
        self.assertIn("## Places (1)", text)
        self.assertIn("## Factions (0)", text)
        self.assertIn("## Timeline events (0)", text)
        first = text.index("CHR-001 | First Character | draft | First summary")
        second = text.index(
            "CHR-002 | Second Character | approved | Second summary"
        )
        place = text.index("PLC-001 | Place One | draft | Place summary")
        self.assertLess(first, second)
        self.assertLess(second, place)
        self.assertLess(text.index("## Characters"), text.index("## Places"))

    def test_long_summary_is_cut_at_90_characters(self):
        root = self.make_repo()
        long_summary = "x" * 120
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            entry_text("Long One", "CHR-001", summary=long_summary),
        )
        text = self.build(root, "--date", "2026-12-16")
        self.assertIn("x" * 90 + "...", text)
        self.assertNotIn(long_summary, text)

    def test_missing_summary_says_no_summary_and_counts_line_to_fill(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            entry_text("No Summary Event", "EVT-001"),
        )
        text = self.build(root, "--date", "2026-12-16")
        self.assertIn("EVT-001 | No Summary Event | draft | no summary", text)
        self.assertIn("## Lines to fill (1)", text)
        self.assertIn("EVT-001 | timeline/EVT-001.md | no summary", text)

    def test_malformed_id_is_listed_under_needs_attention_with_file_name(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "bad.md",
            entry_text("Bad ID", "CHR-12", summary="Bad summary"),
        )
        text = self.build(root, "--date", "2026-12-16")
        self.assertIn("## Needs attention (1)", text)
        self.assertIn("needs attention: characters/bad.md (Canon ID: CHR-12)", text)
        self.assertNotIn("CHR-012", text)

    def test_check_passes_on_fresh_index(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "factions",
            "FCT-001.md",
            entry_text("Faction One", "FCT-001", "draft", "Faction summary"),
        )
        text = self.build(root, "--date", "2026-12-16")
        self.assertIn("## Factions (1)", text)
        self.assertIn(
            "FCT-001 | Faction One | draft | Faction summary", text
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("passed all checks", result.stdout)

    def test_faction_without_id_shows_no_canon_id_under_needs_attention(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "factions",
            "faction-no-id.md",
            entry_text("Faction No ID", None, "draft", "Faction summary"),
        )
        text = self.build(root, "--date", "2026-12-16")
        self.assertIn("## Factions (1)", text)
        self.assertIn("## Needs attention (1)", text)
        self.assertIn(
            "needs attention: factions/faction-no-id.md (no Canon ID)", text
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_stale_index_fails_check(self):
        root = self.make_repo()
        path = self.add_entry(
            root,
            "places",
            "PLC-001.md",
            entry_text("Place One", "PLC-001", summary="Old summary"),
        )
        self.build(root, "--date", "2026-12-16")
        path.write_text(
            entry_text("Place One", "PLC-001", summary="New summary"),
            encoding="utf-8",
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("does not match", result.stdout)

    def test_index_with_extra_id_fails_check(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            entry_text("Entry One", "CHR-001", summary="Entry summary"),
        )
        text = self.build(root, "--date", "2026-12-16")
        text += "- EVT-999 | Ghost | draft | no summary\n"
        (root / "docs" / "CANON-INDEX.md").write_text(text, encoding="utf-8")
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("EVT-999", result.stdout)

    def test_index_missing_an_entry_fails_check(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            entry_text("Entry One", "CHR-001", summary="Entry summary"),
        )
        text = self.build(root, "--date", "2026-12-16")
        text = "\n".join(
            line for line in text.splitlines() if "CHR-001 | Entry One" not in line
        ) + "\n"
        (root / "docs" / "CANON-INDEX.md").write_text(text, encoding="utf-8")
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("characters/CHR-001.md", result.stdout)
        self.assertIn("missing", result.stdout)


if __name__ == "__main__":
    unittest.main()
