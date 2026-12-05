"""The terminal over the queue of questions: it shows, reads a key and calls. It decides nothing.

What is open, who may answer, which values fit and which groups may be answered at once are all the library's
(questions.py, answers.py), where a web page or any other host finds the same. Whether there is a terminal is the
command line's to check; here input and output are only the two functions given.
"""

import unicodedata
from pathlib import Path

from . import answers, questions, sources, suggest, tomlout
from .model import SCHEMAS, Refused

KEYS = "[a]ccept [e]dit [s]kip [n]ot now [u]ndo [?] [q]uit"
WORDS = {"a": "accept", "s": "skip"}
SHEET = "s2t-sheet/1"
_READ = ("sources", "chain", "records", "catalogues")


def _printable(write):
    """write(), with every control or format character but a new line replaced: nothing from a file of the folder or
    from a sheet moves the cursor or hides a line of what a person is asked to agree to."""
    return lambda text: write("".join(c if c == "\n" or unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp", "Cs") else "\ufffd" for c in str(text)))


def _read(read):
    try:
        return read().strip()
    except EOFError:
        return None


def _show(item, group, write):
    write(f"\n{item['kind']} under {item['group']}: {len(group)} open")
    write(item["text"])
    for line in item["context"]:
        write(f"    {line}")
    write(KEYS + (" [A]ll of this group" if len(group) > 1 else ""))


def _edit(folder, item, by, date, read, write):
    """Ask for the new words or number until the library takes them; whether an answer was recorded."""
    if "edit" not in item["options"]:
        write("edit is not offered here; change the file itself, or accept or skip")
        for line in item["context"]:
            if line.startswith("to edit it:"):
                write(line)
        return False
    while True:
        write("new words or number (empty to go back):")
        value = _read(read)
        if not value:
            return False
        try:
            answers.answer(folder, item["key"], "edit", value, by, date)
            return True
        except Refused as error:
            write(f"refused: {error}")


def _all(folder, group, by, date, read, write):
    """List the group, take one empty line, accept them; how many were."""
    keys = [question["key"] for question in group][:questions.GROUP_CAP]
    try:
        chosen = answers.plan_batch(folder, keys, by)
    except Refused as error:
        write(f"refused: {error}")
        return 0
    for question in chosen:
        write(f"  {question['text']}")
    write(f"press Enter to accept these {len(chosen)}, anything else to leave them:")
    if _read(read) != "":
        return 0
    return len(answers.batch(folder, keys, by, date))


def run(folder, by, date, read, write, kinds=None, under=None, limit=None):
    """Ask until nothing is left, the limit is reached or the person quits: {"answered", "left"}."""
    folder, write = Path(folder), _printable(write)
    answers.person(folder, by)
    state = questions.queue(folder, kinds, under)
    write(f"{state['answered']} answered, {state['left']} left")
    later, given, handled = set(), 0, 0
    while limit is None or handled < limit:
        found = questions.queue(folder, kinds, under)["questions"]
        found = [question for question in found if question["key"] not in later]
        if not found:
            break
        item = found[0]
        group = [q for q in found if (q["kind"], q["group"]) == (item["kind"], item["group"])]
        _show(item, group, write)
        key = _read(read)
        done = 0
        try:
            if key is None or key == "q":
                break
            if key in WORDS:
                answers.answer(folder, item["key"], WORDS[key], "", by, date)
                done = 1
            elif key == "e":
                done = int(_edit(folder, item, by, date, read, write))
            elif key == "n":
                later.add(item["key"])
                handled += 1
            elif key == "u":
                write(answers.undo(folder, by))
                given -= 1
            elif key == "?":
                found = questions.details(folder, item["key"])
                for one in found["trace"]:
                    label = f" [{one['label']}]" if one["label"] else ""
                    write(f"  {one['id']} {one['kind']} ({one['status']}){label}: {one['statement']}")
                for line in found["lines"]:
                    text = line["text"].replace("\n", "\n      ")        # a quoted line never starts at the margin
                    write(f"  {line['locator']}: {text}")
            elif key == "A":
                done = _all(folder, group, by, date, read, write)
            else:
                write(f"type one of: {KEYS}")
        except Refused as error:
            write(f"refused: {error}")
        given += done
        handled += done
    left = questions.queue(folder, kinds, under)["left"]
    write(f"\n{given} answered now, {left} left")
    return {"answered": given, "left": left}


def sheet(folder, path):
    """Write the open questions as a TOML sheet, each with an empty answer, to a file of the person's; the entries."""
    folder, path = Path(folder), Path(path)
    where, data = path.resolve(), folder.resolve()
    if where.parent == data and where.suffix in (".toml", ".json") or any(data / name in where.parents
                                                                           for name in _READ):
        raise Refused("the sheet is not written over a file the folder is read from")
    entries = [{"key": q["key"], "kind": q["kind"], "subjects": q["subjects"], "text": q["text"],
                "context": q["context"], "options": q["options"], "suggested": q["suggested"] or "", "answer": ""}
               for q in questions.queue(folder)["questions"]]
    head = ("# Fill each answer with a (accept), s (skip), the new words or number, or leave it empty.\n"
            "# Then: s2t ask --apply <this file>\n")
    text = head + tomlout.dumps({"schema": SHEET, **({"question": entries} if entries else {})})
    sources.write_text(path, text)
    return entries


def apply(folder, path, by, date, read, write):
    """Show what a filled sheet would do, take one y, then do it: {"applied", "not_open", "refused"} counts."""
    write = _printable(write)
    data = suggest.parse(Path(path))
    if data.get("schema", SHEET) not in (SHEET, SCHEMAS["chain"]) or not isinstance(data.get("question"), list):
        raise Refused("not a sheet that s2t ask --sheet wrote")
    found = answers.review_sheet(folder, data["question"], by)
    for item in found["items"]:
        value = f" {item['value']}" if item["value"] else ""
        write(f"  {item['answer']}{value}: {item['question']}")
    for key in found["not_open"]:
        write(f"not open now, left out: {key}")
    for one in found["refused"]:
        write(f"left out: {one['key']}: {one['why']}")
    counts = found["counts"]
    write(f"{counts['accept']} accept, {counts['edit']} edit, {counts['skip']} skip, as {by}")
    result = {"applied": 0, "not_open": len(found["not_open"]), "refused": len(found["refused"])}
    if not found["items"]:
        return result
    write("type y to apply:")
    if _read(read) != "y":
        write("nothing applied")
        return result
    done = answers.apply_sheet(folder, data["question"], by, date)
    for one in done["refused"]:
        write(f"left out: {one['key']}: {one['why']}")
    return {"applied": len(done["applied"]), "not_open": len(done["not_open"]), "refused": len(done["refused"])}
