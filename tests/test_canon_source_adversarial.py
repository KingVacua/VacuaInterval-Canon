"""Adversarial tests for the shared canon source reader and writer."""
from __future__ import annotations

import copy
import errno
import importlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
SCRIPT = SCRIPTS / "canon_source.py"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
MARKER = "VACUA-CANON-SOURCE"


def source_section(ident="BOOK-VACUA-0001", title="Example", status="OPEN",
                   owner_note="", body="Body text"):
    return {
        "id": ident,
        "title": title,
        "status": status,
        "owner_note": owner_note,
        "body": body,
    }


def source_object(sections=None, marker=MARKER, version=1):
    return {
        "marker": marker,
        "version": version,
        "sections": [] if sections is None else sections,
    }


def source_json(sections=None, marker=MARKER, version=1):
    return json.dumps(source_object(sections, marker, version), indent=2) + "\n"


def markdown_source(sections=None, marker=MARKER, front=None):
    if front is None:
        front = json.dumps({"marker": marker, "version": 1})
    lines = ["---", front, "---"]
    for section in ([] if sections is None else sections):
        lines.append(
            f"<!-- canon-section id={section['id']} "
            f"status={section['status']} -->"
        )
        lines.append(f"# {section['title']}")
        lines.append(f"owner_note: {section['owner_note']}")
        lines.append(section["body"])
    return "\n".join(lines) + "\n"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")


def run_cli(cwd, *args, env=None):
    run_env = dict(os.environ if env is None else env)
    run_env.pop("GITHUB_STEP_SUMMARY", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        env=run_env,
        capture_output=True,
        text=True,
        check=False,
    )


def error_lines(result):
    return [line for line in result.stdout.splitlines() if line.startswith("Error:")]


