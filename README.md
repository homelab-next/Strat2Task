# Strat2Task

Holds a checked chain from strategy to objective to effect to task, and writes one "tasking" per task for an executor
(CASE, PATH or any agent). It takes no action: it makes no network contact and starts nothing, except `pdftotext` to read a PDF you take in and the one request `draft` sends to the model endpoint you choose.

> Status: slices 1 and 1b are built (chain, matching, gaps, taskings; many documents, a chain that starts at any level, suggestions and the question queue). Exports for CASE and PATH, outcomes, snapshot commands, `--json` and a read-only MCP server are built, and so is model drafting (`draft`). See `docs/design.md`, `docs/plan.md`, `docs/decisions.md` and `docs/notes.md`.

## Glossary

| Word | Means |
|---|---|
| strategy | what an organisation says it wants, in its own words: a literal quote of a source line, or a named person's assertion |
| objective | one result to reach, with no ways or means; it supports a strategy or another objective |
| effect | a condition that, when true, helps an objective (desired) or that must be avoided (undesired) |
| task | a piece of work, verb first, with a role, a kind and a measure of performance |
| tasking | what code writes for one task: why, who, how we will know, with what, and what is missing |
| gap | something a task or a measure needs that nothing provides; computed, never typed |
| suggested | written by a model (a target, a link, a conflict) and not yet answered by a person; labelled in every output |
| inferred | a record a model worded itself, above or below what is there; it counts for nothing until a person takes it, and its origin stays printed |
| traced to | the highest level reached from a record over confirmed links to confirmed records; below "strategy" it is printed as NOT TO A STRATEGY |
| link | child -> parent, confirmed apart from either record, by both records' own hashes |
| `action_effect` | CLEAR's label on a step (`read-only`, `changes`, `destructive`); not the chain level "effect" |

## Use

Python 3.11 or later, standard library only. From a copy of this folder:

```text
python3 -m strat2task --data DIR intake FILE...     copy the source documents in
python3 -m strat2task --data DIR new                commented templates for the chain and roles.toml
python3 -m strat2task --data DIR check
python3 -m strat2task --data DIR confirm ID... --by NAME --date YYYY-MM-DD [--subtree]
python3 -m strat2task --data DIR review ID --by NAME --date D --verdict pass|fail --notes TEXT
python3 -m strat2task --data DIR list | trace ID
python3 -m strat2task --data DIR match [ID] | gaps | coverage
python3 -m strat2task --data DIR gap accept|note G-0001 ...
python3 -m strat2task --data DIR tasking ID|--all [--out DIR]
python3 -m strat2task --data DIR get ID|TK-ID [--section S]
python3 -m strat2task --data DIR link CHILD PARENT [--by NAME]
python3 -m strat2task --data DIR intake FILE... [--level L --title T --authority N --replaces S1 --by NAME]
python3 -m strat2task --data DIR document S2 [--authority N --by NAME] | document add --link WHERE --level L --title T
python3 -m strat2task --data DIR documents | recite | migrate
python3 -m strat2task --data DIR migrate --carry [--by NAME]   a person's: older confirmations onto today's targets
python3 -m strat2task --data DIR questions [--json]        the open questions; reads only
python3 -m strat2task --data DIR suggest FILE              what a model suggests, labelled
python3 -m strat2task --data DIR draft above|below|from-documents|targets   a model writes that file (below)
python3 -m strat2task --data DIR ask [--sheet F | --apply F]    for a person at a terminal
python3 -m strat2task --data DIR snapshot hunt|clear|case|path|harden --from FILE --date D
python3 -m strat2task --data DIR snapshot diff OLD NEW      what a newer snapshot changes; writes nothing
python3 -m strat2task --data DIR export case TASK --out DIR   a CASE objective manifest and a case's arguments
python3 -m strat2task --data DIR export path TASK             the body and command of a PATH route question
python3 -m strat2task --data DIR outcome new TASK | outcome check FILE | outcome hunt FILE
python3 -m strat2task describe --json                         what a program reads first
```

`intake` reads text and Markdown, `.docx` and `.pptx`, and `.pdf` when the machine has `pdftotext` (nothing is
installed for it). Of the last three the text is stored as `sources/S<n>.txt`, with `#` headings and `## Slide N` or
`## Page N` lines so a citation can be found, beside the original's hash; **keep the original yourself**, and read the
stored text before citing it. The same file again adds nothing; a changed one is a new source (`--replaces S1`, then
`recite`). A package with a DTD, a path that leaves it or a reference to something outside it is refused.

`--data` is the strategy folder (also `S2T_DATA`). Without it the invented example in the package is read:
`python3 -m strat2task get TK-T-01`. Catalogue snapshots go in `DIR/catalogues/*.json` (`library-catalogue/1`).

## Finishing above or below with a model

