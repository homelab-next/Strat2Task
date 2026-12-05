"""What stops an invented statement: a quote is checked against the cited lines, an assertion needs a person's name, a
target needs a source that holds its number or a person who owns it, and a model gets neither of the last two.

All of it is code over the text of the cited lines; nothing in a source can instruct it.
"""

import re

from . import sources
from .checks import MAX_LIST, MODEL, PERSON, label, show, strings, tables
from .model import CAPS, KINDS, Refused

_QUOTES = str.maketrans({**dict.fromkeys("‘’‚‛", "'"), **dict.fromkeys("“”„‟", '"')})
_NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
_SOFT = "­"


def fold(text):
    """Case, runs of whitespace, straight and curly quotes, soft hyphens and words split at a line end."""
    text = re.sub(_SOFT + r"[ \t\r]*\n\s*", "", text).replace(_SOFT, "")
    text = re.sub(r"(?<=\w)[-‐][ \t\r]*\n\s*(?=\w)", "", text)
    return " ".join(text.translate(_QUOTES).casefold().split())


def _quoted(statement, text):
    """Whether the folded statement stands in the folded text, not cut inside a word or a number."""
    wanted = fold(statement)
    return bool(wanted) and re.search(r"(?<![^\W_])" + re.escape(wanted) + r"(?![^\W_])", fold(text)) is not None


def _person(value):
    return isinstance(value, str) and value.startswith("person:") and bool(PERSON.fullmatch(value[7:]))


def _author(value):
    return isinstance(value, str) and value.partition(":")[0] in ("person", "model") \
        and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", value.partition(":")[2]))


def _target_problems(measure, model, span, people):
    name = f"measure {show(measure.get('id', ''))}"
    target, by = measure.get("target"), measure.get("target_by")
    if target is None and by is None:
        return []
    if not isinstance(target, str):
        return [(f"{name}: target", "target_by is given without a target")]
    if not isinstance(by, str):
        return [(f"{name}: target_by", "a target needs the source line or the person it comes from")]
    if by.startswith("model:"):                             # a suggestion: labelled until a person answers
        return [] if MODEL.fullmatch(by) else [(f"{name}: target_by", "not model:<name>")]
    if by.startswith("person:"):
        if model:
            return [(f"{name}: target_by", "a model-authored record cannot give a person's target")]
        if not _person(by):
            return [(f"{name}: target_by", "not person:<name>")]
        return [] if by[7:] in people else [(f"{name}: target_by", f"{show(by[7:])} is not a person of roles.toml")]
    if not sources.LOCATOR.fullmatch(by):
        return [(f"{name}: target_by", "neither a source locator, person:<name> nor model:<name>")]
    try:
        text = span(by)
    except Refused as error:
        return [(f"{name}: target_by", str(error))]
    numbers = _NUMBER.findall(target)
    if not numbers or not set(numbers) <= set(_NUMBER.findall(text)):
        return [(f"{name}: target", f"the number of {show(target)} is not in {by}")]
    return []


def _record_problems(kind, record, span, people):
    """[(key, what)] of one record's basis."""
    out = []
    basis, at, by, author = (record.get(key) for key in ("basis", "at", "by", "author"))
    model = isinstance(author, str) and author.partition(":")[0].strip().lower() == "model"
    if author is not None and not _author(author):
        out.append(("author", "not person:<name> or model:<name>"))
    if kind == "strategy" and basis == "proposed":
        out.append(("basis", "a strategy is cited, asserted or inferred, never proposed"))
    if basis == "inferred":
        if not (isinstance(author, str) and MODEL.fullmatch(author)):
            out.append(("author", "an inferred record needs author = \"model:<name>\""))
        if at is not None:
            out.append(("at", "an inferred record cites nothing"))
    if basis == "asserted":
        if model:
            out.append(("basis", "a model-authored record cannot be asserted"))
        if not _person(by):
            out.append(("by", "an asserted record needs by = \"person:<name>\""))
        if at is not None:
            out.append(("at", "an asserted record cites nothing"))
    elif by is not None:
        out.append(("by", "only an asserted record has by"))
    if basis == "proposed" and author is None:
        out.append(("author", "a proposed record needs its author"))
    if record.get("derived") is True and basis != "cited":
        out.append(("derived", "only a cited record is derived"))
    spans = []
    cited = strings(at)[:MAX_LIST]
    for locator in cited if basis != "asserted" else []:
        try:
            spans.append(span(locator))
        except Refused as error:
            out.append(("at", f"{show(locator)}: {error}"))
    if basis == "cited":
        statement = record.get("statement")
        if not strings(at):
            out.append(("at", "a cited record needs its source lines"))
        elif isinstance(statement, str) and len(statement) <= CAPS["statement"] and len(spans) == len(cited):
            where = ", ".join(cited)[:100]
            if record.get("derived") is True and kind != "strategy":
                known = set(_NUMBER.findall("\n".join(spans)))
                out += [("statement", f"the number {number} is not in {where}")
                        for number in sorted(set(_NUMBER.findall(statement)) - known)]
            elif not any(_quoted(statement, text) for text in spans):
                out.append(("statement", f"not a literal quote of {where}"))
    for measure in tables(record, "measure"):
        out += _target_problems(measure, model, span, people)
    return out


def problems(chain, manifest, folder, roles):
    """The grounding problems of a loaded chain, in a fixed order."""
    out = []
    for entry in manifest.get("sources", []):
        why = sources.changed(folder, entry)
        if why:
            out.append(f"sources: {entry['id']}: {why}")

    span = sources.reader(folder, manifest)
    known = {entry["id"] for entry in manifest.get("sources", [])}
    for kind in KINDS:
        for record in chain[kind][:CAPS["records_per_kind"]]:
            name = label(record, kind)
            out += [f"{name}: {key}: {what}" for key, what in _record_problems(kind, record, span, roles["people"])]
            out += [f"{name}: ref: {show(one)} is not a source of the manifest"
                    for one in strings(record.get("ref")) if one not in known]
    return out
