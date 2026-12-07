# Build notes: where the plan was wrong or silent, and the reading taken

> Internal working notes for the project's builders, not user documentation. See README.md for what the library does.

Slices 1 (Tasks 1 to 11) and 1b (Tasks A1 to A10) are built. Owner decisions in `decisions.md` still override everything.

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
  `forbid_remote_models` (kept for Task 22; nothing reads them yet, and `check` warns when the latter is true). Defaults as design question 5.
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

## Keys a catalogue may gain
The reader no longer refuses an unknown key (design 4.1), so a library can add one within `library-catalogue/1`.
Unchanged and still strict: an unknown `library` or `action_effect` refuses the file. A status word this reader does
not know is still not marked `weak-item` (only those of `model.WEAK` are); the prompt reads it as a lead.

## Review fixes of 2026-12-05
- A model's review never changes the status word. `reviewed` comes from a person's review only; a model's pass or fail
  is kept in `records/review.toml` and told in the reason.

- `--issued` and `--replaces` need a person at a terminal too, as `--authority` does.

- A person's or a source line's target is part of the confirmed hash (scheme 3, design 11.9); a model's suggestion is
  not. `person:<name>` in `target_by` must be in `roles.toml`. Scheme-2 confirmations of records with such a target
  count again only after their person runs `s2t migrate --carry` or confirms again. Links keep the wording hash. This
  replaces the readings above that say targets are outside every hash.

- `s2t ask` replaces control and format characters in everything it writes. A sheet entry whose key is not 16 hex
  digits is refused by its number and never repeated. `questions.details` still returns source lines as they are: a
  host that draws them escapes them itself.

- A conflict a model suggested raises no `conflict` gap until a person answers it (accept or edit); skipped, it never
  does. It stays in the tasking's `conflicts`, labelled, and in the queue.

- A snapshot whose `content_sha256` does not verify is not loaded (an adapter or a person writing one must compute it
  as design 4.1 says). HUNT's `external` and `rejected` are weak.

- One command reads the chain and the records once (`tasking --all` once more, for the linter). What is computed from
  them is kept on the `Records` object that `status.records` returns and dies with it: a host reads again after any
  write. At the caps (400 of each kind) `confirm --subtree`, `gaps`, `coverage` and `tasking --all` take seconds.

- An answer that `records/answers.toml` could not take is refused before it is carried out, and `undo` refuses, changing
  nothing, an entry that names a retyped record with no earlier wording.

