# CI causes

One entry per live break. Each entry names the cause, the evidence, and the rule that stops it coming back. The numbers (K-1, K-2, ...) are the same in every KingVacua repository that keeps this file.

## 2026-12-19 - canon checks accepted broken files and crashed on bad arguments (K-15) - VacuaInterval-Canon

Cause (K-15): the canon check scripts read files with text error replacement, treated unreadable or wrong-type paths as absent, silently overwrote duplicate fields, and let Python argument parsers print usage text and exit with code 2. A broken or hostile canon file could therefore pass without an error line, and a malformed field could be hidden by the last value on the line. `scripts/canon_from_issue.py` also had no rollback after a local commit if a later check failed.

Evidence: adversarial runs against `scripts/entry_check.py`, `scripts/pairing_check.py`, `scripts/changelog_check.py`, `scripts/roles_check.py`, `scripts/canon_index.py`, `scripts/canon_index_check.py`, `scripts/canon_cross_check.py`, `scripts/canon_from_issue.py`, `scripts/doc_truth_check.py` and `scripts/ci_check.py` with missing, empty, corrupt, unreadable, oversized, wrong-type and escaping-symlink paths, duplicate and unknown fields, bad IDs, control characters, long lines, bad arguments and two hash seeds. The repository had no canon entries, so no canon content fault was found.

Fix: added `scripts/safe_files.py` for strict path and text checks and one plain `Error` line. Wired it into the check scripts and the generator, added duplicate and unknown field errors, line length and control character checks, prefix and duplicate ID checks, sorted deterministic output, plain argument errors with exit code 1, and owner/value/rollback guards in `scripts/canon_from_issue.py`. Added adversarial coverage in `tests/test_hardening.py` and the audit report in `docs/audits/canon-checks-hardening.md`. No check was weakened and no workflow was changed.

Rule (K-15): a check script must read canon input strictly, report a missing, empty, corrupt, unreadable, oversized, wrong-type or escaping-symlink file as one plain `Error` line naming that file, reject unknown or duplicate fields, emit deterministic output, and reject bad arguments with one plain `Error` line and exit code 1. A form handler must validate all values and templates before writing and must roll back on a failed check. Never hide a file fault with error replacement or a silent skip.
