# Build notes: where the plan was wrong or silent, and the reading taken

> Internal working notes for the project's builders, not user documentation. See README.md for what the library does.

Slices 1 (Tasks 1 to 11) and 1b (Tasks A1 to A10) are built. Owner decisions in `decisions.md` still override everything.
Where a bullet below about `phase` disagrees with "Following revision 3" at the end, the end is what the code does.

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

## Phase: points settled while building
Where contract 17 (revision 2) or `docs/phase-spec.md` was silent, awkward or in conflict with a rule that was already here. In the order met.

- **A strategy folder cannot be read by the family's reader.** The reader (and HUB's independent checker) reads a folder one level deep, one
  record to a file, each record with an `id`; a strategy folder keeps tables of records in `chain/*.toml`, and its `roles.toml` has no
  `schema`, which the checker calls unusable. Settled: a new record schema, `s2t-record/1` (one record to a file: the record, its links up,
  its measures, `concerns`, its chain status), and a strategy folder is read as exactly that folder (`phase_input.export` writes it).
  `phase` on either gives the same document. HUB's checker, handed a strategy folder, cannot agree with the row it made; hand it the
  export. **HUB's registry must be extended** with `s2t-record/1` and the kind `word`; until then the kit test sets the registry for its
  own process, because the kit reads the causes of a change with HUB's packaged registry whatever `registry=` it was given.
- **`measure` is not an item kind.** The spec lists it among the items; contract 17.3 makes it a row on an item. Items are `strategy`,
  `objective`, `effect`, `task`, and one legend item `WORD-read` (kind `word`, ID shape `WORD-[a-z]+`), which the registry copy lists.
