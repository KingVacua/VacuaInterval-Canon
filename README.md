# VacuaInterval Canon

Single source of truth for the VacuaInterval universe. Both the graphic novel and the multiplayer game (Unacceptable Online) draw from this repo.

See [docs/CANON-INDEX.md](docs/CANON-INDEX.md) for the generated list of every canon entry by type, with its status and summary.

## Structure
| Path | Holds | Canon ID prefix |
| --- | --- | --- |
| `characters/` | one file per character, based on `characters/_TEMPLATE.md` | `CHR-###` |
| `factions/` | groups, powers, conflicts; one file per faction, based on `templates/faction.md` | `FCT-###` |
| `places/` | one file per place, based on `templates/place.md` | `PLC-###` |
| `timeline/` | ordered events across the universe, based on `templates/timeline-event.md` | `EVT-###` |
| `style-guide/` | tone, naming rules, visual direction | none |
| `CANON-CHANGELOG.md` | every canon change, plus which comic issues and game content it affects | none |
| `roles.json` | who may change what | none |

## Rules
1. Canon changes go through pull requests approved by the owner.
2. Every change gets a changelog entry listing affected comic issues and game content.
3. Downstream repos (GraphicNovel, Unacceptable Online) read from here and never redefine canon locally.

## Add an entry from a phone
Open a new issue in the GitHub app and choose the New canon entry form. Pick the type, fill in the name, a one-line summary and the fields you know, then tick the draft box. The `canon-from-issue.yml` workflow turns the form into a new draft entry file and a changelog line, and opens a pull request on a branch named for the issue. Fields you left empty say OPEN, and the pull request lists them. If a required value is missing or the name already exists, the workflow comments on the issue and opens nothing. Only KingVacua can add entries with this form.
Pick faction to create a draft faction entry in `factions/` from `templates/faction.md`; the draft gets the next free `FCT-###` Canon ID.
Pick place to create a draft place entry in `places/` from `templates/place.md`; the repo has no field yet for place type or size, and the pull request says so.
Pick timeline event to create a draft timeline entry in `timeline/` from `templates/timeline-event.md`; the form takes optional `Date:` (YYYY-MM-DD or a year), `Order:` (a whole number) and `Caused by:` (an `EVT-###` of another event). A field left blank has no line in the draft.

## What the check does, and does not do

`scripts/ci_check.py` runs on pushes to main and pull requests. Rule 2 is checked
against the files changed in that push or pull request.

`scripts/entry_check.py` checks every character, faction, place and timeline event
entry for required fields, unique valid Canon IDs (`CHR`, `FCT`, `PLC` and `EVT`),
matching file names and a changelog entry; timeline `Date:`, `Order:` and
`Caused by:` fields are checked when present; empty folders and templates pass.

`scripts/changelog_check.py` checks every dated changelog section for Date, Change, Affects comic, Affects game and Approved by lines, date order and named paths, files and Canon IDs.
`scripts/canon_index_check.py` checks that `docs/CANON-INDEX.md` matches the canon entries and names no missing entry or stale ID.
`scripts/canon_cross_check.py` compares every character, faction, place and timeline entry with the others: every ID named in an entry must be owned by an entry, two entries may not use the same name with different IDs, two timeline events may not use the same `Order:`, a timeline event may not be dated or ordered before the event in its `Caused by:` line, and a place chain may not loop back to itself.
The `cross-check` job stops a merge when it finds a missing ID, a duplicate name with two IDs or a duplicate order.
The `cross-check` job only warns, and asks for a look, when it finds an out-of-order timeline event or a looping place chain.
`scripts/pairing_check.py` fails when a character, faction, place or timeline event entry changes without a change to CANON-CHANGELOG.md.
All check scripts use strict file reads through `scripts/safe_files.py`. A missing, empty, corrupt, unreadable, oversized, wrong-type or escaping-symlink canon or index file gives one plain `Error:` line that names the file and exit 1. An unknown or duplicate field, an overlong line or a control character also fails. Bad arguments give one plain `Error:` line and exit 1, and check scripts change no file. `scripts/canon_from_issue.py` accepts only the owner and changes no file when a value is bad or missing; if a local check fails after the draft is written, it rolls the draft back.
`scripts/roles_check.py` checks the changed files of a push or pull request against `roles.json`.
Area map: `characters/`, `factions/`, `places/`, `timeline/`, `CANON-CHANGELOG.md` and `docs/CANON-INDEX.md` need writer, founder or the canon form bot; `style-guide/` needs artist or founder; `roles.json`, `.github/workflows/` and the rest of the repo need founder.

The content folders are empty: `characters/` holds only `_TEMPLATE.md`, and
`factions/`, `places/`, `timeline/` and `style-guide/` hold only README files. So a green
check means the rules ran and found no problem. It does not mean any entry has
passed review, because nothing has been written yet.

`scripts/doc_truth_check.py` exists so the README, docs and workflow comments do
not drift from the repo as it grows. It checks that files and scripts named in
the docs exist, documented commands run with `--help`, stated test and check
counts match the repo, and named workflows exist in `.github/workflows/`. A
stated test count may be off by up to two tests. Fix the docs in the same change
that changes the fact.

## Status snapshots

`main` is protected. The self-check workflow writes its status snapshots to the
unprotected `status` branch, never to `main`:

- [status/health.json](https://raw.githubusercontent.com/KingVacua/VacuaInterval-Canon/status/status/health.json)
- [status/heal.json](https://raw.githubusercontent.com/KingVacua/VacuaInterval-Canon/status/status/heal.json)

See also [status/README.md](status/README.md).