class TempRoot(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "source.json"
        write(self.target, source_json([source_section()]))

    def tearDown(self):
        self._tmp.cleanup()

    def assert_plain_error_and_unchanged(self, result, before, target=None):
        target = target or self.target
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = error_lines(result)
        self.assertEqual(len(lines), 1, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(list(target.parent.glob(".canon-write-*")), [])


class InputRiskTests(TempRoot):
    def check_bad_candidate(self, name, data):
        before = self.target.read_bytes()
        candidate = self.root / name
        if data is not None:
            write(candidate, data)
        result = run_cli(self.root, "write", "source.json", "--from", name)
        self.assert_plain_error_and_unchanged(result, before)

    def test_missing_file_is_one_plain_error_and_writes_nothing(self):
        self.check_bad_candidate("missing.json", None)

    def test_empty_file_is_one_plain_error_and_writes_nothing(self):
        self.check_bad_candidate("empty.json", "")

    def test_bad_json_is_one_plain_error_and_writes_nothing(self):
        self.check_bad_candidate("bad.json", "{not json\n")

    def test_bad_markdown_front_matter_is_one_plain_error_and_writes_nothing(self):
        self.check_bad_candidate("bad.md", "---\nnot json\n---\n")

    def test_wrong_type_is_one_plain_error_and_writes_nothing(self):
        self.check_bad_candidate(
            "wrong_type.json",
            json.dumps({
                "marker": MARKER,
                "version": 1,
                "sections": "not a list",
            }),
        )

    def test_missing_required_field_is_one_plain_error_and_writes_nothing(self):
        section = source_section()
        section.pop("body")
        self.check_bad_candidate(
            "missing_field.json", source_json([section])
        )

    def test_duplicate_id_is_one_plain_error_and_writes_nothing(self):
        self.check_bad_candidate(
            "duplicate.json",
            source_json([source_section(), source_section()]),
        )

    def test_check_missing_file_is_one_plain_error(self):
        result = run_cli(self.root, "check", "missing.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")


class MarkerRiskTests(TempRoot):
    def test_document_with_no_marker_is_refused(self):
        section = source_section()
        candidate = source_object([section])
        candidate.pop("marker")
        before = self.target.read_bytes()
        write(self.root / "nomarker.json", json.dumps(candidate))
        result = run_cli(self.root, "write", "source.json", "--from", "nomarker.json")
        self.assert_plain_error_and_unchanged(result, before)

    def test_markdown_document_with_no_marker_is_refused(self):
        before = self.target.read_bytes()
        front = json.dumps({"version": 1})
        write(self.root / "nomarker.md", markdown_source([source_section()], front=front))
        result = run_cli(self.root, "write", "source.json", "--from", "nomarker.md")
        self.assert_plain_error_and_unchanged(result, before)

    def test_document_with_two_markers_is_refused(self):
        before = self.target.read_bytes()
        raw = (
            '{"marker":"' + MARKER + '","marker":"' + MARKER +
            '","version":1,"sections":[]}\n'
        )
        write(self.root / "twomarkers.json", raw)
        result = run_cli(self.root, "write", "source.json", "--from", "twomarkers.json")
        self.assert_plain_error_and_unchanged(result, before)

    def test_markdown_document_with_two_markers_is_refused(self):
        before = self.target.read_bytes()
        front = '{"marker":"' + MARKER + '","marker":"' + MARKER + '","version":1}'
        write(self.root / "twomarkers.md", markdown_source([], front=front))
        result = run_cli(self.root, "write", "source.json", "--from", "twomarkers.md")
        self.assert_plain_error_and_unchanged(result, before)

    def test_locked_section_with_no_owner_note_is_refused(self):
        before = self.target.read_bytes()
        locked = source_section(status="LOCKED", owner_note="")
        write(self.root / "locked.json", source_json([locked]))
        result = run_cli(self.root, "write", "source.json", "--from", "locked.json")
        self.assert_plain_error_and_unchanged(result, before)
        self.assertIn("owner_note", result.stdout)

    def test_open_patch_cannot_change_locked_section(self):
        locked = source_section(
            ident="BOOK-VACUA-0001",
            status="LOCKED",
            owner_note="Locked by Vacua",
            body="Original locked text.",
        )
        write(self.target, source_json([locked]))
        before = self.target.read_bytes()
        patch = source_section(
            ident="BOOK-VACUA-0001",
            title="Changed title",
            status="OPEN",
            body="Changed open text.",
        )
        write(self.root / "patch.json", source_json([patch]))
        result = run_cli(self.root, "write", "source.json", "--from", "patch.json")
        self.assert_plain_error_and_unchanged(result, before)
        self.assertIn("LOCKED", result.stdout)
        self.assertNotIn("Original locked text", result.stdout)
        self.assertNotIn("Changed open text", result.stdout)

    def test_removing_or_unlocking_locked_section_is_refused(self):
        locked = source_section(
            status="LOCKED", owner_note="Locked by Vacua", body="Keep."
        )
        write(self.target, source_json([locked]))
        before = self.target.read_bytes()
        cases = [
            source_json([]),
            source_json([source_section(status="OPEN", body="Keep.")]),
            source_json([source_section(status="LOCKED", owner_note="Other", body="Keep.")]),
        ]
        for index, candidate in enumerate(cases):
            write(self.root / f"case{index}.json", candidate)
            result = run_cli(self.root, "write", "source.json", "--from", f"case{index}.json")
            self.assert_plain_error_and_unchanged(result, before)

    def test_tool_cannot_set_locked_status(self):
        before = self.target.read_bytes()
        locked = source_section(
            ident="BOOK-VACUA-0002", status="LOCKED", owner_note="I lock this"
        )
        write(self.root / "newlocked.json", source_json([source_section(), locked]))
        result = run_cli(self.root, "write", "source.json", "--from", "newlocked.json")
        self.assert_plain_error_and_unchanged(result, before)

    def test_preserving_locked_section_and_adding_open_section_allows_write(self):
        locked = source_section(
            status="LOCKED", owner_note="Locked by Vacua", body="Keep exactly."
        )
        write(self.target, source_json([locked]))
        added = source_section(ident="BOOK-VACUA-0002", body="New open text.")
        write(self.root / "added.json", source_json([locked, added]))
        result = run_cli(self.root, "write", "source.json", "--from", "added.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            (self.root / "source.json").read_bytes(),
            (self.root / "added.json").read_bytes(),
        )

    def test_safe_files_writer_refuses_locked_change_for_any_tool(self):
        imports = importlib.import_module("safe_files")
        old_section = source_section(
            status="LOCKED", owner_note="Locked by Vacua", body="Old."
        )
        old_text = source_json([old_section])
        new_text = source_json([
            source_section(status="OPEN", body="Changed through safe_files.")
        ])
        write(self.target, old_text)
        before = self.target.read_bytes()
        with self.assertRaises(imports.CheckError):
            imports.write_text_file(self.root, self.target, "source.json", new_text)
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual(list(self.root.glob(".canon-write-*")), [])

    def test_safe_files_append_refuses_locked_change(self):
        imports = importlib.import_module("safe_files")
        old_section = source_section(
            status="LOCKED", owner_note="Locked by Vacua", body="Old."
        )
        write(self.target, source_json([old_section]))
        before = self.target.read_bytes()
        with self.assertRaises(imports.CheckError):
            imports.append_text_file(self.root, self.target, "source.json", "junk\n")
        self.assertEqual(self.target.read_bytes(), before)


class WriteRiskTests(TempRoot):
    def test_two_writers_at_once_leave_one_complete_file(self):
        base = source_section(title="Base", body="Base text.")
        write(self.target, source_json([base]))
        candidate_a = source_section(title="First", body="A" * 3000)
        candidate_b = source_section(title="Second", body="B" * 3000)
        write(self.root / "a.json", source_json([candidate_a]))
        write(self.root / "b.json", source_json([candidate_b]))
        expected = {
            (self.root / "a.json").read_bytes(),
            (self.root / "b.json").read_bytes(),
        }
        for _ in range(8):
            write(self.target, source_json([base]))
            first = subprocess.Popen(
                [sys.executable, str(SCRIPT), "write", "source.json", "--from", "a.json"],
                cwd=self.root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            second = subprocess.Popen(
                [sys.executable, str(SCRIPT), "write", "source.json", "--from", "b.json"],
                cwd=self.root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            out_a = first.communicate(timeout=30)
            out_b = second.communicate(timeout=30)
            self.assertEqual(first.returncode, 0, out_a)
            self.assertEqual(second.returncode, 0, out_b)
            final = self.target.read_bytes()
            self.assertIn(final, expected)
            self.assertEqual(list(self.root.glob(".canon-write-*")), [])
            self.assertEqual(list(self.root.glob(".*.lock")), [])

    def test_full_disk_failure_keeps_old_file_readable_and_no_temp(self):
        imports = importlib.import_module("safe_files")
        canon_source = importlib.import_module("canon_source")
        before = source_json([source_section(title="Old")])
        write(self.target, before)
        added = source_section(ident="BOOK-VACUA-0002", body="New.")
        new_doc = canon_source.parse_text(
            source_json([source_section(title="Old"), added]), "source.json"
        )
        with mock.patch.object(
            imports.os,
            "fsync",
            side_effect=OSError(errno.ENOSPC, "No space left on device"),
        ):
            with self.assertRaises(imports.CheckError):
                canon_source.save_source(self.root, self.target, new_doc)
        self.assertEqual(self.target.read_text(encoding="utf-8"), before)
        self.assertEqual(list(self.root.glob(".canon-write-*")), [])

    def test_replace_failure_keeps_old_file_readable_and_no_temp(self):
        imports = importlib.import_module("safe_files")
        before = source_json([source_section(title="Old")])
        write(self.target, before)
        with mock.patch.object(
            imports.os,
            "replace",
            side_effect=OSError(errno.ENOSPC, "No space left on device"),
        ):
            with self.assertRaises(imports.CheckError):
                imports.write_text_file(
                    self.root,
                    self.target,
                    "source.json",
                    source_json([source_section(title="New")]),
                )
        self.assertEqual(self.target.read_text(encoding="utf-8"), before)
        self.assertEqual(list(self.root.glob(".canon-write-*")), [])

    def test_read_only_folder_refuses_write_and_keeps_old(self):
        imports = importlib.import_module("safe_files")
        canon_source = importlib.import_module("canon_source")
        before = self.target.read_bytes()
        new_doc = canon_source.parse_text(
            source_json([source_section(title="New")]), "source.json"
        )
        self.target.parent.chmod(0o555)
        try:
            with self.assertRaises(imports.CheckError):
                canon_source.save_source(self.root, self.target, new_doc)
            self.assertEqual(self.target.read_bytes(), before)
            self.assertEqual(list(self.root.glob(".canon-write-*")), [])
        finally:
            self.target.parent.chmod(0o755)


class EncodingRiskTests(TempRoot):
    def load_with_cli(self, name, data):
        path = self.root / name
        write(path, data)
        result = run_cli(self.root, "check", name)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_bom_loads_same_content(self):
        text = source_json([source_section(title="BOM title", body="BOM body")])
        plain = self.load_with_cli("plain.json", text)
        bom = self.load_with_cli("bom.json", b"\xef\xbb\xbf" + text.encode("utf-8"))
        self.assertEqual(bom, plain)

    def test_crlf_loads_same_content_and_write_preserves_crlf(self):
        text = source_json([source_section(title="CRLF title", body="CRLF body")])
        plain = self.load_with_cli("plain.json", text)
        crlf_text = text.replace("\n", "\r\n")
        crlf = self.load_with_cli("crlf.json", crlf_text.encode("utf-8"))
        self.assertEqual(crlf, plain)
        write(self.target, crlf_text.encode("utf-8"))
        write(self.root / "new.json", source_json([
            source_section(title="Changed title", body="Changed body")
        ]))
        result = run_cli(self.root, "write", "source.json", "--from", "new.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        final = self.target.read_bytes()
        self.assertNotIn(b"\n", final.replace(b"\r\n", b""))
        self.assertIn(b"\r\n", final)

    def test_write_preserves_bom_and_missing_final_newline(self):
        text = source_json([source_section(title="Keep style")])
        write(self.target, b"\xef\xbb\xbf" + text.rstrip("\n").encode("utf-8"))
        write(self.root / "new.json", source_json([
            source_section(title="Changed title", body="Changed")
        ]))
        result = run_cli(self.root, "write", "source.json", "--from", "new.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        final = self.target.read_bytes()
        self.assertTrue(final.startswith(b"\xef\xbb\xbf"))
        self.assertFalse(final.endswith(b"\n"))
        self.assertIn(b"Changed title", final)

    def test_no_final_newline_loads_same_content(self):
        text = source_json([source_section(title="No newline")])
        plain = self.load_with_cli("plain.json", text)
        nonewline = self.load_with_cli("nonewline.json", text.rstrip("\n"))
        self.assertEqual(nonewline, plain)

    def test_lone_carriage_return_is_refused_plainly(self):
        text = source_json([source_section()]).replace("\n", "\r")
        write(self.root / "cr.json", text.encode("utf-8"))
        result = run_cli(self.root, "check", "cr.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")

    def test_mixed_line_endings_are_refused_plainly(self):
        text = source_json([source_section()])
        mixed = text.replace("\n", "\r\n", 1)
        write(self.root / "mixed.json", mixed.encode("utf-8"))
        result = run_cli(self.root, "check", "mixed.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")

    def test_markdown_crlf_loads_same_content_and_write_preserves_crlf(self):
        text = markdown_source([
            source_section(title="Markdown pair", body="Line one\nLine two")
        ])
        plain = self.load_with_cli("plain.md", text)
        write(self.target, b"")
        crlf_text = text.replace("\n", "\r\n")
        crlf = self.load_with_cli("crlf.md", crlf_text.encode("utf-8"))
        self.assertEqual(crlf, plain)
        write(self.target, crlf_text.encode("utf-8"))
        write(self.root / "new.md", markdown_source([
            source_section(title="Markdown changed", body="Changed")
        ]))
        result = run_cli(self.root, "write", "source.json", "--from", "new.md")
        # Target is JSON: writing a Markdown document into a .json target is refused.
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(self.target.read_bytes(), crlf_text.encode("utf-8"))


class SizeRiskTests(TempRoot):
    def test_five_mib_file_is_refused_plainly(self):
        path = self.root / "huge.json"
        path.write_bytes(b" " * (5 * 1024 * 1024))
        result = run_cli(self.root, "check", "huge.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")

    def test_ten_thousand_sections_are_refused_plainly(self):
        sections = [
            {
                "id": f"BOOK-VACUA-{i:04d}",
                "title": "T",
                "status": "OPEN",
                "owner_note": "",
                "body": "",
            }
            for i in range(10000)
        ]
        text = json.dumps(source_object(sections), separators=(",", ":"))
        write(self.root / "many.json", text)
        result = run_cli(self.root, "check", "many.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")

    def test_two_hundred_thousand_character_body_is_refused_plainly(self):
        section = source_section(body="x" * 200000)
        write(self.root / "bigbody.json", source_json([section]))
        result = run_cli(self.root, "check", "bigbody.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")

    def test_one_long_single_line_is_refused_plainly(self):
        section = source_section(body="word " * 3000)
        text = json.dumps(source_object([section]), separators=(",", ":"))
        write(self.root / "longline.json", text)
        result = run_cli(self.root, "check", "longline.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertEqual(result.stderr, "")


class HostileRiskTests(TempRoot):
    def test_hostile_text_is_not_in_report_and_never_reaches_shell(self):
        marker_file = self.root / "pwned"
        hostile_title = (
            "Quote \" ' $(touch pwned) `touch pwned2` [link](http://evil.example/x) "
            "שלום مرحبا ghp_secretTOKEN123 user@example.com"
        )
        hostile_body = (
            "Body \"quote\" $(touch pwned) `id` [md](https://bad.example) "
            "RTL שלום\\nمرحبا token ghp_secretTOKEN123 mail user@example.com"
        )
        write(self.root / "hostile.json", source_json([
            source_section(
                ident="BOOK-VACUA-0001",
                title=hostile_title,
                body=hostile_body,
            )
        ]))
        result = run_cli(self.root, "check", "hostile.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = result.stdout
        for raw in (
            "$(touch", "`touch", "pwned2", "[link]", "evil.example",
            "שלום", "مرحبا", "ghp_secretTOKEN123", "user@example.com",
            "Quote", "Body",
        ):
            self.assertNotIn(raw, output)
        self.assertFalse(marker_file.exists())
        self.assertFalse((self.root / "pwned2").exists())
        report = json.loads(output)
        self.assertEqual(report["section_count"], 1)
        self.assertEqual(report["sections"], [
            {"id": "BOOK-VACUA-0001", "status": "OPEN"}
        ])

    def test_newline_in_title_is_refused_without_echoing_it(self):
        hostile = "Line one\n$(touch pwned)"
        write(self.root / "newline_title.json", source_json([
            source_section(title=hostile, body="ok")
        ]))
        result = run_cli(self.root, "check", "newline_title.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertNotIn("$(touch", result.stdout)
        self.assertNotIn("Line one", result.stdout)
        self.assertFalse((self.root / "pwned").exists())

    def test_markdown_hostile_text_is_not_raw(self):
        marker_file = self.root / "pwned"
        hostile_title = "MD $(touch pwned) [x](http://evil.example) שלום"
        write(self.root / "hostile.md", markdown_source([
            source_section(title=hostile_title, body="`touch pwned`")
        ]))
        result = run_cli(self.root, "check", "hostile.md")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for raw in ("$(touch", "pwned", "[x]", "evil.example", "שלום"):
            self.assertNotIn(raw, result.stdout)
        self.assertFalse(marker_file.exists())


class OutputRiskTests(TempRoot):
    def test_two_runs_print_same_bytes_under_different_hash_seeds(self):
        write(self.root / "source.json", source_json([
            source_section(ident="BOOK-VACUA-0002", title="B", body="Two"),
            source_section(ident="BOOK-VACUA-0001", title="A", body="One"),
        ]))
        env_one = dict(os.environ, PYTHONHASHSEED="1")
        env_two = dict(os.environ, PYTHONHASHSEED="2")
        first = run_cli(self.root, "check", "source.json", env=env_one)
        second = run_cli(self.root, "check", "source.json", env=env_two)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first.stdout.encode("utf-8"), second.stdout.encode("utf-8"))

    def test_report_has_no_local_path_token_or_email(self):
        secret_dir = self.root / "secret-dir"
        secret_dir.mkdir()
        path = secret_dir / "source.json"
        write(path, source_json([
            source_section(
                title="Token ghp_secretTOKEN123",
                body="Mail user@example.com and local /tmp/secret-dir/source.json",
            )
        ]))
        result = run_cli(self.root, "check", "secret-dir/source.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = result.stdout
        self.assertNotIn(str(self.root), output)
        self.assertNotIn("/tmp", output)
        self.assertNotIn("ghp_", output)
        self.assertNotIn("@", output)
        self.assertNotIn("secret-dir", output)

    def test_error_has_no_local_path_or_secret(self):
        result = run_cli(self.root, "check", "secret-dir/missing-file.json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(error_lines(result)), 1)
        self.assertNotIn(str(self.root), result.stdout)
        self.assertNotIn("/tmp", result.stdout)
        self.assertNotIn("secret-dir", result.stdout)


class GuardTests(TempRoot):
    def test_locked_refusal_and_atomic_write_rules_are_present(self):
        imports = importlib.import_module("safe_files")
        canon_source = importlib.import_module("canon_source")
        safe_text = Path(imports.__file__).read_text(encoding="utf-8")
        source_text = Path(canon_source.__file__).read_text(encoding="utf-8")
        self.assertGreaterEqual(safe_text.count("_enforce_locked_sections("), 3)
        self.assertIn("os.fsync(", safe_text)
        self.assertIn("os.replace(", safe_text)
        self.assertIn("read-only", safe_text)
        self.assertIn("_assert_locked_unchanged(", source_text)

    def test_ci_checks_job_runs_the_adversarial_tests(self):
        workflow = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("  checks:\n", workflow)
        self.assertIn("test_canon_source_adversarial.py", workflow)


if __name__ == "__main__":
    unittest.main()
