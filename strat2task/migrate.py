"""From confirmations of the first scheme to a record's own hash and its links, exactly.

Under the first scheme a person confirmed a record together with everything above it. So an entry that names the
record's current first-scheme hash says: this record, and its link to each of its parents, as they are now. Any other
entry was already stale and is left as it is. A review is carried over by the same rule. status.records reads an
unmigrated folder through this same conversion, so nothing changes until, or after, it is written.
"""

from pathlib import Path

from . import confirm, links
from .chain import Chain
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
            link = {"child": rid, "parent": parent, "child_sha256": mine, "parent_sha256": chain.sha256(parent),
                    "by": by, "date": entry["date"], "migrated": True}
            if links.identity(link) not in linked:
                linked.add(links.identity(link))
                out["link"].append(link)
    same = ("id", "sha256", "by", "date", "verdict", "notes")
    seen = {tuple(e[k] for k in same) for e in reviews}
    for entry in reviews:
        if "migrated" not in entry and exact(entry):
            new = {**entry, "sha256": chain.sha256(entry["id"]), "migrated": True}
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
