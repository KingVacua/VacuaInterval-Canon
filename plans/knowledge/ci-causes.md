# CI causes

One entry per live break. Each entry names the cause, the evidence, and the rule that stops it coming back. The numbers (K-1, K-2, ...) are the same in every KingVacua repository that keeps this file.

## 2026-12-19 - canon checks accepted broken files and crashed on bad arguments (K-15) - VacuaInterval-Canon

Seen: 2026-12-19

Symptom: canon checks accepted broken files and crashed on bad arguments.

Cause (K-15): the canon check scripts read files with text error replacement, treated unreadable or wrong-type paths as absent, silently overwrote duplicate fields, and let Python argument parsers print usage text and exit with code 2. A broken or hostile canon file could therefore pass without an error line, and a malformed field could be hidden by the last value on the line. `scripts/canon_from_issue.py` also had no rollback after a local commit if a later check failed. Evidence: adversarial runs against `scripts/entry_check.py`, `scripts/pairing_check.py`, `scripts/changelog_check.py`, `scripts/roles_check.py`, `scripts/canon_index.py`, `scripts/canon_index_check.py`, `scripts/canon_cross_check.py`, `scripts/canon_from_issue.py`, `scripts/doc_truth_check.py` and `scripts/ci_check.py` with missing, empty, corrupt, unreadable, oversized, wrong-type and escaping-symlink paths, duplicate and unknown fields, bad IDs, control characters, long lines, bad arguments and two hash seeds. The repository had no canon entries, so no canon content fault was found. Fix: added `scripts/safe_files.py` for strict path and text checks and one plain `Error` line. Wired it into the check scripts and the generator, added duplicate and unknown field errors, line length and control character checks, prefix and duplicate ID checks, sorted deterministic output, plain argument errors with exit code 1, and owner/value/rollback guards in `scripts/canon_from_issue.py`. Added adversarial coverage in `tests/test_hardening.py` and the audit report in `docs/audits/canon-checks-hardening.md`. No check was weakened and no workflow was changed.

Evidence: adversarial runs against `scripts/entry_check.py`, `scripts/pairing_check.py`, `scripts/changelog_check.py`, `scripts/roles_check.py`, `scripts/canon_index.py`, `scripts/canon_index_check.py`, `scripts/canon_cross_check.py`, `scripts/canon_from_issue.py`, `scripts/doc_truth_check.py` and `scripts/ci_check.py` with missing, empty, corrupt, unreadable, oversized, wrong-type and escaping-symlink paths, duplicate and unknown fields, bad IDs, control characters, long lines, bad arguments and two hash seeds. The repository had no canon entries, so no canon content fault was found. Fix: added `scripts/safe_files.py` for strict path and text checks and one plain `Error` line. Wired it into the check scripts and the generator, added duplicate and unknown field errors, line length and control character checks, prefix and duplicate ID checks, sorted deterministic output, plain argument errors with exit code 1, and owner/value/rollback guards in `scripts/canon_from_issue.py`. Added adversarial coverage in `tests/test_hardening.py` and the audit report in `docs/audits/canon-checks-hardening.md`. No check was weakened and no workflow was changed.

Fixed by: added `scripts/safe_files.py` for strict path and text checks and one plain `Error` line. Wired it into the check scripts and the generator, added duplicate and unknown field errors, line length and control character checks, prefix and duplicate ID checks, sorted deterministic output, plain argument errors with exit code 1, and owner/value/rollback guards in `scripts/canon_from_issue.py`. Added adversarial coverage in `tests/test_hardening.py` and the audit report in `docs/audits/canon-checks-hardening.md`. No check was weakened and no workflow was changed.

Did not work: No separate failed attempt was recorded; the change described in Fixed by removed the cause.

Guard: manual - no current P rule covers this repository-specific cause; the tests or checks named in Prevention guard it.

Prevention (K-15): a check script must read canon input strictly, report a missing, empty, corrupt, unreadable, oversized, wrong-type or escaping-symlink file as one plain `Error` line naming that file, reject unknown or duplicate fields, emit deterministic output, and reject bad arguments with one plain `Error` line and exit code 1. A form handler must validate all values and templates before writing and must roll back on a failed check. Never hide a file fault with error replacement or a silent skip.

Status: closed.

## 2026-12-25 - concurrency group keyed on the commit id cancelled nothing (K-104) - VacuaInterval-Canon

Seen: 2026-12-25

Symptom: concurrency group keyed on the commit id cancelled nothing.

