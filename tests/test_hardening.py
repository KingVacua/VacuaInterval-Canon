"""Adversarial hardening tests for the canon check scripts."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]

CHAR_SECTIONS = (
    "## Story",
    "## Visual direction",
    "## Game mapping",
    "## Continuity notes",
)
CHAR_FIELDS = (
    "Alias / title",
    "Role in the story",
    "Origin",
    "Motivation",
    "Flaw",
    "Key relationships",
    "First appearance (issue / page)",
    "Silhouette and palette",
    "Signature props / costume",
    "Expressions to maintain",
    "Reference art path",
    "Playable class (if any)",
    "Core abilities (names only, stats live in the game repo)",
    "Playstyle in one line",
    "Voice / sound cues",
    "Must never",
    "Open questions",
    "Spoiler-sensitive facts (what must not be revealed before the Reveal date)",
)
FACTION_FIELDS = (
    "Name",
    "Ideology",
    "Leadership",
    "Territory",
    "Allies",
    "Enemies",
    "Characters that belong to it",
)
PLACE_FIELDS = (
    "Alias / title",
    "Role in the story",
    "Origin",
    "Key relationships",
    "Territory",
    "First appearance (issue / page)",
    "Silhouette and palette",
    "Signature props / costume",
    "Reference art path",
    "Voice / sound cues",
    "Must never",
    "Open questions",
    "Spoiler-sensitive facts (what must not be revealed before the Reveal date)",
)
TIMELINE_FIELDS = (
    "Alias / title",
    "Role in the story",
    "Origin",
    "Motivation",
    "Key relationships",
    "First appearance (issue / page)",
    "Reference art path",
    "Voice / sound cues",
    "Must never",
    "Open questions",
    "Spoiler-sensitive facts (what must not be revealed before the Reveal date)",
)
VALID_CHANGELOG = """# Canon Changelog

