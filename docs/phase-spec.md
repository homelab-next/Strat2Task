# Phase spec: what `phase` does in this module

Date: 2026-12-08. It applies part 17 of the family contract (the phase-document contract, held in the HUB repository as
`docs/contract-17.md`, revision 5 patch 1) to this module. Schema first: the "complete input" row is the automated case; anything
less is an honest best effort that states its assumptions and gaps. The module prepares; a person or an agent acts and
decides.

## Strat2Task (`s2t phase`)

**Job.** Turn guidance into a coherent chain from strategy to task, and hand it back.

| | |
|---|---|
| Complete input | strategy, objectives, effects and tasks already in Strat2Task's own record schema (a folder of its records, or its own earlier document) |
| Also takes | the owner's guidance text with taken proposals; LEARN's document; an EVAL ledger; outcomes of its tasks |
| Draws on | its own chain rules (an effect needs a measure of effectiveness; a task needs a measure of performance and a role); catalogue snapshots of the libraries a task may call on |
| Items | `strategy`, `objective`, `effect`, `task` (a measure is a row on an effect or a task, 17.3), and the legend `word`; see `phase-document.md` |
| Same across cycles | a record keeps its own ID (`OBJ-`, `EFF-`, `T-`); a measure belongs to its effect or task |
| Recommends | nothing of its own. It links and checks. A missing level is a gap, and a model's suggestion for it is a `proposed` row. |
| Assumes | nothing silently. A task with no role is listed, not given one. |
| Gaps it states | a level with nothing in it; an effect with no MOE; a task with no MOP or no role; a measure with no target; guidance lines nobody turned into anything; an objective no task serves |
| Asks | no sibling |
| Applied in a cycle | an upstream record changed; a person took a proposal; a decision |
| Proposed only | a lesson or ledger row suggesting an objective, effect or task be changed or dropped |

**What changes from today.** Strat2Task keeps its records and commands. `phase` is new: it prints the chain as one
document. It reads its own earlier document, so a cycle that changes nothing says so.

## Decided: `concerns`

An effect and a task may each carry `concerns`: a list of what it is about, in the terms the family's other libraries use.
Each entry is a `<token>:<id>` reference to an item of another library's catalogue (for example a technique a hunt plan
covers, a hardening measure, a check, a detection rule, a file kind) or a plain subject word. It is optional. It is what
lets a later module match a goal to the library items that could serve it. An entry is checked against a catalogue snapshot
where one is handed in, by the family's snapshot rule; one that cannot be checked is kept and noted. A task or effect with no
`concerns` is listed as a gap worded `says nothing about what it concerns: a later plan cannot match it to a library item`.

## Decided: a catalogue

Strat2Task prints `catalogue --json` (`library-catalogue/1`) like the rest of the family, listing its records with a `kind`
and a `state`, so a neighbour can check a reference to one. Its token is `s2t`; `strat2task` is read as the same module.
