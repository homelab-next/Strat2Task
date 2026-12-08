"""`s2t catalogue --json`: the records of the chain as a library-catalogue/1, so that a neighbour can check a reference to one.

An item's `sha256` covers the record's CONTENT only (chain.sha256, the hash a confirmation names), never whether anyone confirmed
it: confirming a record changes its `state` and `status` and leaves its `sha256`, so no pointer to it goes stale. `content_sha256`
is the family's hash of the document without itself and `taken`, so it moves when a state does; a pointer should name the item.
"""

from . import __version__, contract, render, status
from .model import CHAIN_STATUS, KINDS, SCHEMAS, sha256
from .phase_input import CONFIRMED


def build(folder, chain):
    held = status.records(folder)
    items = []
    for kind in KINDS:
        for rid in chain.ids(kind):
            word = status.of(chain, held, rid)
            items.append({"id": rid, "kind": kind, "title": chain.record(rid)["statement"][:300],
                          "sections": list(render.RECORD_SECTIONS), "status": word,
                          "sha256": chain.sha256(rid), "state": "confirmed" if word in CONFIRMED else "suggested"})
    doc = {"schema": SCHEMAS["catalogue"], "library": contract.TOKEN, "version": __version__, "items": items,
           "vocab": {"kinds": list(KINDS), "state": ["suggested", "confirmed"], "status": list(CHAIN_STATUS)}}
    doc["content_sha256"] = sha256(doc)
    return {key: doc[key] for key in sorted(doc)}