## 2026-12-18
- Date: 2026-12-18
- Change: Added characters/CHR-001.md for CHR-001.
- Affects comic: none yet
- Affects game: none yet
- Approved by: pending review
"""


def character_text(title="Entry One", canon_id="CHR-001", extra=""):
    lines = [
        f"# {title}",
        "",
        "Status: draft",
        f"Canon ID: {canon_id}",
        "Scope: shared",
        "Reveal: unreleased",
        "Alt-continuity: none",
    ]
    if extra:
        lines.extend(extra.splitlines())
    for label in CHAR_FIELDS:
        value = "none" if label == "Playable class (if any)" else "Placeholder"
        lines.append(f"- {label}: {value}")
    lines.extend(["", *CHAR_SECTIONS])
    return "\n".join(lines) + "\n"


def faction_text(title="Faction One", canon_id="FCT-001", extra=""):
    lines = [
        f"# {title}",
        "",
        "Status: draft",
        f"Canon ID: {canon_id}",
    ]
    if extra:
        lines.extend(extra.splitlines())
    for label in FACTION_FIELDS:
        lines.append(f"{label}: Placeholder")
    return "\n".join(lines) + "\n"


def place_text(title="Place One", canon_id="PLC-001", extra=""):
    lines = [
        f"# {title}",
        "",
        "Status: draft",
        f"Canon ID: {canon_id}",
        "Scope: shared",
        "Reveal: unreleased",
        "Alt-continuity: none",
    ]
    if extra:
        lines.extend(extra.splitlines())
    for label in PLACE_FIELDS:
        lines.append(f"- {label}: Placeholder")
    lines.extend(["", *CHAR_SECTIONS])
    return "\n".join(lines) + "\n"


def timeline_text(title="Event One", canon_id="EVT-001", extra=""):
    lines = [
        f"# {title}",
        "",
        "Status: draft",
        f"Canon ID: {canon_id}",
        "Scope: shared",
        "Reveal: unreleased",
        "Alt-continuity: none",
    ]
    if extra:
        lines.extend(extra.splitlines())
    for label in TIMELINE_FIELDS:
        lines.append(f"- {label}: Placeholder")
    lines.extend(["", *CHAR_SECTIONS])
    return "\n".join(lines) + "\n"


def run_script(script, cwd, *args, env=None, seed=None):
    run_env = dict(os.environ if env is None else env)
    run_env.pop("GITHUB_STEP_SUMMARY", None)
    run_env.pop("BASE_SHA", None)
    run_env.pop("ACTOR", None)
    if seed is not None:
        run_env["PYTHONHASHSEED"] = str(seed)
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        cwd=cwd,
        env=run_env,
        capture_output=True,
        text=True,
        check=False,
    )


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def git(repo, *args):
    result = subprocess.run(
        GIT + list(args), cwd=repo, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return result.stdout.strip()


def snapshot(root):
    result = {}
    for path in sorted(Path(root).rglob("*")):
        rel = path.relative_to(root)
        if ".git" in rel.parts:
            continue
        if path.is_file() and not path.is_symlink():
            result[rel.as_posix()] = path.read_bytes()
    return result


class HardeningBase(unittest.TestCase):
    def make_repo(self, with_index=False):
        temp = tempfile.TemporaryDirectory(prefix="canon-hardening-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for folder in ("characters", "factions", "places", "timeline", "docs"):
            (root / folder).mkdir()
        write(root / "CANON-CHANGELOG.md", VALID_CHANGELOG)
        write(root / "characters" / "CHR-001.md", character_text())
        if with_index:
            built = run_script(
                "canon_index.py", root, "--date", "2026-12-18"
            )
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        return root

    def outside_file(self, text="# Outside\n"):
        temp = tempfile.TemporaryDirectory(prefix="canon-outside-")
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "outside.md"
        path.write_text(text, encoding="utf-8")
        return path

    def make_unreadable(self, path):
        path.chmod(0)
        self.addCleanup(lambda: path.chmod(0o644) if path.exists() else None)

    def replace_with_symlink(self, path, target):
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
        os.symlink(target, path)

    def assert_one_error(self, result, needle):
        combined = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, combined)
        self.assertNotIn("Traceback", combined)
        lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, combined)
        self.assertTrue(lines[0].startswith("Error:"), lines[0])
        self.assertIn(needle, lines[0])


class TestFileFaults(HardeningBase):
    def test_entry_check_rejects_bad_changelog_files(self):
        def make_dir(path):
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists() or path.is_symlink():
                path.unlink()
            path.mkdir()

        faults = (
            ("missing", lambda root: (root / "CANON-CHANGELOG.md").unlink()),
            (
                "empty",
                lambda root: write(root / "CANON-CHANGELOG.md", ""),
            ),
            (
                "corrupt",
                lambda root: write_bytes(
                    root / "CANON-CHANGELOG.md", b"\xff\xfe"
                ),
            ),
            (
                "oversized",
                lambda root: write_bytes(
                    root / "CANON-CHANGELOG.md", b"x" * (1_048_576 + 10)
                ),
            ),
            (
                "unreadable",
                lambda root: self.make_unreadable(root / "CANON-CHANGELOG.md"),
            ),
            (
                "wrong type",
                lambda root: make_dir(root / "CANON-CHANGELOG.md"),
            ),
            (
                "escaping symlink",
                lambda root: self.replace_with_symlink(
                    root / "CANON-CHANGELOG.md", self.outside_file()
                ),
            ),
        )
        for label, mutate in faults:
            with self.subTest(fault=label):
                root = self.make_repo()
                mutate(root)
                result = run_script("entry_check.py", root)
                self.assert_one_error(result, "CANON-CHANGELOG.md")

    def test_entry_check_rejects_bad_entry_files(self):
        def make_dir(path):
            path.unlink()
            path.mkdir()

        entry_rel = Path("characters") / "CHR-001.md"
        faults = (
            ("empty", lambda root: write(root / entry_rel, "")),
            ("whitespace", lambda root: write(root / entry_rel, "   \n")),
            (
                "corrupt",
                lambda root: write_bytes(root / entry_rel, b"\xff\xfe"),
            ),
            (
                "oversized",
                lambda root: write_bytes(
                    root / entry_rel, b"x" * (1_048_576 + 10)
                ),
            ),
            (
                "unreadable",
                lambda root: self.make_unreadable(root / entry_rel),
            ),
            ("wrong type", lambda root: make_dir(root / entry_rel)),
            (
                "escaping symlink",
                lambda root: self.replace_with_symlink(
                    root / entry_rel, self.outside_file()
                ),
            ),
        )
        for label, mutate in faults:
            with self.subTest(fault=label):
                root = self.make_repo()
                mutate(root)
                result = run_script("entry_check.py", root)
                self.assert_one_error(result, "characters/CHR-001.md")

    def test_entry_check_rejects_missing_and_wrong_type_folders(self):
        for folder in ("characters", "factions", "places", "timeline"):
            with self.subTest(folder=folder, fault="missing"):
                root = self.make_repo()
                shutil.rmtree(root / folder)
                result = run_script("entry_check.py", root)
                self.assert_one_error(result, f"{folder}/")
            with self.subTest(folder=folder, fault="wrong type"):
                root = self.make_repo()
                shutil.rmtree(root / folder)
                write(root / folder, "not a directory\n")
                result = run_script("entry_check.py", root)
                self.assert_one_error(result, f"{folder}/")
            with self.subTest(folder=folder, fault="escaping symlink"):
                root = self.make_repo()
                outside = Path(tempfile.mkdtemp(prefix="canon-dir-"))
                self.addCleanup(shutil.rmtree, outside, True)
                (outside / "CHR-001.md").write_text(
                    character_text(), encoding="utf-8"
                )
                shutil.rmtree(root / folder)
                os.symlink(outside, root / folder)
                result = run_script("entry_check.py", root)
                self.assert_one_error(result, f"{folder}/")

    def test_canon_index_check_rejects_bad_index_files(self):
        def make_dir(path):
            path.unlink()
            path.mkdir()

        index_rel = Path("docs") / "CANON-INDEX.md"
        faults = (
            ("missing", lambda root: (root / index_rel).unlink()),
            ("empty", lambda root: write(root / index_rel, "")),
            (
                "corrupt",
                lambda root: write_bytes(root / index_rel, b"\xff\xfe"),
            ),
            (
                "oversized",
                lambda root: write_bytes(
                    root / index_rel, b"x" * (1_048_576 + 10)
                ),
            ),
            (
                "unreadable",
                lambda root: self.make_unreadable(root / index_rel),
            ),
            ("wrong type", lambda root: make_dir(root / index_rel)),
            (
                "escaping symlink",
                lambda root: self.replace_with_symlink(
                    root / index_rel, self.outside_file("# Index\n")
                ),
            ),
        )
        for label, mutate in faults:
            with self.subTest(fault=label):
                root = self.make_repo(with_index=True)
                mutate(root)
                result = run_script(
                    "canon_index_check.py", root, "--root", str(root)
                )
                self.assert_one_error(result, "docs/CANON-INDEX.md")

    def test_changelog_and_pairing_reject_bad_changelog(self):
        def make_dir(path):
            path.unlink()
            path.mkdir()

        faults = (
            ("missing", lambda root: (root / "CANON-CHANGELOG.md").unlink()),
            ("empty", lambda root: write(root / "CANON-CHANGELOG.md", "")),
            (
                "corrupt",
                lambda root: write_bytes(
                    root / "CANON-CHANGELOG.md", b"\xff\xfe"
                ),
            ),
            (
                "oversized",
                lambda root: write_bytes(
                    root / "CANON-CHANGELOG.md", b"x" * (1_048_576 + 10)
                ),
            ),
            (
                "unreadable",
                lambda root: self.make_unreadable(root / "CANON-CHANGELOG.md"),
            ),
            (
                "wrong type",
                lambda root: make_dir(root / "CANON-CHANGELOG.md"),
            ),
            (
                "escaping symlink",
                lambda root: self.replace_with_symlink(
                    root / "CANON-CHANGELOG.md", self.outside_file()
                ),
            ),
        )
        for label, mutate in faults:
            for script in ("changelog_check.py", "pairing_check.py"):
                with self.subTest(fault=label, script=script):
                    root = self.make_repo()
                    mutate(root)
                    result = run_script(script, root)
                    self.assert_one_error(result, "CANON-CHANGELOG.md")

    def test_roles_check_rejects_bad_roles_json(self):
        def make_dir(path):
            path.unlink()
            path.mkdir()

        faults = (
            ("missing", lambda root: (root / "roles.json").unlink()),
            ("empty", lambda root: write(root / "roles.json", "")),
            (
                "corrupt",
                lambda root: write_bytes(root / "roles.json", b"\xff\xfe"),
            ),
            (
                "oversized",
                lambda root: write_bytes(
                    root / "roles.json", b"x" * (1_048_576 + 10)
                ),
            ),
            (
                "unreadable",
                lambda root: self.make_unreadable(root / "roles.json"),
            ),
            ("wrong type", lambda root: make_dir(root / "roles.json")),
            (
                "escaping symlink",
                lambda root: self.replace_with_symlink(
                    root / "roles.json", self.outside_file("{}")
                ),
            ),
        )
        for label, mutate in faults:
            with self.subTest(fault=label):
                root = self.make_repo()
                write(root / "roles.json", (REPO / "roles.json").read_text())
                write(root / "README.md", "# Fixture\n")
                mutate(root)
                result = run_script(
                    "roles_check.py",
                    root,
                    "--actor",
                    "KingVacua",
                    "README.md",
                )
                self.assert_one_error(result, "roles.json")

    def test_cross_check_rejects_bad_entry_files_and_folders(self):
        def make_dir(path):
            path.unlink()
            path.mkdir()

        root = self.make_repo()
        mutate_entry = (
            ("empty", lambda r: write(r / "characters" / "CHR-001.md", "")),
            (
                "corrupt",
                lambda r: write_bytes(
                    r / "characters" / "CHR-001.md", b"\xff\xfe"
                ),
            ),
            (
                "oversized",
                lambda r: write_bytes(
                    r / "characters" / "CHR-001.md",
                    b"x" * (1_048_576 + 10),
                ),
            ),
            (
                "unreadable",
                lambda r: self.make_unreadable(
                    r / "characters" / "CHR-001.md"
                ),
            ),
            (
                "wrong type",
                lambda r: make_dir(r / "characters" / "CHR-001.md"),
            ),
            (
                "escaping symlink",
                lambda r: self.replace_with_symlink(
                    r / "characters" / "CHR-001.md", self.outside_file()
                ),
            ),
        )
        self.assertTrue(root.is_dir())
        for label, mutate in mutate_entry:
            with self.subTest(fault=label):
                case = self.make_repo()
                mutate(case)
                result = run_script(
                    "canon_cross_check.py", case, "--root", str(case)
                )
                self.assert_one_error(result, "characters/CHR-001.md")
        for label, mutate in (
            (
                "missing folder",
                lambda r: shutil.rmtree(r / "characters"),
            ),
            (
                "folder wrong type",
                lambda r: (
                    shutil.rmtree(r / "characters"),
                    write(r / "characters", "x\n"),
                ),
            ),
        ):
            with self.subTest(fault=label):
                case = self.make_repo()
                mutate(case)
                result = run_script(
                    "canon_cross_check.py", case, "--root", str(case)
                )
                self.assert_one_error(result, "characters/")

    def test_ci_check_rejects_corrupt_canon_file(self):
        root = self.make_repo(with_index=True)
        write(root / "roles.json", (REPO / "roles.json").read_text())
        write(root / "README.md", "# Fixture\n")
        git(root, "init", "-q")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "fixture")
        write_bytes(root / "characters" / "CHR-001.md", b"\xff\xfe")
        result = run_script("ci_check.py", root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertIn("characters/CHR-001.md", result.stdout)

    def test_non_markdown_file_in_canon_folder_fails(self):
        root = self.make_repo()
        write(root / "characters" / "CHR-001.txt", "not an entry\n")
        result = run_script("entry_check.py", root)
        self.assert_one_error(result, "characters/CHR-001.txt")

    def test_doc_truth_rejects_bad_existing_index(self):
        def make_dir(path):
            path.unlink()
            path.mkdir()

        index_rel = Path("docs") / "CANON-INDEX.md"
        faults = (
            ("empty", lambda root: write(root / index_rel, "")),
            (
                "corrupt",
                lambda root: write_bytes(root / index_rel, b"\xff\xfe"),
            ),
            (
                "wrong type",
                lambda root: make_dir(root / index_rel),
            ),
            (
                "escaping symlink",
                lambda root: self.replace_with_symlink(
                    root / index_rel, self.outside_file("# Index\n")
                ),
            ),
        )
        for label, mutate in faults:
            with self.subTest(fault=label):
                root = self.make_repo(with_index=True)
                mutate(root)
                result = run_script(
                    "doc_truth_check.py", root, "--root", str(root)
                )
                self.assert_one_error(result, "docs/CANON-INDEX.md")

    def test_canon_index_generator_does_not_change_index_on_bad_input(self):
        root = self.make_repo(with_index=True)
        index_path = root / "docs" / "CANON-INDEX.md"
        before = index_path.read_bytes()
        write_bytes(root / "characters" / "CHR-001.md", b"\xff\xfe")
        result = run_script("canon_index.py", root, "--date", "2026-12-18")
        self.assert_one_error(result, "characters/CHR-001.md")
        self.assertEqual(index_path.read_bytes(), before)

    def test_canon_index_generator_refuses_escaping_index_symlink(self):
        root = self.make_repo(with_index=True)
        index_path = root / "docs" / "CANON-INDEX.md"
        outside = self.outside_file("sentinel\n")
        outside.write_text("sentinel\n", encoding="utf-8")
        self.replace_with_symlink(index_path, outside)
        result = run_script("canon_index.py", root, "--date", "2026-12-18")
        self.assert_one_error(result, "docs/CANON-INDEX.md")
        self.assertEqual(outside.read_text(encoding="utf-8"), "sentinel\n")


class TestFieldValidation(HardeningBase):
    def test_duplicate_and_unknown_fields_fail(self):
        cases = (
            (
                "duplicate",
                character_text(extra="- Origin: Second origin"),
                ("Origin", "more than once"),
            ),
            (
                "unknown",
                character_text(extra="- Favorite color: blue"),
                ("Favorite color", "unknown field"),
            ),
        )
        for label, text, needles in cases:
            with self.subTest(case=label):
                root = self.make_repo()
                write(root / "characters" / "CHR-001.md", text)
                result = run_script("entry_check.py", root)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stdout + result.stderr)
                self.assertIn("characters/CHR-001.md", result.stdout)
                for needle in needles:
                    self.assertIn(needle, result.stdout)

    def test_ids_must_match_their_folder_prefix(self):
        cases = (
            ("characters", "CHR", "FCT-001", faction_text()),
            ("factions", "FCT", "CHR-001", character_text()),
            ("places", "PLC", "CHR-001", character_text()),
            ("timeline", "EVT", "CHR-001", character_text()),
        )
        for folder, prefix, bad_id, template in cases:
            with self.subTest(folder=folder):
                root = self.make_repo()
                text = template.replace(
                    template.splitlines()[3], f"Canon ID: {bad_id}"
                )
                path = root / folder / f"{bad_id}.md"
                write(path, text)
                result = run_script("entry_check.py", root)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f"{folder}/{bad_id}.md", result.stdout)
                self.assertIn(f"must look like {prefix}-001", result.stdout)

    def test_empty_titles_and_names_fail(self):
        root = self.make_repo()
        text = character_text().replace("# Entry One", "# ", 1)
        write(root / "characters" / "CHR-001.md", text)
        result = run_script("entry_check.py", root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("characters/CHR-001.md", result.stdout)
        self.assertIn("title heading", result.stdout)

        root = self.make_repo()
        write(
            root / "factions" / "FCT-001.md",
            faction_text(title=" ", canon_id="FCT-001"),
        )
        result = run_script("entry_check.py", root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("factions/FCT-001.md", result.stdout)
        self.assertIn("title heading", result.stdout)

    def test_control_characters_and_long_lines_fail(self):
        cases = (
            (
                "zero width",
                character_text(title="Entry\u200bOne"),
                "control or invisible",
            ),
            (
                "escape",
                character_text(title="Entry\x1bOne"),
                "control or invisible",
            ),
            (
                "long line",
                character_text().replace(
                    "- Origin: Placeholder", "- Origin: " + "x" * 20_000
                ),
                "too long",
            ),
        )
        for label, text, needle in cases:
            with self.subTest(case=label):
                root = self.make_repo()
                write(root / "characters" / "CHR-001.md", text)
                result = run_script("entry_check.py", root)
                self.assert_one_error(result, "characters/CHR-001.md")
                self.assertIn(needle, result.stdout)
        with self.subTest(case="nul byte"):
            root = self.make_repo()
            write_bytes(
                root / "characters" / "CHR-001.md",
                character_text().encode("utf-8") + b"\x00",
            )
            result = run_script("entry_check.py", root)
            self.assert_one_error(result, "characters/CHR-001.md")

    def test_printable_unicode_is_handled_without_crashing(self):
        root = self.make_repo()
        write(
            root / "characters" / "CHR-001.md",
            character_text(title="Entrée"),
        )
        result = run_script("entry_check.py", root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_canon_index_check_rejects_duplicate_entry_field(self):
        root = self.make_repo(with_index=True)
        text = character_text(extra="- Origin: Second origin")
        write(root / "characters" / "CHR-001.md", text)
        result = run_script(
            "canon_index_check.py", root, "--root", str(root)
        )
        self.assert_one_error(result, "characters/CHR-001.md")

    def test_changelog_duplicate_and_unknown_fields_fail(self):
        duplicate = VALID_CHANGELOG.replace(
            "- Change: Added characters/CHR-001.md for CHR-001.\n",
            "- Change: Added characters/CHR-001.md for CHR-001.\n"
            "- Change: Added a second change.\n",
        )
        unknown = VALID_CHANGELOG.replace(
            "- Approved by: pending review\n",
            "- Approved by: pending review\n- Reviewer: Someone\n",
        )
        for label, text, needle in (
            ("duplicate", duplicate, "more than once"),
            ("unknown", unknown, "unknown field 'Reviewer'"),
        ):
            with self.subTest(case=label):
                root = self.make_repo()
                write(root / "CANON-CHANGELOG.md", text)
                result = run_script("changelog_check.py", root)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stdout + result.stderr)
                self.assertIn("CANON-CHANGELOG.md", result.stdout)
                self.assertIn(needle, result.stdout)

    def test_long_lines_in_changelog_and_index_fail(self):
        root = self.make_repo(with_index=True)
        changelog = VALID_CHANGELOG.replace(
            "- Approved by: pending review",
            "- Approved by: pending review\n" + "x" * 20_000,
        )
        write(root / "CANON-CHANGELOG.md", changelog)
        for script in ("entry_check.py", "changelog_check.py", "canon_index_check.py"):
            with self.subTest(script=script):
                result = run_script(script, root)
                self.assert_one_error(result, "CANON-CHANGELOG.md")
        root = self.make_repo(with_index=True)
        index = root / "docs" / "CANON-INDEX.md"
        index.write_text(index.read_text() + "x" * 20_000 + "\n", encoding="utf-8")
        result = run_script(
            "canon_index_check.py", root, "--root", str(root)
        )
        self.assert_one_error(result, "docs/CANON-INDEX.md")

    def test_roles_wrong_field_types_fail_without_crash(self):
        cases = (
            ("top level list", lambda data: [], "top level must be an object"),
            ("roles not object", lambda data: {"roles": [], "members": {}}, "missing 'roles'"),
            (
                "member not object",
                lambda data: {
                    **data,
                    "members": {**data["members"], "KingVacua": ["founder"]},
                },
                "not an object",
            ),
            (
                "member role list",
                lambda data: {
                    **data,
                    "members": {
                        **data["members"],
                        "KingVacua": {"role": ["founder"]},
                    },
                },
                "missing role",
            ),
            (
                "perm number",
                lambda data: {
                    **data,
                    "roles": {
                        **data["roles"],
                        "writer": {"title": "Writer", "perms": [1]},
                    },
                },
                "non-string permission",
            ),
            (
                "unknown top field",
                lambda data: {**data, "extra": 1},
                "unknown top-level field",
            ),
            (
                "unknown role field",
                lambda data: {
                    **data,
                    "roles": {
                        **data["roles"],
                        "writer": {
                            "title": "Writer",
                            "perms": ["lore.propose", "repo.pr"],
                            "extra": 1,
                        },
                    },
                },
                "unknown field",
            ),
        )
        base = json.loads((REPO / "roles.json").read_text(encoding="utf-8"))
        for label, mutate, needle in cases:
            with self.subTest(case=label):
                root = self.make_repo()
                write(root / "README.md", "# Fixture\n")
                write(
                    root / "roles.json",
                    json.dumps(mutate(json.loads(json.dumps(base)))),
                )
                result = run_script(
                    "roles_check.py",
                    root,
                    "--actor",
                    "KingVacua",
                    "README.md",
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stdout + result.stderr)
                self.assertIn("roles.json", result.stdout)
                self.assertIn(needle, result.stdout)


class TestDeterminismArgsReadOnly(HardeningBase):
    def test_output_is_identical_under_two_hash_seeds(self):
        root = self.make_repo(with_index=True)
        write(
            root / "characters" / "CHR-001.md",
            character_text().replace(
                "- Key relationships: Placeholder",
                "- Key relationships: See EVT-999 and CHR-900.",
            ),
        )
        built = run_script("canon_index.py", root, "--date", "2026-12-18")
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        commands = (
            ("entry_check.py", ()),
            ("changelog_check.py", ()),
            ("canon_index_check.py", ("--root", str(root))),
            ("canon_cross_check.py", ("--root", str(root))),
            ("roles_check.py", ("--actor", "MissingPerson", "README.md")),
        )
        write(root / "README.md", "# Fixture\n")
        for script, args in commands:
            with self.subTest(script=script):
                first = run_script(script, root, *args, seed=1)
                second = run_script(script, root, *args, seed=2)
                self.assertEqual(first.returncode, second.returncode)
                self.assertEqual(first.stdout, second.stdout)
        index_first = root / "docs" / "CANON-INDEX.md"
        first = run_script(
            "canon_index.py", root, "--date", "2026-12-18", seed=1
        )
        text_first = index_first.read_text(encoding="utf-8")
        second = run_script(
            "canon_index.py", root, "--date", "2026-12-18", seed=2
        )
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(text_first, index_first.read_text(encoding="utf-8"))

    def test_bad_arguments_give_one_error_line_and_exit_one(self):
        root = self.make_repo()
        scripts = (
            "entry_check.py",
            "pairing_check.py",
            "changelog_check.py",
            "roles_check.py",
            "canon_index.py",
            "canon_index_check.py",
            "canon_cross_check.py",
            "doc_truth_check.py",
            "canon_from_issue.py",
            "ci_check.py",
        )
        for script in scripts:
            with self.subTest(script=script):
                result = run_script(script, root, "--definitely-bad")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stdout + result.stderr)
                lines = [
                    line
                    for line in result.stdout.strip().splitlines()
                    if line.strip()
                ]
                self.assertEqual(len(lines), 1, result.stdout + result.stderr)
                self.assertTrue(lines[0].startswith("Error:"), lines[0])

    def test_check_scripts_stay_read_only(self):
        root = self.make_repo(with_index=True)
        write(root / "roles.json", (REPO / "roles.json").read_text())
        write(root / "README.md", "# Fixture\n")
        git(root, "init", "-q")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "fixture")
        before = snapshot(root)
        commands = (
            ("entry_check.py", ()),
            ("changelog_check.py", ()),
            ("canon_index_check.py", ("--root", str(root))),
            ("pairing_check.py", ()),
            ("roles_check.py", ("--actor", "KingVacua", "README.md")),
            ("ci_check.py", ()),
            ("canon_cross_check.py", ("--root", str(root))),
            ("doc_truth_check.py", ()),
        )
        for script, args in commands:
            with self.subTest(script=script):
                result = run_script(script, root, *args)
                self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertEqual(snapshot(root), before)


class FakeGitHub:
    def __init__(self):
        self.existing_branches = set()
        self.commits = []
        self.pull_requests = []
        self.comments = []

    def branch_exists(self, repo, branch):
        return branch in self.existing_branches

    def commit_files(self, repo, branch, base_sha, files, message):
        self.commits.append(
            {
                "repo": repo,
                "branch": branch,
                "base_sha": base_sha,
                "files": dict(files),
                "message": message,
            }
        )
        self.existing_branches.add(branch)
        return {"sha": "fake-commit"}

    def open_pull_request(self, repo, head, base, title, body):
        self.pull_requests.append(
            {
                "repo": repo,
                "head": head,
                "base": base,
                "title": title,
                "body": body,
            }
        )
        return {
            "html_url": f"https://github.com/{repo}/pull/{len(self.pull_requests)}",
            "number": len(self.pull_requests),
        }

    def comment_issue(self, repo, number, body):
        self.comments.append({"repo": repo, "number": number, "body": body})
        return {"id": len(self.comments)}


def load_canon_from_issue():
    spec = importlib.util.spec_from_file_location(
        "canon_from_issue_hardening", SCRIPTS / "canon_from_issue.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def issue_form(**overrides):
    values = {
        "Type": "character",
        "Name": "Form Entry",
        "Summary": "Placeholder summary",
        "Scope": "shared",
        "Playable class (if any)": "none",
        "Draft": "- [X] This entry is a draft, not LOCKED.",
    }
    values.update(overrides)
    lines = []
    for label, value in values.items():
        lines.extend([f"### {label}", value if value else "_No response_", ""])
    return "\n".join(lines)


def make_event(body, number=7, login="KingVacua"):
    return {
        "action": "opened",
        "issue": {
            "number": number,
            "body": body,
            "user": {"login": login},
        },
        "repository": {"full_name": "KingVacua/VacuaInterval-Canon"},
    }


class TestCanonFromIssueHardening(HardeningBase):
    def setUp(self):
        self.module = load_canon_from_issue()

    def copy_repo(self):
        temp = tempfile.mkdtemp(prefix="canon-hardening-form-")
        self.addCleanup(shutil.rmtree, temp, True)
        root = Path(temp) / "repo"
        shutil.copytree(
            REPO,
            root,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        git(root, "init", "-q")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "base")
        return root, git(root, "rev-parse", "HEAD")

    def test_non_owner_is_refused_and_no_file_is_touched(self):
        root, head = self.copy_repo()
        before = snapshot(root)
        github = FakeGitHub()
        result = self.module.process_issue(
            root, make_event(issue_form(), login="NotTheOwner"), github, today="2026-12-18"
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertEqual(len(github.comments), 1)
        self.assertIn("only KingVacua", github.comments[0]["body"])
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(snapshot(root), before)
        self.assertEqual(git(root, "rev-parse", "HEAD"), head)

    def test_bad_values_refuse_without_any_file_change(self):
        duplicate_body = issue_form() + "\n### Name\nDuplicate Name\n"
        cases = (
            ("missing name", issue_form(Name=""), None),
            ("control char name", issue_form(Name="Bad\x1bName"), None),
            ("long name", issue_form(Name="A" * 5000), None),
            ("duplicate field", duplicate_body, None),
            (
                "place missing scope",
                issue_form(Type="place", Name="Place One", Scope=""),
                None,
            ),
            (
                "corrupt template",
                issue_form(Type="faction", Name="Faction One"),
                lambda root: write_bytes(
                    root / "templates" / "faction.md", b"\xff\xfe"
                ),
            ),
            (
                "escaping template symlink",
                issue_form(Type="place", Name="Place One"),
                lambda root: self.replace_with_symlink(
                    root / "templates" / "place.md", self.outside_file()
                ),
            ),
            (
                "corrupt index",
                issue_form(),
                lambda root: write_bytes(
                    root / "docs" / "CANON-INDEX.md", b"\xff\xfe"
                ),
            ),
        )
        for label, body, prepare in cases:
            with self.subTest(case=label):
                root, head = self.copy_repo()
                if prepare:
                    prepare(root)
                before = snapshot(root)
                github = FakeGitHub()
                result = self.module.process_issue(
                    root,
                    make_event(body, number=30),
                    github,
                    today="2026-12-18",
                )
                self.assertTrue(result.startswith("refused:"), result)
                self.assertEqual(len(github.comments), 1)
                self.assertTrue(
                    github.comments[0]["body"].startswith(
                        "Cannot add canon entry: "
                    )
                )
                self.assertEqual(github.commits, [])
                self.assertEqual(github.pull_requests, [])
                self.assertEqual(snapshot(root), before)
                self.assertEqual(git(root, "rev-parse", "HEAD"), head)

    def test_failed_check_rolls_back_local_commit_and_files(self):
        root, head = self.copy_repo()
        template = root / "characters" / "_TEMPLATE.md"
        text = "\n".join(
            line
            for line in template.read_text(encoding="utf-8").splitlines()
            if not line.startswith("- Origin:")
        ) + "\n"
        template.write_text(text, encoding="utf-8")
        before = snapshot(root)
        github = FakeGitHub()
        result = self.module.process_issue(
            root, make_event(issue_form(), number=31), github, today="2026-12-18"
        )
        self.assertTrue(result.startswith("refused:"), result)
        self.assertIn("entry check failed", github.comments[0]["body"])
        self.assertEqual(github.commits, [])
        self.assertEqual(github.pull_requests, [])
        self.assertEqual(snapshot(root), before)
        self.assertEqual(git(root, "rev-parse", "HEAD"), head)

    def test_success_touches_only_entry_changelog_and_generated_index(self):
        root, _head = self.copy_repo()
        before = snapshot(root)
        github = FakeGitHub()
        result = self.module.process_issue(
            root, make_event(issue_form(), number=32), github, today="2026-12-18"
        )
        self.assertTrue(result.startswith("opened:"), result)
        after = snapshot(root)
        changed = {
            path for path in set(before) | set(after)
            if before.get(path) != after.get(path)
        }
        expected = {
            "characters/CHR-001.md",
            "CANON-CHANGELOG.md",
            "docs/CANON-INDEX.md",
        }
        self.assertEqual(changed, expected)
        self.assertEqual(set(github.commits[0]["files"]), expected)


if __name__ == "__main__":
    unittest.main()