- **ID shapes.** The spec writes `OBJ-` and `EFF-`; Strat2Task's own records, and HUB's registry, are `S-`, `O-`, `E-`, `T-` with two or
  more digits (a record's own check says two to four). The real shapes are used.
- **An outcome edits no item, so it is not shown beside the task.** The spec asks for "what is done" as `shown` text beside the task. A
  `shown` row is part of the item's hash, and HUB's kit holds that an outcome among the inputs leaves every item as it was (17.5). So an
  outcome and an EVAL ledger are `unused` with `fault: false`; the row says only the structured facts (`T-01: done`), never the outcome's
  own words. Nothing of an outcome reaches the reader of the chain. A malformed outcome is two rows: set aside (false) and not whole (true).
- **Confirming a record changes its item.** `Status` (confirmed or suggested) is a `shown` row, so it is in the item's hash and a
  confirmation is a `changed` row whose cause is the record. The catalogue's item hash is the other way: content only.
- **One measure on an item.** A record may hold up to six measures; the first of the right kind by ID is `measure`, the others are counted
  in a `More measures` column and an assumption. Objectives' own measures are not handed on. A measure of the wrong kind for its level
  (an effect's mop) cannot exist: the record's own check refuses it.
- **A target is a text here.** `1`, `0`, `100` are whole numbers; `true`/`false` booleans; `at least 90`, `>= 3`, `at most 2`, `= 5`
  an operator and a value; anything else (`100%`, `99.5`, words) is `null` with `target_in_words`. A bare number carries no direction:
  Strat2Task's text has none. A target a model suggested (or whose `target_by` is a model) is no target: the gap says so.
- **One group.** An item has one `group`, a record may have several parents. A task is grouped under its first effect (else its first
  objective), an effect under its first objective, an objective only under another objective; the rest are in a `Serves` column and in
  `detail` (`up=`). The strategy is its own table: the renderer prints one table for each kind of top-level item, and a strategy as the
  parent of every objective would make one long table of everything. "Tables under each objective" is read as: each objective's table
  rows are the objective, its effects and their tasks.
- **A record gone from a folder handed in again is kept.** Contract 17.4 retires an item when the input it rested on is handed in again
  without it, and gives causes for an owner's line, a decision and a record; there is no cause for a record that is no longer there. The
  item is kept, a gap says it is gone from the folder, and only a decision retires it. A retired item stays retired even while its
  record is in the folder (the record is set aside, with a row).
- **Rests on the folder, a cause names the member.** `rests_on` names the folder's hash (so "handed in again" is found by name, as 17.4
  does it); a `record` cause names the member's own hash and ID (the checker wants that).
- **Gaps beyond the spec's list.** "Has no effect above it" (a record with nothing to serve) and, for LEARN, "a proposal addressed to s2t
  that names no record". Each says what would close it. Gaps are made again every cycle; a gap about an input not handed in again is one
  row, `GAP-recheck`, for the hub.
- **`concerns` checking.** `s2t check` holds only the shape (a reference to a library of the family, or a plain word, no repeats); the
  check against a snapshot is in `phase`. An entry whose library has no snapshot is an assumption, one row for each library, made when the
  record comes in and not again each cycle. An entry a snapshot does not hold is a gap. A snapshot is read by Strat2Task's own reading
  (extended to the family's tokens and aliases and to an `@` in an ID); `snapshot LIBRARY` still takes the five libraries it did (a test
  holds that list) and `describe` says what is readable.
- **No schema bump.** `concerns` is an optional key; contract part 3 allows it within `s2t-chain/1`. An older reader refuses a folder that
  uses it (it is strict about unknown keys in a file a person types).
- **Lessons from LEARN.** LEARN's document says who an item is for in `detail` (`addressed_to:<token> ...`); that is LEARN's convention, not
  the contract's, and is what is read. A `proposal` that names a record's ID in its text is a `proposed` row for that record (cause: the
  upstream item); naming none is a gap; a lead or a look is one line under "Read and changed nothing". Nothing is guessed from words.
- **A decision removes the proposed row it is about,** accept or reject (the reference module keeps it on an accept that applies nothing).
  An accept of a change this module cannot apply is `nothing-to-change`. A reject retires a current item.
- **Contract gaps the fuzz found.** A decision whose ID is empty or no plain token: the checker wants a `read` row for it that no `read` row
  can hold. A phase document whose data key was renamed: the spine reads it as text, the checker as unusable. Neither is fixed here.
- **`--context` is accepted and read for nothing:** a context pack changes no result here (docs/context.md).
- **Existing tests touched, both with a reason.** `tests/test_no_action.py` lets the vendored `spine/phasedoc.py` import `socket` (it reads
  the machine's own name, to be sure a document never says it; it connects to nothing), keyed by the file's path. `describe` carries the
  family's `phase.id_shape.effect`, which `test_contract` calls a bare key; it is listed under `legacy_keys` of `library-describe/1`.
  The version stayed 0.1.0 until revision 6 (0.2.0): every answer carries it and a baseline test holds those hashes.
- **Two screens.** A complete chain of ten records takes 48 lines of sections 1 to 5 (two screens). The degraded example takes 92 (three:
  every gap is printed twice, once in "Needs a person" and once in "Gaps", and section 2 is derived). Both are within what the contract
  says: a longer document is a note, never a problem.
- **The examples.** `examples/cycle1`: 67 lines, no gap. `examples/guidance`: 114 lines, 15 gaps and two proposals waiting. `examples/cycle2`: 93
  lines. Carried forward in cycle 2: all 11 items keep their `sha256`; one is retired (a decision), and one proposal waits; 23 of the 58
  non-blank lines of the first document's text appear again, the rest being the changed state, the new section 6 and the proposal.

## Following revision 3

Revision 3 of part 17 (HUB's `docs/decisions.md`, "Revision 3 of part 17") answered, among others, this module's own notes above. The spine
(`phasedoc.py`, `records.py`, `inputs.py`, `registry.py`), the registry and `contract-17.md` are HUB's, byte for byte; `describe --json` says
`part17_revision: 3`. `phase.build` and `phase_input.read_all` take the registry (`registry=` everywhere; nothing is patched).

What changed in the hand-off (the full shape is in `phase-document.md`):

- **Parents and concerns are keys.** `under` (every item it sits under: a task under its effect, objective and strategy; an effect under
  its objective and the strategy; an objective under its strategy) and `group` (the nearest parent; an objective's is its parent
  objective, else the strategy, so the strategy now has the objectives under it as arrows). `concerns` is a sorted list. Both are in the
  hash. The `Serves`, `Concerns` and `Status` shown labels are gone (HUB draws `Concerns`).
- **`detail` is not used.** The words that were in it (`up=`, `role=`, `concerns=`) are all gone: `up` is `under`; `concerns` is a key;
  `role` is the shown label `Role`, which a person reads and which no neighbour needs. No word remains in `detail`, so none is a string
  convention. (LEARN's `addressed_to:` in the `detail` of a LEARN item is LEARN's, read here and never written.)
- **A record no person confirmed is `proposed`** (a status below `confirmed`, whoever wrote it), not `current` with "Status: suggested".
  It waits under "Needs a person", is not in `changes`, and when a person confirms it, it appears as `added` with the cause `record`
  (its hash does not change: the state does). A confirmed record edited and not confirmed again stays as it was and a `changed` row waits
  (`P-<ID>-<12 hex of the record>`); this is consequence of the rule, and it means a person must confirm again before an edit is a change.
- **Outcomes go beside the task.** A `phase-outcome/1`, an `s2t-outcome/1` (its run, date and each measure's recorded value, named by
  the task's own indicator) and a row of an EVAL ledger (`Scored`, with the row's citable ID) are `beside` rows of the task. `beside` is not
  in the hash and not a change; it is carried to every later cycle. What cannot be placed (a run or an outcome of no task here, a ledger with
  no row for an item here) stays `unused` with `fault: false`. A run's `task_sha256` is not compared: whether a run still counts after
  its task changed is not said.
- **Causes.** A change two inputs caused has the first as `cause` and the rest as `also`. A LEARN lesson retired upstream withdraws the
  change it proposed (an `upstream-item` retirement, C14); nothing else is retired this way, because no record of this module has a
  retired state. An accept that applies nothing leaves its proposed row waiting (17.12.30).
- **A measure with no `kind`** is allowed in an `s2t-record/1`; its `measure.kind` is null and `GAP-kind-<ID>` says so.
- **Section 5** holds only gaps not for a person; the examples are now two screens even for the degraded one (98 lines, was 114).

What was still awkward:

- **A subject word is one token.** HUB's `concerns` entry may not hold a space; Strat2Task's own `concerns` words may (`scheduled tasks`).
  They are written with a hyphen in the document (`scheduled-tasks`); the record is not changed. A neighbour that matches the word
  against the record's own must fold the hyphen.
- **`under` is every ancestor, `group` one.** A record with two parents of one level is drawn under the first; the assumption
  `ASM-parents` says so. A record in the folder that names a parent which is not in the document has that parent left out of `under`.
- (Settled in revision 4: see "Following revision 4".) **A file of text with no final newline was unusable to HUB's reader** (`inputs.read_input` sees "the document not a file" and sets it
  aside with `fault: true`) yet is plain text to HUB's checker `lint.py`, which then disagrees with the document. Found by the fuzz, which
  now ends its guidance text with a newline (HUB is read-only here; it is HUB's to settle).
- **No record of this module is ever retired by an input.** There is no `retired` state in `s2t-record/1`; a record gone from a folder
  is a gap, and only a decision retires. So the `upstream-item` retirement is used only for a lesson.
- **A `phase-outcome/1` has an `id` the module cannot rely on:** the form HUB prints has one, a run of ours has none, so a `beside` row of a
  run is cited by the hash of its file alone.
- **A task's run and an EVAL row can say different things** and both are shown; nothing here reconciles them.

Tests edited, because they asserted the old shape: `test_phase_rows` (the shown labels; the group arrows; `detail`; T-05 proposed),
`test_phase_concerns` (`concerns` key, sorted), `test_phase_cycles` (an edit is confirmed again before it is a change; confirming is `added`;
"No item changed."), `test_phase_inputs` (an outcome and a ledger are beside, not unused; the decisions about T-05, which is proposed),
`test_phase_family` (the kit's two new rules; no registry patch; the hash is the same when confirmed; revision 3), `test_phase_spine` (the
registry is HUB's), `test_no_action` (no `socket` exception), `test_phase_examples` (the counts, the new inputs, no note), `test_phase_fuzz`
(the text ends in a newline, above). The helper `complete(case, "all")` confirms every record.

The examples: `examples/cycle1` 62 lines, no gap, ten records confirmed. `examples/guidance` 98 lines, 15 gaps and two proposals waiting.
`examples/cycle2` 93 lines, with a run of T-01 and a score of T-02 beside their tasks. Carried forward in cycle 2: all 11 items keep their
`sha256`; one is retired (a decision), one proposal waits; 17 of the 38 non-blank lines of the first document's text appear again.

## Following revision 4

Revision 4 of part 17 (HUB's `docs/decisions.md`, "Revision 4 of part 17"; `docs/adopting.md`, section 7). The spine (`phasedoc.py`, `records.py`,
`inputs.py`, `registry.py`, `canon.py`, `text.py`, `danger.py`), the registry and `contract-17.md` are HUB's again, byte for byte (the equality tests
are kept); `describe --json` says `part17_revision: 4`. Nothing in this module's own code had to change for the registry (`before` is gone from EVAL's
entry, `plans` has its new kinds: neither is used here).

What changed in the hand-off (the full shape is in `phase-document.md`):

- **`member`** (D8). An item made from a record of a strategy folder rests on `{input: the folder's hash, id, member: the record's hash}`. A record
  handed in alone has no `member`. It is not in the item hash, so no item hash moved.
- **`concerns`** (D12). One token each: a `<token>:<id>` reference or a subject word of letters, digits and hyphens. The hyphen for a space was
  already written; now it is tested. An entry that is neither (the record's own check also accepts `.` and `_` in a word, and longer module tokens) is
  dropped, and `ASM-concerns-dropped` says how many.
- **Columns** (D11). This module writes three `shown` labels at most (`Role`, `Success`, `More measures`), so no label goes to the line under the
  table; it writes no `because`. The example chain still reads in two screens: 62, 98 and 93 lines, as before (the revision changed only hashes there).
- **A run of an earlier wording** (D5 and the question this module left open in revision 3). The exported task record carries `own_sha256`, the
  chain's content hash of the task (what a tasking's `task_sha256` was taken from; a new optional key of `s2t-record/1`, on tasks only). Where an
  `s2t-outcome/1` run's `task_sha256` is not that hash, its `beside` row ends `(written against an earlier wording)`; the row is kept. A record
  with no `own_sha256` (a flat folder written by an earlier version) makes no such claim.

Workarounds that revision 4 made unnecessary, and are gone:

- The fuzz's guidance text ends in a newline no more: a text with no final newline is text on both sides (D3).
- The comment in the fuzz about HUB's reader and checker disagreeing on such a text; the "still awkward" bullet on it in "Following revision 3"
  is settled.

Tests that asserted the old shape and were edited: `test_phase_family` (revision 3 became 4; the kit has the new rule `a-saved-answer-replays-exactly`,
which passes here because this module asks nothing) and `test_phase_beside` (its run now carries the task's real hash; a dummy hash is now "an earlier
wording"). New: `test_phase_rev4`.

Still awkward: `own_sha256` makes the exported record say something the chain, not the record, holds; the strategy-folder hash a document names changes
for every task when the chain hash scheme does. A person who reads "written against an earlier wording" is not told what changed.

## Following revision 5

Revision 5 and its patches 5.1 and 5.2 of part 17 (HUB's `docs/decisions.md`, "Revision 4.1", "Revision 5", "Revision 5.1"; `docs/adopting.md`, section 8; the loop
walk's `tests/loop/REPORT.md`, misfits 4 and 10 and section (c)). The spine (`phasedoc.py`, `records.py`, `inputs.py`, `registry.py`, `canon.py`, `text.py`,
`danger.py`), the registry and `contract-17.md` are HUB's again, byte for byte (the equality tests are kept); `describe --json` says `part17_revision: 5`,
`part17_patch: 1` and `phase.kinds` as `[{kind, acts}]` (`task` true, the rest false), which a test holds equal to the registry. Revision 4.1 comes with the
spine: a proposed child is part of its parent's line (`E-01: Proposals: T-05`), the line of a row is under its table.

What changed in the hand-off (the full shape is in `phase-document.md`):

- **A folder is every file under it** (5.1; misfit 4). The strategy folder is read by the vendored `inputs.read_folder`, so its name, hash and `members` are
  the family reader's (and a test compares them with HUB's own reader). Its children are still the `s2t-record/1` records this module's own checks read out of
  `chain/*.toml`, but each now carries the hash of its file, and that is the `member` of `rests_on` and the `input` of a `record` cause. The folder of
  exported records `s2t export` writes is a different folder with a different hash, so a document made of one is no longer the document made of the
  other (their items, gaps and headline are equal: a test says so; it used to say the bytes were).
- **Gaps with the same wording are one gap with `items`** (E5). One gap for every effect with no measure, every task with no role, and so on; the IDs
  changed with it (`GAP-moe`, `GAP-mop`, `GAP-role`, `GAP-target`, `GAP-concerns`, `GAP-parent-<kind>`, `GAP-serve`, `GAP-concern-<library>-<ID>`,
  `GAP-gone-<input>`). `GAP-kind-<measure ID>` keeps the contract's words, so records that share a measure ID share a gap. A long chain is shorter.
- **A lesson reaches the module it is for** (E1). Read by `for`, not by the `detail` `addressed_to:` (which a LEARN item may keep, and is ignored). What a lesson
  becomes: a proposed change to each record it names; a retirement of the tasks it opens with ("Retire T-04", "Retire T-04 and T-05"); a new proposed task
  made of its words where it names no record (`T-06`, with `detail` `lesson <library> <lesson ID> <item hash>` so that it is found again and never proposed
  twice, no `rests_on`, no gap of the chain raised for it). A person's accept applies only the retirement; reject removes the row (and retires the new
  task: a `changes` row with the decision as cause and the lesson in `also`). A decision handed in again after it was applied is `nothing-to-change`.
  Withdrawn upstream (`retired`): a proposed change to a record goes, a task made of the lesson stays for a person to reject. A lesson already decided
  stays decided while the next LEARN document keeps the item's ID (the earlier document's `read` row says so); it is NOT compared by hash, because the
  earlier row does not hold it: a lesson that LEARN rewords under the same ID is not proposed again. The old `upstream-item` rows are no longer made.
