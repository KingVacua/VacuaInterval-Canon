# AGENTS.md - KingVacua/VacuaInterval-Canon

## What this repo is

Single source of truth for the VacuaInterval universe. The graphic novel and the Unacceptable Online game read canon entries, changelog history and roles from this repository; they never redefine canon locally.

## Process rules

- Work on a branch; never commit to `main`.
- Open a pull request; merge only when every job passed (green). Never merge red.
- Never weaken, skip or remove a check, a rule or a gate count.
- Leave deploy workflows, other workflows and branch protection alone unless the task names them.
- Canon changes need a `CANON-CHANGELOG.md` line listing affected comic issues and game content; never redefine canon in a downstream repository.
- Add every CI cause or new rule to `plans/knowledge/ci-causes.md` in the same format as the existing entries (Cause, Evidence, Fix, Rule). Knowledge entries live there; `docs/audits/` holds the audit notes.
- No bypass, no token in argv, no force-push, no `--no-verify` in CI.

## Local checks before push

- Full checks: `python scripts/ci_check.py`
- Tests: run the unittest discovery over the tests folder, as the ci workflow does
- Entry, changelog, index, pairing and roles: `python scripts/entry_check.py`, `changelog_check.py`, `canon_index_check.py`, `pairing_check.py`, `roles_check.py --actor KingVacua`
- Doc truth: `python scripts/doc_truth_check.py`
- Audit: `bash hooks/pre-push-audit.sh --check`

## When a job fails

- Read the failing job log and the matching K entry in `plans/knowledge/ci-causes.md`; `docs/audits/` holds the hardening notes.
- Reproduce locally with the commands above, fix the cause, never silence the job, then push and wait for every job to pass.

## Required checks on main

- `checks` and `cross-check` (`.github/workflows/ci.yml`), `audit` (`.github/workflows/pre-push-audit.yml`).
- `canon index` (`.github/workflows/canon-index.yml`) opens a pull request for a regenerated index and never pushes to `main`.
