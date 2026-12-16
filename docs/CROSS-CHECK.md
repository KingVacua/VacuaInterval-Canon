# Canon Cross-check

`scripts/canon_cross_check.py` compares every canon entry with the other
entries. It reads the files under `characters/`, `factions/`, `places/` and
`timeline/` and reports these kinds of finding:

- missing ID: an ID written in an entry that no entry owns;
- duplicate name: the same entry name used by two entries with different Canon
  IDs;
- duplicate order: two timeline events with the same `Order:` number;
- out of order event: a timeline event dated before the event in its
  `Caused by:` line, an invalid date or order, or a cause chain that loops
  back;
- looping place chain: a place that names itself, or a chain of places that
  loops back.

For a timeline event, the script reads only the `Date:`, `Order:` and
`Caused by:` field lines. It does not read free text as a cause.

A missing ID, a duplicate name with two IDs and a duplicate order stop the
build. An out of order event and a looping place chain warn and do not stop the
build.

## Current result

- Findings: 0
- Timeline entries: 0

No timeline entries exist yet. The content folders hold no canon entries yet,
so the cross-check finds 0 findings.

## Run it

From the repo root, run:

```sh
python scripts/canon_cross_check.py
```

The script prints one line for each finding and ends with
`cross-check: N findings`. It exits 1 for a missing ID, a duplicate name with
two IDs or a duplicate order, and exits 0 for warnings and for a clean check.

To write the report to a file, add `--output` with a path:

```sh
python scripts/canon_cross_check.py --output build/CROSS-CHECK.md
```

The `cross-check` job in `.github/workflows/ci.yml` runs the script on every
pull request and push to main. It writes the report to `docs/CROSS-CHECK.md`
and adds a summary to the job summary. That job does not commit the report.
This page is the committed record of the current result.
