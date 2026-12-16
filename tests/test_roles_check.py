"""Tests for scripts/roles_check.py, the canon role check."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "roles_check.py"
GIT = [
    "git",
    "-c",
    "user.name=test",
    "-c",
    "user.email=test@example.com",
]

ROLES = {
    "roles": {
        "founder": {"title": "Owner", "perms": ["*"]},
        "writer": {
            "title": "Writer",
            "perms": ["lore.propose", "repo.pr"],
        },
        "game_designer": {
            "title": "Game Designer",
            "perms": ["repo.read", "repo.pr"],
        },
        "artist": {
            "title": "Visual Artist",
            "perms": ["style.propose", "repo.pr"],
        },
        "guest": {"title": "Observer", "perms": ["repo.read"]},
    },
    "members": {
        "FixtureOwner": {"role": "founder"},
        "FixtureWriter": {"role": "writer"},
        "FixtureArtist": {"role": "artist"},
        "FixtureDesigner": {"role": "game_designer"},
        "FixtureGuest": {"role": "guest"},
    },
}


def git(repo, *args):
    subprocess.run(
        GIT + list(args),
        cwd=repo,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class TestRolesCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        for folder in (
            "characters",
            "factions",
            "timeline",
            "style-guide",
            ".github/workflows",
        ):
            (self.repo / folder).mkdir(parents=True, exist_ok=True)
        (self.repo / "roles.json").write_text(
            json.dumps(ROLES), encoding="utf-8"
        )
        (self.repo / "CANON-CHANGELOG.md").write_text(
            "# Changelog\n", encoding="utf-8"
        )
        (self.repo / "characters" / "_TEMPLATE.md").write_text(
            "# Template\n", encoding="utf-8"
        )
        (self.repo / "factions" / "README.md").write_text(
            "# Factions\n", encoding="utf-8"
        )
        (self.repo / "timeline" / "README.md").write_text(
            "# Timeline\n", encoding="utf-8"
        )
        (self.repo / "style-guide" / "README.md").write_text(
            "# Style\n", encoding="utf-8"
        )
        (self.repo / ".github" / "workflows" / "ci.yml").write_text(
            "name: ci\n", encoding="utf-8"
        )
        git(self.repo, "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "base")
        self.base_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, text=True
        ).strip()

    def commit(self, message="change"):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", message)

    def run_check(self, actor, base=None, *extra):
        env = os.environ.copy()
        env["ACTOR"] = actor
        env["BASE_SHA"] = self.base_sha if base is None else base
        return subprocess.run(
            [sys.executable, str(CHECK), *extra],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_writer_entry_and_changelog_passes(self):
        (self.repo / "characters" / "entry-one.md").write_text(
            "# Entry\n", encoding="utf-8"
        )
        (self.repo / "CANON-CHANGELOG.md").write_text(
            "# Changelog\n\n- Change: Added characters/entry-one.md.\n",
            encoding="utf-8",
        )
        self.commit()
        result = self.run_check("FixtureWriter")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(
            "OK: role check passed for FixtureWriter (2 changed file(s))",
            result.stdout,
        )

    def test_artist_style_guide_passes(self):
        (self.repo / "style-guide" / "palette.md").write_text(
            "# Palette\n", encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureArtist")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FixtureArtist (1 changed file(s))", result.stdout)

    def test_founder_can_change_roles_and_workflow(self):
        roles = json.loads(
            (self.repo / "roles.json").read_text(encoding="utf-8")
        )
        (self.repo / "roles.json").write_text(
            json.dumps(roles, indent=2), encoding="utf-8"
        )
        workflow = self.repo / ".github" / "workflows" / "ci.yml"
        workflow.write_text("name: ci\n# changed\n", encoding="utf-8")
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FixtureOwner (2 changed file(s))", result.stdout)

    def test_actor_option_is_accepted(self):
        (self.repo / "characters" / "entry-one.md").write_text(
            "# Entry\n", encoding="utf-8"
        )
        self.commit()
        result = self.run_check("", None, "--actor", "FixtureWriter")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FixtureWriter (1 changed file(s))", result.stdout)

    def test_change_outside_allowed_area_fails_and_names_allowed(self):
        (self.repo / "style-guide" / "palette.md").write_text(
            "# Palette\n", encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureWriter")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("style-guide/palette.md", result.stdout)
        self.assertIn(
            "area 'style-guide/' needs 'style.propose'", result.stdout
        )
        self.assertIn(
            "actor 'FixtureWriter' (role 'writer') may not change it",
            result.stdout,
        )
        self.assertIn("FixtureArtist (artist)", result.stdout)
        self.assertIn("FixtureOwner (founder)", result.stdout)

    def test_only_founder_can_change_roles_and_workflows(self):
        roles = json.loads(
            (self.repo / "roles.json").read_text(encoding="utf-8")
        )
        (self.repo / "roles.json").write_text(
            json.dumps(roles, indent=2), encoding="utf-8"
        )
        workflow = self.repo / ".github" / "workflows" / "ci.yml"
        workflow.write_text("name: ci\n# changed\n", encoding="utf-8")
        self.commit()
        result = self.run_check("FixtureWriter")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("roles.json: area 'roles.json' needs '*'", result.stdout)
        self.assertIn(
            ".github/workflows/ci.yml: area '.github/workflows/' needs '*'",
            result.stdout,
        )
        self.assertIn("FixtureOwner (founder)", result.stdout)

    def test_unlisted_person_fails_by_name(self):
        (self.repo / "characters" / "entry-one.md").write_text(
            "# Entry\n", encoding="utf-8"
        )
        self.commit()
        result = self.run_check("MissingPerson")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(
            "roles.json: member 'MissingPerson' is not listed (missing role)",
            result.stdout,
        )

    def test_missing_role_fails(self):
        roles = json.loads(
            (self.repo / "roles.json").read_text(encoding="utf-8")
        )
        del roles["roles"]["writer"]
        (self.repo / "roles.json").write_text(
            json.dumps(roles), encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("roles.json: missing role 'writer'", result.stdout)

    def test_missing_area_fails(self):
        roles = json.loads(
            (self.repo / "roles.json").read_text(encoding="utf-8")
        )
        roles["roles"]["artist"]["perms"] = ["repo.pr"]
        (self.repo / "roles.json").write_text(
            json.dumps(roles), encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(
            "roles.json: missing area 'style-guide/' "
            "(no role grants 'style.propose')",
            result.stdout,
        )

    def test_malformed_json_fails(self):
        (self.repo / "roles.json").write_text("{", encoding="utf-8")
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("roles.json: invalid JSON:", result.stdout)

    def test_missing_roles_json_fails(self):
        (self.repo / "roles.json").unlink()
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("roles.json: missing", result.stdout)

    def test_missing_roles_section_fails(self):
        (self.repo / "roles.json").write_text(
            json.dumps({"members": ROLES["members"]}), encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("roles.json: missing 'roles'", result.stdout)

    def test_missing_members_section_fails(self):
        (self.repo / "roles.json").write_text(
            json.dumps({"roles": ROLES["roles"]}), encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("roles.json: missing 'members'", result.stdout)

    def test_missing_perms_list_fails(self):
        roles = json.loads(
            (self.repo / "roles.json").read_text(encoding="utf-8")
        )
        roles["roles"]["writer"] = {"title": "Writer"}
        (self.repo / "roles.json").write_text(
            json.dumps(roles), encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(
            "roles.json: role 'writer' is missing permission list 'perms'",
            result.stdout,
        )

    def test_member_with_unknown_role_fails(self):
        roles = json.loads(
            (self.repo / "roles.json").read_text(encoding="utf-8")
        )
        roles["members"]["FixtureNew"] = {"role": "editor"}
        (self.repo / "roles.json").write_text(
            json.dumps(roles), encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureOwner")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(
            "roles.json: member 'FixtureNew' has missing role 'editor'",
            result.stdout,
        )

    def test_push_without_base_uses_previous_commit(self):
        (self.repo / "style-guide" / "palette.md").write_text(
            "# Palette\n", encoding="utf-8"
        )
        self.commit()
        result = self.run_check("FixtureWriter", "")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("may not change", result.stdout)
        self.assertIn("style-guide/palette.md", result.stdout)


if __name__ == "__main__":
    unittest.main()
