# Strat2Task

Strat2Task holds a checked chain from strategy to objective to effect to task, and writes one "tasking" per task for an executor (CASE, PATH or any agent). Python 3.11 or later, standard library only. Licence: Apache-2.0 (see `LICENSE` and `NOTICE`).

## Status

Version 0.2.2. Built: the chain with matching, gaps and taskings; many documents; a chain that starts at any level; suggestions and the question queue; exports for CASE and PATH; outcomes; snapshot commands; `--json`; a read-only MCP server; model drafting (`draft`); and the `phase` verb that HUB's loop runner calls (contract part 17, revision 6, patch 2). It is first in the loop: its document is what GOALS reads next, then PLANS. Not built: any sign-in. Only a person at a terminal passes a gate, and that is a guard against accident, not against a program that fakes a terminal.

## Try it

From a copy of this folder. Without `--data` the invented example in the package is read.

```text
python3 -m strat2task check                          prints "clean", exit 0
python3 -m strat2task list                           the example's records, one line each
python3 -m strat2task gaps                           the gaps found in the example chain, exit 0
python3 -m strat2task get TK-T-01                    one task and what it rests on
python3 -m strat2task tasking T-01                   the tasking written for one task
python3 -m strat2task phase --made-at 2026-12-10T09:00:00Z strat2task/data/example
                                                     one Markdown document, exit 0
```

To start your own, `python3 -m strat2task --data DIR new` writes commented templates; `check` on them prints "clean". `intake FILE...` copies your source documents in.

## Commands

| Command | What it does |
|---|---|
| `intake`, `document`, `documents`, `recite`, `migrate` | bring source documents in and keep their citations true |
| `new`, `check`, `list`, `trace`, `get` | make, validate and read the chain |
| `confirm`, `review`, `link`, `gap accept`, `gap note`, `ask` | a person's decisions, at a terminal |
| `match`, `gaps`, `coverage`, `questions` | match tasks to library items; what is missing; what is open |
| `tasking`, `export case`, `export path` | the tasking for an executor |
| `suggest`, `draft` | what a model suggests; labelled, never a decision |
| `snapshot`, `outcome`, `catalogue`, `issue new` | other libraries' catalogues, outcomes, the chain as a catalogue, the issue form |
| `context ...` | the private overlay (a pack of your own material) |
| `phase` | the loop verb: documents in, one Markdown document out |
| `describe --json`, `python3 -m strat2task.mcp` | what a program reads first; a read-only MCP server |

Every flag and the exit codes are in `docs/usage.md`.

## What it does not do

It takes no action on any system and makes no network contact. It starts only `pdftotext` (to read a PDF you take in) and sends the one request `draft` makes to the model endpoint you choose, by default this machine. It does not confirm anything for you: nothing a model writes counts until a person accepts it.

## What is not safe

- Model drafting is suggestion only. A drafted item is not a decision and opens no gate.
- Only a person at an authenticated terminal accepts. Strat2Task has no sign-in of its own, so its person gates (a terminal plus a name in `roles.toml`) are a stopgap until a host supplies identity.
- Do not put real strategy documents in this repository. Keep them in the private overlay (`FAMILY_PRIVATE_DIR` or `--context`); the folder `strat2task/data/example/` is invented.
- Sending text to a remote model is an explicit choice: `draft` makes the one request to the endpoint you name, and a named private overlay refuses a remote endpoint unless it says otherwise.

## Where it sits in the family

It is the first phase of the loop that HUB runs, ahead of GOALS and PLANS, and one of a family of libraries that includes HUNT, CLEAR, HARDEN and ASSESS; owner-specific data lives in a private overlay (`FAMILY_PRIVATE_DIR`), never in these repositories. See [HUB's family page](https://github.com/homelab-next/HUB/blob/main/docs/family.md).

## Read more

- `docs/usage.md`: every command, drafting with a model, the private overlay, `phase`, the MCP server, who can answer
- `docs/contract.md`, `docs/contract-17.md`, `docs/phase-document.md`, `docs/phase-spec.md`: the contracts and what `phase` hands on
- `docs/executor.md`: what an executor must do with a tasking
- `docs/design.md`, `docs/plan.md`, `docs/decisions.md`, `docs/notes.md`, `docs/context.md`, `docs/revision-6.md`: design, plan, decisions, notes
- `docs/attack-licence.md`: the MITRE ATT&CK licence text

Tests: `python3 -m unittest discover -s tests`

Before a push: `tools/check` (leak scan, copies, the suite); `tools/install-prepush-hook.sh` runs it on every push.

## MITRE ATT&CK

`strat2task/data/attack_ids.json` reproduces technique IDs and names of MITRE ATT&CK, https://attack.mitre.org. "© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation." The full licence text is in `docs/attack-licence.md`.
