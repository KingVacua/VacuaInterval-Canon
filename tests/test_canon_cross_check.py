"""Tests for scripts/canon_cross_check.py, the canon entry cross-check."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "canon_cross_check.py"


def character_text(name, canon_id, body=""):
    return (
        f"# {name}\n\n"
        "Status: draft\n"
        f"Canon ID: {canon_id}\n"
        "Scope: shared\n\n"
        "## Story\n"
        f"- Key relationships: {body}\n"
    )


def place_text(name, canon_id, territory=""):
    return (
        f"# {name}\n\n"
        "Status: draft\n"
        f"Canon ID: {canon_id}\n"
        "Scope: shared\n\n"
        "## Story\n"
        f"- Territory: {territory}\n"
    )


def event_text(name, canon_id, extra=""):
    return (
        f"# {name}\n\n"
        "Status: draft\n"
        f"Canon ID: {canon_id}\n"
        "Scope: shared\n"
        f"{extra}\n"
        "## Story\n"
        "- Role in the story: Placeholder role\n"
    )


class TestCanonCrossCheck(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for folder in ("characters", "factions", "places", "timeline", "docs"):
            (root / folder).mkdir()
        return root

    def add_entry(self, root, folder, filename, text):
        path = root / folder / filename
        path.write_text(text, encoding="utf-8")
        return path

    @staticmethod
    def run_check(root, *args):
        return subprocess.run(
            [sys.executable, str(CHECK), "--root", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    @staticmethod
    def last_line(result):
        lines = [line for line in result.stdout.splitlines() if line.strip()]
        return lines[-1] if lines else ""

    def test_unknown_id_in_text_is_found_and_fails(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            character_text("Entry One", "CHR-001", "See EVT-999 for details."),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("characters/CHR-001.md:", result.stdout)
        self.assertIn("missing ID", result.stdout)
        self.assertIn("EVT-999", result.stdout)
        self.assertIn("no entry owns it", result.stdout)
        self.assertEqual(self.last_line(result), "cross-check: 1 findings")

    def test_common_word_that_matches_no_name_is_not_found(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            place_text(
                "Place One",
                "PLC-001",
                "The one old gate stands alone; the word gate is only a word.",
            ),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "cross-check: 0 findings")

    def test_exact_longer_place_name_does_not_match_shorter_entry_name(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            place_text("Place", "PLC-001", "Place Three"),
        )
        self.add_entry(
            root,
            "places",
            "PLC-002.md",
            place_text("Place Two", "PLC-002"),
        )
        self.add_entry(
            root,
            "places",
            "PLC-003.md",
            place_text("Place Three", "PLC-003", "Place Two"),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.last_line(result), "cross-check: 0 findings")

    def test_same_name_with_two_ids_is_found_and_fails(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            character_text("Shared Name", "CHR-001"),
        )
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            place_text("Shared Name", "PLC-001"),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("duplicate name", result.stdout)
        self.assertIn("Shared Name", result.stdout)
        self.assertIn("CHR-001", result.stdout)
        self.assertIn("PLC-001", result.stdout)
        self.assertIn("characters/CHR-001.md:1", result.stdout)
        self.assertIn("places/PLC-001.md:1", result.stdout)
        self.assertEqual(self.last_line(result), "cross-check: 1 findings")

    def test_out_of_order_event_warns_without_failing(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            event_text(
                "Event One",
                "EVT-001",
                "Date: 2021-01-01\nOrder: 1\n\n",
            ),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-002.md",
            event_text(
                "Event Two",
                "EVT-002",
                "Date: 2020-01-01\nOrder: 2\nCaused by: EVT-001\n\n",
            ),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("out of order event", result.stdout)
        self.assertIn("warning", result.stdout)
        self.assertIn("timeline/EVT-002.md:", result.stdout)
        self.assertIn("EVT-002", result.stdout)
        self.assertIn("EVT-001", result.stdout)
        self.assertIn("2020-01-01", result.stdout)
        self.assertIn("2021-01-01", result.stdout)
        self.assertEqual(self.last_line(result), "cross-check: 1 findings")

    def test_year_dates_before_cause_warn_without_failing(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            event_text("Event One", "EVT-001", "Date: 2021\n\n"),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-002.md",
            event_text(
                "Event Two",
                "EVT-002",
                "Date: 2020\nCaused by: EVT-001\n\n",
            ),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("out of order event", result.stdout)
        self.assertIn("dated 2020 before its cause", result.stdout)
        self.assertIn("dated 2021", result.stdout)
        self.assertEqual(self.last_line(result), "cross-check: 1 findings")

    def test_free_text_caused_by_is_not_read(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            event_text("Event One", "EVT-001", "Date: 2021-01-01\n\n"),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-002.md",
            "# Event Two\n\nStatus: draft\nCanon ID: EVT-002\nScope: shared\n"
            "Date: 2020-01-01\n\n## Story\n"
            "- Role in the story: This event was caused by EVT-001.\n",
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.last_line(result), "cross-check: 0 findings")

    def test_two_events_with_same_order_are_found(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            event_text("Event One", "EVT-001", "Order: 1\n\n"),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-002.md",
            event_text("Event Two", "EVT-002", "Order: 1\n\n"),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("duplicate order", result.stdout)
        self.assertIn("timeline/EVT-001.md:", result.stdout)
        self.assertIn("timeline/EVT-002.md:", result.stdout)
        self.assertIn("order 1", result.stdout)
        self.assertEqual(self.last_line(result), "cross-check: 1 findings")

    def test_looping_place_chain_warns_without_failing(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            place_text("Place One", "PLC-001", "Place Two"),
        )
        self.add_entry(
            root,
            "places",
            "PLC-002.md",
            place_text("Place Two", "PLC-002", "Place One"),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("looping place chain", result.stdout)
        self.assertIn("warning", result.stdout)
        self.assertIn("Place One", result.stdout)
        self.assertIn("Place Two", result.stdout)
        self.assertIn("PLC-001", result.stdout)
        self.assertIn("PLC-002", result.stdout)
        self.assertEqual(self.last_line(result), "cross-check: 1 findings")

    def test_place_naming_itself_warns_without_failing(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            place_text("Place One", "PLC-001", "Place One"),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("looping place chain", result.stdout)
        self.assertIn("place 'Place One' names itself", result.stdout)
        self.assertIn("places/PLC-001.md:8", result.stdout)

    def test_clean_set_prints_zero_findings(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            character_text("Entry One", "CHR-001", "Linked to Place One."),
        )
        self.add_entry(
            root,
            "factions",
            "FCT-001.md",
            "# Faction One\n\nStatus: draft\nCanon ID: FCT-001\n"
            "Name: Faction One\n",
        )
        self.add_entry(
            root,
            "places",
            "PLC-001.md",
            place_text("Place One", "PLC-001", "Territory: Place Two"),
        )
        self.add_entry(
            root,
            "places",
            "PLC-002.md",
            place_text("Place Two", "PLC-002", "Territory: Place Three"),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            event_text(
                "Event One",
                "EVT-001",
                "Date: 2020-01-01\nOrder: 1\n\n",
            ),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-002.md",
            event_text(
                "Event Two",
                "EVT-002",
                "Date: 2020-06-01\nOrder: 2\nCaused by: EVT-001\n\n",
            ),
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "cross-check: 0 findings")

    def test_findings_are_sorted_by_type_then_file(self):
        root = self.make_repo()
        self.add_entry(
            root,
            "timeline",
            "EVT-001.md",
            event_text("Event One", "EVT-001", "Date: 2020-01-01\n\n"),
        )
        self.add_entry(
            root,
            "timeline",
            "EVT-002.md",
            event_text(
                "Event Two",
                "EVT-002",
                "Date: 2019-01-01\nCaused by: EVT-001\n\n",
            ),
        )
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            character_text("Entry One", "CHR-001", "See EVT-999."),
        )
        self.add_entry(
            root,
            "characters",
            "CHR-002.md",
            character_text("Shared", "CHR-002"),
        )
        self.add_entry(
            root,
            "factions",
            "FCT-001.md",
            "# Shared\n\nStatus: draft\nCanon ID: FCT-001\nName: Shared\n",
        )
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = [
            line for line in result.stdout.splitlines() if ": error:" in line or ": warning:" in line
        ]
        kinds = [
            line.split(": ", 2)[2].split(":", 1)[0]
            for line in lines
        ]
        self.assertEqual(kinds, sorted(kinds))
        self.assertEqual(
            kinds,
            ["duplicate name", "missing ID", "out of order event"],
        )

    def test_summary_has_count_and_first_five_and_report_has_all(self):
        root = self.make_repo()
        body = "\n".join(f"See missing CHR-{number:03d}." for number in range(901, 907))
        self.add_entry(
            root,
            "characters",
            "CHR-001.md",
            character_text("Entry One", "CHR-001", body),
        )
        summary = root / "summary.md"
        result = self.run_check(
            root,
            "--output",
            "docs/CROSS-CHECK.md",
            "--summary",
            str(summary),
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        summary_text = summary.read_text(encoding="utf-8")
        self.assertIn("cross-check: 6 findings", summary_text)
        summary_findings = [
            line for line in summary_text.splitlines() if line.startswith("- ")
        ]
        self.assertEqual(len(summary_findings), 5)
        self.assertIn("CHR-901", summary_findings[0])
        self.assertIn("CHR-905", summary_findings[4])
        self.assertNotIn("CHR-906", summary_text)
        report = (root / "docs" / "CROSS-CHECK.md").read_text(encoding="utf-8")
        self.assertIn("cross-check: 6 findings", report)
        report_findings = [
            line for line in report.splitlines() if line.startswith("- ")
        ]
        self.assertEqual(len(report_findings), 6)
        self.assertIn("CHR-906", report)

    def test_empty_folders_print_zero_findings(self):
        root = self.make_repo()
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "cross-check: 0 findings")


if __name__ == "__main__":
    unittest.main()
