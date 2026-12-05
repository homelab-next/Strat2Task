"""A strategy folder loaded and checked: records, the links upward, and each record's own hash.

A record's own hash covers what it says: not its links upward, its locators, the sources' bytes or its measures'
targets; for a derived record also the folded text of the cited lines. A confirmation names it. A link has its own
confirmation, by both ends' hashes (links.py). sha256_v1 is the hash of the first scheme, kept to migrate it.
"""

import hashlib
from pathlib import Path

from . import checks, documents, grounding, sources
from .model import KINDS, Refused, by_model, canonical, nearest, sha256, sort_key

NOT_OWN = ("supports", "creates", "at", "ref")              # left out of a record's own hash
TARGET_KEYS = ("target", "target_by", "target_why")         # and these of each measure


class Chain:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.data, problems = checks.load_chain(self.folder)
        self.roles, more = checks.load_roles(self.folder)
        problems += more
        try:
            if not self.folder.is_dir():
                raise Refused("no such strategy folder")
            self.manifest = sources.load_manifest(self.folder)
            written = self._recite()
            problems += checks.chain_problems(self.data, self.roles)
            problems += grounding.problems(self.data, self.manifest, self.folder)
        except Refused as error:
            written = {}
            problems += checks.chain_problems(self.data, self.roles)
            self.manifest = {"sources": []}
            problems.append(f"sources: {error}")
        self.problems = problems
        self._records, self._kinds = {}, {}
        for kind in KINDS:
            for record in self.data[kind]:
                rid = checks.record_id(record)
                if rid:
                    self._records.setdefault(rid, record)
                    self._kinds.setdefault(rid, kind)
        self._raw = {rid: written.get(rid, record) for rid, record in self._records.items()}
        authors = {}                    # (child, parent): who declared it; a person's word outranks a model's
        for child, parent, author in checks.declarations(self.data):
            if child in self._records and parent in self._records:
                if (child, parent) not in authors or by_model(authors[child, parent]):
                    authors[child, parent] = author
        self.link_authors = authors
        self._parents = {rid: sorted({p for c, p in authors if c == rid}, key=sort_key) for rid in self._records}
        self._parents_v1 = {rid: self._declared_v1(rid) for rid in self._records}
        self._children = {rid: [] for rid in self._records}
        for rid in sorted(self._records, key=sort_key):
            for parent in self._parents[rid]:
                self._children[parent].append(rid)
        self._own, self._hashes, self._hashes_v1, self._sources = {}, {}, {}, {}
        self._by_people = {node: [p for p in parents if not by_model(self.link_authors[node, p])]
                           for node, parents in self._parents.items()}
        self.warnings = checks.chain_warnings(self.data) + documents.mismatches(self)

    def _recite(self):
        """Apply records/recite.toml to each record's `at`, only where the new lines hold the same words as the old
        ones; {ID: the record as its file has it} for those moved."""
        moved = {(e["id"], e["from"]): e["to"]
                 for e in sources.read_records(self.folder, "recite", documents.RECITE_KEYS)}
        if not moved:
            return {}
        span = sources.reader(self.folder, self.manifest)

        def holds(record, old, new):
            try:
                return documents.same_words(record, span(old), span(new))
            except Refused:
                return False

        written = {}
        for kind in KINDS:
            for number, record in enumerate(self.data[kind]):
                rid, at = checks.record_id(record), []
                for locator in checks.strings(record.get("at")):
                    seen = {locator}
                    while (rid, locator) in moved and moved[rid, locator] not in seen \
                            and holds(record, locator, moved[rid, locator]):
                        locator = moved[rid, locator]
                        seen.add(locator)
                    at.append(locator)
                if at != checks.strings(record.get("at")):
                    written[rid] = record
                    self.data[kind][number] = {**record, "at": at}
        return written

    def _declared_v1(self, rid):
        key = checks.LINKS.get(self._kinds[rid])
        if key is None:
            return []
        return sorted({p for p in checks.strings(self._records[rid].get(key)) if p in self._records}, key=sort_key)

    def ids(self, kind=None):
        return sorted((r for r in self._records if kind in (None, self._kinds[r])), key=sort_key)

    def record(self, rid):
        if rid not in self._records:
            hint = ", ".join(nearest(str(rid), self._records)) or "the chain is empty"
            raise Refused(f"unknown id {checks.show(rid)}; nearest: {hint}")
        return self._records[rid]

    def kind(self, rid):
        self.record(rid)
        return self._kinds[rid]

    def parents(self, rid):
        self.record(rid)
        return list(self._parents[rid])

    def parents_v1(self, rid):
        """The parents the first scheme knew: supports and creates."""
        self.record(rid)
        return list(self._parents_v1[rid])

    def children(self, rid):
        self.record(rid)
        return list(self._children[rid])

    def _walk(self, rid, links):
        """Everything reached from rid, level by level, sorted by ID within a level."""
        self.record(rid)
        out, level, seen = [], [rid], {rid}
        while level:
            level = sorted({n for node in level for n in links[node]} - seen, key=sort_key)
            seen.update(level)
            out += level
        return out

    def ancestors(self, rid):
        return self._walk(rid, self._parents)

    def descendants(self, rid):
        return self._walk(rid, self._children)

    def subtree(self, rid):
        return [rid, *self.descendants(rid)]

    def _source_sha256(self, source_id):
        if source_id not in self._sources:
            try:
                entry = sources.entry_of(self.manifest, source_id)
                self._sources[source_id] = hashlib.sha256(sources.stored_bytes(self.folder, entry)).hexdigest()
            except Refused:
                self._sources[source_id] = "missing"
        return self._sources[source_id]

    def _cited(self, record):
        found = {}
        for locator in checks.strings(record.get("at")) + [m.get("target_by") for m in checks.tables(record, "measure")]:
            match = sources.LOCATOR.fullmatch(locator) if isinstance(locator, str) else None
            if match:
                found[f"S{match[1]}"] = self._source_sha256(f"S{match[1]}")
        return found

    def sha256_v1(self, rid):
        return self.sha256(rid)

    def _cited_texts(self, record):
        """The folded text of each cited span of a derived record."""
        span = sources.reader(self.folder, self.manifest)
        out = []
        for locator in checks.strings(record.get("at"))[:checks.MAX_LIST]:
            try:
                out.append(grounding.fold(span(locator)))
            except Refused:
                out.append("missing")
        return sorted(out)

    def sha256(self, rid):
        """The record's own hash: what a confirmation names."""
        if rid not in self._own:
            self._own[rid] = self._hash_own(rid)
        return self._own[rid]

    def _hash_own(self, rid):
        record = {key: value for key, value in self.record(rid).items() if key not in NOT_OWN}
        measures = record.get("measure")
        if isinstance(measures, list):                      # sorted again: a target must not decide the order
            record["measure"] = sorted(({k: v for k, v in m.items() if k not in TARGET_KEYS} if isinstance(m, dict)
                                        else m for m in measures), key=canonical)
        body = {"own": record}
        if record.get("derived") is True:
            body["cited"] = self._cited_texts(self.record(rid))
        return sha256(body)

    def sha256_v1(self, rid):
        """The hash of the first scheme: the record, everything above it and the sources it cites."""
        self.record(rid)
        # parents first, without recursion; a record on a cycle (already refused by the checks) counts as it stands
        stack, opened = [rid], set()
        while stack:
            node = stack[-1]
            waiting = [p for p in self._parents_v1[node] if p not in self._hashes_v1 and p not in opened]
            if node not in self._hashes_v1 and waiting and node not in opened:
                opened.add(node)
                stack += waiting
                continue
            stack.pop()
            if node not in self._hashes_v1:
                record = self._raw[node]
                self._hashes_v1[node] = sha256({"record": record, "sources": self._cited(record),
                                             "above": sorted(self._hashes_v1.get(p, "cycle") for p in self._parents_v1[node])})
        return self._hashes_v1[rid]

    def problems_of(self, rid):
        """The problems that stop rid: those naming it or anything a person declared above it, and those naming no
        record."""
        self.record(rid)
        mine = {rid, *self._walk(rid, self._by_people)}
        return [p for p in self.problems if p.partition(":")[0] in mine or p.partition(":")[0] not in self._records]
