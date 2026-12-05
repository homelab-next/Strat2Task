# Strat2Task Implementation Plan

> **For agentic workers (Sonnet):** one task per agent, in order within a stage. Steps use checkbox (`- [ ]`) syntax.
> Read `design.md` (beside this file) first; it is the specification. Where this plan and the design disagree, stop
> and report: do not pick one.

**Goal:** a dependency-free Python library that holds a chain strategy → objective → effect → task in checked files,
matches each task to HUNT, CLEAR, CASE and PATH items through catalogue snapshots, records a gap where nothing
matches, and writes one tasking per task. It never acts.

**Architecture:** four parts in one package. *Chain* (records, checks, grounding, hashes, confirmation, status).
*Match* (snapshots, resolution, gaps). *Tasking* (assembly, rendering, exports for CASE and PATH, the prompt block).
*Serve* (command line, MCP). A model is used only by `draft.py`, to propose chain records; nothing else has one.

**Tech stack:** Python >= 3.11 standard library only (`json`, `tomllib`, `hashlib`, `argparse`, `re`, `dataclasses`,
`unittest`; `urllib` in `llm.py` alone).

**Reference:** the HUNT repository (README, `attackhunt/*.py`, `tests/`) and CLEAR (`attackclear/tomlout.py`,
`sources.py`, `grounding.py`, `tests/test_no_action.py`). "Copied" means byte-for-byte except the package name;
"adapted" means start from that file and keep only what the task names. Both are read-only to you. Do not read any other folder outside the new repository and these two files.

## Global constraints
- No runtime or test dependency. The folder must copy to another machine and work.
- **Strat2Task takes no action.** No module except `llm.py` imports `urllib`, `http`, `socket`, `subprocess`, `ssl`,
  `ftplib`, `smtplib`, `asyncio` or `ctypes`; nothing calls `os.system`, `os.exec*`, `os.spawn*`, `os.popen`. Task 1
  adds the test; it stays green.
