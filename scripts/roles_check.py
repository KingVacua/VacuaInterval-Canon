#!/usr/bin/env python3
"""Check that changed files only touch areas allowed by roles.json.

Area map:
  characters/, factions/, places/, timeline/ -> lore.propose (writer or founder)
  CANON-CHANGELOG.md, docs/CANON-INDEX.md -> lore.propose (writer or founder)
  style-guide/                       -> style.propose (artist or founder)
  roles.json                         -> * (founder only)
  .github/workflows/                 -> * (founder only)
  rest of repo                       -> * (founder only)

Reads changed files from BASE_SHA (push or pull request) with a fallback to
the previous commit, or takes file names on the command line.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import safe_files
from safe_files import CheckError

LABEL = "roles.json"
REQUIRED_ROLES = ("founder", "writer", "game_designer", "artist", "guest")
AREA_PERMS = (
    ("characters/", "lore.propose"),
    ("factions/", "lore.propose"),
    ("places/", "lore.propose"),
    ("timeline/", "lore.propose"),
    ("CANON-CHANGELOG.md", "lore.propose"),
    ("docs/CANON-INDEX.md", "lore.propose"),
    ("style-guide/", "style.propose"),
    ("roles.json", "*"),
    (".github/workflows/", "*"),
    ("rest of repo", "*"),
)
ZERO_SHA = "0" * 40


def load_roles(path):
    """Return (data, errors) for roles.json. Never guess a default permission."""
    errors = []
    path = Path(path)
    if not path.exists() and not path.is_symlink():
        return None, [f"{LABEL}: missing"]
    root = path.parent if str(path.parent) else Path(".")
    try:
        raw = safe_files.read_text_file(root, path, LABEL)
    except CheckError as exc:
        message = str(exc)
        if message == f"{LABEL}: file is missing":
            return None, [f"{LABEL}: missing"]
        return None, [message]
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return None, [f"{LABEL}: invalid JSON: {exc}"]
    if not isinstance(data, dict):
        return None, [f"{LABEL}: invalid: top level must be an object"]

    roles = data.get("roles")
    members = data.get("members")
    if not isinstance(roles, dict):
        errors.append(f"{LABEL}: missing 'roles'")
        roles = {}
    if not isinstance(members, dict):
        errors.append(f"{LABEL}: missing 'members'")
        members = {}

    for key in sorted(set(data) - {"roles", "members"}):
        errors.append(f"{LABEL}: unknown top-level field '{key}'")

    for role in REQUIRED_ROLES:
        if role not in roles:
            errors.append(f"{LABEL}: missing role '{role}'")

    valid_roles = {}
    for role, info in roles.items():
        if not isinstance(role, str) or not role.strip():
            errors.append(f"{LABEL}: role name must be a non-empty string")
            continue
        if not isinstance(info, dict) or not isinstance(info.get("perms"), list):
            errors.append(
                f"{LABEL}: role '{role}' is missing permission list 'perms'"
            )
            continue
        unknown = sorted(set(info) - {"title", "perms"})
        for field in unknown:
            errors.append(
                f"{LABEL}: role '{role}' has unknown field '{field}'"
            )
        if "title" in info and not isinstance(info["title"], str):
            errors.append(
                f"{LABEL}: role '{role}' field 'title' must be a string"
            )
        perms = info["perms"]
        bad_perm = False
        for perm in perms:
            if not isinstance(perm, str) or not perm.strip():
                errors.append(
                    f"{LABEL}: role '{role}' has a non-string permission"
                )
                bad_perm = True
                break
        if bad_perm:
            continue
        valid_roles[role] = info
        if role != "founder" and "*" in perms:
            errors.append(
                f"{LABEL}: only founder may hold '*', found in '{role}'"
            )

    for person in sorted(members):
        info = members[person]
        if not isinstance(person, str) or not person.strip():
            errors.append(f"{LABEL}: member name must be a non-empty string")
            continue
        if not isinstance(info, dict):
            errors.append(f"{LABEL}: member '{person}' is not an object")
            continue
        unknown = sorted(set(info) - {"role"})
        for field in unknown:
            errors.append(
                f"{LABEL}: member '{person}' has unknown field '{field}'"
            )
        role = info.get("role")
        if not isinstance(role, str) or role not in roles:
            errors.append(
                f"{LABEL}: member '{person}' has missing role '{role}'"
            )

    for area, perm in AREA_PERMS:
        if not any(perm in info["perms"] for info in valid_roles.values()):
            errors.append(
                f"{LABEL}: missing area '{area}' (no role grants '{perm}')"
            )

    if errors:
        return None, errors
    return {"roles": valid_roles, "members": members}, []


def changed_files():
    """Files in this change set. Works for a pull request and a direct push."""
    base = os.environ.get("BASE_SHA", "").strip()
    if base and base != ZERO_SHA:
        try:
            out = subprocess.check_output(
                ["git", "diff", "--name-only", f"{base}...HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            return [line for line in out.splitlines() if line]
        except (subprocess.CalledProcessError, OSError):
            pass
    try:
        out = subprocess.check_output(
            ["git", "show", "--name-only", "--pretty=format:", "HEAD~1..HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return [line for line in out.splitlines() if line]
    except (subprocess.CalledProcessError, OSError):
        try:
            subprocess.check_output(
                ["git", "rev-parse", "--is-inside-work-tree"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (subprocess.CalledProcessError, OSError) as exc:
            raise CheckError("git: not a git repository") from exc
        return []


def area_for(path):
    if path == "roles.json":
        return "roles.json", "*"
    if path == "CANON-CHANGELOG.md":
        return "CANON-CHANGELOG.md", "lore.propose"
    for area, perm in AREA_PERMS:
        if area == "rest of repo":
            continue
        if area.endswith("/"):
            if path == area.rstrip("/") or path.startswith(area):
                return area, perm
        elif path == area:
            return area, perm
    return "rest of repo", "*"


def allowed_people(roles, members, perm):
    people = []
    for person in sorted(members):
        info = members[person]
        if not isinstance(info, dict):
            continue
        role = info.get("role")
        perms = roles.get(role, {}).get("perms", [])
        if "*" in perms or perm in perms:
            people.append(f"{person} ({role})")
    return people


def fail(errors):
    safe_files.plain_error("; ".join(str(error) for error in errors))
    return 1


def main(argv=None):
    parser = safe_files.PlainArgumentParser(description=__doc__)
    parser.add_argument("--actor", help="person making the change")
    parser.add_argument("--files-from", help="file with one changed path per line")
    parser.add_argument("files", nargs="*", help="changed files")
    args = parser.parse_args(argv)

    root = Path(".")
    try:
        root_abs = safe_files.resolved_root(root)
    except CheckError as exc:
        safe_files.plain_error(str(exc))
        return 1
    data, errors = load_roles(root_abs / "roles.json")
    if data is None:
        return fail(errors)

    actor = (
        args.actor
        or os.environ.get("ACTOR", "")
        or os.environ.get("GITHUB_ACTOR", "")
    ).strip()
    if not actor:
        return fail([f"{LABEL}: actor is missing (set --actor or ACTOR)"])
    if actor.startswith("-") or "/" in actor or "\\" in actor or ".." in actor:
        return fail([f"invalid actor '{actor}': must be a plain member name"])

    changed = [path.replace("\\", "/") for path in args.files]
    if args.files_from:
        try:
            raw = safe_files.read_text_file(
                root_abs,
                Path(args.files_from),
                str(args.files_from),
                allow_empty=True,
            )
        except CheckError as exc:
            safe_files.plain_error(str(exc))
            return 1
        lines = raw.splitlines()
        changed.extend(
            line.strip().replace("\\", "/") for line in lines if line.strip()
        )
    if not changed and not args.files_from:
        try:
            changed = [
                path.replace("\\", "/") for path in changed_files()
            ]
        except CheckError as exc:
            safe_files.plain_error(str(exc))
            return 1

    errors = []
    if actor not in data["members"]:
        errors.append(
            f"{LABEL}: member '{actor}' is not listed (missing role)"
        )
    else:
        role_name = data["members"][actor].get("role")
        perms = data["roles"].get(role_name, {}).get("perms", [])
        for path in changed:
            area, perm = area_for(path)
            if "*" in perms or perm in perms:
                continue
            allowed = allowed_people(data["roles"], data["members"], perm)
            allowed_text = (
                ", ".join(allowed) if allowed else "no member in roles.json"
            )
            errors.append(
                f"{path}: area '{area}' needs '{perm}'; actor '{actor}' "
                f"(role '{role_name}') may not change it; allowed: {allowed_text}"
            )

    if errors:
        return fail(errors)
    print(
        f"OK: role check passed for {actor} "
        f"({len(changed)} changed file(s))"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
