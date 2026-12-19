# Shared canon source adversarial audit

Date: 2026-12-19
Scope: `scripts/`, `tests/`, `docs/audits/` and `.github/workflows/ci.yml`.
No canon entry, changelog line, template, role rule, story or owner decision
was changed. This repo holds no shared source document yet; this audit adds the
bounded reader/writer contract and tests for it.

## Result

`scripts/canon_source.py` now reads and writes a shared canon source in two
forms: a JSON document with a `VACUA-CANON-SOURCE` document marker, version 1
and a `sections` list, and a Markdown document with JSON front matter carrying
the same marker and `<!-- canon-section id=... status=... -->` markers. Both
forms require the fields `id`, `title`, `status`, `owner_note` and `body` on
each section. A `LOCKED` section needs a non-empty `owner_note`.

`scripts/safe_files.py` now guards every write through the shared helpers:
`write_text_file` and `append_text_file` refuse any change to a `LOCKED`
section, use a temporary file in the target folder, flush and `fsync` the
temporary file, then `os.replace` it over the target. A failed write leaves the
old file unchanged and removes the temporary file. A read-only parent folder is
refused before any file is created.

The adversarial tests are in `tests/test_canon_source_adversarial.py`. They
were run against the new code after first failing against the missing helper.
They run in the existing `checks` job in `.github/workflows/ci.yml`; the job
name did not change.

## Risk rows

| Risk | Requirement | Change | Evidence |
| --- | --- | --- | --- |
| Bad input was not refused before a write | Missing or empty file, bad JSON, bad Markdown front matter, wrong type, missing required field and duplicate id give one plain `Error:` line and nothing is written | Strict parser and argument handling in `scripts/canon_source.py`; write loads and validates the old and new source before touching the target | `InputRiskTests` |
| Markers and `LOCKED` sections could be bypassed | No marker, two markers, an `OPEN` patch changing a `LOCKED` section, and a `LOCKED` section without an owner note are refused; no tool may change a `LOCKED` section | Document marker required once; duplicate JSON keys and markers refused; `LOCKED` requires `owner_note`; `_assert_locked_unchanged` in `scripts/canon_source.py` and `_enforce_locked_sections` in `scripts/safe_files.py`; setting a new `LOCKED` status refused because only the owner locks canon | `MarkerRiskTests` |
| Interrupted or racing writes could corrupt the file | Two writers at once, a full disk and a read-only folder leave the file fully old or fully new; a refused write leaves the old file readable | Temporary file in the same folder with `flush`, `os.fsync` and `os.replace`; parent folder write-bit check; cleanup on every failure | `WriteRiskTests` |
| Encoding changed content or line endings silently | BOM, CRLF, lone CR, mixed endings and no final newline load the same content or are refused plainly; a write preserves BOM and line-ending style | BOM stripped on read and restored on write; CRLF, lone CR and mixed endings detected; writer keeps original newline style and final-newline state | `EncodingRiskTests` |
| Large input could exhaust reads or memory | A 5 MiB file, 10,000 sections, a 200,000-character body and one long single line are refused plainly | Bounded byte, line, section, title, owner-note and body limits in `scripts/canon_source.py`; file size is checked before reading in `scripts/safe_files.py` | `SizeRiskTests` |
| Hostile text could reach a shell or a report raw | Quotes, `$(...)`, backticks, a newline in a title, Markdown links and RTL text never become live shell text or raw report text | No shell or subprocess call in the source helper; titles with newlines are refused; reports contain only section ids, statuses, counts and a SHA-256 digest; errors use safe labels and do not echo titles or bodies | `HostileRiskTests` |
| Reports were not deterministic or could leak paths, tokens or email | Two runs on the same input print the same bytes; no report contains a local path, token or email | Sorted section ids, fixed JSON key order, fixed separators, ASCII-escaped report JSON and content-only digest; paths reduced to a safe basename and token/email patterns redacted | `OutputRiskTests` |
| Guard rules could be removed silently | Tests are in the existing CI job and a guard test fails if the `LOCKED` refusal or the atomic-write rule is removed | Explicit shared-source test step in the existing `checks` job; guard test inspects the central guard call, `os.fsync` and `os.replace` in `scripts/safe_files.py` and the locked check in `scripts/canon_source.py` | `GuardTests` |

