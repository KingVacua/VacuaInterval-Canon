#!/usr/bin/env python3
"""Canon CI: integrity, unique IDs, templates, changelog discipline. Exit 1 on failure."""
import json, os, re, stat, subprocess, sys, unicodedata
from pathlib import Path

MAX_FILE_BYTES = 1_048_576
MAX_LINE_LENGTH = 4096
BLOCKED_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}
STATUSES = {"draft", "approved", "retired"}
CLASSES = {"Vanguard", "Weaver", "Sentinel", "Cipher", "none"}
REQUIRED = ("## Story", "## Visual direction", "## Game mapping", "## Continuity notes")
ID_RE = re.compile(r"^Canon ID:\s*(CHR-\d{3})\s*$", re.M)
STATUS_RE = re.compile(r"^Status:\s*(\S+)\s*$", re.M)
CLASS_RE = re.compile(r"^- Playable class \(if any\):\s*(.+?)\s*$", re.M)
SECRET_RE = re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36})")
MARKER_RE = re.compile(r"^(<<<<<<< |>>>>>>> )", re.M)
CANON_DIRS = ("characters/", "factions/", "places/", "timeline/", "style-guide/")

if len(sys.argv) > 1:
    args = sys.argv[1:]
    if args in (["--help"], ["-h"]):
        print("Usage: ci_check.py")
        sys.exit(0)
    print("Error: unrecognized arguments: " + " ".join(args))
    sys.exit(1)

root = Path(".").resolve()
try:
    listing = subprocess.check_output(["git", "ls-files"], text=True)
except (subprocess.CalledProcessError, OSError) as exc:
    print(f"Error: git ls-files failed: {exc}")
    sys.exit(1)
files = [Path(p) for p in listing.splitlines()]
errors = []


def text_safety_error(text, label):
    for ch in text:
        if ch in ("\n", "\r"):
            continue
        if unicodedata.category(ch) in BLOCKED_CATEGORIES:
            return f"{label}: file contains a control or invisible character"
    for number, line in enumerate(text.splitlines(), start=1):
        if len(line) > MAX_LINE_LENGTH:
            return (
                f"{label}: line {number} is too long "
                f"({len(line)} chars; limit {MAX_LINE_LENGTH})"
            )
    return None


rp = Path("roles.json")
roles_safe = True
if rp.is_symlink():
    try:
        rp.resolve(strict=False).relative_to(root)
    except (OSError, ValueError):
        roles_safe = False
        errors.append("roles.json: symlink points outside the repository")
if not roles_safe:
    pass
elif not rp.exists() and not rp.is_symlink():
    errors.append("roles.json is missing")
else:
    try:
        if rp.stat().st_mode & 0o444 == 0:
            raise OSError("file is not readable")
        raw_roles = rp.read_text(encoding="utf-8")
        d = json.loads(raw_roles)
        if not isinstance(d, dict):
            errors.append("roles.json invalid: top level must be an object")
        else:
            roles = d.get("roles", {})
            members = d.get("members", {})
            if not isinstance(roles, dict):
                errors.append("roles.json invalid: 'roles' must be an object")
                roles = {}
            if not isinstance(members, dict):
                errors.append("roles.json invalid: 'members' must be an object")
                members = {}
            for who, m in members.items():
                if not isinstance(m, dict):
                    errors.append(f"roles.json: {who} is not an object")
                    continue
                role = m.get("role")
                if not isinstance(role, str) or role not in roles:
                    errors.append(
                        f"roles.json: {who} has unknown role {role!r}"
                    )
            for r, v in roles.items():
                if not isinstance(v, dict) or not isinstance(v.get("perms"), list):
                    errors.append(
                        f"roles.json: role {r!r} has no permission list"
                    )
                    continue
                perms = v["perms"]
                if any(not isinstance(perm, str) for perm in perms):
                    errors.append(
                        f"roles.json: role {r!r} has a non-string permission"
                    )
                    continue
                if "*" in perms and r != "founder":
                    errors.append(
                        f"roles.json: only founder may hold '*', found in {r}"
                    )
    except (ValueError, OSError, UnicodeDecodeError) as e:
        errors.append(f"roles.json invalid: {e}")

if not Path("CANON-CHANGELOG.md").exists():
    errors.append("CANON-CHANGELOG.md is missing")

