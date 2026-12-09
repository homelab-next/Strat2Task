"""`s2t phase`: the chain from strategy to task as ONE document (contract 17, docs/phase-spec.md).

It links and checks and invents nothing. A level that nothing fills is a gap, never filled. What it reads: a strategy folder (or a
folder of s2t-record/1 files), its own earlier document, the owner's guidance text (a line becomes an item only through a
`phase-proposal/1` a person took), LEARN's document, decisions, issues and catalogue snapshots. An outcome or an EVAL ledger is
read and set aside: it edits no item. The module takes no action, reads no clock and gives the same bytes for the same inputs.
"""

import re

from . import __version__, catalogue, outcome, phase_input
from .checks import CONCERN_REF
from .model import KINDS, PREFIX
from .spine import inputs, phasedoc, records, registry
from .spine.text import TOKEN as TOKEN_RE, one_line, safe_id

TOKEN = "s2t"
RECORD = phase_input.RECORD
HANDLED = (records.PROPOSAL, records.DECISION, records.OUTCOME, records.ISSUE)
LESSON_DETAIL = "lesson "          # the `detail` of an item made from a lesson: which lesson, and the lesson item's own hash
LEGEND_ID = "WORD-read"
LEGEND_TEXT = ("An arrow marks what sits under the item above it: objectives under the strategy, effects under an objective, tasks "
               "under an effect. A record that says proposed has not been confirmed by a person: it waits under Needs a person and is "
               "not relied on. Concerns names what a record is about.")
UP = {"task": ("effect", "objective"), "effect": ("objective",), "objective": ("objective", "strategy"), "strategy": ()}
KIND_WORD = {"strategy": "strategies", "objective": "objectives", "effect": "effects", "task": "tasks"}
MENTION = re.compile(r"(?<![A-Za-z0-9])([SOET]-[0-9]{2,})(?![A-Za-z0-9])")
RETIRE = re.compile(r"retire\s+([A-Z]-[0-9]{2,}(?:\s*(?:,|and)\s*[A-Z]-[0-9]{2,})*)(?![A-Za-z0-9-])", re.IGNORECASE)
TARGET_OP = {"at least": "at-least", ">=": "at-least", "at most": "at-most", "<=": "at-most", "equals": "equals", "equal": "equals",
             "=": "equals"}


def target_of(text):
    """(target, target_in_words) of what a measure's target says: a whole number, true or false, `at least N`, else only words."""
    said = one_line(str(text))[0]
    if not said:
        return None, None
    if re.fullmatch(r"[0-9]{1,15}", said):
        return int(said), None
    if said.lower() in ("true", "false"):
        return said.lower() == "true", None
    found = re.fullmatch(r"(at least|at most|equals?|>=|<=|=)\s*([0-9]{1,15})", said, re.IGNORECASE)
    if found:
        return {"op": TARGET_OP[found[1].lower()], "value": int(found[2])}, None
    return None, said


# a subject word of Strat2Task may hold spaces; the family's `concerns` entry is one token, so the spaces become hyphens
def _words(target, said):
    if isinstance(target, dict):
        return f"{target['op'].replace('-', ' ')} {target['value']}"
    return said if target is None else str(target).lower() if isinstance(target, bool) else str(target)