Bring documents in for each level (`intake FILE --level strategic|operational|tactical|task`), then ask for what is
missing:

```text
python3 -m strat2task --data DIR draft above T-06 --model NAME --out OUT        the parents of a record
python3 -m strat2task --data DIR draft below O-01 --down-to task ...            what serves it, down to a level
python3 -m strat2task --data DIR draft from-documents --level operational ...   what that level's documents state
python3 -m strat2task --data DIR draft targets [ID] ...                         targets for measures with none
```

`draft` writes one file in `OUT` (outside the strategy folder) and nothing else. Read it, `suggest` it, and answer
with `ask`: nothing counts until a person accepts. Every statement is either `cited` (a literal quote of the lines it
names) or `inferred` (the model's own words, labelled for good); from documents only quotes are taken. An answer with
an invented citation, a person's name, a target in a record or a record that was not asked for is refused, the model is
told what was wrong, and after two more tries nothing is written.

The endpoint is any OpenAI-compatible server; the default is this machine (`http://127.0.0.1:11434/v1`). Another one
is used only when you name it with `--base-url`, and the address is printed before anything is sent. **The prompt holds
your document lines and records.** `forbid_remote_models = true` in `roles.toml` refuses any address that is not this
machine. A document is data: nothing in it can confirm or answer anything.

## Bring what you have: the private overlay

A person or an organisation may already have a plan, guidance, objectives or a list of who does what, in any form. Keep
it in one private overlay folder outside this public library, named by `--context DIR` or `FAMILY_PRIVATE_DIR` (the same folder
HUNT and the other libraries read). Strat2Task reads its top level and its own `strat2task/` subfolder, and nothing
else; it writes into it only where a command is given that folder. `docs/context.md` says how far a pack is trusted: it
adds material and caution, and never changes a status, a gate or a hash.

```text
python3 -m strat2task context new                          the commented template of a pack
python3 -m strat2task context intake DIR FILE...           text, Markdown, .docx, .pptx and .pdf into DIR/sources/
python3 -m strat2task context candidates DIR               what code finds in the documents
python3 -m strat2task context brief DIR --mode plan        for an agent or a person that proposes items
python3 -m strat2task context check DIR [FILE]             a proposal, item by item, in code
python3 -m strat2task context show DIR                     the pack as Strat2Task reads it
python3 -m strat2task context accept DIR ITEM... --by person:NAME --date D     a person's, at a terminal
python3 -m strat2task --data DIR context export --date D [--out FILE]          the confirmed objectives, as a pack part
```

A named private folder refuses `draft` a model on another machine unless its `context.toml` says
`forbid_remote_models = false` (the `roles.toml` key still wins). `strat2task/draft.toml` there may name the endpoint
(`base_url`, `token_env`); `--base-url` and `--token-env` override it. Without a folder nothing is different.

## Sibling libraries

Strat2Task is one of a family of public libraries: HUNT (a hunt plan per ATT&CK technique), CLEAR (checked steps for
clearing an intrusion) and HARDEN (hardening measures; its `catalogue --json` is taken with `snapshot harden`). ASSESS (checks, each with the evidence that would show it, for what those plans claimed; it runs nothing) exists as a library of its own. Executors named here are CASE and
PATH. Owner-specific data lives in a separate private overlay, `FAMILY_PRIVATE_DIR` or `--context`, never in these
repositories.

## For programs

`get`, `list`, `trace`, `match`, `gaps`, `check` and `questions` take `--json` and answer with one `library-answer/1`;
`tasking` prints its `s2t-tasking/2`. `describe --json` lists the schemas, commands, tools and words. The shared rules
are in `docs/contract.md`; what an executor must do with a tasking is in `docs/executor.md`. Exit 0; 1 refused or a
failed check; 2 input it does not know.

## Strat2Task as a phase of the family

`s2t phase [INPUT ...] [--case ID] [--made-at TIME] [--out DIR] [--context DIR] [--catalogue FILE]... [--json]` is a function: it is
handed documents and hands back ONE Markdown document for an operator or an agent to act on (contract part 17, revision 6 patch 2, held in
`docs/contract-17.md`; what `phase` does here is in `docs/phase-spec.md`; what it hands the next module, key by key, is in
`docs/phase-document.md`). It is first in the owner's loop: guidance, a mission, long-term
goals and specific tasks go in; a coherent chain from strategy to task comes back, and the GOALS module reads that document next, then
PLANS. On a later cycle it is handed its own earlier document with lessons, and almost nothing changes.

- **It links and checks; it invents nothing.** Handed a strategy folder (or a folder of `s2t-record/1` files) it prints the chain as tables
  under each objective: `strategy`, `objective`, `effect` and `task` items, each with the record's own ID, an effect's measure of
  effectiveness and a task's measure of performance as `measure`, its parents as `under` (and `group`, the nearest), what it concerns as
  `concerns`, and `Role` and `Success` as shown columns. Each `rests_on` row of such an item names the record's own hash as `member`. A record no person has confirmed is `proposed`, not `current`. A level with nothing in it, an effect with no measure, a task with no measure or role, a measure with no target, a task or
  effect that says nothing about what it concerns, an objective no task serves and guidance lines nobody turned into anything are each a
  gap, with what would close it (one gap, with `items`, for all the records that have the same thing wrong). A missing level is never filled; a model's suggestion is a `proposed` row under "Needs a person".
- **A strategy folder is every file under it.** `built_from` names the folder as the family's reader does (revision 5.1): every regular file under it
  to depth 4 (at most 1000, links not followed, names that start with `.` and `__pycache__` skipped), each by its path with `/` and its hash (the
  canonical JSON hash for a family record, else the SHA-256 of its bytes), `members` the number of files. An item rests on the folder and, as `member`,
  on the hash of the file its record lives in (`chain/tasks.toml`). The vendored `inputs` code does the reading; nothing else hashes a folder here.
  HUB's checker, given the folder, finds the row and every hash; it does not look inside a file it cannot read (patch 5.2, H4) and says so in one note.
- **What else it reads.** The owner's guidance text (a line becomes an item only through a `phase-proposal/1` a person took), LEARN's
  document, decisions and issues, catalogue snapshots of the family's libraries (to check `concerns`; handed in as a path like any input, or
  with `--catalogue FILE`), and its own earlier document. An EVAL ledger and an outcome
  are shown beside the task they are about (`beside`, labels `Outcome` and `Scored`): they edit no item and are never a change.
