"""A strategy folder loaded and checked: records, the links upward, and each record's hash.

A record's hash covers the record, the hashes of everything it supports or creates (so a change above is a change
here) and the SHA-256 of every source it cites, read as the file is now.
"""

import hashlib
from pathlib import Path

from . import checks, grounding, sources
from .model import KINDS, Refused, nearest, sha256, sort_key


class Chain:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.data, problems = checks.load_chain(self.folder)
        self.roles, more = checks.load_roles(self.folder)
        problems += more
        problems += checks.chain_problems(self.data, self.roles)
        try:
            if not self.folder.is_dir():
                raise Refused("no such strategy folder")
            self.manifest = sources.load_manifest(self.folder)
            problems += grounding.problems(self.data, self.manifest, self.folder)
        except Refused as error:
            self.manifest = {"sources": []}
            problems.append(f"sources: {error}")
        self.problems = problems
        self.warnings = checks.chain_warnings(self.data)
        self._records, self._kinds = {}, {}
        for kind in KINDS:
            for record in self.data[kind]:
                rid = checks.record_id(record)
                if rid:
                    self._records.setdefault(rid, record)
                    self._kinds.setdefault(rid, kind)
        self._parents = {rid: self._linked(rid) for rid in self._records}
        self._children = {rid: [] for rid in self._records}
        for rid in sorted(self._records, key=sort_key):
            for parent in self._parents[rid]:
                self._children[parent].append(rid)
        self._hashes, self._sources = {}, {}

    def _linked(self, rid):
        kind = self._kinds[rid]
        if kind not in checks.LINKS:
            return []
        key = checks.LINKS[kind][0]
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

    def sha256(self, rid):
        """The hash a confirmation names."""
        self.record(rid)
        # parents first, without recursion; a record on a cycle (already refused by the checks) counts as it stands
        stack, opened = [rid], set()
        while stack:
            node = stack[-1]
            waiting = [p for p in self._parents[node] if p not in self._hashes and p not in opened]
            if node not in self._hashes and waiting and node not in opened:
                opened.add(node)
                stack += waiting
                continue
            stack.pop()
            if node not in self._hashes:
                record = self._records[node]
                self._hashes[node] = sha256({"record": record, "sources": self._cited(record),
                                             "above": sorted(self._hashes.get(p, "cycle") for p in self._parents[node])})
        return self._hashes[rid]

    def problems_of(self, rid):
        """The problems that stop rid: those naming it or anything above it, and those naming no record."""
        mine = {rid, *self.ancestors(rid)}
        return [p for p in self.problems if p.partition(":")[0] in mine or p.partition(":")[0] not in self._records]