- **A person's decision confirms a record** (misfit (c)). The generic reading of a decision already made an `accept` of a proposed item current; this is now
  its stated purpose, tested (a `person:` accept makes the record current, a `model:` or `persona:` one counts for nothing, a stale one changes
  nothing) and said in the README: a stated claim like any typed name. `s2t confirm` still refuses without a terminal.
- **`s2t phase --help`** prints usage and exits 0 (misfit 10); a catalogue handed in as a path is an input (it always was; `--catalogue` is the older spelling and
  gives the same bytes). A catalogue the family's reader takes but this module cannot check `concerns` against (the kit's is two fields) is set aside with
  `fault: false`; one whose own hash is wrong stays a fault. The issue form fills its `id` (vendored `records.form`).

What is still awkward, and HUB's:

- **Native store IDs (settled, 5.2 H4).** HUB's checker no longer looks inside a `rests_on.member` file it cannot read: it checks that the folder holds a file with
  that hash and says so in one note. The `NOT_HELD` filter of `tests/phase_support.py` is gone; `lint_native` only sets that one note aside, and the former expected
  failure in `test_phase_native_store.py` is a passing assertion (0 problems, at most one note).
- **The kit's first document may hold a proposed child (settled, 5.2 H3).** The kit now accepts a proposed child on its parent's line, so `HubKit` runs on a chain with
  `T-05` proposed, and so passes `an-item-for-attention-is-not-a-decision` on it.
