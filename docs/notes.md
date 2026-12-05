# Build notes: where the plan was wrong or silent, and the reading taken

Slice 1 (Tasks 1 to 11) is built. Owner decisions in `decisions.md` still override everything.

## Where the design or plan could not be built as written
- The worked example shows E-01 and T-01 authored by a model while carrying a person's target. The plan forbids that,
  so both are authored by a person in the example. The rule stays.
- A tasking must hold the snapshot date on every match and also "no date-shaped value". The date is in `taken` and
  `header.snapshots`; the shape test exempts those and the names and dates of people's records. The prompt block
  carries neither.
- "Rank by objectives above, then ID" would list E-02 before T-04. Gaps of the work rank before gaps of a measure.
- `s2t-mcp` is not declared in `pyproject.toml` until Task 16 gives it a module.

## Readings of what the plan did not say
- `roles.toml`: `[roles."ID"] title, skill?`; `[people."name"] roles`; optional `[may_confirm]`; `synthetic` and
  `forbid_remote_models` (kept for Task 22; nothing reads them yet). Defaults as design question 5.
- Records of every level may cite `at`; a `cited` effect or task is quote-checked like an objective. `derived` is
  allowed on a cited objective or effect only. A quote may not be cut inside a word or number.
- A model-authored record may take a target from a source line that holds the number (design 2.1), never from a person.
  A strategy has no `author` key, so Task 22 must itself never write `by` on one.
- Every written text is one line with no control or format character. Statements, conditions, `asked`, `period` and
  measure texts hold nothing shaped like an address, host name or e-mail.
- A record hash also covers sources named by `target_by`. A confirmation counts only while its person may confirm that
  level. A failed review by an independent reviewer keeps a record at `confirmed` until that reviewer passes it.
- `harden` and `assess` with no snapshot give `no-library`, not `no-catalogue`. A match with a missing section,
  platform, type or route is not resolved. A map status with no platform named is weak if any platform is weak.
- A task is a gap for "unserved" when it has any gap not about a measure (as the plan says), while `coverage` counts
  it as matched when one resolved match is not weak (as the design says). An objective with no task is unserved.
- `taken` is optional in a snapshot (HUNT writes it only when given a date; shown as `undated`). HUNT's real
  `catalogue --json` of 2026-12-05 (706 items) passes the check.
- Only `hunt` and `clearplan` have a pull command (and `hunt` an MCP call). PATH matches give `pivot routes`. CASE has
  none known, and the tasking says so.
- A match reads "read it as a lead" unless the library says `reviewed` or `tested`; so a CASE loop `built` and a PATH
  route are leads too.
- `get` on a chain record serves `summary`, `trace`, `measures`, `gaps`. `tasking ID` without `--out` prints JSON.
  A snapshot file that fails its check stops `tasking` and `get`; `match`, `gaps` and `coverage` report it and exit 1.
- The packaged example is only read.

## Tests first
Each task's tests were run against a stub before the code. Exceptions: the copied hygiene test and the no-action
test's planted cases pass by themselves; a few tests errored instead of failing on an assertion (Tasks 1, 2, 4, 7, 8,
10, 11); two tests of the packaged example passed once the example existed (Task 6). Some test mistakes were corrected
after the code was written (Tasks 2, 3, 5). The random-values test in `tests/test_hostile.py` passed at once.

## Left for later
Tasks 12 to 22. `tasking.for` says the exports are not built.
