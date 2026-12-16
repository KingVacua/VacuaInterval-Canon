#!/usr/bin/env python3
"""Canon CI: integrity, unique IDs, templates, changelog discipline. Exit 1 on failure."""
import json, os, re, subprocess, sys
from pathlib import Path

STATUSES = {"draft", "approved", "retired"}
CLASSES = {"Vanguard", "Weaver", "Sentinel", "Cipher", "none"}
REQUIRED = ("## Story", "## Visual direction", "## Game mapping", "## Continuity notes")
ID_RE = re.compile(r"^Canon ID:\s*(CHR-\d{3})\s*$", re.M)
STATUS_RE = re.compile(r"^Status:\s*(\S+)\s*$", re.M)
CLASS_RE = re.compile(r"^- Playable class \(if any\):\s*(.+?)\s*$", re.M)
SECRET_RE = re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36})")
MARKER_RE = re.compile(r"^(<<<<<<< |>>>>>>> )", re.M)
CANON_DIRS = ("characters/", "factions/", "places/", "timeline/", "style-guide/")

files = [Path(p) for p in subprocess.check_output(["git", "ls-files"], text=True).splitlines()]
errors = []

rp = Path("roles.json")
if not rp.exists():
    errors.append("roles.json is missing")
else:
    try:
        d = json.loads(rp.read_text())
        roles = d.get("roles", {})
        for who, m in d.get("members", {}).items():
            if m.get("role") not in roles:
                errors.append(f"roles.json: {who} has unknown role {m.get('role')!r}")
        for r, v in roles.items():
            if "*" in v.get("perms", []) and r != "founder":
                errors.append(f"roles.json: only founder may hold '*', found in {r}")
    except (ValueError, AttributeError) as e:
        errors.append(f"roles.json invalid: {e}")

if not Path("CANON-CHANGELOG.md").exists():
    errors.append("CANON-CHANGELOG.md is missing")

seen = {}
for p in files:
    try:
        t = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if p.name != "ci_check.py":
        if MARKER_RE.search(t):
            errors.append(f"{p}: unresolved merge conflict markers")
        if SECRET_RE.search(t):
            errors.append(f"{p}: looks like a secret or private key")

    if p.parts[0] == "characters" and p.suffix == ".md" and not p.name.startswith("_") and p.name != "README.md":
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