## Reader refusal list

These are the reader places checked read-only. Neither reader repo was changed.

### Book: `KingVacua/VacuaInterval-GraphicNovel`

- `KingVacua/VacuaInterval-GraphicNovel/scripts/canon_live_check.py` reads
  Markdown entries under `characters/`, `factions/`, `timeline/` and
  `style-guide/`, plus `CANON-CHANGELOG.md`. It requires entry fields such as
  `Canon ID:` and the entry template sections. A shared source JSON file in one
  of those folders is refused as "not a Markdown entry file"; a shared source
  Markdown file with front matter or section markers is refused for missing
  entry fields. A shared source kept under `canon/` is outside that scan and is
  not refused, but this reader does not read it either. Fix in the book repo
  next: add a reader for the shared source format, or keep the source out of
  the entry folders and point the book's canon map at it.
- `KingVacua/VacuaInterval-GraphicNovel/scripts/canon_sources_check.py` checks
  only its listed Canon paths (`README.md`, `BOUNDARIES.md`,
  `characters/_TEMPLATE.md`, `factions/README.md`, `CANON-CHANGELOG.md`,
  `roles.json`). It does not check or refuse the new shared source path now.
  If the book adds that path to its
  `KingVacua/VacuaInterval-GraphicNovel/docs/CANON-SOURCES.md`, the path must
  exist on Canon main and the book's
  `KingVacua/VacuaInterval-GraphicNovel/docs/CANON-BASELINE.json` needs an
  entry in the book repo.
- `KingVacua/VacuaInterval-GraphicNovel/scripts/canon_drift_check.py` compares
  only the paths in
  `KingVacua/VacuaInterval-GraphicNovel/docs/CANON-BASELINE.json`; it has no
  entry for the new shared source helper or audit doc, so it does not refuse
  this change. A future baseline update for a new shared source must be made
  in the book repo.
- `KingVacua/VacuaInterval-GraphicNovel/scripts/panel_spec.py` reads entry text
  as UTF-8 without stripping a byte-order mark. A shared source entry copied
  there with a BOM can put the BOM on the first heading or field. Fix in the
  book repo next: normalize UTF-8 BOM before entry field parsing, as
  `scripts/canon_source.py` now does.

### Game: `KingVacua/VacuaInterval-RiftWardens`

- `KingVacua/VacuaInterval-RiftWardens/game/chapters/chapter_loader.gd` reads
  chapter JSON files and requires `id`, `title`, `issue`, `text_status` and
  `beats`. It accepts only `text_status` values `placeholder` and `canon` and
  rejects `text_status: canon` text that still starts with `PLACEHOLDER:`.
  Copying the shared source JSON shape (`marker`, `version`, `sections`) into
  a chapter file would be refused for missing `id`, `title`, `issue`,
  `text_status` and `beats`; Markdown front matter would be refused as not a
  JSON object. Fix in the game repo next: add an adapter from the shared source
  sections to the chapter schema, or a reader that consumes the shared source
  directly. Do not copy the raw shared source into a chapter file.
- The game repo has no automated Canon repo reader in the checked tree; its
  chapter docs and README only say story text comes from
  `KingVacua/VacuaInterval-Canon`. The game's chapter checks will keep using
  the chapter schema and placeholder rules until that adapter is added in the
  game repo.

### Site: `KingVacua/vacua-site`

- `KingVacua/vacua-site/app/canon.py` reads a copied
  `KingVacua/vacua-site/app/data/canon_panel.json` with required `character`,
  `action` and `source` fields. Copying the shared
  source JSON shape there would hide the panel because the required fields are
  absent; Markdown front matter is not JSON. The site reader is not changed and
  needs an exporter from the shared source if the panel should read it later.

## Open items for Jermont

1. Decide the repository path for the first real shared source document and
   whether it is JSON, Markdown front matter, or both. This audit adds the
   bounded reader/writer contract only and adds no canon.
2. Only Jermont locks canon. The helper refuses every tool attempt to set
   `LOCKED`; a `LOCKED` section must be added or changed by the owner outside
   these tools with a non-empty `owner_note`.
3. The book and game reader changes in the list above belong in their own
   repos; this audit did not change either repo.
