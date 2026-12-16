"""Tests for the cross-check report claim check in scripts/doc_truth_check.py."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "doc_truth_check.py"


class TestCrossCheckDocTruth(unittest.TestCase):
    def make_repo(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "docs").mkdir()
        (root / "scripts").mkdir()
        (root / "tests").mkdir()
        (root / ".github" / "workflows").mkdir(parents=True)
        (root / "docs" / "GUIDE.md").write_text("# Guide\n", encoding="utf-8")
        return root

    @staticmethod
    def add_cross_check(root, findings=0, timeline=0):
        (root / "scripts" / "canon_cross_check.py").write_text(
            "class Entry:\n"
            "    def __init__(self, folder):\n"
            "        self.folder = folder\n\n"
            "def build_findings(root):\n"
            f"    return ['finding'] * {findings}\n\n"
            "def load_entries(root):\n"
            f"    return [Entry('timeline') for _ in range({timeline})]\n",
            encoding="utf-8",
        )
        (root / "docs" / "CROSS-CHECK.md").write_text(
            "# Canon Cross-check\n\n"
            "- Findings: 0\n"
            "- Timeline entries: 0\n\n"
            "Run `python scripts/canon_cross_check.py`.\n",
            encoding="utf-8",
        )

    @staticmethod
    def run_check(root):
        return subprocess.run(
            [sys.executable, str(CHECK)],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cross_check_doc_true_claims_pass(self):
        root = self.make_repo()
        self.add_cross_check(root, findings=0, timeline=0)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_cross_check_doc_wrong_claims_fail(self):
        root = self.make_repo()
        self.add_cross_check(root, findings=2, timeline=3)
        result = self.run_check(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("docs/CROSS-CHECK.md:3", result.stdout)
        self.assertIn("says 0 findings", result.stdout)
        self.assertIn("finds 2 now", result.stdout)
        self.assertIn("docs/CROSS-CHECK.md:4", result.stdout)
        self.assertIn("says 0 timeline entries", result.stdout)
        self.assertIn("holds 3 timeline entries now", result.stdout)


if __name__ == "__main__":
    unittest.main()