- **A new task from a lesson that names nothing is an invention of a kind**: the module has no other item to hang a "look again" on. It is proposed, never
  current, and no check of the chain counts it.

Tests edited, because they asserted the old shape: `test_phase_rows` (the gap IDs and texts, one gap with `items`; the longer chain is 60 objectives, as the
shorter gaps are no longer enough lines; a strategy folder and its exported records give the same items, not the same bytes), `test_phase_concerns` (one gap for
two records), `test_phase_beside` (`GAP-kind-<measure ID>`; the strategy folder is the input), `test_phase_cycles`, `test_phase_family` (revision 5.1; the four
new kit rules; a confirmed chain for the kit; the legend test looks for the proposed child in its parent's line), `test_phase_forms` (the describe keys),
`test_phase_inputs` (lessons are read by `for`, have a `lesson` cause and a read row each), `test_phase_examples` (the cycle 2 changes and the line counts: 62, 93
and 103). The helper `learn_document` writes `for`, not a `detail`, and `asks` (`change` unless the item says otherwise). New: `test_phase_native_store`, and tests in `test_phase_inputs`, `test_phase_forms` and
`test_phase_spine`.

The examples: `examples/cycle1` 62 lines; `examples/guidance` 93 lines; `examples/cycle2` 103 lines, with LEARN's lead (`asks: attention`), two proposals for `s2t` (one to retire T-04,
one to reword E-01) and one for another module, a person's accept of both proposals, and T-05 retired by a decision: T-04 is retired and E-01's reword waits as
`accepted, and this module does not know how to apply it`.

