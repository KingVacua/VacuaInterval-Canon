"""Regression tests for the Canon process guard (P100/P88)."""

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


class WorkflowGuardTest(unittest.TestCase):
    def workflow_text(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_every_workflow_has_concurrency_group(self):
        found = sorted(WORKFLOWS.glob("*.yml"))
        self.assertTrue(found)
        for path in found:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("concurrency:\n", text)
                self.assertRegex(text, r"(?m)^  group: \S")

    def test_canon_index_does_not_push_to_main(self):
        text = self.workflow_text("canon-index.yml")
        self.assertNotRegex(text, r"git\s+push[^\n]*\b(?:HEAD:main|main)\b")
        self.assertIn("refs/heads/$branch", text)
        self.assertIn("gh pr create", text)
        self.assertIn("pull-requests: write", text)
        self.assertIn("git diff --cached --quiet", text)

    def test_canon_index_keeps_no_cancel_concurrency(self):
        text = self.workflow_text("canon-index.yml")
        self.assertIn("concurrency:\n", text)
        self.assertIn("  group: canon-index-main\n", text)
        self.assertIn("  cancel-in-progress: false\n", text)

    def test_agents_has_process_rules_and_knowledge_path(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("What this repo is", text)
        self.assertIn("never commit to `main`", text)
        self.assertIn("merge only when every job passed", text)
        self.assertIn("Never weaken, skip or remove a check", text)
        self.assertIn("plans/knowledge/ci-causes.md", text)


if __name__ == "__main__":
    unittest.main()
