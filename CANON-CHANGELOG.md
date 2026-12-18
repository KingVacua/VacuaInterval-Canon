# Canon Changelog

Newest first. Each entry lists what changed and what it affects downstream.

## Template
- Date:
- Change:
- Affects comic (issue / page):
- Affects game (class / level / ability):
- Approved by:

## 2026-12-18
- Date: 2026-12-18
- Change: Renamed the game from Rift Wardens to Unacceptable Online in README.md and BOUNDARIES.md. The GitHub repo name stays VacuaInterval-RiftWardens.
- Affects comic: none (title wording only)
- Affects game: Unacceptable Online is now the game title in both docs
- Approved by: pending review

## 2026-12-16
- Date: 2026-12-16
- Change: Added docs/CROSS-CHECK.md (and stopped ignoring it in .gitignore) to say what the cross-check compares, the current result (0 findings and no timeline entries yet) and how to run it. Added an end-to-end phone form test in tests/test_phone_form_e2e.py for the four entry types, a test that fails when .github/ISSUE_TEMPLATE/new-canon-entry.yml gains or renames a field that scripts/canon_from_issue.py does not read, and a refusal test that changes no file. Added a doc truth check in scripts/doc_truth_check.py to keep the cross-check report claims true, with tests in tests/test_cross_check_doc_truth.py.
- Affects comic: none yet (tooling, docs and tests only; no canon entries exist)
- Affects game: none yet (same)
- Approved by: pending review

## 2026-12-16
- Date: 2026-12-16
- Change: Gave timeline events optional Date, Order and Caused by fields in templates/timeline-event.md, README.md, timeline/README.md and .github/ISSUE_TEMPLATE/new-canon-entry.yml. Updated scripts/canon_from_issue.py to keep filled fields and omit blank ones, with one comment on a wrong date or event ID. Updated scripts/entry_check.py to check the optional fields and scripts/canon_cross_check.py to read them, compare dates and catch a repeated Order. Updated tests in tests/test_canon_from_issue.py, tests/test_entry_check.py and tests/test_canon_cross_check.py.
- Affects comic: none yet (no timeline event entries exist; future timeline events can carry Date, Order and Caused by)
- Affects game: none yet (same)
- Approved by: pending review

## 2026-12-16
- Date: 2026-12-16
- Change: Gave factions a Canon ID in templates/faction.md (FCT-###), updated the factions row in README.md and factions/README.md, made scripts/canon_from_issue.py build faction drafts from templates/faction.md with a valid FCT ID and regenerate docs/CANON-INDEX.md, and updated scripts/entry_check.py, scripts/canon_index.py and scripts/changelog_check.py so a missing or duplicate faction Canon ID fails or shows under Needs attention. Updated .github/ISSUE_TEMPLATE/new-canon-entry.yml wording and tests in tests/test_entry_check.py, tests/test_canon_index.py, tests/test_canon_from_issue.py and tests/test_changelog_check.py.
- Affects comic: none yet (no faction entries exist; future faction entries carry FCT-###)
- Affects game: none yet (same)
- Approved by: pending review

## 2026-12-16
- Date: 2026-12-16
- Change: Added scripts/canon_index.py to write docs/CANON-INDEX.md from entry files and the changelog, scripts/canon_index_check.py to keep it in step with the entries, and .github/workflows/canon-index.yml to regenerate it on main when a canon entry or the changelog changes. Added tests/test_canon_index.py, linked docs/CANON-INDEX.md from README.md, and allowed the canon form bot to update docs/CANON-INDEX.md in scripts/roles_check.py.
- Affects comic: none yet (the index adds no canon)
- Affects game: none yet (the index adds no canon)
- Approved by: pending review

## 2026-12-16
- Date: 2026-12-16
- Change: Added place template (templates/place.md), timeline event template (templates/timeline-event.md), places/README.md, PLC and EVT Canon IDs in scripts/canon_from_issue.py, entry_check.py, changelog_check.py, pairing_check.py and the phone form, plus tests and README updates. Place and timeline event entries now build drafts through the form.
- Affects comic: none yet (no place or timeline event entries exist; future entries use templates/place.md and templates/timeline-event.md)
- Affects game: none yet (future entries use the same scope tags)
- Approved by: pending review

## 2026-12-16
- Date: 2026-12-16
- Change: Owner decision: when canon/BRAIN.md in KingVacua/VacuaInterval and an entry in this repo disagree, BRAIN.md wins. A clashing entry is corrected to match it or marked, and the change is recorded here.
- Affects comic: The book now follows LOCKED facts in canon/BRAIN.md first; a clashing Canon entry is corrected or marked before the book uses it.
- Affects game: The game now follows LOCKED facts in canon/BRAIN.md first; a clashing Canon entry is corrected or marked before the game uses it.
- Approved by: KingVacua

## 2026-11-14
- Change: Character template (characters/_TEMPLATE.md) now requires Scope (shared | book-only | game-only), Reveal and Alt-continuity fields, adds a note that Game mapping applies only to shared or game-only characters, and adds a spoiler-sensitive-facts line under Continuity notes. Implements the scope tags from BOUNDARIES.md. Commit 61cc467.
- Affects comic: none yet (no character files exist; future character entries must carry a Scope tag)
- Affects game: none yet (same)
- Approved by: KingVacua

## 2026-11-14 (earlier)
- Change: BOUNDARIES.md added. Defines the one-way dependency (Canon feeds both products), who owns what, scope tags, spoiler and release gating, conflict precedence, access separation, asset licensing and the change process. Commit 0cad223.
- Affects comic: all issues follow the scope tags and may not use game-only entries or reveal shared plot facts out of order
- Affects game: all content follows the scope tags and may not use book-only entries or reveal shared plot facts before the book does
- Approved by: KingVacua

## 2026-11-11
- Change: Canon repo created.
- Affects comic: none yet
- Affects game: none yet
- Approved by: KingVacua
