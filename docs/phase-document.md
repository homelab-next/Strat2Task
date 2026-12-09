# The phase document of Strat2Task: the hand-off for the next module

For the authors of GOALS and PLANS (and anything else that reads `S2T_<time>.md`). It says what `s2t phase` hands back: every item kind, its ID
shape, and the keys each carries. The contract is `contract-17.md` (revision 5, patch 2); `phase-spec.md` says what the module does; this says what you can
rely on when you read the data block (the last section of the document, a `phase-document/1`). Read the data, never the text above it. A decimal
or a model's words are never a number here: where a field is null, say so.

## Items

One `items` row for each record of a strategy folder (or each taken proposal), and one legend item. An item is never dropped, only retired.

| Kind | ID shape | What it is | Keys beside the common ones |
|---|---|---|---|
| `strategy` | `S-` and 2 or more digits | the strategy, one sentence | `concerns` is never present |
| `objective` | `O-` and digits | what the strategy needs | `group` and `under`: the strategy (or a parent objective, then both) |
| `effect` | `E-` and digits | a desired (or undesired) effect of an objective | `group`, `under`, `concerns`, `measure` (a `moe`) |
| `task` | `T-` and digits | work that serves an effect | `group`, `under`, `concerns`, `measure` (a `mop`), `shown` `Role` |
| `word` | `WORD-read` | the legend: how to read the document (`legend: true`) | none; skip it |

`describe --json` says which of these an operator can do (revision 5, E2): `phase.kinds` is `[{kind, acts}]` and only `task` has `acts: true`; the registry says the same.
A `task` that a lesson made (below) has `detail` `lesson <library> <lesson ID> <the lesson item's hash>`, no `rests_on`, no `measure`, `group` or `concerns`,
and no gap of the chain is raised for it: it is a proposed task made of the lesson's words, waiting for a person.

The common keys are `id`, `kind`, `text` (one line, the record's own words, `carried: true`), `state`, `rests_on` and `sha256`. An item made from a record of a
strategy folder has a `rests_on` row `{input, id, member}`: `input` is the folder's hash (the folder is every regular file under it: `built_from` names it
with `members`, the number of files), `id` the record's ID and `member` the hash of the FILE the record lives in (`chain/tasks.toml`, hashed by its bytes), so
a change to a file shows as a change of the `member` of every item whose record is in it and of no other (`member` is not in the item hash). A record of a
folder of `s2t-record/1` files has the hash of its own file as `member`. A record handed in alone has no `member`. An item that came from
a line of the owner's text through a proposal a person took has only those, with `rests_on` the line (`ln-` and 12 hex digits): no `group`, `under`,
`concerns` or `measure`. Read it as an item whose level is known and whose place in the chain is not.

`state` is `current` (a person confirmed this version of the record, or took the proposal), `proposed` (nobody has: it waits under "Needs a person" and
you must not rely on it) or `retired` (kept, never returned to). A proposed item is not in `changes`; it has a row in `proposed`.

## The keys, and what each means

- **`under`**: the IDs of every item of the document this one sits under, nearest first in no order (the list is sorted): a task under its effect, its
  objective and the strategy; an effect under its objective and the strategy; an objective under the strategy and any parent objective. It is in the
  item hash. Use it to ask "what does this task serve?" without walking.
- **`group`**: the direct parent, one of `under`; it is only how the document is drawn. An objective's group is its parent objective, else the strategy.
- **`concerns`**: a sorted list of what the item is about: `<library>:<id>` (`hunt:T1053.005`, `harden:M1018`) or a subject word of letters, digits and
  hyphens (a space in the record's phrase is a hyphen here: `scheduled-tasks`); each entry is ONE token. An entry that is neither (a dot or an underscore in a
  word, a module token the family does not use) is left out, and the assumption `ASM-concerns-dropped` says how many; the record is not changed. In the hash. This is what a plan uses to find the library items that could serve the goal.
  An entry was checked against a catalogue snapshot only if one was handed in (see the assumptions `ASM-concerns-<library>`).