class Phase:
    def __init__(self, paths, case, made_at, registry_=None):
        self.registry = registry_ or registry.default()
        self.loaded = phase_input.read_all(paths, self.registry)
        self.case, self.made_at = case, made_at
        self.unused, self.gaps, self.assumptions, self.read = list(self.loaded.unused()), [], [], []
        self.items, self.cause, self.proposed, self.rejected = {}, {}, {}, set()
        self.beside = {}
        self.fresh, self.members, self.old_items, self.ups, self.content = {}, {}, {}, {}, {}
        self.dropped = set()
        self.together, self.lesson_for, self.lesson_state = {}, {}, {}
        self.under, self.also, self.applied = {}, None, []

    # ------------------------------------------------------------ small things
    def note(self, inp, why, fault=False):
        self.unused.append({"name": inp.name, "why": why, "fault": fault})

    def gap(self, ident, text, closes, for_="person", items=None):
        self.gaps.append({"id": ident[:100], "text": text, "closes": closes, "for": for_, **({"items": items} if items else {})})

    def said(self, ident, text, closes, item, for_="person"):
        """A gap that says the same thing of several items is one gap that lists them (E5): collected here, made once the chain is read."""
        self.together.setdefault((ident, text, closes, for_), set()).add(item)

    def because(self, rid, cause):
        """A cause of a change of item `rid`: the first is the row's `cause`, a further one goes in its `also` (C3)."""
        held = self.cause.setdefault(rid, [])
        if cause not in held:
            held.append(cause)

    def module_of(self, word):
        found = self.registry.find(word)
        return found["token"] if found else None

    # ------------------------------------------------------------ the earlier document
    def earlier(self):
        docs = self.loaded.documents_of(TOKEN)
        self.old_input, self.old = docs[0] if docs else (None, None)
        for inp, _ in docs[1:]:
            self.unused.append({"name": inp.name, "why": "an earlier document of this module", "fault": False, "role": "earlier"})
        if self.old:
            self.items = {i["id"]: dict(i) for i in self.old["items"]}
            self.old_items = {i["id"]: i for i in self.old["items"]}
            self.proposed = {r["id"]: dict(r) for r in self.old["proposed"]}

    # ------------------------------------------------------------ the records of a strategy folder
    def group_of(self, rec, ids):
        parents = rec.get("up", [])
        for level in UP[rec["level"]]:
            for parent in parents:
                if parent in ids and parent != rec["id"] and phase_input.SHAPE[level].fullmatch(parent):
                    return parent
        return None

    def record_item(self, rec, inp, ids, member=None):
        kind, rid = rec["level"], rec["id"]
        group = self.group_of(rec, ids)
        under, todo = set(), list(rec.get("up", []))        # every item it sits under: its parents, and theirs
        while todo:
            at = todo.pop()
            if at in ids and at != rid and at not in under:
                under.add(at)
                todo += self.ups.get(at, [])
        under = sorted(under)
        shown = []
        if kind == "task" and rec.get("role"):
            shown.append({"label": "Role", "text": rec.get("role_title") or rec["role"]})
        measure, wanted = None, "mop" if kind == "task" else "moe"
        held = sorted(rec.get("measure", []), key=lambda m: m["id"]) if kind in ("effect", "task") else []
        for m in held:
            if m.get("kind") == wanted:
                measure = self.measure_of(m, wanted)
                break
        if measure is None:                                   # a measure that does not say what it measures has no kind (C6)
            for m in held:
                if m.get("kind") is None:
                    measure = self.measure_of(m, None)
                    break
        if measure is not None and (measure["target"] is not None or measure["target_in_words"]):
            shown.append({"label": "Success", "text": f"{measure['indicator']}: {_words(measure['target'], measure['target_in_words'])}"})
        more = len([m for m in held if m.get("kind") in (wanted, None)]) - (1 if measure else 0)
        if more > 0:
            shown.append({"label": "More measures", "text": str(more)})
        state = "current" if rec["status"] in phase_input.CONFIRMED else "proposed"
        rest = {"input": inp.sha256, "id": rid}
        if member is not None:
            rest["member"] = member              # D8: the folder is the input; the hash of this one record says which record
        item = phasedoc.new_item(rid, kind, rec["statement"], state=state, rests_on=[rest],
                                 group=group, carried=True, shown=shown, measure=measure,
                                 concerns=self.tokens(rid, rec.get("concerns", [])), under=under)
        item["sha256"] = phasedoc.item_sha256(item)
        return item

    def tokens(self, rid, entries):
        """Each `concerns` entry as one token (D12): a `<token>:<id>` reference, or a subject word of letters, digits and hyphens (its spaces
        become hyphens). An entry that is neither is dropped here, and the assumption says how many."""
        out = set()
        for entry in entries:
            word = entry.replace(" ", "-")
            if phasedoc.CONCERN_REF.fullmatch(entry) or phasedoc.CONCERN_WORD.fullmatch(word):
                out.add(entry if phasedoc.CONCERN_REF.fullmatch(entry) else word)
            else:
                self.dropped.add((rid, entry))
        return sorted(out)

    @staticmethod
    def measure_of(m, kind):
        said = m.get("target") if m.get("target") and not _by_model(m.get("target_by")) else None
        target, words = target_of(said) if said else (None, None)
        return {"id": m["id"], "kind": kind, "indicator": m["indicator"], "target": target, "target_in_words": words}

    def read_records(self):
        mine, held = [], {}
        for inp, rec in self.loaded.records(RECORD):
            found = phase_input.problem_of(rec)
            if found:
                self.note(inp, "a record of Strat2Task that is not whole: " + found, True)
                continue
            mine.append((inp, rec))
            if rec.get("own_sha256"):
                self.content[rec["id"]] = rec["own_sha256"]
            held.setdefault(rec["id"], []).append(inp)
        twice = {rid for rid, found in held.items() if len(found) > 1}
        for rid in sorted(twice):
            for inp in held[rid]:
                self.note(inp, "its ID is also another record's: neither is used")
        mine = [(inp, rec) for inp, rec in mine if rec["id"] not in twice]
        self.ups = {rec["id"]: list(rec.get("up", [])) for _, rec in mine}
        ids = {rec["id"] for _, rec in mine} | {i for i, it in self.items.items() if it["state"] != "retired"}
        folders = {c.sha256: f for f in self.loaded.items if f.kind == "folder" for c in f.children}
        for inp, rec in sorted(mine, key=lambda p: phase_input.key(p[1])):
            holder = folders.get(inp.sha256, inp)
            before = self.items.get(rec["id"])
            if before is not None and any(r["id"].startswith("ln-") for r in before["rests_on"]):
                self.note(inp, "its ID is held by an item made from a line of the owner's text: the record is not used")
                continue
            if before is not None and self.is_lesson_item(before):
                self.note(inp, "its ID is held by an item made from a lesson: the record is not used")
                continue
            self.fresh[rec["id"]] = (self.record_item(rec, holder, ids, phase_input.member_of(inp) if holder is not inp else None), inp)

    # ------------------------------------------------------------ merging what the records say with what the earlier document held
    def merge_records(self):
        for rid, (item, inp) in sorted(self.fresh.items(), key=lambda p: phase_input.sort_key(p[0])):
            cause = {"kind": "record", "input": phase_input.member_of(inp), "id": rid, "name": inp.rel.rsplit("/", 1)[-1]}
            before = self.items.get(rid)
            if before is None:
                self.items[rid] = item
                if item["state"] == "proposed":
                    self.proposed[rid] = {"id": rid, "item": None, "change": "added", "text": item["text"], "cause": cause,
                                          "carried": True}
                else:
                    self.because(rid, cause)
                continue
            if before["state"] == "retired":
                self.note(inp, "its item is retired: an item never comes back")
                continue
            for stale in [k for k, r in self.proposed.items() if r["item"] == rid and r["cause"].get("kind") == "record"]:
                del self.proposed[stale]                # a waiting change of the record is made again from what the record says now
            if before["state"] == "current" and item["state"] == "proposed" and item["sha256"] != before["sha256"]:
                row = safe_id(f"P-{rid}-{inp.sha256[:12]}")            # the record changed and no person has confirmed it: it waits
                self.proposed[row] = {"id": row, "item": rid, "change": "changed", "text": item["text"], "cause": cause, "carried": True}
                self.items[rid] = {**before, "rests_on": before["rests_on"]}
                continue
            state = "current" if before["state"] == "current" or item["state"] == "current" else "proposed"
            now = {**item, "state": state}
            now["sha256"] = phasedoc.item_sha256(now)
            if now["sha256"] == before["sha256"] and state == before["state"]:
                self.items[rid] = {**before, "rests_on": item["rests_on"]}
                continue
            self.items[rid] = now
            if state == "proposed":
                self.proposed[rid] = {**self.proposed.get(rid, {"id": rid, "item": None, "change": "added", "cause": cause,
                                                                 "carried": True}), "text": item["text"], "cause": cause}
            else:
                self.proposed.pop(rid, None)
                self.because(rid, cause)

    # ------------------------------------------------------------ the owner's text, through the proposals a person took
    def next_id(self, kind):
        taken = [int(i[2:]) for i in {*self.items, *self.fresh} if i.startswith(PREFIX[kind] + "-") and i[2:].isdigit()]
        return f"{PREFIX[kind]}-{max(taken + [0]) + 1:02d}"

    def read_proposals(self):
        held = {}
        for schema in (records.PROPOSAL, records.DECISION):
            for inp, rec in self.loaded.records(schema):
                if isinstance(rec.get("id"), str):
                    held.setdefault(rec["id"], []).append(inp)
        self.twice = {i for i, found in held.items() if len(found) > 1}
        for ident in sorted(self.twice):
            for inp in held[ident]:
                self.note(inp, "its ID is also another record's: neither is used")
        props = []
        for inp, rec in self.loaded.records(records.PROPOSAL):
            found = records.problems(rec)
            if found:
                self.note(inp, "the proposal is not whole: " + found[0], True)
                continue
            if rec["id"] in self.twice:
                continue
            becomes = rec["becomes"]
            if self.module_of(becomes["library"]) != TOKEN:
                self.note(inp, "a proposal for another module")
                continue
            kind = becomes.get("kind")
            wanted = becomes.get("id")
            if kind not in KINDS or (wanted and not phase_input.SHAPE[kind].fullmatch(wanted)):
                self.note(inp, "a proposal whose kind or ID is not one of this module's", True)
                continue
            match = inputs.match_proposal(rec, self.loaded)
            if match.state != "found":
                self.note(inp, {"file-not-handed-in": "its file was not handed in: the item is kept as it was",
                                "line-gone": "no line of its file says it any more"}.get(match.state, "its source is not whole"),
                          match.state == "unreadable")
                continue
            props.append((inputs.norm(rec["source"]["text"]), becomes["text"], inp, rec, match))
        for _, _, inp, rec, match in sorted(props, key=lambda p: p[:2]):
            self.proposal(inp, rec, match)

    def proposal(self, inp, rec, match):
        becomes = rec["becomes"]
        rest = {"input": match.source.sha256, "id": match.id}
        same = [i for i in self.items.values() if rest["id"] in [r["id"] for r in i.get("rests_on", [])]]
        ident = becomes.get("id") or (same[0]["id"] if same else self.next_id(becomes["kind"]))
        before = self.items.get(ident)
        if ident in self.fresh:
            self.note(inp, "its ID is held by a record of a strategy folder: the proposal is not used")
            return
        if before is not None and before["state"] == "retired":
            self.note(inp, "its item is retired: an item never comes back")
            return
        taken = records.taken(rec)
        state = "current" if taken else (before["state"] if before else "proposed")
        item = phasedoc.new_item(ident, becomes["kind"], becomes["text"], state=state, rests_on=[rest], carried=True,
                                 )
        item["sha256"] = phasedoc.item_sha256(item)
        cause = {"kind": "proposal", "input": inp.sha256, "id": rec["id"], "name": inp.name}
        if before is None:
            self.items[ident] = item
            if state == "current":
                self.because(ident, cause)
            else:
                self.proposed[ident] = {"id": ident, "item": None, "change": "added", "text": becomes["text"], "cause": cause,
                                        "carried": True}
        elif item["sha256"] != before["sha256"] and not taken:
            row = f"P-{ident}-{rec['id']}"
            self.proposed[safe_id(row) if len(row) > 100 else row] = {
                "id": safe_id(row) if len(row) > 100 else row, "item": ident, "change": "changed", "text": becomes["text"],
                "cause": cause, "carried": True}
        elif item["sha256"] != before["sha256"] or state != before["state"]:
            self.items[ident] = item
            self.because(ident, cause)
            self.proposed.pop(ident, None)
        else:
            self.items[ident] = {**before, "rests_on": [rest]}

    # ------------------------------------------------------------ not handed in is not taken back
    def source_names(self):
        return {r["sha256"]: r["name"] for r in self.old["built_from"]} if self.old else {}

    def recheck(self):
        """Retire an item of an owner's line the file no longer holds; keep everything else and say what could not be re-checked."""
        if not self.old:
            return
        names, held = self.source_names(), self.loaded.ids_by_hash()
        unreached = []
        for ident, item in sorted(self.items.items(), key=lambda p: phase_input.sort_key(p[0])):
            if item["state"] == "retired" or ident in self.cause or ident in {i["id"] for i in self.fresh_items()} \
                    or ident not in {i["id"] for i in self.old["items"]} or not item.get("rests_on"):
                continue
            rest = item["rests_on"][0]
            if rest["id"].startswith("ln-"):
                verdict = self.loaded.recheck(self.old, item)
                if verdict == "gone":
                    text = next(i for i in self.loaded.texts() if i.name == names.get(rest["input"]))
                    self.items[ident] = {**item, "state": "retired"}
                    self.because(ident, {"kind": "owner-line", "input": text.sha256, "id": rest["id"], "name": text.name})
                    continue
                if verdict == "not-handed-in":
                    unreached.append(ident)
                continue
            now = [i for i in self.loaded.items if i.name == names.get(rest["input"]) and i.kind != "unused"]
            if not now:
                unreached.append(ident)
            elif not any(ident in held.get(i.sha256, set()) for i in now):
                self.said(safe_id(f"GAP-gone-{now[0].name}"), f"Items no longer in {now[0].name}, which was handed in again; they are kept",
                          "retire each with a decision, or put its record back", ident)
        if unreached:
            self.gap("GAP-recheck", f"{len(unreached)} items rest on an input that was not handed in again, so they could not be "
                     "re-checked: " + ", ".join(unreached[:6]) + (" and more" if len(unreached) > 6 else "") + ".",
                     "hand the strategy folder or the owner's text in again", "hub")

    def fresh_items(self):
        return [item for item, _ in self.fresh.values()]

    # ------------------------------------------------------------ decisions
    def decisions(self):
        mark_of = lambda inp, rec: {"kind": "decision", "input": inp.sha256, "id": rec["id"]}
        for inp, rec in sorted(self.loaded.records(records.DECISION), key=lambda p: (p[1].get("made_at", ""), p[0].sha256)):
            found = records.problems(rec)
            if found:
                self.note(inp, "the decision is not whole: " + found[0], True)
                self.not_whole(inp, rec)
                continue
            about = rec["about"]
            lesson = self.lesson_for.get((self.module_of(about["library"]) or about["library"], about["item"]))
            if lesson is None and self.module_of(about["library"]) != TOKEN:
                self.note(inp, "a decision about another module")
                continue
            if rec["id"] in self.twice:
                continue
            mark = mark_of(inp, rec)
            for_lesson = lesson is not None and self.module_of(about["library"]) != TOKEN
            counts, why, entry = self.counts(rec, lesson if for_lesson else None)
            if not counts:
                self.note(inp, "counts for nothing: " + why)
                self.read.append({**mark, "effect": "counts-for-nothing"})
                continue
            self.also = None
            if entry is not None:                    # revision 6: a delegate's decision that counts is applied as a person's, and says under which entry
                self.under[inp.sha256, rec["id"]] = {"entry": entry["id"], "level": rec["under"]["level"]}
                self.also = {"kind": "record", "input": rec["under"]["actions_sha256"], "id": entry["id"]}
            if for_lesson:
                self.lesson_decision(inp, rec, lesson, mark)
                continue
            now, row = self.items.get(about["item"]), self.proposed.get(about.get("proposal"))
            fits = now is not None and (about["item_sha256"] == now["sha256"]
                                        or (row is not None and row["item"] is None and row["id"] == about["item"]))
            if not fits or (now["state"] == "retired" and rec["decision"] == "accept"):
                self.read.append({**mark, "effect": "stale"})
                continue
            before = now["state"]
            if rec["decision"] == "accept":
                if now["state"] == "proposed":
                    self.items[about["item"]] = {**now, "state": "current"}
            elif now["state"] != "retired" and (row is None or row["item"] is None):
                self.items[about["item"]] = {**now, "state": "retired"}
            moved = self.items[about["item"]]["state"] != before
            if row is not None and (rec["decision"] == "reject" or moved):       # an accept that applies nothing leaves the row waiting (17.12.30)
                self.proposed.pop(row["id"], None)
                if rec["decision"] == "reject":
                    self.rejected.add(row["id"])
            if moved:
                self.because(about["item"], {**mark, "name": inp.name})
                if self.also:
                    self.because(about["item"], self.also)
            if row is not None and moved:
                self.applied.append(row)
            self.read.append({**mark, "effect": "applied" if moved or row is not None and rec["decision"] == "reject" else "nothing-to-change"})

    def counts(self, rec, lesson=None):
        """(whether the decision counts, why, the entry) from the spine's one rule, and nothing decided here. The item the row concerns is the item
        the decision is about, or for a decision about a lesson the item the lesson's row is to (the first by row ID), else the item its `concerns`
        names; the change is the lesson's `Change` row."""
        about = rec["about"]
        if lesson is None:
            item_id, change = (about["item"] if about["item"] in self.items else None), None
        else:
            item_id, change = self.lesson_concern(lesson), next((r.get("text") for r in lesson["item"].get("shown", [])
                                                                 if isinstance(r, dict) and r.get("label") == "Change"), None)
        item = self.items.get(item_id)
        return records.counts(rec, {"library": TOKEN, "kind": item["kind"] if item else None, "change": change}, self.loaded)

    def lesson_concern(self, state):
        """The ID of the item of this document that the row of a lesson concerns, or None."""
        rows = sorted((self.proposed[r] for r in state["rows"] if r in self.proposed), key=lambda r: r["id"])
        if rows:
            return rows[0]["item"] or rows[0]["id"]
        for entry in state["item"].get("concerns") or []:
            if isinstance(entry, str) and entry.partition(":")[0] == TOKEN and entry.partition(":")[2] in self.items:
                return entry.partition(":")[2]
        return None

    def not_whole(self, inp, rec):
        """A decision that is not whole, about this module: it counts for nothing, and is read as that (17.12.8)."""
        about = rec.get("about") if isinstance(rec.get("about"), dict) else {}
        lesson = isinstance(about.get("library"), str) and (self.module_of(about["library"]) or about["library"], about.get("item")) in self.lesson_for
        if (about.get("library") != TOKEN and not lesson) or rec.get("id") in self.twice:
            return
        if not records.counts(rec)[0]:
            self.note(inp, "counts for nothing: " + records.counts(rec)[1])
        if isinstance(rec.get("id"), str) and TOKEN_RE.fullmatch(rec["id"]):
            self.read.append({"kind": "decision", "input": inp.sha256, "id": rec["id"], "effect": "counts-for-nothing"})

    # ------------------------------------------------------------ what other modules and the people at work hand back
    def propose_change(self, item_id, source_id, text, cause, carried=True):
        row = f"P-{item_id}-{source_id}"
        row = safe_id(row) if len(row) > 100 else row
        if row not in self.rejected and row not in self.proposed:
            self.proposed[row] = {"id": row, "item": item_id, "change": "changed", "text": text, "cause": cause,
                                  **({"carried": True} if carried else {})}

    # ------------------------------------------------------------ a lesson addressed to this module (E1)
    @staticmethod
    def is_lesson_item(item):
        return str(item.get("detail", "")).startswith(LESSON_DETAIL)

    def lessons(self):
        """Every item of a handed-in phase document of another module that carries `for` = this module, whatever its state, is read once.
        One that asks `change` becomes this module's own `proposed` row caused by the lesson; nothing is applied here. One that asks for
        attention, or says nothing of what it asks, makes no row and no record: one `read` row `noted` with `from` and `text`. A LEARN document with nothing for this module has one
        `read` row that says so."""
        self.lesson_for, self.lesson_state, seen = {}, {}, set()
        for inp in sorted([i for i in self.loaded._all() if i.kind == "document"], key=lambda i: (i.name, i.sha256)):
            if inp.sha256 in seen:
                continue
            seen.add(inp.sha256)
            token = self.module_of(inp.value.get("library"))
            if token == TOKEN and not inp.is_view():
                continue
            mine = [i for i in inp.value.get("items", []) if isinstance(i, dict) and isinstance(i.get("id"), str)
                    and isinstance(i.get("for"), str) and self.module_of(i["for"]) == TOKEN]
            if token == TOKEN or (not mine and token != "learn"):
                self.note(inp, "a phase document of another module: only the lessons addressed to this module are read")
            elif not mine:
                self.read.append({"kind": "lesson", "input": inp.sha256, "id": inp.name, "effect": "none-for-this-module"})
            for lesson in mine if token != TOKEN else []:
                self.lesson(inp, token or str(inp.value.get("library")), lesson)

    def lesson(self, inp, lib, it):
        lid, sha = it["id"], it.get("sha256") if isinstance(it.get("sha256"), str) else ""
        mark = {"kind": "lesson", "input": inp.sha256, "id": lid}
        cause = {**mark, "name": inp.name}
        detail = f"{LESSON_DETAIL}{lib} {lid} {sha}"
        state = {"mark": mark, "cause": cause, "sha": sha, "rows": [], "final": None, "item": it}
        self.lesson_for[lib, lid] = self.lesson_state[inp.sha256, lid] = state
        if phasedoc.asks_of(it) == "attention":          # 5.2 H1: read once as noted; no row is put up for a decision, no record is made
            state["final"], state["attention"] = "noted", {"from": lib, "text": it.get("text", "")}
            if "asks" not in it and not any(a.get("stands_for") == phasedoc.NO_ASKS for a in self.assumptions):
                self.assumptions.append({"id": "ASM-asks", "stands_for": phasedoc.NO_ASKS,
                                         "text": "An item addressed to this module that does not say what it asks is read as asking for attention."})
            return
        waiting = [r["id"] for r in self.proposed.values() if r["cause"].get("kind") == "lesson" and r["cause"].get("id") == lid]
        for ident in waiting:
            self.proposed[ident]["cause"] = cause           # the document that says it now, if LEARN wrote another one
        note = next((i for i in self.items.values() if i.get("detail") == detail), None)
        before = next((r["effect"] for r in (self.old or {}).get("read", []) if r.get("kind") == "lesson" and r.get("id") == lid), None)
        if note is not None and note["state"] == "retired":
            state["final"] = "rejected"
        elif waiting and it.get("state") == "retired":
            for row in [self.proposed[r] for r in waiting if self.proposed[r]["item"] is not None]:
                del self.proposed[row["id"]]            # withdrawn upstream: a change it proposed to a record no longer waits for a person
            state["rows"] = [r for r in waiting if r in self.proposed]
        elif waiting:
            state["rows"] = waiting
        elif before in ("applied", "rejected"):
            state["final"] = before                      # it was decided in an earlier cycle and the lesson has not changed
        elif it.get("state") == "retired" or note is not None:
            state["final"] = "nothing-to-change"         # withdrawn upstream: nothing is proposed from it
        else:
            state["rows"] = self.lesson_rows(it, cause, detail)

    def lesson_rows(self, it, cause, detail):
        """The rows a lesson makes: a retirement of the tasks it says to retire, a proposed change to each record it names, or, where it names
        none, one new proposed item. Returns the IDs of the rows."""
        text = one_line(it.get("text", ""), 400)[0] or it["id"]
        named = sorted({m for m in MENTION.findall(it.get("text", "")) if m in self.items and self.items[m]["state"] != "retired"
                        and not self.is_lesson_item(self.items[m])}, key=phase_input.sort_key)
        rows = []
        if named:
            said = RETIRE.match(text)                  # "Retire T-04" or "Retire T-04 and T-05": the tasks it opens with, nothing else it mentions
            retire = [m for m in MENTION.findall(said[1]) if m in named and self.items[m]["kind"] == "task"] if said else []
            named = retire or named
            for item_id in named:
                row = safe_id(f"P-{item_id}-{it['id']}")
                self.proposed[row] = {"id": row, "item": item_id, "change": "retired" if retire else "changed", "text": text,
                                      "cause": cause, "carried": True}
                rows.append(row)
        else:
            ident = self.next_id("task")
            item = phasedoc.new_item(ident, "task", text, state="proposed", detail=detail, carried=True)
            item["sha256"] = phasedoc.item_sha256(item)
            self.items[ident] = item
            self.proposed[ident] = {"id": ident, "item": None, "change": "added", "text": text, "cause": cause, "carried": True}
            rows.append(ident)
        return rows

    def lesson_decision(self, inp, rec, state, mark):
        """A person's decision about a lesson item: reject removes what the lesson made; accept applies a retirement and nothing else (the
        chain's own records are a person's to edit): a change the module cannot apply stays waiting and says so."""
        decided = {**mark, "name": inp.name}
        rows = [self.proposed[r] for r in state["rows"] if r in self.proposed]
        if rec["about"]["item_sha256"] != state["sha"]:
            self.read.append({**mark, "effect": "stale"})
            return
        if "attention" in state:                        # 5.2 H1: an item that asks for attention is no decision
            self.read.append({**mark, "effect": "nothing-to-change"})
            return
        if not rows:                                    # nothing waits: a decision handed in again that an earlier cycle applied changes nothing
            said = state["final"] == ("rejected" if rec["decision"] == "reject" else "applied")
            self.read.append({**mark, "effect": "nothing-to-change" if said else "stale"})
            return
        applied = 0
        for row in rows:
            made = row["item"] is None and self.items.get(row["id"])
            if rec["decision"] == "reject":
                del self.proposed[row["id"]]
                if made and made["state"] != "retired":
                    self.items[row["id"]] = {**made, "state": "retired"}
                    self.because(row["id"], decided)
                    self.because(row["id"], state["cause"])
                    if self.also:
                        self.because(row["id"], self.also)
            elif row["change"] == "retired" and row["item"] in self.items and self.items[row["item"]]["state"] != "retired":
                self.items[row["item"]] = {**self.items[row["item"]], "state": "retired"}
                del self.proposed[row["id"]]
                self.because(row["item"], decided)
                self.because(row["item"], state["cause"])
                if self.also:
                    self.because(row["item"], self.also)
                self.applied.append(row)
                applied += 1
            elif not row["text"].startswith(phasedoc.ACCEPTED_NOT_APPLIED):
                said = phasedoc.ACCEPTED_NOT_APPLIED + ": "
                row["text"] = said + one_line(row["text"], 400 - len(said))[0]
        done = rec["decision"] == "reject" or applied == len(rows)
        state["final"] = ("rejected" if rec["decision"] == "reject" else "applied") if done else "nothing-to-change"
        self.read.append({**mark, "effect": "applied" if done else "nothing-to-change"})

    def settle_lessons(self):
        """One `read` row for each lesson addressed to this module, whatever happened to it."""
        for state in self.lesson_state.values():
            effect = state["final"]
            if effect is None:
                waiting = [self.proposed[r] for r in state["rows"] if r in self.proposed]
                accepted = bool(waiting) and all(r["text"].startswith(phasedoc.ACCEPTED_NOT_APPLIED) for r in waiting)
                effect = "nothing-to-change" if accepted or not waiting else "proposed"
            self.read.append({**state["mark"], "effect": effect, **state.get("attention", {})})

    def issues(self):
        for inp, rec in self.loaded.records(records.ISSUE):
            item = rec.get("item") if isinstance(rec.get("item"), dict) else {}
            lesson = inputs.lesson_id(inp.sha256)
            if self.module_of(item.get("library")) == TOKEN and rec.get("kind") in ("wrong", "unclear") and item.get("id") in self.items \
                    and self.items[item["id"]]["state"] != "retired":
                self.propose_change(item["id"], lesson, f"An issue says {item['id']} is {rec['kind']}: look again.",
                                    {"kind": "lesson", "input": inp.sha256, "id": lesson, "name": inp.name}, carried=False)
            self.read.append({"kind": "lesson", "input": inp.sha256, "id": lesson, "effect": "nothing-to-change"})

    def put_beside(self, ident, label, text, inp, record_id=None):
        """What a handed-in record says about an item, beside it: carried text, outside the item's hash, never a change (C1)."""
        row = {"label": label, "text": one_line(text, 400)[0][:400] or "-", "input": inp.sha256}
        if record_id:
            row["id"] = record_id
        held = self.beside.setdefault(ident, [])
        if row not in held:
            held.append(row)

    def outcomes(self):
        used = set()
        for inp, rec in self.loaded.records(records.OUTCOME):
            ref = rec.get("item") if isinstance(rec.get("item"), dict) else {}
            if records.problems(rec):
                self.note(inp, "an outcome that is not whole goes to EVAL")
                self.note(inp, "the outcome is not whole", True)
            elif self.module_of(ref.get("library")) == TOKEN and ref.get("id") in self.items:
                self.put_beside(ref["id"], "Outcome", rec["result"] + (": " + rec["what"] if rec.get("what") else ""), inp,
                                rec["id"] if isinstance(rec.get("id"), str) else None)
                used.add(inp.sha256)
            else:
                self.note(inp, "an outcome for no item of this document: it goes to EVAL")
        for inp in self.loaded._all():
            if inp.kind != "record" or inp.value.get("schema") in (RECORD, *HANDLED):
                if inp.kind == "answer":
                    self.note(inp, "an answer from a sibling: this module asks none")
                continue
            schema = inp.value.get("schema")
            if schema == "s2t-outcome/1" and not outcome._shape(inp.value):
                task = inp.value["tasking"][3:]
                if task in self.items:
                    self.put_beside(task, "Outcome", self.run_words(inp.value, self.items[task], self.content.get(task)), inp)
                    continue
                self.note(inp, "a run of a task that this document does not hold: it goes to EVAL")
            elif schema == "eval-ledger/1":
                rows = [r for r in inp.value.get("row", []) if isinstance(r, dict) and r.get("item") in self.items
                        and isinstance(r.get("score"), str)]
                for row in rows:
                    key = row.get("key")
                    self.put_beside(row["item"], "Scored", row["score"], inp,
                                    f"{row['row']}#{key}" if isinstance(key, str) and key else row.get("row"))
                if not rows:
                    self.note(inp, "a ledger with no row for an item of this document: it edits no item")
            elif schema in ("s2t-outcome/1", "s2t-tasking/2"):
                self.note(inp, "a run record or a tasking that is not whole, or that this module reads for nothing here: it edits no item")
            elif schema in (records.ACTIONS, records.LEVEL):
                pass                                    # revision 6: read by `records.counts` for every decision; named in built_from, never unused
            else:
                self.note(inp, "a record this module does not read")

    @staticmethod
    def run_words(run, item, content=None):
        """What a run of a task recorded, in the words it gave: the measure's value, as recorded. A run keeps its row where the task's
        wording has changed since (its `task_sha256` is not the task's content hash now): the row says so and a reader decides."""
        names = {item["measure"]["id"]: item["measure"]["indicator"]} if item.get("measure") else {}
        said = "; ".join(f"{names.get(m['id'], m['id'])} = {str(m['value']).lower() if isinstance(m['value'], bool) else m['value']}"
                         for m in run["measures"])
        late = " (written against an earlier wording)" if content and run.get("task_sha256") != content else ""
        return f"run {run['run']} on {run['date']}: {said}{late}"

    # ------------------------------------------------------------ concerns, checked where a catalogue was handed in
    def snapshots(self):
        found = {}
        for inp in self.loaded._all():
            if inp.kind != "catalogue":
                continue
            wrong = catalogue.problems(inp.value)
            if wrong:
                if wrong[0].endswith("(it is not the hash of this snapshot)"):          # whole in everything else, and its hash is not its own: changed by hand
                    self.note(inp, "a catalogue snapshot that fails Strat2Task's check", True)
                else:
                    self.note(inp, "a catalogue that is not a snapshot this module can check concerns against: its entries are kept as written")
                continue
            token = self.module_of(inp.value["library"])
            found.setdefault(token, set()).update(i["id"] for i in inp.value["items"])
        return found

    def concerns(self):
        held, unchecked = self.snapshots(), {}
        for rid in sorted(self.items, key=phase_input.sort_key):
            item = self.items[rid]
            if item["state"] == "retired":
                continue
            for entry in self.concerns_of(item):
                match = CONCERN_REF.fullmatch(entry)
                if not match:
                    continue
                library = self.module_of(match[1]) or match[1]
                if library in held and match[2] not in held[library]:
                    self.said(safe_id(f"GAP-concern-{library}-{match[2]}"), f"Records that concern {entry}, which the {library} catalogue handed in "
                              "does not hold", "correct the entry or hand in a newer catalogue", rid)
                elif library not in held and rid in self.fresh:        # an entry is noted when it comes in, not again every cycle
                    unchecked.setdefault(library, set()).add(entry)
        for library, entries in sorted(unchecked.items()):
            self.assumptions.append({"id": f"ASM-concerns-{library}", "text": f"{len(entries)} {'entry' if len(entries) == 1 else 'entries'} that {'names' if len(entries) == 1 else 'name'} {library} {'was' if len(entries) == 1 else 'were'} kept as "
                                     f"written: no {library} catalogue was handed in.", "stands_for": f"a check of each entry against the {library} catalogue"})

    def dropped_concerns(self):
        if self.dropped:
            n = len(self.dropped)
            self.assumptions.append({"id": "ASM-concerns-dropped", "text": f"{n} `concerns` {'entry is' if n == 1 else 'entries are'} neither a <token>:<id> reference "
                                     "nor a word of letters, digits and hyphens: left out of the document; the record is not changed.",
                                     "stands_for": "an entry the record's own check accepts and the family's `concerns` does not"})

    @staticmethod
    def concerns_of(item):
        return list(item.get("concerns", []))

    # ------------------------------------------------------------ gaps: what no input closed
    def gaps_of_the_chain(self):
        self.gaps_of_the_text()
        live = {i: it for i, it in self.items.items() if it["state"] != "retired" and it["kind"] in KINDS and not self.is_lesson_item(it)}
        if not live:
            self.gap("GAP-input", "Nothing usable was handed in, so there is no chain to link.",
                     "hand in a strategy folder, or the owner's text with the proposals a person took", "hub")
            return
        current = {i: it for i, it in live.items() if it["state"] == "current"}
        for kind in KINDS:
            if not any(it["kind"] == kind for it in current.values()):
                only = " Only proposed ones exist." if any(it["kind"] == kind for it in live.values()) else ""
                self.gap(f"GAP-level-{kind}", f"There is no {kind} in the chain: nothing of that level was handed in or taken.{only}",
                         f"hand in the {kind} records, or take a proposal for one")
        for rid, it in sorted(live.items(), key=lambda p: phase_input.sort_key(p[0])):
            kind, measure = it["kind"], it.get("measure")
            if kind == "effect" and not measure:
                self.said("GAP-moe", "Effects with no measure of effectiveness", "add a measure of effectiveness to each effect", rid)
            if kind == "task" and not measure:
                self.said("GAP-mop", "Tasks with no measure of performance", "add a measure of performance to each task", rid)
            if kind == "task" and not any(s["label"] == "Role" for s in it.get("shown", [])):
                self.said("GAP-role", "Tasks with no role (none is given)", "name the role that does each task", rid)
            if measure and measure["kind"] is None:
                self.said(safe_id(f"GAP-kind-{measure['id']}"), f"measure {measure['id']} does not say whether it measures performance or effectiveness",
                          "say whether the measure is a measure of performance or of effectiveness", rid)
            if measure and measure["target"] is None and not measure["target_in_words"]:
                self.said("GAP-target", "Records whose measure has no target", "a person states each target", rid)
            if kind in ("effect", "task") and not self.concerns_of(it):
                self.said("GAP-concerns", "Records that say nothing about what they concern: a later plan cannot match them to a library item",
                          "name it: <library>:<id> of a catalogue, or a plain word", rid)
            wanted = {"effect": "objective", "task": "effect", "objective": "strategy"}.get(kind)
            above = [u for u in self.up_of(it) if u in live]
            if wanted and not any(live[u]["kind"] == wanted for u in above) and not (kind == "task" and above):
                self.said(f"GAP-parent-{wanted}", f"Records with no {wanted} above them: nothing says what they serve",
                          f"link each to {'an' if wanted[0] in 'aeiou' else 'a'} {wanted}", rid)
        for rid in sorted((i for i, it in live.items() if it["kind"] == "objective"), key=phase_input.sort_key):
            if not self.served(rid, live):
                self.said("GAP-serve", "Objectives that no task serves", "add a task that serves each, or an effect with one", rid)
        for (ident, text, closes, for_), found in sorted(self.together.items()):
            self.gap(ident, text, closes, for_, sorted(found, key=phase_input.sort_key))

    def gaps_of_the_text(self):
        rested = {r["id"] for it in self.items.values() for r in it.get("rests_on", [])}
        for text in self.loaded.texts():
            loose = [n for n, line in text.lines() if inputs.line_id(line) not in rested]
            if loose:
                self.gap(f"GAP-lines-{safe_id(text.name)}", f"{len(loose)} lines of {text.name} were not turned into anything.",
                         "write a proposal for each line that is to become an item, and take it")

    @staticmethod
    def up_of(item):
        return list(item.get("under", []))

    def served(self, rid, live):
        below = {i for i, it in live.items() if rid in self.up_of(it) or it.get("group") == rid}
        seen = set()
        while below:
            ident = below.pop()
            if ident in seen:
                continue
            seen.add(ident)
            if live[ident]["kind"] == "task":
                return True
            below |= {i for i, it in live.items() if ident in self.up_of(it) or it.get("group") == ident}
        return False

    def has_two_parents(self, item):
        """Whether it sits under two items of one level (a task under two effects, say), not merely under an effect and its objective."""
        levels = [self.items[u]["kind"] for u in item.get("under", []) if u in self.items]
        return any(levels.count(kind) > 1 for kind in set(levels))

    def assumptions_of_the_chain(self):
        many = sorted(i for i, it in self.items.items() if it["state"] != "retired" and self.has_two_parents(it))
        if many:
            self.assumptions.append({"id": "ASM-parents", "text": f"{len(many)} records sit under two items of one level: each is "
                                     "printed under its nearest parent, and every parent is in its `under`.",
                                     "stands_for": "one place in the table for a record with several parents"})
        extra = sorted(i for i, it in self.items.items() if any(s["label"] == "More measures" for s in it.get("shown", [])))
        if extra:
            self.assumptions.append({"id": "ASM-measures", "text": f"{len(extra)} records have more than one measure of their kind: the "
                                     "first by ID is the one handed on as `measure`.", "stands_for": "one measure on an item"})

    # ------------------------------------------------------------ the document
    def data(self):
        self.earlier()
        self.read_records()
        self.merge_records()
        self.read_proposals()
        self.recheck()
        self.lessons()
        self.decisions()
        for row in self.read:
            if row["kind"] == "decision" and (row["input"], row["id"]) in self.under:
                row["under"] = self.under[row["input"], row["id"]]
        self.settle_lessons()
        self.issues()
        self.outcomes()
        self.break_cycles()
        self.same_item()
        self.settle_beside()
        if LEGEND_ID not in self.items and not self.old and any(i["kind"] in KINDS for i in self.items.values()):
            item = phasedoc.new_item(LEGEND_ID, "word", LEGEND_TEXT, legend=True)
            item["sha256"] = phasedoc.item_sha256(item)
            self.items[LEGEND_ID] = item
        self.concerns()
        self.dropped_concerns()
        self.gaps_of_the_chain()
        self.assumptions_of_the_chain()
        proposed = self.waiting()
        order = sorted(self.items.values(), key=lambda i: (KINDS.index(i["kind"]) if i["kind"] in KINDS else 9,
                                                           phase_input.sort_key(i["id"])))
        count = {k: len([i for i in order if i["kind"] == k and i["state"] != "retired" and not self.is_lesson_item(i)]) for k in KINDS}
        say = ", ".join(f"{count[k]} {k if count[k] == 1 else KIND_WORD[k]}" for k in KINDS)
        headline = (f"A chain of {say}; {len(self.gaps)} {'gap' if len(self.gaps) == 1 else 'gaps'}, "
                    f"{len(proposed)} {'proposal waits' if len(proposed) == 1 else 'proposals wait'} for a person.") \
            if any(count.values()) else "Nothing to link yet: hand in a strategy folder, or the owner's text with the proposals a person took."
        data = {"library": TOKEN, "version": __version__, "case": self.case, "made_at": self.made_at, "headline": headline,
                "built_from": self.loaded.built_from(),
                "revised_from": {"name": self.old_input.name, "sha256": self.old["sha256"]} if self.old else None,
                "items": order, "assumptions": sorted(self.assumptions, key=lambda a: a["id"]),
                "gaps": sorted(self.gaps, key=lambda g: g["id"]), "changes": [], "proposed": proposed, "asked": [], "answers": [],
                "read": sorted(self.read, key=lambda r: (r["id"], r["input"])),
                "unused": sorted(self.unused, key=lambda r: (r["name"], r["why"], bool(r.get("role")))),
                "suggested_timing": []}
        new, cuts = phasedoc.prepare(data)
        if cuts:
            data["unused"] = sorted([*data["unused"], {"name": "the records", "why": f"{len(cuts)} texts were cut at 400 characters",
                                                       "fault": True}], key=lambda r: (r["name"], r["why"]))
            new, _ = phasedoc.prepare(data)
        if self.old:
            data["changes"] = [{**row, **self.cause_of(row["item"])} for row in phasedoc.diff(self.old, new)]
            new, _ = phasedoc.prepare(data)
        return new

    def waiting(self):
        """The rows that wait for a person: those whose item is still there to be decided."""
        return sorted((p for p in self.proposed.values()
                       if (p["item"] is None and self.items.get(p["id"], {}).get("state") == "proposed")
                       or (p["item"] is not None and self.items.get(p["item"], {}).get("state") not in (None, "retired"))),
                      key=lambda p: p["id"])

    def same_item(self):
        """Revision 6: rows that came from lessons or proposals (waiting, or applied in this document) and concern the same item. The item each
        concerns is the item of the row, or for a row that adds one, the item its lesson's `concerns` names. Each such item carries a `beside`
        row `Also about this item` for each of its rows (ID and text) and the document holds ONE gap for a person; nothing is chosen between them."""
        by_item = {}
        for row in [*self.waiting(), *self.applied]:
            causes = [c for c in [row.get("cause"), *(row.get("also") or [])] if isinstance(c, dict)]
            cause = next((c for c in causes if c.get("kind") in ("lesson", "proposal")), None)
            if cause is None:
                continue
            item_id = row["item"]
            if item_id is None:
                lesson = next((s["item"] for s in self.lesson_state.values() if s["mark"]["id"] == cause.get("id")), None)
                item_id = next((e.partition(":")[2] for e in (lesson or {}).get("concerns") or []
                                if isinstance(e, str) and e.partition(":")[0] == TOKEN and e.partition(":")[2] in self.items), None)
            if item_id in self.items:
                by_item.setdefault(item_id, {})[row["id"]] = (row, cause)
        held, named = self.loaded.ids_by_hash(), []
        for item_id, rows in sorted(by_item.items()):
            if len(rows) < 2:
                continue
            for rid, (row, cause) in sorted(rows.items()):
                found = cause["input"] if cause.get("input") in held else (self.old_input.sha256 if self.old_input else None)
                if found is None:
                    continue
                said = {"label": "Also about this item", "text": one_line(f"{rid}: {row['text']}", 400)[0], "input": found,
                        **({"id": cause["id"]} if cause.get("input") == found and cause.get("id") in held[found] else {})}
                self.beside.setdefault(item_id, []).append(said)
                named.append(rid)
        if named:
            self.gap("GAP-same-item", "these concern the same item and may not all be wanted", "a person decides which of them is wanted; "
                     "deciding one does not decide the others", "person", sorted(named))

    def settle_beside(self):
        """`beside` is carried from the earlier document and added to by this cycle's inputs; it is not in any item's hash."""
        for ident, item in list(self.items.items()):
            rows = [dict(r) for r in (self.old_items.get(ident) or {}).get("beside", []) if r.get("label") != "Also about this item"]
            rows += [r for r in self.beside.get(ident, []) if r not in rows]
            item = {k: v for k, v in item.items() if k != "beside"}
            if rows:
                item["beside"] = rows
            self.items[ident] = item

    def break_cycles(self):
        """A group is never a cycle: an item whose group leads back to itself is printed without one."""
        for rid in sorted(self.items):
            seen, at = {rid}, self.items[rid].get("group")
            while at in self.items and at not in seen:
                seen.add(at)
                at = self.items[at].get("group")
            if at in seen:
                item = {k: v for k, v in self.items[rid].items() if k != "group"}
                item["sha256"] = phasedoc.item_sha256(item)
                self.items[rid] = item

    def cause_of(self, rid):
        """{"cause": the first cause, "also": the others} of a change to item `rid`."""
        found = list(self.cause.get(rid, []))
        if not found and rid in self.fresh:
            inp = self.fresh[rid][1]
            found = [{"kind": "record", "input": phase_input.member_of(inp), "id": rid, "name": inp.rel.rsplit("/", 1)[-1]}]
        if not found:
            found = [{"kind": "record", "input": "0" * 64, "id": rid}]
        return {"cause": found[0], **({"also": found[1:]} if found[1:] else {})}


def _by_model(who):
    return str(who or "").partition(":")[0].strip().lower() == "model"


def build(paths, case=None, made_at=None, registry_=None):
    return Phase(paths, case, made_at, registry_).data()