## Following patch 5.2 (H1, H3, H4)

- **H1.** Only an item that carries `asks: "change"` becomes a `proposed` row (as before). One that carries `asks: "attention"`, or no `asks`, is one `read` row with
  effect `noted` and the keys `from` (the sending library) and `text`, written as HUB's reference module writes them; the vendored spine derives the `attention` row of
  `for_a_person` and prints `### For your attention`. It makes no task (no `T-nn`) and no `changes` row. If any such item had no `asks`, one assumption (`ASM-asks`,
  `stands_for` the contract's words) says they were read as attention. A person's decision about an attention item is read `nothing-to-change` (`stale` where it names
  another hash). Lessons that ask for a change, and a person's decision confirming a chain record, are as before. The cycle 2 example's lead asks for attention, so
  the document lost its `T-06` and its "Take or leave" row (107 to 103 lines).
- **Walk.** In HUB's loop walk (read only) both Strat2Task documents pass `hublib.lint` with their inputs and `--registry` (0 problems, one note); the cycle 2 document
  is 112 lines (was 128), "Needs a person" holds 1 row (was 7) and six lines under `### For your attention`, and `T-08` to `T-13` are gone (LEARN had no `asks` yet).

## Following revision 6 (delegated decisions), version 0.2.0

- **Pinned.** The spine (`phasedoc.py`, `records.py`, the unchanged `inputs.py`, `registry.py`), `registry.toml`, `contract-17.md` and `revision-6.md` are HUB's at revision 6,
  patch 0; `describe` says `part17_revision: 6`, `part17_patch: 0`, `phase.decisions: "delegable"` and the three new vocabulary lists.
- **One call.** `Phase.counts` asks `records.counts(decision, {library: s2t, kind, change}, inputs)`. The kind is that of the item a decision about this module is about; for a decision
  about a lesson, that of the item its row is to (the first row by ID, as the checker takes it), else the item the lesson's `concerns` names `s2t:<ID>`. The change is the lesson's `Change`
  row. Nothing is decided here: the reason a decision does not count is the spine's, word for word.
- **Applied under an entry** as a person's accept or reject is: the decision is the `cause`, `also` holds the lesson and `{record, <the list's hash>, <entry>}`, and the `read` row carries `under`.
- **Same item.** `same_item` groups waiting rows and rows applied in this cycle that came from a lesson or proposal by the item they concern. Two or more: a `beside` row each on that item
  and ONE gap (`GAP-same-item`) with the row IDs. These `beside` rows are not carried into the next document. HUB's kit finds only rows that name an existing item (`item` set); a lesson that
  adds a task and names an item in `concerns` is named here too, which the kit does not look for.
- **No list, no change.** A document made with no list handed in is byte-identical to the one the library wrote before (the examples were identical before the version moved); the only change is
  the version, `0.1.0` to `0.2.0`, and the hashes that cover it (the examples and `tests/fixtures/context/baseline.json`, whose old hashes were reproduced with the old version before they were replaced).
- **Kit.** All six new rules run and pass; none is `not run` (this module does not write the lessons, and its `phase.lessons` is not `none`). A list or level record is not under `unused`.
- **Tests.** `tests/test_phase_delegation.py`: a delegate's decision that counts, one below the level, one a restraint stops (`never`, and only words), a list no person issued, no list, a level not in
  force, a person's decision with a hostile list, a decision about an item of this module, two rows about one item, and one.

## Following revision 6 patch 1 (P1 to P9), version 0.2.1

- The spine, registry and contract are HUB's at patch 1; `describe` says `part17_patch: 1`.
- **P1.** `counts` is handed `kinds`: the existing items a lesson's `concerns` names as `s2t:<ID>`, else the item its row is to (`phasedoc.lesson_concerns`); the local reading of the first row is gone.
- **P3, P4.** `Also about this item` rows are `{label, id, text}` with no `input`, made afresh and never carried; waiting rows and rows applied in this document; the gap only while one waits. Rows applied in an earlier document are not in this one, so are not named.
- **P6.** A decision not whole is `unused` with a fault and has no `read` row (before: a `counts-for-nothing` row). **P5.** The reason is the spine's, with or without a list.
- **P9.** The plain decision form offers `origin` and `as_role`, so the decision files of the cycle 2 example changed, and the hashes that name them.
- A document made with no list handed in differs from 0.2.0's only in the version and the hashes that cover it, and in the hashes of the example's decision files.

## Following revision 6 patch 2 (Q1, Q2), version 0.2.2

- The spine (`phasedoc.py`), `contract-17.md` and `revision-6.md` are HUB's at patch 2; `describe` says `part17_patch: 2`. Q1 (the document's own `made_at` is kept whole when strings are set aside) needs nothing of this module.
- **Q2.** The same-item gap reads `these concern <ID> and may not all be wanted`, closing `decide which of them is wanted; deciding one does not decide the other`; `<ID>` is the item the rows concern. Rows of more than one item
  give one gap each, `GAP-same-item-<ID>`, each with its own row IDs in `items` (before: one `GAP-same-item`).
- The examples hold no same-item gap, so they changed only in the version (`0.2.2`) and the hashes that cover it; `tests/fixtures/context/baseline.json` changed in the seven answers that print the version.

## What is pinned to the hub

The spine code is held byte-equal to HUB's; `registry.toml` is a consistent part of HUB's (every entry it holds equals HUB's, HUB may hold more); `contract-17.md` equals HUB's while both report the same `part17_revision` and `part17_patch`.
No other HUB document is copied: see HUB's `docs/adopting.md`, section 10 "What a library pins, and what it does not".