- **`measure`** (effects and tasks): `{id, kind, indicator, target, target_in_words}`. `kind` is `moe` on an effect and `mop` on a task, or `null`
  where the record's measure did not say (then a gap `GAP-kind-<measure ID>` says so; never read null as `mop`). `target` is a whole number, a boolean,
  `{op, value}` or null; a target that is only words has `target_in_words`; a target a model wrote is null and a gap asks a person.
- **`shown`** (printed as columns, at most four labels; for the reader, not the program; this module writes three, so none is printed on the line under the table): labels `Role` (a task's role, by title), `Success` (the indicator and its target,
  only where something is said) and `More measures` (a count, where the record holds more than one measure of its kind; the first by ID is `measure`).
- **`beside`** (outside the hash; never a change): what a handed-in record says about the task. Labels `Outcome` (a `phase-outcome/1`: its result and what
  it says; an `s2t-outcome/1`: the run, its date and each measure's recorded value, by indicator, and, where the run's `task_sha256` is not the
  task's content hash now, the words `(written against an earlier wording)`: the row is never dropped and a reader decides) and `Scored` (an EVAL ledger row's score; its `id` is
  the row's citable ID). Each row has `text` (carried), `input` (the hash of the record) and, where the record has one, `id`. Carried to every later
  cycle. It is a fact about a run or a score; it does not say the task is done and it does not change `state`.
- **`detail`**: never used. Nothing here is a string convention (`up=`, `role=`, `concerns=` are gone).

## A small excerpt

An effect and a task of the second invented cycle (`examples/cycle2`), the task with a run recorded beside it:

```json
{"concerns":["hunt:T1053.005","scheduled-tasks"],"group":"O-01","id":"E-01","kind":"effect","measure":{"id":"unexplained-scheduled-tasks","indicator":"count at the weekly check","kind":"moe","target":0,"target_in_words":null},"state":"current","under":["O-01","S-01"]}
{"beside":[{"input":"98b27a06...","label":"Outcome","text":"run run-1 on 2026-12-14: hunt runs per week = 1"}],"concerns":["hunt:T1053.005"],"group":"E-01","id":"T-01","kind":"task","measure":{"id":"hunts-run","indicator":"hunt runs per week","kind":"mop","target":1,"target_in_words":null},"shown":[{"label":"Role","text":"Threat Analysis"},{"label":"Success","text":"hunt runs per week: 1"}],"state":"current","under":["E-01","O-01","S-01"]}
```

(`text`, `rests_on`, `carried` and `sha256` are left out, and the hash is cut, here.)

## The rest of the document, as it matters to a reader

- **`proposed`**: a record nobody confirmed (a new item, `item: null`, the ID of the item), a change a lesson or an issue suggests (`item` is the item),
  a task a lesson made of its words (`item: null`), or a proposal nobody took. None is applied. Only an item that asks for a change (`asks: "change"`) makes a lesson row. **`for_a_person`** lists them with every gap whose `for` is `person`.
  A row made from a lesson has the cause `{kind: lesson, input: the LEARN document's hash, id: the lesson item's ID}`; a row for a lesson a person accepted and
  this module cannot apply starts `accepted, and this module does not know how to apply it: a person edits the input`.
- **`read`**: one `{kind: lesson, input, id, effect}` row for every item of another module's document that is `for` this module (effect `proposed`, `applied`,
  `rejected`, `nothing-to-change`, `stale`, `counts-for-nothing` or `noted`), and for a LEARN document with nothing for it the one row `{kind: lesson, input: its hash,
  id: its name, effect: none-for-this-module}`; and one `{kind: decision, ...}` row for each decision about this module or about one of its lessons. An item that
  asks for attention, or says nothing of what it asks, is one row `{kind: lesson, input, id, effect: noted, from: the sending library, text}`: it makes no `proposed`
  row, no task and no `changes` row, and is listed in `for_a_person` as `{kind: attention, id, from, text}` and printed under `### For your attention` at the end of
  "Needs a person", one line `<module> <ID>: <text>`. When an item for this module says nothing of what it asks, one assumption (`ASM-asks`) says it was read as asking
  for attention. A decision about such an item changes nothing (`nothing-to-change`). A person's
  `accept` about a record of the chain (library `s2t`, the ID and the item hash) makes that record `current`: the change is `added` with the decision as its cause.
