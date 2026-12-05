# Owner decisions (these override design.md and plan.md where they differ)

Dated 2026-12-05.

- Name `Strat2Task`, package `strat2task`, command `s2t`; its output is a "tasking". Apache-2.0, private repository.
- HUNT and CLEAR publish `catalogue --json`; adapters bridge libraries that do not yet.
- Levels map to CASE as: strategic = strategy, operational = objective, tactical = effect, task = task.
- Roles are NICE work-role IDs plus `roles.toml`. Leaders confirm strategy and objectives; at home one person may hold every role.
- **Remote models are allowed for strategy documents** (this replaces design question 7 and every "loopback only" rule here).
  The default endpoint stays local; using a remote one is an explicit choice, and `draft` says which endpoint it sends to.
  A work deployment may forbid remote endpoints by setting; keep that setting.
- CASE reading taskings and writing outcomes directly comes later; export files and a hand-written outcome first.
- No renaming of CLEAR's or CASE's "effect"; Strat2Task calls CLEAR's label `action_effect`.
- CSF outcome IDs as tags later.
- Strat2Task takes no actions.
