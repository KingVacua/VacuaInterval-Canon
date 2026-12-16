# VacuaInterval Canon

Single source of truth for the VacuaInterval universe. Both the graphic novel and the multiplayer game (Rift Wardens) draw from this repo.

## Structure
- `characters/` one file per character, based on `_TEMPLATE.md`
- `factions/` groups, powers, conflicts
- `timeline/` ordered events across the universe
- `style-guide/` tone, naming rules, visual direction
- `CANON-CHANGELOG.md` every canon change, plus which comic issues and game content it affects
- `roles.json` who may change what

## Rules
1. Canon changes go through pull requests approved by the owner.
2. Every change gets a changelog entry listing affected comic issues and game content.
3. Downstream repos (GraphicNovel, Rift Wardens) read from here and never redefine canon locally.

## What the check does, and does not do

`scripts/ci_check.py` runs on pushes to main and pull requests. Rule 2 is checked
against the files changed in that push or pull request.

`scripts/entry_check.py` checks every character and faction entry for required
fields, unique valid character Canon IDs, matching file names and a changelog entry; empty folders and templates pass.

`scripts/changelog_check.py` checks every dated changelog section for Date, Change, Affects comic, Affects game and Approved by lines, date order and named paths.
`scripts/pairing_check.py` fails when a character or faction entry changes without a change to CANON-CHANGELOG.md.
`scripts/roles_check.py` checks the changed files of a push or pull request against `roles.json`.
Area map: `characters/`, `factions/`, `timeline/` and `CANON-CHANGELOG.md` need writer or founder; `style-guide/` needs artist or founder; `roles.json`, `.github/workflows/` and the rest of the repo need founder.

The content folders are empty: `characters/` holds only `_TEMPLATE.md`, and
`factions/`, `timeline/` and `style-guide/` hold only README files. So a green
check means the rules ran and found no problem. It does not mean any character
or faction has passed review, because nothing has been written yet.

`scripts/doc_truth_check.py` exists so the README, docs and workflow comments do
not drift from the repo as it grows. It checks that files and scripts named in
the docs exist, documented commands run with `--help`, stated test and check
counts match the repo, and named workflows exist in `.github/workflows/`. A
stated test count may be off by up to two tests. Fix the docs in the same change
that changes the fact.