- Removed: the unused vocabularies and `targets.unused`, and the `case` and `path` sections of `get`, which only said
  "not built" (the tasking's `for` keys stay, as `s2t-tasking/2` removes no key).

## Left for later
The CLEAR and CASE adapters of Tasks 18 and 19 (below).

## Slices 2 and 3 (Tasks 12 to 21): readings, and where the plan could not be built as written
- HUNT's `plan_sha256` is carried from its snapshot into `matches[]`; `outcome hunt` joins a `hunt-outcome/1` to the
  taskings by it. A tasking written before differs and is written again.
- `export case` takes the first effect, objective and strategy of the confirmed trace (nearest first), not the first by
  ID. A measure of an undesired effect is never written. The manifest's ID is `s2t-t-01`, its file `objective-T-01.yaml`.
- `export path` is refused under `confirm-chain` too, and asks one match only: joining two would ask for a route
  nobody declared. The others are named.
- An outcome counts by `task_sha256` alone; `tasking_sha256` is recorded and a difference is told. `s2t-outcome/1` has
  `schema`, `library` and `version` beside the design's keys. A tasking holds no history; `get` shows it.
- An unknown ID exits 2 only where the chain loads cleanly: where a file failed, the ID may be in it, and it is exit 1.
  A section a chain record does not have is `not-built`, exit 1.
- A match with no `action_effect` writes `null`. The contract allows three words; the conformance examples hold only
  matches that state one.
- MCP: the folder is `S2T_DATA` or `--data`. A chain with any problem is not served by any tool. The text has a second
  line saying what follows is quoted data; `structuredContent` is the command's answer unchanged.
- `snapshot hunt|clear|case|path|harden` check and copy a file the library (or a person) wrote, since Strat2Task starts
  nothing. `--from` is a file. PATH's is taken from 0.18.0 on.
- Not built: adapters that read CLEAR's and CASE's data folders. CLEAR is to write its own catalogue; CASE's loops are
  YAML, which the standard library does not read.

## Slice 1b: how a screen (a web page, CASE's workbench) calls it
The command line and the terminal prompt are front ends over plain functions. Everything returned goes through `json`
as it is.

| Need | Call |
|---|---|
| the queue | `questions.queue(folder, kinds=None, under=None, limit=None)`: `{answered, left, questions[], groups[]}` |
| one question's trace and source lines | `questions.details(folder, key)` |
| accept, edit, skip | `answers.answer(folder, key, answer, value, by, date)`: the entry, `answered`, `left` |
| accept a whole group | `answers.plan_batch(folder, keys, by)` to show it, `answers.batch(folder, keys, by, date)` |
| undo | `answers.undo(folder, by)` |
| a filled sheet or form | `answers.review_sheet(folder, [{key, answer}], by)` (writes nothing), `answers.apply_sheet(..., date)` |
| documents, conflicts, targets | `documents.listing(chain)`, `conflicts.found(chain, answers)`, `targets.state(...)` |
| one tasking | `tasking.build(chain, tasking.records(folder), catalogues, task_id)` |

Record lists, traces and the per-objective coverage rows are still composed in `cli.py` from `status.of`,
`status.label`, `status.traced`, `targets.state` and `gaps.beneath`; a host composes them the same way, or they move
into the library when the screen is designed. The rootedness counts are `gaps.rooted(chain, records)`.

A refusal raises `model.Refused` with a sentence to show. A question has `key, kind, subjects, records, group, text,
context[], suggested, why, options[]`.

**The person's identity (`by`) and the date come from the host application.** The library checks only that `by` is a
person of `roles.toml` who may answer at that level, and never `model:`. It signs nobody in, and the terminal check is
the command line's (`cli._persons`), not the library's: a host must authenticate its user itself, take `by` from that
session and never from a request an agent can write, and give agents `questions` and `suggest` only. `links.declare` takes no name at all, so the host
decides who may call it.

## Slice 1b: where the plan or design could not be built as written, and the reading taken
- Decided later by the owner, "only a person passes gates": `confirm`, `review` by a person, `link` and
  `gap accept|note` now need the terminal and listed person that `ask` needs (design 11.3). `link` gained `--by`.
  A `model:` review stays free of it. `migrate` stays free of it: it converts exactly, writing only what every read
  already computes. One difference once written: a later change above no longer lapses the record's own confirmation,
  only its link (the rule of 11.1), where an unmigrated folder would show the record stale.
- `--authority` on `intake` and `document` is gated too (and takes `--by` as `link` does), since it decides which side
  of a conflict prevails; without it both commands stay free. There is no default authority any more: an unset one
  out-ranks nothing. A manifest written before this carries a stamped `"authority": 5` that cannot be told from a
  person's. Editing a
  file of the folder by hand is outside the check.
- Tests reach the gated commands through the library, or through the command line with a stand-in terminal object put
  in place of standard input and output (`test_cli_chain.at_terminal`).
- `no-parent`: a record not yet confirmed whose parent a person declared is a question, not yet a gap. The gap is
  raised for a record that is confirmed and not rooted, or that nobody declared a parent for. Read literally, the plan
  would have given gaps on every unconfirmed folder and changed tests it did not name.
- Gap ranking: the boost for an unserved objective does not apply to gaps of the chain.
- An older (v1) confirmation or review is always read through the exact conversion, also after the folder has newer
  entries; the plan said only for a folder with none. This keeps a first new confirmation from making the rest stale.
- `confirm.read` returns entries without their `scheme` and `migrated` marks.
- A subtree confirmation takes only links a person declared, and no inferred record unless it is named.
- A link a model declared invalidates nothing; it can still make a later objective cycle show as a check problem.
- A person's `[[link]]` with no author counts as a person's.
- The packaged example keeps T-05 proposed, so it shows five questions, not the four of design 11.10 (the extra one
  confirms T-05). The tests of the four use a folder where T-05 is confirmed.
- The prompt block names no person beside a target; the terminal-free outputs elsewhere do. Its "Why" names who
  confirmed a task that stands alone, as design 11.5 words it.
- A summary and a prompt show a conflict only when the task's side does not prevail, or people's records disagree with
  no answer; every tasking holds all of them in `conflicts` and `get --section conflicts`.
- `S1` of the example has no `level`, so that `check` stays free of a `level-mismatch` warning.
- Tests changed beyond those the plan named: `support.confirm_example` now confirms the links too; in
  `test_checks_chain.py` the missing-`supports`/`creates` cases and the shuffle test's second fault; the packaged
  example tests in `test_cli_chain.py` and `test_cli_match.py`; `test_render.py`'s status line.
- Tests first: each task's tests were run against a stub. Some errored instead of failing on an assertion (A1, A3, A5,
  A6, A7, A8, A9, A10), and some test mistakes were corrected after the code (A9, A10).

## Intake of .docx, .pptx and .pdf
- Bounds: 25 MB the file, 2000 entries, 10 MB a part that is read, 100 MB declared in all, elements 200 deep, and the
  extracted text within the 2 MB of any source. Only stored and deflated entries.
- Not read: headers, footers, footnotes, comments, pictures, charts. Text hidden by formatting is read like any other,
  so read the stored text. Word's list numbers are not in the file's text and are not made up.
- `pdftotext` is run on standard input with a 60 second limit and no `-layout`, so two columns are not merged.

## Drafting (Task 22, extended)
- The model answers with the TOML `s2t suggest` takes, not locators alone: it copies the words and code checks the
  quote, so a part of a numbered line can be a statement. Strategy, objective, effect and task alike.
- `suggest` now takes `cited` records and tasks too; `chain/suggested.toml` may hold a model's `cited` record.
- A draft takes no target inside a record and no `recorded_by`; a match is a library and an ID from the candidates
  (by plain words), never a PATH route.
- At most 200,000 characters of document lines go into one prompt; `--source` narrows them.
- A `.docx` or PDF line that holds a host name or an address cannot be a statement, quoted or not, as before.
- `s2t_brief` (MCP) is refused under `forbid_remote_models`. A file an agent hands over passes `suggest`'s checks, not
  the narrower ones of a mode (what was asked for is the person's to see).