seen = {}
for p in files:
    label = p.as_posix()
    try:
        link_info = p.lstat()
    except OSError as exc:
        errors.append(f"{p}: file is missing or unreadable ({exc.strerror or exc})")
        continue
    if stat.S_ISLNK(link_info.st_mode):
        try:
            resolved = p.resolve(strict=False)
        except OSError:
            errors.append(f"{p}: symlink cannot be resolved")
            continue
        try:
            resolved.relative_to(root)
        except ValueError:
            errors.append(f"{p}: symlink points outside the repository")
            continue
        if not p.exists():
            errors.append(f"{p}: symlink is broken")
            continue
    try:
        info = p.stat()
    except OSError as exc:
        errors.append(f"{p}: file is missing or unreadable ({exc.strerror or exc})")
        continue
    if not stat.S_ISREG(info.st_mode):
        errors.append(f"{p}: is not a regular file")
        continue
    if info.st_mode & 0o444 == 0:
        errors.append(f"{p}: file is not readable")
        continue
    if info.st_size > MAX_FILE_BYTES:
        errors.append(f"{p}: file is too large ({info.st_size} bytes)")
        continue
    if info.st_size == 0:
        errors.append(f"{p}: file is empty")
        continue
    try:
        data = p.read_bytes()
    except OSError as exc:
        errors.append(f"{p}: cannot read file ({exc.strerror or exc})")
        continue
    if b"\x00" in data:
        errors.append(f"{p}: file is corrupt (contains a NUL byte)")
        continue
    try:
        t = data.decode("utf-8")
    except UnicodeDecodeError:
        errors.append(f"{p}: file is corrupt (not valid UTF-8)")
        continue
    is_canon_file = (
        p.parts and p.parts[0] in ("characters", "factions", "places", "timeline")
    ) or label in ("CANON-CHANGELOG.md", "docs/CANON-INDEX.md", "roles.json")
    if is_canon_file:
        problem = text_safety_error(t, label)
        if problem:
            errors.append(problem)
    if p.name != "ci_check.py":
        if MARKER_RE.search(t):
            errors.append(f"{p}: unresolved merge conflict markers")
        if SECRET_RE.search(t):
            errors.append(f"{p}: looks like a secret or private key")

    if p.parts and p.parts[0] == "characters" and p.suffix == ".md" and not p.name.startswith("_") and p.name != "README.md":
        for need in REQUIRED:
            if need not in t:
                errors.append(f"{p}: missing section '{need}'")
        m = ID_RE.search(t)
        if not m:
            errors.append(f"{p}: needs a line like 'Canon ID: CHR-001'")
        elif m.group(1) == "CHR-000":
            errors.append(f"{p}: Canon ID CHR-000 is the template placeholder")
        elif m.group(1) in seen:
            errors.append(f"{p}: duplicate Canon ID {m.group(1)} (also in {seen[m.group(1)]})")
        else:
            seen[m.group(1)] = p
        s = STATUS_RE.search(t)
        if not s or s.group(1) not in STATUSES:
            errors.append(f"{p}: Status must be one of {sorted(STATUSES)}")
        c = CLASS_RE.search(t)
        if not c or c.group(1) not in CLASSES:
            errors.append(f"{p}: Playable class must be one of {sorted(CLASSES)}")

ZERO_SHA = "0" * 40


def changed_files():
    """Files in this change set. Works for a pull request and for a direct push.

    BASE_SHA is set by the workflow. On a push it may be empty or all zeros
    (new branch), so fall back to the previous commit.
    """
    base = os.environ.get("BASE_SHA", "").strip()
    if base and base != ZERO_SHA:
        try:
            out = subprocess.check_output(
                ["git", "diff", "--name-only", f"{base}...HEAD"],
                text=True, stderr=subprocess.DEVNULL)
            return out.splitlines()
        except (subprocess.CalledProcessError, OSError):
            pass  # base is not in this clone (shallow or force push)
    try:
        out = subprocess.check_output(
            ["git", "show", "--name-only", "--pretty=format:", "HEAD~1..HEAD"],
            text=True, stderr=subprocess.DEVNULL)
        return [line for line in out.splitlines() if line]
    except (subprocess.CalledProcessError, OSError):
        return []  # root commit: nothing to compare


changed = changed_files()
if any(c.startswith(CANON_DIRS) and not c.endswith("README.md") for c in changed) and "CANON-CHANGELOG.md" not in changed:
    errors.append("canon content changed but CANON-CHANGELOG.md was not updated")

if errors:
    print(f"{len(errors)} problem(s):")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print(f"OK: {len(files)} tracked files, {len(seen)} character(s) passed all checks")