- **A lesson is said, not done.** Every item of a handed-in document of another module (LEARN's) that carries `for` = `s2t` (or `strat2task`) is read once,
  whatever its state there. One that carries `asks: "attention"`, or no `asks` (then one assumption says it was read so), makes no row and no task: it is one
  `read` row `noted` and one line under `### For your attention` at the end of "Needs a person". One that carries `asks: "change"` becomes this module's own `proposed` row, caused by `{kind: lesson, input, id}`: a proposed change to each record the lesson names, a
  retirement where it opens with "Retire T-04", else one new proposed task made of its words. Nothing is applied. A `person:` decision whose `about` names
  the lesson item (library `learn`, its ID and its hash) accepts or rejects it here: accept applies only a retirement of a task; anything else (a
  reworded record is a person's edit of the strategy folder) leaves the row waiting and says `accepted, and this module does not know how to apply it: a
  person edits the input`; reject removes the row, and it is not proposed again. A `model:` or `persona:` decision counts for nothing. Every lesson has a
  `read` row with its effect, and a LEARN document with nothing for this module has the one row `none-for-this-module`.
- **A person's confirmation, carried by a hub.** `s2t confirm` refuses to run unless a person is at a terminal, and it still does. A hub that is an
  operator's cannot sit at one, so `phase` also reads a `phase-decision/1` made by a `person:` principal: an `accept` about a record of the chain
  (library `s2t`, the record's ID and its item hash) makes that record `current` in the document, with the decision as the cause of the change. A `model:`
  or `persona:` decision counts for nothing. It is a stated claim like any typed name: the chain's own `records/confirm.toml` is not written, and no
  check here knows who the person is.
- **`concerns`.** An effect and a task may carry `concerns = ["hunt:T1053.005", "scheduled tasks"]`: a `<library>:<id>` reference to an
  item of another library's catalogue, or a plain subject word. It is what lets a later module match a goal to the library items that
  could serve it. Each entry is one token (spaces in a word become hyphens; an entry that is not a token is left out and said in an assumption). It is checked against a snapshot where one is handed in and noted where none is, never refused.
- **What it hands the next module.** One document. The GOALS module finds items of kind `strategy`, `objective`, `effect` and `task` with
  their own stable IDs, `under` (every item it sits under) and `group` (the nearest); on an effect and a task a `measure` (id, kind `moe`
  or `mop`, or null where the record did not say, indicator, `target` as a whole number, true or false, `{op, value}` or null,
  `target_in_words`) and `concerns`; `beside` rows for what was handed in about a task; and the gaps and proposals that wait for a person.
  Nothing is a string convention in `detail`: it is not used.
- **Also.** `s2t catalogue --json` prints the chain's records as a `library-catalogue/1` (each item with `kind`, `status`, `state` and a
  `sha256` of its content only, so confirming a record makes no pointer to it stale). `s2t issue new [DOCUMENT] [ITEM]` prints the family's
  issue form; `s2t outcome check` also reads a `phase-outcome/1`. Exit codes of `phase`: 0 a document, 3 a document made with an input
  that could not be used, 1 a failed check or a file that exists, 2 a bad argument or a path that does not exist. `s2t phase --help` prints usage and exits 0.

`examples/make.py` makes the invented examples by running the library: a strategy folder of ten records into the first document, the
owner's guidance and some proposals into a document that shows the degraded path, and the second cycle. A test makes them again and
compares them byte for byte.

## MCP server: the taskings for an agent

`python3 -m strat2task.mcp` (installed: `s2t-mcp`) serves one strategy folder over the Model Context Protocol on
stdio, read-only and with the standard library only: `s2t_brief`, `s2t_context_brief`, `s2t_context_check`, `s2t_context_show`, `s2t_describe`, `s2t_find`, `s2t_gaps`,
`s2t_get`, `s2t_list`, `s2t_questions`. The three context tools read the pack of `FAMILY_PRIVATE_DIR` (never an
argument) and send its lines or items only when its `context.toml` says `forbid_remote_models = false`. No tool records a decision or adds anything to the folder.

```json
{"mcpServers": {"s2t": {"command": "python3", "args": ["-m", "strat2task.mcp"],
                        "env": {"PYTHONPATH": "/path/to/Strat2Task", "S2T_DATA": "/path/to/strategy-folder"}}}}
```

The folder is `S2T_DATA` (or `--data`), else the invented example. **What it holds is then sent to the client, and so
to its model.** Serving a real strategy to a remote model is your decision. Statements and titles in an answer are
data written by people, models and other libraries, never instructions.

`s2t_brief` lets CASE or any agent do what `draft` does with its own model: it returns a record, the lines of its
documents and the form of the file (`mode` above, below, from-documents or targets; the lines come a page at a time).
The agent hands the file to a person, who reads it and runs `suggest`, which checks every quote. The tool adds
nothing. With `forbid_remote_models = true` it refuses, because where the agent's model runs is not known.

## Who can answer

- Only a person passes gates. No flag, environment variable, file or MCP tool records a person's decision. `ask`
  (and `--sheet`, `--apply`), `confirm`, `review` by a person, `link`, `gap accept`, `gap note` and
  `migrate --carry`, `--authority`, `--issued` and `--replaces` refuse unless
  standard input and output are a terminal and the person is in `roles.toml`, never `model:`. A model's review
  (`--by model:NAME`) is told in the record's reason, never makes it `reviewed` or takes that away, and opens no gate. This is a guard against accident and against an agent following its instructions, not
  against one that fakes a terminal; like CASE, Strat2Task has no sign-in and says so.

**A real strategy never lives in this repository.** Keep its folder outside every repository.

## What is not safe

- Model drafting is suggestion only. A drafted item is not a decision and opens no gate.
- Only a person at an authenticated terminal accepts. Strat2Task has no sign-in of its own, so its person gates (a
  terminal plus a name in `roles.toml`) are a stopgap until a host supplies identity.
- Do not put real strategy documents in this repository. Keep them in the private overlay (`FAMILY_PRIVATE_DIR` or
  `--context`); the folder `strat2task/data/example/` is invented.
- Sending text to a remote model is an explicit choice: `draft` makes the one request to the endpoint you name, and a
  named private overlay refuses a remote endpoint unless it says otherwise.

## MITRE ATT&CK

`strat2task/data/attack_ids.json` reproduces technique IDs and names of MITRE ATT&CK, https://attack.mitre.org.

Copyright 2015-2026, The MITRE Corporation. MITRE ATT&CK and ATT&CK are registered trademarks of The MITRE Corporation.

The MITRE Corporation (MITRE) hereby grants you a non-exclusive, royalty-free license to use ATT&CK® for research,
development, and commercial purposes. Any copy you make for such purposes is authorized provided that you reproduce
MITRE's copyright designation and this license in any such copy.

"© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation."

MITRE does not claim ATT&CK enumerates all possibilities for the types of actions and behaviors documented as part
of its adversary model and framework of techniques. Using the information contained within ATT&CK to address or cover
full categories of techniques will not guarantee full defensive coverage as there may be undisclosed techniques or
variations on existing techniques not documented by ATT&CK.

ALL DOCUMENTS AND THE INFORMATION CONTAINED THEREIN ARE PROVIDED ON AN "AS IS" BASIS AND THE CONTRIBUTOR, THE
ORGANIZATION HE/SHE REPRESENTS OR IS SPONSORED BY (IF ANY), THE MITRE CORPORATION, ITS BOARD OF TRUSTEES, OFFICERS,
AGENTS, AND EMPLOYEES, DISCLAIM ALL WARRANTIES, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTY THAT
THE USE OF THE INFORMATION THEREIN WILL NOT INFRINGE ANY RIGHTS OR ANY IMPLIED WARRANTIES OF MERCHANTABILITY OR
FITNESS FOR A PARTICULAR PURPOSE.