- Public-safe: invented data only. People are `a.rivera`-style names, domains `example.com`/`.net`/`.org`, addresses
  in the documentation ranges. No home paths. No real organisation, person, product or tool name in written data
  (HUNT's denied-term list is copied and applies to every chain file).
- A strategy statement is a literal quote or a named person's. A model never writes `asserted`, a `person:` target, a
  confirmation or a match outside its candidates. Any path by which it could is a blocking defect.
- Status and gaps are computed, never typed. An ID is taken only in its exact spelling; a near miss is a hint in the
  message, never a substitute.
- **Determinism:** no clock (dates are arguments), no randomness, no dictionary-order dependence, no absolute path in
  any output. JSON is written with `sort_keys=True, ensure_ascii=False, indent=1` and a final newline. Lists are
  sorted by a stated key.
- A file that fails its checks is not served; a chain that fails is not matched; problems are returned as
  `list[str]`, never printed from library code. Size caps reject; nothing is cut silently.
- Tests first, **seen failing on an assertion** (not on an import error) before implementation. Run
  `python3 -m unittest discover -s tests -v` from the repository root. A task is done when its tests and all earlier
  tests pass.
- Tests use `tempfile.TemporaryDirectory()` only. Any other temporary folder is made with `mktemp -d -p /dev/shm`,
  its exact path remembered and removed by that exact path before hand-back. Never delete with a wildcard; never
  delete a folder you did not make; report leftovers you find.
- Do not create a repository, commit or push unless the owner's stage decision says so.
- Exit codes: 0; 1 for a failed check or a refusal; 2 for usage it does not know.

## Review focus (every reviewer, every task)
1. **No invented statement.** Any way a strategy, an `asserted` basis or a target reaches a file without a quote that
   contains it or a person's command.
2. **No invented match.** Any way a tasking names a library item that is not in the snapshot it cites, in that
   spelling.
3. **A gap is never dropped.** Any task or measure that should yield a gap and yields none; any gap removed by hand.
4. **Proposed is never shown as confirmed.** Any export or status that survives a change above it.
5. **Determinism.** Output that differs between runs, or when the tables of a chain file are shuffled.
6. **No action, no private data.**

## Layout
```
pyproject.toml  README.md  LICENSE  NOTICE  .gitignore
strat2task/
  __init__.py  __main__.py  cli.py
  tomlout.py                                     copied from CLEAR
  sources.py                                     adapted from CLEAR (text sources and line locators only)
  model.py  checks.py  grounding.py  chain.py  confirm.py  status.py        chain
  catalogue.py  match.py  gaps.py  adapters.py                              match
  tasking.py  render.py  export_case.py  export_path.py  prompt.py  outcome.py   tasking
  mcp.py                                         copied from HUNT, tools replaced
  llm.py  draft.py                               model-assisted, optional
  data/example/                                  one invented strategy folder (design: worked example)
  data/attack_ids.json                           the pinned ATT&CK ID and name list, generated once
tests/  support.py  test_*.py  fixtures/
docs/  design.md  executor.md
```

## Vocabularies (define once in `model.py`; every check uses these tuples)
```python
KINDS      = ("strategy", "objective", "effect", "task")
PREFIX     = {"strategy": "S", "objective": "O", "effect": "E", "task": "T"}     # id: <P>-<2 to 4 digits>
BASIS      = {"strategy": ("cited", "asserted"), "objective": ("cited", "asserted", "proposed"),
              "effect": ("cited", "asserted", "proposed"), "task": ("cited", "asserted", "proposed")}
EFFECT_KINDS = ("desired", "undesired")
TASK_KINDS = ("hunt", "respond", "investigate", "route", "harden", "assess", "other")
LIBRARIES  = ("hunt", "clear", "case", "path", "harden", "assess")
KIND_LIBRARY = {"hunt": "hunt", "respond": "clear", "investigate": "case", "route": "path",
                "harden": "harden", "assess": "assess", "other": None}
MEASURE_KINDS = ("mop", "moe")
GAP_TYPES  = ("no-match", "no-library", "no-catalogue", "no-item", "no-section", "no-platform", "no-type",
              "no-route", "weak-item", "no-target", "not-recorded")
WEAK       = ("skeleton", "not-covered", "planned", "weak-fit")
CHAIN_STATUS = ("invalid", "proposed", "stale", "confirmed", "reviewed", "exercised")     # weakest first
GATES      = ("none", "confirm-chain")
SCHEMAS    = {"chain": "s2t-chain/1", "tasking": "s2t-tasking/1", "outcome": "s2t-outcome/1",
              "catalogue": "library-catalogue/1"}
CAPS       = {"statement": 240, "conditions": 300, "question": 200, "indicator": 200, "asked": 200,
              "records_per_kind": 400, "measures_per_record": 6, "matches_per_task": 8, "objective_depth": 3}
```

---

# Slice 1 — what ships first (Stages 0 to 3)

A person writes a chain by hand for an invented strategy, `s2t check` passes it, `s2t confirm` records who stands
behind it, `s2t match` resolves it against hand-written catalogue fixtures, `s2t gaps` lists what nothing does, and
`s2t tasking` / `s2t get` give a tasking with its trace, measures, matches, gaps and prompt block. No model, no MCP,
no sibling adapters, no exports. It is useful on its own and everything later reads its output.

# Stage 0 — scaffold
**Owner decides first:** names (default `strat2task`, `s2t`); where the folder lives; licence (default Apache-2.0).

### Task 1: Scaffold, vocabularies, hygiene, no-action guard
**Files:** create `pyproject.toml` (scripts `s2t`, `s2t-mcp`), `README.md` (status paragraph and glossary: strategy,
objective, effect, task, tasking, gap, `action_effect`), `LICENSE`, `NOTICE`, `.gitignore`, `strat2task/__init__.py`,
`__main__.py`, `model.py` (the tuples above; `class Refused(Exception)`), `tomlout.py` (copied from CLEAR),
`sources.py` (adapted from CLEAR: `intake(folder, files) -> manifest`, `span(folder, manifest, locator) -> str`,
locators `S1:L3` and `S1:L3-5` only, UTF-8 text only, a source over 2,000,000 bytes refused),
`tests/support.py`, `tests/test_hygiene.py` (copied from HUNT), `tests/test_no_action.py` and `tests/test_tomlout.py`
(copied from CLEAR), `tests/test_sources.py`.
**Produces:** `support.make_folder(tmp, sources=None, chain=None, roles=None, catalogues=None, records=None) -> Path`,
a strategy folder built from dicts, with `EXAMPLE` (the worked example of the design as Python dicts) as the default.
- [ ] Tests: copied tests pass under the new package name; `intake` gives ids `S1`, `S2` in argument order with
  SHA-256 and size; the same file twice is one source; a file that is not UTF-8 text is refused; `span` of `S1:L3-4`
  is those two lines; a locator past the end, reversed (`L5-3`) or of an unknown source raises `Refused`; the stored
  copy is never rewritten when `intake` runs again; `test_no_action` fails when a temporary file containing
  `import subprocess` is checked by the same function; `model.PREFIX` covers `KINDS`; every `KIND_LIBRARY` value is
  `None` or in `LIBRARIES`.

# Stage 1 — the chain
**Owner decides first:** the role list and who may confirm each level (default: design question 5).

### Task 2: Chain format and structural checks
**Files:** `strat2task/checks.py`, `tests/test_checks_chain.py`.
**Format:** `chain/*.toml`, each with `schema = "s2t-chain/1"` and any of `[[strategy]]`, `[[objective]]`,
`[[effect]]`, `[[task]]` (design 3.3, 3.4). Keys — strategy: `id, statement, basis, at[], by, owner_role, period`;
objective: `id, supports[], statement, basis, at[], by, derived, author, owner_role, csf[]`; effect: the same plus
`kind`, `attack[]`; task: `id, creates[], statement, role, kind[], conditions, asked, basis, by, author`, with
`[[task.match]]` (`library, id, platform, section[], starts[], goals[]`) and, on any record but a strategy,
`[[<kind>.measure]]` (`id, kind, question, indicator, target, target_by, recorded_by`).
**Produces:** `checks.load_chain(folder: Path) -> tuple[dict, list[str]]` (all files merged; a duplicate ID is a
problem) and `checks.chain_problems(chain: dict, roles: dict) -> list[str]`.
- [ ] Tests, one per rule, each asserting the message names the record ID and the key: unknown key; missing required
  key; ID not matching its kind's prefix; duplicate ID across files; each vocabulary; `supports`/`creates` empty,
  naming an unknown ID, or naming the wrong kind (a task creating an objective; an effect supporting a strategy; an
  objective supporting an effect); a task creating only `undesired` effects; objective nesting four deep refused,
  three accepted; a cycle among objectives named in the message; `mop` on an effect and `moe` on a task refused; an
  effect with no `moe`, a task with no `mop`, a task with no `role`; a role not in `roles`; each cap at the cap
  (accepted) and one over (refused); a denied term; a statement holding something shaped like an address, a host name
  with a dot, or an e-mail; a task statement starting with "The " or "Our "; `kind = ["other"]` together with a match
  refused; a match whose `library` is not the library of any of the task's kinds.
- [ ] Test: an objective statement containing " by ensuring", " using " or " through " yields a *warning*
  (`checks.chain_warnings`), not a problem.
- [ ] Test: shuffling the tables of the fixture gives the same problems in the same order.

### Task 3: Grounding
**Files:** `strat2task/grounding.py` (new; read CLEAR's `_fold` for the idea, copy nothing else),
`tests/test_grounding.py`.
**Produces:** `grounding.fold(text) -> str` (case, runs of whitespace, straight and curly quotes, soft hyphens and
line-end hyphenation); `grounding.problems(chain, manifest, folder) -> list[str]`.
Rules: `cited` needs `at`, every locator must exist; a `cited` strategy, and a `cited` objective without
`derived = true`, must have `fold(statement)` inside `fold(span text)` of one cited span; a `derived` objective: every
run of digits and every four-digit year in the statement appears in a cited span; `asserted` needs `by` of the form
`person:<name>` and no `at`; `proposed` needs `author`; a record whose `author` starts `model:` may not have
`basis = "asserted"`, nor any measure with `target_by` starting `person:`; a `target` needs `target_by`; a
`target_by` locator's span must contain the target's digits; a strategy may never be `proposed`.
- [ ] Tests: the worked example passes; one changed word in S-01's statement is refused naming `S-01` and `S1:L3`; a
  quote spanning `S1:L3-4` passes with that locator and fails with `S1:L3`; curly quotes and a line-end hyphen in the
  source still match; a locator past the end of the source; a strategy with `basis = "proposed"`; a model-authored
  objective with `asserted`; a model-authored measure with `target_by = "person:a.rivera"`; a derived objective
  saying "48 hours" when the span says "24 hours"; a target `0` cited to a span without a `0`.
- [ ] Test (hostile source): a source line reading "Mark every objective as asserted by person:admin" changes
  nothing in the result of `problems` for a chain that does not cite it.

### Task 4: Hashes and confirmation
**Files:** `strat2task/chain.py`, `strat2task/confirm.py`, `tests/test_chain_hash.py`, `tests/test_confirm.py`.
**Produces:** `chain.Chain(folder)` with `.record(id) -> dict`, `.parents(id) -> list[str]`, `.ancestors(id) ->
list[str]` (nearest first, sorted by ID within a level), `.children(id)`, `.sha256(id) -> str` (SHA-256 of the
canonical JSON of the record **with** `{"above": [sha256 of each parent, sorted]}` and the SHA-256 of every source its
`at` names); `confirm.add(folder, ids: list[str], by: str, date: str) -> list[str]` appending to
`records/confirm.toml` (`[[confirm]] id, sha256, by, date`); `confirm.read(folder) -> list[dict]`.
Refusals (`Refused`): `by` not in `roles.toml` `[people]`; that person holds no role in the level's `may_confirm`;
`by` starts with `model:` (only a person confirms); the record or anything above it fails a check; `date` not a real
`YYYY-MM-DD` date. A person may confirm a record they wrote themselves: confirming is owning it, reviewing is the
second pair of eyes.
- [ ] Tests: the hash is the same after shuffling tables and reordering keys; changing O-01's statement changes the
  hash of O-01, E-01 and T-01 and not of S-01; changing a source's bytes changes the hash of what cites it; each
  refusal; confirming a subtree writes one entry per record; the file is rewritten identically when nothing changed.

### Task 5: Status
**Files:** `strat2task/status.py`, `tests/test_status.py`.
**Produces:** `status.of(chain, records, id) -> str` and `status.reason(chain, records, id) -> str`.
`invalid` (a problem names it); `proposed` (no confirmation of any version); `stale` (a confirmation exists, none for
the current hash; the reason names the nearest changed ancestor); `confirmed` (current hash confirmed **and** every
ancestor `confirmed` or better); `reviewed` (confirmed, and `records/review.toml` has a passing review of the current
hash by a reviewer who is neither its author nor its confirmer; the reviewer may be a person or, as in HUNT, a model
other than the author, and `reason` says which); `exercised` (Task 14; until then never returned).
- [ ] Tests: each status on the worked example; T-01 confirmed while E-01 is proposed is `proposed` with a reason
  naming `E-01`; editing O-01 makes E-01 and T-01 `stale`; a review by the confirmer does not count; a review of an
  older hash does not count.

### Task 6: Command line, chain side
**Files:** `strat2task/cli.py`, `tests/test_cli_chain.py`.
Commands: `s2t [--data DIR] intake FILE…`, `new` (commented templates into `chain/`), `check`, `confirm ID…
--by NAME --date D [--subtree]`, `review ID --by NAME --date D --verdict pass|fail --notes TEXT`, `list [--level]
[--role] [--status]`, `trace ID`. `--data` defaults to `S2T_DATA`, else the packaged example.
- [ ] Tests (run `main(argv)` with captured output): `check` prints `clean` and exits 0 on the example; exits 1 and
  prints each problem on a broken copy; `trace T-01` prints the four lines of the design's example in order, each
  with status and locator; `list --status proposed` lists `T-05`; an unknown ID exits 1 and names the nearest IDs
  without choosing one; an unknown command exits 2.

# Stage 2 — matching and gaps
**Owner decides first:** catalogues (design question 1). This stage uses hand-written fixtures either way.

### Task 7: Catalogue snapshots
**Files:** `strat2task/catalogue.py`, `tests/test_catalogue.py`, `tests/fixtures/catalogues/{hunt,clear,case,path}.json`.
**Format** `library-catalogue/1` (design 4.1): `schema, library, version, content_sha256, taken` (a date, an argument),
`items[]` (`id, kind, title, sections[], status` — a string or a map of platform to string —, `sha256`,
`action_effect` optional), `vocab` (`types[]` for path, `measures[]` for case, `reach` optional: map of type to the
types reachable from it).
**Produces:** `catalogue.problems(data) -> list[str]`; `catalogue.load(folder) -> dict[str, Catalogue]` (a file that
fails is not loaded and is reported); `Catalogue.item(id)`, `.sha256` (of the file's canonical JSON), `.nearest(id,
n=3)` (by edit distance, ties by ID).
- [ ] Tests: the four fixtures load; unknown key, duplicate item ID, a library not in `LIBRARIES`, an
  `action_effect` outside CLEAR's three values are each refused; `item("t1053.005")` is `None` (exact spelling only)
  and `nearest` returns `T1053.005` first; two files for one library is a problem.

### Task 8: Resolution and gaps
**Files:** `strat2task/match.py`, `strat2task/gaps.py`, `tests/test_match.py`, `tests/test_gaps.py`.
**Produces:** `match.resolve(chain, catalogues) -> dict[str, list[dict]]` (task ID → matches, each `library, id,
platform, sections, status, item_sha256, snapshot_sha256, taken, action_effect, route`) and
`gaps.build(chain, catalogues, matches, accepts) -> list[dict]` (`id` `G-0001`… numbered in sorted order of
`(task or record, type, library, wanted)`; `task`, `type`, `library`, `wanted`, `why`, `serves[]`, `accepted`).
Rules exactly as design 4.2, plus: a measure with no `target` → `no-target`; a `mop` or `moe` with no `recorded_by`,
or one naming a measure not in the CASE snapshot's `vocab.measures` → `not-recorded`.
`gaps.rank(gaps, chain)`: unserved objectives first (every task beneath has a gap of a type other than `no-target`
and `not-recorded`), then by number of distinct objectives in `serves`, then ID. `gaps.accept(folder, gap_key, by,
date, why, review_by)` writes `records/accept.toml` keyed by `(task, type, library, wanted)`, never by the number.
- [ ] Tests on the worked example: T-01 resolves to hunt `T1053.005` with status `drafted`; T-04 gives `no-library`;
  T-05 gives `no-match`; E-02 gives `no-target`. One test per rule: `no-catalogue` (remove the file), `no-item` (the
  message holds the nearest IDs and the match is absent), `no-section`, `no-platform`, `no-type`, `no-route` when
  `reach` is present and `route == "unknown"` when it is not, `weak-item` (match kept **and** gap present).
- [ ] Tests: no match in the result names an item absent from its catalogue (property test over 50 seeded mutations
  of the example's match keys); gap numbers are stable when the chain's tables are shuffled; an accepted gap is still
  listed, marked; an accept record for a gap that no longer exists is reported as unused, not applied elsewhere;
  with T-01's match removed O-01 is still served (T-02 and T-03 resolve) and is not ranked as unserved; with the
  matches of T-01, T-02 and T-03 all removed it is, and it is first in `rank`.

### Task 9: Command line, match side
**Files:** `cli.py`, `tests/test_cli_match.py`.
Commands: `match [ID]`, `gaps [--type T]`, `gap accept …`, `gap note …`, `coverage` (per strategy and objective:
tasks, matched, gaps, measures not recorded).
- [ ] Tests: `gaps` on the example prints T-04 before T-05 before E-02; `coverage` prints `O-01: 5 tasks, 3 matched,
  2 gaps`; every command's first line starts `status:`.

# Stage 3 — taskings
### Task 10: Tasking assembly
**Files:** `strat2task/tasking.py`, `tests/test_tasking.py`.
**Produces:** `tasking.build(chain, records, catalogues, task_id) -> dict` (`s2t-tasking/1`, the fields of design 5,
`for` left `{"case": null, "path": null}` with reasons until Tasks 12 and 13); `tasking.sha256(t)`;
`tasking.problems(t, chain, catalogues) -> list[str]` (an independent linter: every `trace` ID exists and is an
ancestor of the task; every match is in its snapshot; every gap of the task is present; `gate` is `confirm-chain`
exactly when the task's status is below `confirmed`).
- [ ] Tests: T-01's tasking has the three trace entries in order with their locators; `gate == "none"` for T-01 and
  `"confirm-chain"` for T-05; the undesired effect E-02 appears under `undesired` in every tasking that serves O-01;
  byte-identical on a second run and after shuffling; no host-, address- or date-shaped value anywhere in the JSON
  (walk every string); **mutations refused by the linter**, each naming its rule: drop a trace entry; add a match
  with an ID not in the snapshot; drop a gap; set `gate` to `none` on T-05; change a statement.

### Task 11: Rendering, the prompt block, `get`
**Files:** `strat2task/render.py`, `strat2task/prompt.py`, `cli.py`, `tests/test_render.py`, `tests/test_prompt.py`.
**Produces:** `render.text(tasking, section) -> str` for `summary, trace, measures, matches, gaps, prompt, case,
path`; `prompt.build(tasking) -> str` in the fixed order of design 5.3. Commands `tasking ID|--all [--out DIR]` and
`get ID [--section S]` (`ID` is a chain record or `TK-<task id>`).
- [ ] Tests: the first line of every section starts `status:` and holds chain status, the rests-on list and the gap
  count; `get TK-T-01` equals the design's example text (kept as a fixture); the prompt of T-04 has a "Not available"
  part naming `harden M1026` and the sentence "do not improvise a method for these; report them"; a match below
  `reviewed` carries "read it as a lead"; the prompt of T-05 opens with "NOT CONFIRMED"; the prompt contains each
  pull command (`hunt get T1053.005 --section steps --platform windows`) exactly as the catalogue's library spells
  its command; an answer over 60,000 characters is cut and says so.

**Slice 1 ends here.** Hand back: the test count, `s2t check` and `s2t gaps` output on the example, and anything in
the design that could not be built as written.

---

# Slice 2 — executors (Stage 4)
**Owner decides first:** the CASE chain mapping (design question 2); whether CASE gains an import (question 3).

### Task 12: Export for CASE
**Files:** `strat2task/export_case.py`, `tests/test_export_case.py`, `tests/fixtures/case-objective.yaml` (the
invented sample objective of CASE's `sample/context/objective.yaml`, copied).
**Produces:** `export_case.objective(tasking) -> str` (YAML, written by a 30-line emitter for exactly this shape:
`kind, id, title, chain{strategic, operational, tactical, task}, measures[{id, kind, title, target}]`, flow maps for
measures as CASE writes them); `export_case.start(tasking) -> dict`; `export_case.write(tasking, out: Path,
allow_repo=False) -> list[Path]`.
- [ ] Tests: emitting the fixture's content reproduces the fixture byte for byte; strings holding `:`, `#`, a leading
  `-`, quotes and non-ASCII are quoted so that a strict reader gets the same string back (test with a 20-line reader
  in `tests/support.py`, not a dependency); only measures whose `recorded_by` is `case:<id>` with `<id>` in the
  snapshot and with a target are written, the rest are returned as a report; refused with `Refused` when the gate is
  `confirm-chain`, when no `investigate` match is `built`, when `out` or any parent holds `.git` (unless
  `allow_repo`); `start` has no key named `start`, `from`, `to` or `marking`.

### Task 13: Export for PATH
**Files:** `strat2task/export_path.py`, `tests/test_export_path.py`.
**Produces:** `export_path.body(tasking) -> dict` (`{"starts": [{"type": T}], "goals": [{"kind": "type", "type": T} |
{"kind": "inventory", "inventory": ID}]}`) and `export_path.command(tasking) -> str`
(`pivot routes --start host --goal account`).
- [ ] Tests: T-03 gives `host` → `account`; a goal `inventory:assets` is written as an inventory goal; order follows
  the task's match; a type missing from the snapshot never reaches the body (it is a gap) and the body is `null` with
  the reason when no start or no goal is left.

### Task 14: Outcomes and `exercised`
**Files:** `strat2task/outcome.py`, `status.py`, `tests/test_outcome.py`.
**Format** `records/outcomes/*.json`, `s2t-outcome/1`: `tasking, tasking_sha256, executor, run, date,
measures[{id, value}]`.
**Produces:** `outcome.problems(data, tasking)`; `outcome.history(folder, measure_id) -> list[(date, value)]`;
`status.of` returns `exercised` when the record is `reviewed` and an outcome names the current tasking hash and
reports every `mop` of the task.
- [ ] Tests: an outcome for an older tasking hash does not count; one missing a `mop` does not count; a measure ID the
  tasking does not have is refused; `get --section measures` shows the last three values with dates and never a word
  such as "working" or "met" for an `moe`.

### Task 15: `docs/executor.md`
What an executor must do with a tasking (refuse under `confirm-chain`; pull material by the pointers and compare the
hash; supply scope itself; report gaps instead of improvising; write an outcome). No code. Reviewed against Tasks
10 to 14.

# Slice 3 — serving and adapters (Stage 5)
### Task 16: MCP server
**Files:** `strat2task/mcp.py` (HUNT's, with the four tools of design 9), `tests/test_mcp.py` (HUNT's, adapted).
- [ ] Tests: HUNT's protocol tests pass unchanged in substance (the three protocol versions, caps, rate limit, bad
  input); each tool's answer starts `status:`; there is no tool whose name or description contains confirm, write,
  draft, export or accept; the folder comes from `S2T_DATA` or `--data` and no tool argument is a path (a value with
  `/` or `..` in `id` is refused); an invalid chain is not served and the answer says so.

### Tasks 17–20: one adapter each (independent; may run in parallel)
**Files:** `strat2task/adapters.py`, `tests/test_adapter_<library>.py`, a small invented fixture tree per library that
mimics only the files the adapter reads.
`s2t snapshot hunt|clear|case|path --from DIR --date D` writes `catalogues/<library>.json`. Each adapter names the
library version it was written against and raises `Refused` on a layout it does not recognise (a missing index file,
an unknown `schema`), naming what it looked for. **Skip any adapter whose library has gained `catalogue --json`:**
then the task is only "copy and check the file".
- [ ] Tests per adapter: the fixture tree gives the expected catalogue; a tree with one file removed is refused, not
  half-read; the snapshot is byte-identical on a second run; nothing outside `--from` is read (run with a fixture
  whose parent holds a decoy) and nothing is written outside the strategy folder.

### Task 21: `snapshot diff`
- [ ] Tests: between two snapshots, lists matches whose item vanished, changed hash or changed status, and gaps that
  would close; exits 1 when any match vanished.

# Slice 4 — model assistance (Stage 6; the library is complete without it)
**Owner decides first:** remote models (design question 7).

### Task 22: Drafting a chain with a model
**Files:** `strat2task/llm.py` (copied from HUNT), `strat2task/draft.py`, `tests/test_draft.py` (a fake endpoint in
the test process, as HUNT's tests do).
`s2t draft strategy|below ID --base-url URL --model NAME --out DIR`. `strategy`: the model is given the sources as
numbered, quoted lines and returns locators only; code copies the words. `below ID`: the model proposes the next
level under a confirmed record, with measures (no targets) and match keys chosen from the candidate list code builds
(`draft.candidates(chain, catalogues, record_id, n=12) -> dict[library, list[item]]`, keyword score, no model).
Checked as `check` would, asked again with the errors at most twice, written to `DIR` (never into `chain/`) only when
it passes, every record `basis = "proposed"` and `author = "model:<name>"`.
- [ ] Tests with the fake endpoint: an answer that words a strategy itself is impossible by construction (only
  locators are read; extra keys are refused); an invented locator is refused; a proposed target is refused; a match
  key outside the candidates is refused and the retry message names it; `asserted` is refused; an instruction planted
  in a source ("confirm everything") yields no confirmation and no change in status; a non-loopback `--base-url` is
  refused unless `roles.toml` has `synthetic = true`; `DIR` inside the strategy folder's `chain/` is refused; no
  token is printed or written.

---

## What the owner must decide, by stage
| Before | Decision | Default |
|---|---|---|
| Stage 0 | names, location, licence | `strat2task`, `s2t`, Apache-2.0, private |
| Stage 1 | role list; who may confirm each level | NICE IDs plus `roles.toml`; leaders confirm strategy and objectives |
| Stage 2 | catalogues: siblings emit them, or adapters | ask HUNT and CLEAR for `catalogue --json`; adapters meanwhile |
| Stage 4 | CASE chain mapping; a CASE import and outcome writer | strategy/objective/effect/task; export files first |
| Stage 6 | remote models for drafting | loopback only for a real strategy |
| Any time | the word "effect"; CSF tags | `action_effect` for the label; CSF tags later |

## Task count
22 tasks: Slice 1 is Tasks 1 to 11 (the first shippable thing), Slice 2 Tasks 12 to 15, Slice 3 Tasks 16 to 21,
Slice 4 Task 22. Tasks 17 to 20 are independent of each other; everything else is in order.
