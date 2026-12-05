"""From confirmations of older schemes to today's, exactly.

Under the first scheme a person confirmed a record together with everything above it. So an entry that names the
record's current first-scheme hash says: this record, and its link to each of its parents, as they are now. Any other
entry was already stale and is left as it is. A review is carried over by the same rule. status.records reads an
unmigrated folder through this same conversion, so nothing changes until, or after, it is written. The first scheme
covered targets, so nothing is added to what the person said.

Scheme 2 covered a record's words and no target. Where no target counts, its hash is today's and its entries count as
they are. Where one does, nobody ever confirmed it: such an entry counts for nothing until that person carries it
(pending, carry), seeing the targets as they are now; only an entry that names the record's current wording is offered.
Links name the wording in both schemes and need no conversion.
"""

from pathlib import Path

from . import confirm, links
from .chain import Chain
from .model import Refused, sort_key
from .sources import write_records


def plan(folder):
    """{"confirm", "link", "review": the entries the conversion adds that the folder does not yet hold}."""
    old = [e for e in confirm.entries(folder) if "scheme" not in e]
    reviews = confirm.reviews(folder)
    out = {"confirm": [], "link": [], "review": []}
    if not old and all("migrated" in e for e in reviews):
        return out
    chain = Chain(folder)
    ids = set(chain.ids())

    def exact(entry):
        return entry["id"] in ids and entry["sha256"] == chain.sha256_v1(entry["id"])

    have = {(e["id"], e["sha256"], e["by"]) for e in confirm.entries(folder)}
    linked = {links.identity(e) for e in links.read(folder)}
    for entry in old:
        if not exact(entry):
            continue
        rid, by = entry["id"], entry["by"]
        mine = chain.sha256(rid)
        if (rid, mine, by) not in have:
            have.add((rid, mine, by))
            out["confirm"].append({**entry, "sha256": mine, "scheme": confirm.SCHEME, "migrated": True})
        for parent in chain.parents_v1(rid):
            link = {"child": rid, "parent": parent, "child_sha256": chain.wording_sha256(rid),
                    "parent_sha256": chain.wording_sha256(parent), "by": by, "date": entry["date"], "migrated": True}
            if links.identity(link) not in linked:
                linked.add(links.identity(link))
                out["link"].append(link)
    same = ("id", "sha256", "by", "date", "verdict", "notes")
    seen = {tuple(e[k] for k in same) for e in reviews}
    for entry in reviews:
        if "migrated" not in entry and exact(entry):
            new = {**entry, "sha256": chain.sha256(entry["id"]), "scheme": confirm.SCHEME, "migrated": True}
            if tuple(new[k] for k in same) not in seen:
                out["review"].append(new)
    return out


def run(folder):
    """Write the conversion; one line per entry written. A second run writes nothing."""
    folder = Path(folder)
    found = plan(folder)
    lines = [f"confirmation of {e['id']} by {e['by']}" for e in found["confirm"]]
    lines += [f"link {e['child']} -> {e['parent']} by {e['by']}" for e in found["link"]]
    lines += [f"review of {e['id']} by {e['by']}" for e in found["review"]]
    if found["confirm"]:
        write_records(folder, "confirm", found["confirm"] + confirm.entries(folder))
    if found["link"]:
        write_records(folder, links.FILE, found["link"] + links.read(folder), table="link")
    if found["review"]:
        write_records(folder, "review", found["review"] + confirm.reviews(folder))
    return lines


def pending(folder, by=None):
    """The entries of scheme 2 that a person (by, else anyone) could carry onto targets they did not cover:
    [{"what": "confirmation" | "review", "id", "by", "date", "targets", "entry": what carry would write}]."""
    folder = Path(folder)
    chain = Chain(folder)
    ids = set(chain.ids())
    converted = plan(folder)
    held = {"confirmation": converted["confirm"] + confirm.entries(folder),
            "review": converted["review"] + confirm.reviews(folder)}
    out = []
    for what, entries in held.items():
        # whoever has since confirmed or reviewed the record with its targets covered is not offered the older one
        since = {(e["id"], e["by"]) for e in entries if e.get("scheme") == confirm.SCHEME}
        latest = {}
        for entry in entries:
            rid = entry["id"]
            old = entry.get("scheme") == 2 if what == "confirmation" else "scheme" not in entry
            if not old or rid not in ids or (by is not None and entry["by"] != by) or chain.problems_of(rid):
                continue
            now = chain.sha256(rid)
            if entry["sha256"] != chain.wording_sha256(rid) or entry["sha256"] == now or (rid, entry["by"]) in since:
                continue
            try:
                if what == "confirmation":
                    confirm.may_confirm(chain.roles, entry["by"], chain.kind(rid))
                else:
                    confirm.person(chain.roles, entry["by"])
            except Refused:
                continue
            latest[rid, entry["by"]] = entry
        for (rid, who), entry in sorted(latest.items(), key=lambda one: (sort_key(one[0][0]), one[0][1])):
            new = {**entry, "sha256": chain.sha256(rid), "scheme": confirm.SCHEME}
            if what == "confirmation":
                new.pop("migrated", None)                       # so that undo of the answer behind it takes it too
                new["carried_from"] = entry["sha256"]
            out.append({"what": what, "id": rid, "by": who, "date": entry["date"],
                        "targets": chain.covered_targets(rid), "entry": new})
    return out


def line(one):
    """One entry of pending() as a person reads it."""
    targets = "; ".join(f"{measure}: {value} ({by})" for measure, value, by in one["targets"])
    return f"{one['what']} of {one['id']} by {one['by']} ({one['date']}): {targets}"


def carry(folder, by):
    """A person carries their own entries of scheme 2 onto the targets as they are now; what was carried. WHO THE
    PERSON IS comes from the host, as for answers: it must have signed them in and shown them pending(folder, by)."""
    folder = Path(folder)
    confirm.person(Chain(folder).roles, by)
    found = pending(folder, by)
    for name, what, read in (("confirm", "confirmation", confirm.entries), ("review", "review", confirm.reviews)):
        new = [one["entry"] for one in found if one["what"] == what]
        if new:
            write_records(folder, name, read(folder) + new)
    return found
