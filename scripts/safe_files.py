#!/usr/bin/env python3
"""Safe file reads, path checks, and plain errors shared by the canon scripts."""
from __future__ import annotations

import argparse
import os
import stat
import tempfile
import unicodedata
from pathlib import Path

MAX_FILE_BYTES = 1_048_576
MAX_LINE_LENGTH = 4096
BLOCKED_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}


class CheckError(Exception):
    """A file or argument fault that must be printed as one plain Error line."""


class PlainArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that prints one plain Error line and exits 1."""

    def error(self, message):
        print(f"Error: {message}")
        raise SystemExit(1)


def plain_error(message):
    text = " ".join(
        part.strip() for part in str(message).splitlines() if part.strip()
    )
    print(f"Error: {text or 'unknown error'}")


def fail(message):
    plain_error(message)
    raise SystemExit(1)


def reject_unexpected_args(argv, usage):
    args = list(argv)
    if not args:
        return
    if args in (["--help"], ["-h"]):
        print(usage)
        raise SystemExit(0)
    fail("unrecognized arguments: " + " ".join(args))


def resolved_root(root):
    path = Path(root)
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise CheckError(
            f"{path}: repository root is missing or unreadable"
        ) from exc
    if not resolved.is_dir():
        raise CheckError(f"{path}: repository root is not a directory")
    return resolved


def is_within(path, root):
    try:
        Path(path).relative_to(Path(root))
        return True
    except ValueError:
        return False


def display_label(root, path):
    root_abs = Path(root).resolve()
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    try:
        return candidate.resolve(strict=False).relative_to(root_abs).as_posix()
    except (OSError, ValueError):
        return candidate.as_posix()


def text_safety_error(text, label, max_line=MAX_LINE_LENGTH):
    for ch in text:
        if ch in ("\n", "\r"):
            continue
        if unicodedata.category(ch) in BLOCKED_CATEGORIES:
            return f"{label}: file contains a control or invisible character"
    for number, line in enumerate(text.splitlines(), start=1):
        if len(line) > max_line:
            return (
                f"{label}: line {number} is too long "
                f"({len(line)} chars; limit {max_line})"
            )
    return None


def read_text_file(
    root,
    path,
    label=None,
    *,
    max_bytes=MAX_FILE_BYTES,
    allow_empty=False,
    check_text=True,
):
    root_abs = resolved_root(root)
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    label = label or display_label(root_abs, candidate)
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as exc:
        raise CheckError(f"{label}: cannot resolve path") from exc
    if not is_within(resolved, root_abs):
        raise CheckError(f"{label}: path points outside the repository")
    try:
        link_info = candidate.lstat()
    except FileNotFoundError as exc:
        raise CheckError(f"{label}: file is missing") from exc
    except OSError as exc:
        reason = exc.strerror or "cannot access file"
        raise CheckError(f"{label}: {reason}") from exc
    if stat.S_ISLNK(link_info.st_mode):
        if not candidate.exists():
            raise CheckError(f"{label}: symlink is broken")
    try:
        info = candidate.stat()
    except FileNotFoundError as exc:
        raise CheckError(f"{label}: file is missing") from exc
    except OSError as exc:
        reason = exc.strerror or "cannot access file"
        raise CheckError(f"{label}: {reason}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise CheckError(f"{label}: is not a regular file")
    if info.st_mode & 0o444 == 0:
        raise CheckError(f"{label}: file is not readable")
    if info.st_size > max_bytes:
        raise CheckError(
            f"{label}: file is too large ({info.st_size} bytes; "
            f"limit {max_bytes})"
        )
    if info.st_size == 0 and not allow_empty:
        raise CheckError(f"{label}: file is empty")
    try:
        data = candidate.read_bytes()
    except OSError as exc:
        reason = exc.strerror or "cannot read file"
        raise CheckError(f"{label}: {reason}") from exc
    if len(data) > max_bytes:
        raise CheckError(
            f"{label}: file is too large ({len(data)} bytes; "
            f"limit {max_bytes})"
        )
    if b"\x00" in data:
        raise CheckError(f"{label}: file is corrupt (contains a NUL byte)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(
            f"{label}: file is corrupt (not valid UTF-8)"
        ) from exc
    if not allow_empty and not text.strip():
        raise CheckError(f"{label}: file is empty")
    if check_text:
        problem = text_safety_error(text, label)
        if problem:
            raise CheckError(problem)
    return text


def scan_entries(root, folder):
    """Return (entry paths, errors) for one canon folder, checking every path."""
    root_abs = resolved_root(root)
    base = root_abs / folder
    errors = []
    try:
        link_info = base.lstat()
    except FileNotFoundError:
        return [], [f"{folder}/: directory is missing"]
    except OSError as exc:
        reason = exc.strerror or "cannot access directory"
        return [], [f"{folder}/: {reason}"]
    if stat.S_ISLNK(link_info.st_mode):
        try:
            resolved = base.resolve(strict=False)
        except OSError:
            return [], [f"{folder}/: symlink cannot be resolved"]
        if not is_within(resolved, root_abs):
            return [], [f"{folder}/: symlink points outside the repository"]
        if not resolved.exists():
            return [], [f"{folder}/: symlink is broken"]
    try:
        info = base.stat()
    except FileNotFoundError:
        return [], [f"{folder}/: directory is missing"]
    except OSError as exc:
        reason = exc.strerror or "cannot access directory"
        return [], [f"{folder}/: {reason}"]
    if not stat.S_ISDIR(info.st_mode):
        return [], [f"{folder}/: is not a directory"]
    if info.st_mode & 0o444 == 0 or info.st_mode & 0o111 == 0:
        return [], [f"{folder}/: directory is not readable"]

    found = []

    def skip_name(name):
        return name.startswith("_") or name.casefold() == "readme.md"

    def walk(directory):
        try:
            items = sorted(directory.iterdir(), key=lambda item: item.name)
        except OSError as exc:
            rel = directory.relative_to(root_abs).as_posix()
            reason = exc.strerror or "cannot read directory"
            errors.append(f"{rel}/: {reason}")
            return
        for item in items:
            rel = item.relative_to(root_abs).as_posix()
            if item.is_symlink():
                try:
                    resolved = item.resolve(strict=False)
                except OSError:
                    errors.append(f"{rel}: symlink cannot be resolved")
                    continue
                if not is_within(resolved, root_abs):
                    if not skip_name(item.name):
                        errors.append(
                            f"{rel}: symlink points outside the repository"
                        )
                    continue
                if resolved.is_dir():
                    continue
            if item.is_dir():
                if item.name.casefold().endswith(".md"):
                    if not skip_name(item.name):
                        errors.append(f"{rel}: is not a regular file")
                    continue
                walk(item)
                continue
            if not item.name.casefold().endswith(".md"):
                if not skip_name(item.name):
                    errors.append(f"{rel}: is not a Markdown entry file")
                continue
            if skip_name(item.name):
                continue
            if not item.is_file():
                errors.append(f"{rel}: is not a regular file")
                continue
            found.append(item)
    walk(base)
    found.sort(key=lambda item: item.relative_to(root_abs).as_posix())
    return found, errors


def checked_write_target(root, target, label, *, allow_outside=False):
    root_abs = resolved_root(root)
    candidate = Path(target)
    if not candidate.is_absolute():
        candidate = root_abs / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as exc:
        raise CheckError(f"{label}: cannot resolve path") from exc
    inside = is_within(candidate, root_abs)
    if not inside and not allow_outside:
        raise CheckError(f"{label}: output path is outside the repository")
    if inside and not is_within(resolved, root_abs):
        raise CheckError(f"{label}: symlink points outside the repository")
    if candidate.is_symlink():
        raise CheckError(f"{label}: target is a symlink")
    if candidate.exists():
        try:
            info = candidate.stat()
        except OSError as exc:
            reason = exc.strerror or "cannot access file"
            raise CheckError(f"{label}: {reason}") from exc
        if not stat.S_ISREG(info.st_mode):
            raise CheckError(f"{label}: is not a regular file")
        if info.st_mode & 0o222 == 0:
            raise CheckError(f"{label}: file is not writable")
        if info.st_size > MAX_FILE_BYTES:
            raise CheckError(f"{label}: file is too large")
    parent = candidate.parent
    probe = parent
    while not probe.exists():
        if probe == probe.parent:
            break
        probe = probe.parent
    if probe.exists():
        if not probe.is_dir():
            raise CheckError(f"{label}: parent path is not a directory")
        try:
            parent_info = probe.stat()
        except OSError as exc:
            reason = exc.strerror or "cannot access folder"
            raise CheckError(f"{label}: {reason}") from exc
        if parent_info.st_mode & 0o222 == 0:
            raise CheckError(f"{label}: folder is read-only")
    return candidate


def _enforce_locked_sections(label, old_bytes, new_text):
    """Refuse any write that changes a LOCKED shared-source section."""
    try:
        old_text = old_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return
    if "VACUA-CANON-SOURCE" not in old_text:
        return
    import canon_source

    old_doc = canon_source.parse_text(old_text, label)
    if not any(section["status"] == "LOCKED" for section in old_doc.sections):
        return
    try:
        new_doc = canon_source.parse_text(new_text, label)
    except CheckError as exc:
        raise CheckError(f"{label}: LOCKED sections must be preserved") from exc
    canon_source._assert_locked_unchanged(old_doc, new_doc, label)


def _atomic_write_bytes(candidate, label, data):
    try:
        candidate.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        reason = exc.strerror or "cannot create folder"
        raise CheckError(f"{label}: {reason}") from exc
    try:
        fd, temp_name = tempfile.mkstemp(
            dir=str(candidate.parent), prefix=".canon-write-"
        )
    except OSError as exc:
        reason = exc.strerror or "cannot create temporary file"
        raise CheckError(f"{label}: {reason}") from exc
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_name, 0o644)
        os.replace(temp_name, candidate)
        try:
            dir_fd = os.open(candidate.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except OSError as exc:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        reason = exc.strerror or "cannot write file"
        raise CheckError(f"{label}: {reason}") from exc
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def write_text_file(
    root, target, label, text, *, allow_outside=False, encoding="utf-8"
):
    candidate = checked_write_target(
        root, target, label, allow_outside=allow_outside
    )
    if candidate.exists():
        try:
            old_bytes = candidate.read_bytes()
        except OSError as exc:
            reason = exc.strerror or "cannot read file"
            raise CheckError(f"{label}: {reason}") from exc
        _enforce_locked_sections(label, old_bytes, text)
    _atomic_write_bytes(candidate, label, text.encode(encoding))
    return candidate


def append_text_file(root, target, label, text, *, allow_outside=True):
    candidate = checked_write_target(
        root, target, label, allow_outside=allow_outside
    )
    old_bytes = b""
    if candidate.exists():
        try:
            old_bytes = candidate.read_bytes()
        except OSError as exc:
            reason = exc.strerror or "cannot read file"
            raise CheckError(f"{label}: {reason}") from exc
        try:
            old_text = old_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            old_text = ""
        if old_text:
            _enforce_locked_sections(label, old_bytes, old_text + text)
    _atomic_write_bytes(candidate, label, old_bytes + text.encode("utf-8"))
    return candidate
