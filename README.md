# Strat2Task

Holds a checked chain from strategy to objective to effect to task, and writes one "tasking" per task for an executor
(CASE, PATH or any agent). It takes no action: it makes no network contact and starts nothing.

> Status: being built. See `docs/design.md`, `docs/plan.md`, `docs/decisions.md` and `docs/notes.md`.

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
