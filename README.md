# Strat2Task

Holds a checked chain from strategy to objective to effect to task, and writes one "tasking" per task for an executor
(CASE, PATH or any agent). It takes no action: it makes no network contact and starts nothing.

> Status: the first slice is built (chain, matching, gaps, taskings). No exports, MCP server or model drafting yet. See `docs/design.md`, `docs/plan.md`, `docs/decisions.md` and `docs/notes.md`.

## Glossary

| Word | Means |
|---|---|
| strategy | what an organisation says it wants, in its own words: a literal quote of a source line, or a named person's assertion |
| objective | one result to reach, with no ways or means; it supports a strategy or another objective |
| effect | a condition that, when true, helps an objective (desired) or that must be avoided (undesired) |
| task | a piece of work, verb first, with a role, a kind and a measure of performance |
| tasking | what code writes for one task: why, who, how we will know, with what, and what is missing |
| gap | something a task or a measure needs that nothing provides; computed, never typed |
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
```

`--data` is the strategy folder (also `S2T_DATA`). Without it the invented example in the package is read:
`python3 -m strat2task get TK-T-01`. Catalogue snapshots go in `DIR/catalogues/*.json` (`library-catalogue/1`).

**A real strategy never lives in this repository.** Keep its folder outside every repository.