Cause (K-104): `.github/workflows/ci.yml` and `.github/workflows/pre-push-audit.yml` set `group: ${{ github.workflow }}-${{ github.ref }}-${{ github.sha }}` with `cancel-in-progress: true`. A new commit makes a new group, so an old pull request run was never cancelled and kept burning minutes after a new push. P74 requires the commit id in a ref-keyed group when `cancel-in-progress` is true, so the shape passed every rule and looked like cancellation was on. The two jobs have `permissions: contents: read` only. Evidence: the P95 survey in the canonical pre-push-audit repository listed 24 workflows across 15 repositories with this group, including these two; the yaml on main on 2026-12-25 showed the sha group with `cancel-in-progress: true`. The `canon-index.yml` direct push to `main` is left unchanged for the owner; it is not part of this change. Fix: use `group: ${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` in both workflows. A new pull request push cancels the stale run on the same ref; a push to `main` never cancels a run, so every main commit keeps its result. The jobs, triggers, steps and checks stay unchanged. Add `AGENTS.md` with the process rules and the local commands. The audit doc `docs/audits/canon-source-adversarial.md` already names the reader scripts by their `KingVacua/VacuaInterval-GraphicNovel` paths, so it needed no path fix.

Evidence: the P95 survey in the canonical pre-push-audit repository listed 24 workflows across 15 repositories with this group, including these two; the yaml on main on 2026-12-25 showed the sha group with `cancel-in-progress: true`. The `canon-index.yml` direct push to `main` is left unchanged for the owner; it is not part of this change. Fix: use `group: ${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` in both workflows. A new pull request push cancels the stale run on the same ref; a push to `main` never cancels a run, so every main commit keeps its result. The jobs, triggers, steps and checks stay unchanged. Add `AGENTS.md` with the process rules and the local commands. The audit doc `docs/audits/canon-source-adversarial.md` already names the reader scripts by their `KingVacua/VacuaInterval-GraphicNovel` paths, so it needed no path fix.

Fixed by: use `group: ${{ github.workflow }}-${{ github.ref }}` with `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` in both workflows. A new pull request push cancels the stale run on the same ref; a push to `main` never cancels a run, so every main commit keeps its result. The jobs, triggers, steps and checks stay unchanged. Add `AGENTS.md` with the process rules and the local commands. The audit doc `docs/audits/canon-source-adversarial.md` already names the reader scripts by their `KingVacua/VacuaInterval-GraphicNovel` paths, so it needed no path fix.

Did not work: No separate failed attempt was recorded; the change described in Fixed by removed the cause.

Guard: manual - no current P rule covers this repository-specific cause; the tests or checks named in Prevention guard it.

Prevention (K-104): cancel stale runs with a workflow-and-ref group and `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` on a read-only job; never put `github.sha` in the group together with `cancel-in-progress: true`, and never cancel a required check on `main`.

Status: closed.

## 2026-12-25 - canon-index workflow pushed straight to protected main (K-109) - VacuaInterval-Canon

Seen: 2026-12-25

Symptom: canon-index workflow pushed straight to protected main.

Cause (K-109): `.github/workflows/canon-index.yml` committed `docs/CANON-INDEX.md` and ran `git push origin HEAD:main` after a push to `main`. `main` is protected, so GitHub refuses the push with GH006 and the index stops updating; the direct push also breaks process rule P88, which forbids unknown writes to a protected branch. Evidence: process guard run on 2026-12-25 reported `KingVacua/VacuaInterval-Canon: pushes to protected branch main: .github/workflows/canon-index.yml`. The workflow already had `concurrency: group: canon-index-main` with `cancel-in-progress: false` and a `git diff --cached --quiet` no-change exit, but still targeted `HEAD:main`. Fix: `canon-index.yml` now exits when the index is unchanged, commits the regenerated index to a run-scoped branch and opens a pull request with `gh pr create` using the built-in token. It keeps the non-cancelling concurrency group and adds `pull-requests: write` for the job. `AGENTS.md` now states what the repository is and where the knowledge entries live. No check was weakened and the index audit logic is unchanged.

Evidence: process guard run on 2026-12-25 reported `KingVacua/VacuaInterval-Canon: pushes to protected branch main: .github/workflows/canon-index.yml`. The workflow already had `concurrency: group: canon-index-main` with `cancel-in-progress: false` and a `git diff --cached --quiet` no-change exit, but still targeted `HEAD:main`. Fix: `canon-index.yml` now exits when the index is unchanged, commits the regenerated index to a run-scoped branch and opens a pull request with `gh pr create` using the built-in token. It keeps the non-cancelling concurrency group and adds `pull-requests: write` for the job. `AGENTS.md` now states what the repository is and where the knowledge entries live. No check was weakened and the index audit logic is unchanged.

Fixed by: `canon-index.yml` now exits when the index is unchanged, commits the regenerated index to a run-scoped branch and opens a pull request with `gh pr create` using the built-in token. It keeps the non-cancelling concurrency group and adds `pull-requests: write` for the job. `AGENTS.md` now states what the repository is and where the knowledge entries live. No check was weakened and the index audit logic is unchanged.

Did not work: No separate failed attempt was recorded; the change described in Fixed by removed the cause.

Guard: manual - no current P rule covers this repository-specific cause; the tests or checks named in Prevention guard it.

Prevention (K-109): never push directly to protected `main`; write canon index updates to a branch and open a pull request, keep the tree-changed gate, and keep `cancel-in-progress: false` on the index writer so two runs cannot race.

Status: closed.