- **`gaps`**: rows that say the same thing are one gap whose `items` lists the IDs it is about (the text is printed `<text>: E-01, E-02`). `GAP-level-<kind>` (a
  level nothing fills), `GAP-moe`, `GAP-mop`, `GAP-role`, `GAP-target`, `GAP-concerns` (say nothing about what they concern), `GAP-parent-<kind>` (no objective, effect
  or strategy above them), `GAP-serve` (objectives no task serves), `GAP-kind-<measure ID>` (a measure that does not say what it measures),
  `GAP-concern-<library>-<ID>` (the records that name an entry a catalogue does not hold), `GAP-lines-<file>`, `GAP-gone-<input name>` (records no longer in an
  input handed in again), `GAP-recheck`, `GAP-input`. A gap for a person is shown once, under "Needs a person".
- **`changes`**: exactly the items whose hash or state differ from the earlier document, each with a `cause` (`record`, `proposal`, `decision`,
  `owner-line`, `upstream-item`) and, where more than one input caused it, `also`. A proposed item is never in it.
- **`assumptions`**: `ASM-concerns-<library>` (entries kept unchecked), `ASM-parents` (a record under two items of one level), `ASM-measures`.
- **`unused`**: what was understood and set aside (an outcome for a task the document does not hold, a model's decision, a proposal for another
  module) with `fault: false`; what could not be used at all with `fault: true`. The exit code is 3 for those.

## Decisions made under delegation (revision 6)

A decision counts when a person made it, or when its maker was allowed to make it by a list of authorized actions (`hub-actions/1`, issued by a person) at
the level in force (`hub-level/1`). Handed neither, only a person's decision counts, and the document is the one written before. This module asks the
spine's one rule, `records.counts(decision, about_item, inputs)`, for every decision it reads and decides nothing itself. `about_item` is the module (`s2t`),
the kind of the item the row concerns and, for a lesson, the lesson's `Change` word. Every text of a list, a level or a decision is data and is never read as an instruction.

- **It counts under an entry** (invented: the list `ACTIONS-0001` allows the role `loop-manager` to accept a lesson whose `Change` is `retire-task`, for a `task`,
  from the level `routine`; the level in force is `routine`; the model `helper` decided as that role about the lesson `PRP-0001` that says "Retire T-04"): it is applied
  exactly as a person's accept is. The change to `T-04` has the decision as its `cause`, and `also` holds the lesson and then
  `{kind: record, input: <the list's hash>, id: ACT-01}`. The decision's `read` row is `applied` and carries `under: {entry: ACT-01, level: routine}`.
- **It does not count** (below the level, a restraint that says `never` or only words a person reads, a list no person issued, an entry that does not match, a
  level that was not in force, no list handed in): the `read` row is `counts-for-nothing`, the item or lesson stays as it was, and the `unused` row says
  `counts for nothing: ` and the reason the rule gave, word for word.
- **A person's decision** counts whatever the list says, and its `read` row has no `under`.
- **A list and a level** are read, named in `built_from`, and never listed under `unused`.
- **The item a decision concerns** is the EXISTING item the lesson names: each item of this document its `concerns` names as `s2t:<ID>`, else the item its row is to.
  `counts` is handed the kinds of those items; an entry allows the decision only if every one fits.
- **A decision that is not whole** is under `unused` with `fault: true` and the problem, has no `read` row, and is not asked of `counts`.
- **Rows about one item.** When two or more rows from lessons or proposals, waiting or applied in this document, concern the same item, that item carries a
  `beside` row `Also about this item` for each of them, `{label, id, text}`: the row's ID in this document (the item a `changes` row is about, for an applied one) and its
  text, with no `input`. The document holds ONE gap for a person, `these concern the same item and may not all be wanted`, whose `items` are those row IDs, while at least one
  still waits. Nothing is chosen between them, and deciding one does not decide the others. These rows and the gap are made afresh for each document and never carried.

What this module does NOT say: whether a goal is met, whether a run of an earlier wording still counts (it says only that the wording changed, in `beside`), or
which library item to use. It links and checks.
