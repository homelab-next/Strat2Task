# Owner decisions (these override design.md and plan.md where they differ)

Dated 2026-12-05.

- Name `Strat2Task`, package `strat2task`, command `s2t`; its output is a "tasking". Apache-2.0, a public library; owner-specific data lives in a separate private overlay (`FAMILY_PRIVATE_DIR` or `--context`).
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

## Added 2026-12-05, later
- **People are busy.** Ideally a person writes targets and links; realistically they edit or answer a prompt. A model may *suggest* a target (this replaces "a model never sets a target number"). Confirming prompts for each one: accept, edit or skip. An unanswered suggestion stays labelled model-suggested everywhere, including in taskings; a skipped one shows "no target set". Nothing blocks.
- **Many documents per level** (strategic, operational, tactical).
- **A chain may start at any level.** Levels may be missing in reality. A missing parent is a recorded gap and the tasking says it is not traced to a strategy; a model may suggest a parent, labelled inferred until a person accepts or rewrites it. Adding a higher-level document later links existing work to it, and only what changed needs confirming again.

## Added 2026-12-05: documents at any level, and finishing above or below
The owner asked, in these words: "we should be able to point to or import documents for each layer so that the agent
can finish above or below any objectives/tasks". Taken as:
- `intake` reads `.docx` and `.pptx` with the standard library, and a `.pdf` only through `pdftotext` when the machine
  already has it (no new dependency; a named exception in the no-action guard). This replaces design 3.2's "Strat2Task
  does not parse them". The extracted text is stored beside the original's hash and is untrusted. A web link in a
  document is neither followed nor refused (most real documents hold one); every other outside reference refuses it.
- `s2t draft above ID | below ID | from-documents --level L | targets [ID]` writes one file for `s2t suggest`. It
  writes nothing into the chain and nothing counts until a person accepts it. Every drafted statement is a literal
  quote of a cited line, or marked inferred. **So a model may now infer downward too, a task included** (this replaces
  "a model may not infer a task; inference only goes up").
- An external agent (CASE or any other) may do the same job: a read-only MCP tool gives it what `draft` would give a
  model, and it hands the file to a person.
