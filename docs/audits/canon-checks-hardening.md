# Canon check hardening audit

Date: 2026-12-19
Scope: `scripts/`, `tests/`, `docs/audits/`, and `plans/knowledge/`. No canon
content, changelog entry, template, role rule, workflow or owner decision was
changed.

## Result

The current canon holds no entries, so there is no canon content fault to
report or fix. The hardening work found gaps in the check scripts and closed
them without weakening any check. Every existing test stays green, and new
adversarial tests cover each gap.

## Risk rows

| Risk | Requirement | Change | Evidence |
| --- | --- | --- | --- |
| Broken canon or index input stopped checks silently or crashed | Missing, empty, zero-byte, corrupt, unreadable, oversized, wrong-type and escaping-symlink files must give one plain `Error` line naming the file | Added shared safe file handling in `scripts/safe_files.py`; wired into `scripts/entry_check.py`, `scripts/changelog_check.py`, `scripts/pairing_check.py`, `scripts/roles_check.py`, `scripts/canon_index.py`, `scripts/canon_index_check.py`, `scripts/canon_cross_check.py`, `scripts/canon_from_issue.py`, `scripts/doc_truth_check.py` and `scripts/ci_check.py` | `tests/test_hardening.py` file fault cases |
| Bad fields passed or were overwritten | Reject duplicate and unknown fields, wrong types, duplicate Canon IDs, prefix mismatch, empty names, control or invisible characters, and very long lines | Strict field parsing with duplicate and unknown field errors; missing content folders and non-Markdown files in canon folders fail; line length and control character checks added; roles JSON type checks added | `tests/test_hardening.py` field validation cases and existing entry tests |
| Output order could depend on hash seed | Same output under two `PYTHONHASHSEED` values | Sorted scans, findings, errors and generated files; regression test compares outputs under two seeds | `tests/test_hardening.py` determinism case |
| Bad arguments produced usage dumps or exit 2 | One plain `Error` line and exit 1 | Shared argument parser and simple script argument guard print one plain line and exit 1 | `tests/test_hardening.py` bad argument cases |
| Checkers could mutate inputs | Scripts stay read-only | Checks read only; no bytecode writes; generator writes only its index target and refuses an escaping symlink or bad input before writing | `tests/test_hardening.py` read-only and generator cases |
| Phone form could touch files on bad input or after a failed check | Owner only; only the new entry and changelog change on success; bad or missing value touches nothing | Owner, type, value and duplicate heading refusal before writes; safe template and changelog reads; component snapshots and local rollback on failed or aborted commits; the existing generated index refresh remains because `docs/CANON-INDEX.md` must match entries for the form checks to pass | `tests/test_hardening.py`, `tests/test_canon_from_issue.py`, `tests/test_phone_form_e2e.py` |

## Notes

- The form success path still refreshes `docs/CANON-INDEX.md` in addition to
  the new entry and the changelog line. Existing repository checks and tests
  require the index to match entries. A change to that rule is an owner
  decision, not a hardening edit.
- Printable Unicode text is allowed; control characters, zero-width characters
  and bidi overrides are rejected. If Jermont wants a stricter ASCII-only
  naming rule, he should record it as a canon rule first.
- The current index reports zero entries and the cross-check reports zero
  findings. No entry is marked LOCKED and no canon file changed.

## Tests

`tests/test_hardening.py` adds the adversarial cases. All existing tests and
`scripts/ci_check.py` stay green.

## Open items for Jermont

1. Decide whether the phone form should keep refreshing
   `docs/CANON-INDEX.md`, or whether a separate workflow should own that file.
2. Decide whether printable Unicode names are allowed in canon names. Current
   checks allow them and reject only control and invisible characters.
3. Only Jermont sets LOCKED. No canon entry or owner decision changed in this
   audit.
