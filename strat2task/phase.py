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
LEGEND_ID = "WORD-read"
LEGEND_TEXT = ("An arrow marks what sits under the item above it: objectives under the strategy, effects under an objective, tasks "
               "under an effect. A record that says proposed has not been confirmed by a person: it waits under Needs a person and is "
               "not relied on. Concerns names what a record is about.")
UP = {"task": ("effect", "objective"), "effect": ("objective",), "objective": ("objective", "strategy"), "strategy": ()}
KIND_WORD = {"strategy": "strategies", "objective": "objectives", "effect": "effects", "task": "tasks"}
MENTION = re.compile(r"(?<![A-Za-z0-9])([SOET]-[0-9]{2,})(?![A-Za-z0-9])")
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

    # ------------------------------------------------------------ small things
    def note(self, inp, why, fault=False):
        self.unused.append({"name": inp.name, "why": why, "fault": fault})

    def gap(self, ident, text, closes, for_="person"):
        self.gaps.append({"id": ident[:100], "text": text, "closes": closes, "for": for_})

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
            self.fresh[rec["id"]] = (self.record_item(rec, holder, ids, inp.sha256 if holder is not inp else None), inp)

    # ------------------------------------------------------------ merging what the records say with what the earlier document held
    def merge_records(self):
        for rid, (item, inp) in sorted(self.fresh.items(), key=lambda p: phase_input.sort_key(p[0])):
            cause = {"kind": "record", "input": inp.sha256, "id": rid, "name": inp.name}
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
                self.gap(f"GAP-gone-{ident}", f"{ident} is no longer in {now[0].name}, which was handed in again; it is kept.",
                         f"retire {ident} with a decision, or put its record back")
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
            if self.module_of(about["library"]) != TOKEN:
                self.note(inp, "a decision about another module")
                continue
            if rec["id"] in self.twice:
                continue
            mark = mark_of(inp, rec)
            if not records.counts(rec)[0]:
                self.note(inp, "counts for nothing: " + records.counts(rec)[1])
                self.read.append({**mark, "effect": "counts-for-nothing"})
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
            self.read.append({**mark, "effect": "applied" if moved or row is not None and rec["decision"] == "reject" else "nothing-to-change"})

    def not_whole(self, inp, rec):
        """A decision that is not whole, about this module: it counts for nothing, and is read as that (17.12.8)."""
        about = rec.get("about") if isinstance(rec.get("about"), dict) else {}
        if about.get("library") != TOKEN or rec.get("id") in self.twice:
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

    def lessons(self):
        for inp in sorted([i for i in self.loaded._all() if i.kind == "document"], key=lambda i: (i.name, i.sha256)):
            token = self.module_of(inp.value.get("library"))
            if token == TOKEN and not inp.is_view():
                continue
            if token != "learn":
                self.note(inp, "a phase document of another module: only this module's own and LEARN's are read")
                continue
            for lesson in inp.value.get("items", []):
                detail = lesson.get("detail") if isinstance(lesson.get("detail"), str) else ""
                to = detail[len("addressed_to:"):].split(" ")[0] if detail.startswith("addressed_to:") else ""
                if self.module_of(to) != TOKEN:
                    continue
                mark = {"kind": "lesson", "input": inp.sha256, "id": lesson["id"]}
                if lesson.get("state") == "retired":
                    # the lesson was retired upstream (C14): a change it proposed no longer waits for a person
                    for row in [r for r in self.proposed.values() if r["cause"].get("kind") == "upstream-item"
                                and r["cause"].get("id") == lesson["id"] and r["item"] is not None]:
                        del self.proposed[row["id"]]
                        self.read.append({**mark, "effect": "applied"})
                    continue
                named = sorted({m for m in MENTION.findall(lesson.get("text", ""))
                                if m in self.items and self.items[m]["state"] != "retired"})
                if lesson.get("kind") == "proposal" and named:
                    for item_id in named:
                        self.propose_change(item_id, lesson["id"], lesson["text"],
                                            {"kind": "upstream-item", "input": inp.sha256, "id": lesson["id"], "name": inp.name})
                elif lesson.get("kind") == "proposal":
                    self.gap(f"GAP-lesson-{lesson['id']}", f"The proposal {lesson['id']} is addressed to this module but names no "
                             "record of the chain.", "say which record it concerns, then decide", "person")
                self.read.append({**mark, "effect": "nothing-to-change"})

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
            if catalogue.problems(inp.value):
                self.note(inp, "a catalogue snapshot that fails Strat2Task's check", True)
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
                    self.gap(f"GAP-concern-{rid}-{library}", f"{rid} concerns {entry}, which the {library} catalogue handed in does not hold.",
                             "correct the entry or hand in a newer catalogue")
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
        live = {i: it for i, it in self.items.items() if it["state"] != "retired" and it["kind"] in KINDS}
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
                self.gap(f"GAP-moe-{rid}", f"{rid} has no measure of effectiveness.", "add a measure of effectiveness to the effect")
            if kind == "task" and not measure:
                self.gap(f"GAP-mop-{rid}", f"{rid} has no measure of performance.", "add a measure of performance to the task")
            if kind == "task" and not any(s["label"] == "Role" for s in it.get("shown", [])):
                self.gap(f"GAP-role-{rid}", f"{rid} has no role: it is not given one.", "name the role that does the task")
            if measure and measure["kind"] is None:
                self.gap(f"GAP-kind-{rid}", f"measure {measure['id']} does not say whether it measures performance or effectiveness.",
                         "say whether the measure is a measure of performance or of effectiveness")
            if measure and measure["target"] is None and not measure["target_in_words"]:
                self.gap(f"GAP-target-{rid}", f"The measure {measure['id']} of {rid} has no target.", "a person states the target")
            if kind in ("effect", "task") and not self.concerns_of(it):
                self.gap(f"GAP-concerns-{rid}", f"{rid} says nothing about what it concerns: a later plan cannot match it to a library item.",
                         "name it: <library>:<id> of a catalogue, or a plain word")
            wanted = {"effect": "objective", "task": "effect", "objective": "strategy"}.get(kind)
            above = [u for u in self.up_of(it) if u in live]
            if wanted and not any(live[u]["kind"] == wanted for u in above) and not (kind == "task" and above):
                self.gap(f"GAP-parent-{rid}", f"{rid} has no {wanted} above it: nothing says what it serves.", f"link {rid} to {'an' if wanted[0] in 'aeiou' else 'a'} {wanted}")
        for rid in sorted((i for i, it in live.items() if it["kind"] == "objective"), key=phase_input.sort_key):
            if not self.served(rid, live):
                self.gap(f"GAP-serve-{rid}", f"No task serves the objective {rid}.", "add a task that serves it, or an effect with one")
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
        self.decisions()
        self.lessons()
        self.issues()
        self.outcomes()
        self.break_cycles()
        self.settle_beside()
        if LEGEND_ID not in self.items and not self.old and any(i["kind"] in KINDS for i in self.items.values()):
            item = phasedoc.new_item(LEGEND_ID, "word", LEGEND_TEXT, legend=True)
            item["sha256"] = phasedoc.item_sha256(item)
            self.items[LEGEND_ID] = item
        self.concerns()
        self.dropped_concerns()
        self.gaps_of_the_chain()
        self.assumptions_of_the_chain()
        proposed = sorted((p for p in self.proposed.values()
                           if (p["item"] is None and self.items.get(p["id"], {}).get("state") == "proposed")
                           or (p["item"] is not None and self.items.get(p["item"], {}).get("state") not in (None, "retired"))),
                          key=lambda p: p["id"])
        order = sorted(self.items.values(), key=lambda i: (KINDS.index(i["kind"]) if i["kind"] in KINDS else 9,
                                                           phase_input.sort_key(i["id"])))
        count = {k: len([i for i in order if i["kind"] == k and i["state"] != "retired"]) for k in KINDS}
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

    def settle_beside(self):
        """`beside` is carried from the earlier document and added to by this cycle's inputs; it is not in any item's hash."""
        for ident, item in list(self.items.items()):
            rows = [dict(r) for r in (self.old_items.get(ident) or {}).get("beside", [])]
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
            found = [{"kind": "record", "input": inp.sha256, "id": rid, "name": inp.name}]
        if not found:
            found = [{"kind": "record", "input": "0" * 64, "id": rid}]
        return {"cause": found[0], **({"also": found[1:]} if found[1:] else {})}


def _by_model(who):
    return str(who or "").partition(":")[0].strip().lower() == "model"


def build(paths, case=None, made_at=None, registry_=None):
    return Phase(paths, case, made_at, registry_).data()

