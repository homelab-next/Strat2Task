"""A seeded fuzz of hostile inputs: whatever `phase` is handed, it answers with a document and exit 0 or 3, never a traceback, and the
document passes the checks. S2T_FUZZ sets the number of rounds (default 120); the seed is the round's number, so a failure replays."""

import contextlib
import io
import json
import os
import random
import unittest

import phase_support as s
from phase_support import Case, HUB_THERE, complete, flat, rec, whole_chain, write
from strat2task import cli, phase_input
from strat2task.spine import phasedoc, records, registry as spine_registry

ROUNDS = int(os.environ.get("S2T_FUZZ", "120"))
NASTY = ["", " ", "\u200b", "x\x1b[2J", "a\nb", "/etc/hosts", "~/work", "C:" + "\\Users\\x", "file:///x", "2026-12-10T09:00:00Z", "12:30:45",
         "deadbeef12345678", "\ud800", "\u202e", "a" * 500, "| x |", "```", "## 6. What changed", "### Proposed, not applied", "<script>", "T-01", "ln-aaaaaaaaaaaa",
         "person:x", "\\", "\x00", "'; drop", "𝕏", "../../x", "a/b", "\u00a0\u00a0"]


def blob(rng):
    return bytes(rng.randrange(256) for _ in range(rng.randrange(0, 200)))


def put(folder, name, text):
    """A file with whatever the text holds, a lone surrogate included."""
    path = folder / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8", "surrogatepass"))
    return path


def junk(rng):
    kind = rng.randrange(8)
    if kind == 0:
        return rng.choice(NASTY)
    if kind == 1:
        return rng.choice(NASTY)
    if kind == 2:
        return rng.randrange(-10**12, 10**12)
    if kind == 3:
        return [junk(rng) for _ in range(rng.randrange(0, 4))]
    if kind == 4:
        return {rng.choice(NASTY): junk(rng) for _ in range(rng.randrange(0, 4))}
    if kind == 5:
        return rng.choice([None, True, False])
    return rng.choice(NASTY)


def mutate(rng, value, depth=0):
    """A copy of a JSON value with some of it replaced by hostile things."""
    if isinstance(value, dict):
        out = {k: mutate(rng, v, depth + 1) for k, v in value.items() if rng.random() > 0.05}
        if rng.random() < 0.1:
            out[rng.choice(NASTY)] = junk(rng)
        return out
    if isinstance(value, list):
        return [mutate(rng, v, depth + 1) for v in value]
    if rng.random() < 0.12:
        return junk(rng)
    return value


class Fuzz(Case):
    def one(self, seed):
        rng = random.Random(seed)
        work = self.tmp()
        inputs = []
        recs = whole_chain() + [rec("O-02", "objective", "Another.", ["S-01"]), rec("T-02", "task", "Another task.", ["E-01", "O-01"], kind=["hunt"])]
        folder = work / "records"
        folder.mkdir()
        for r in recs:
            body = {"schema": phase_input.RECORD, "status": "confirmed", "suggested": False, **r}
            body = mutate(rng, body) if rng.random() < 0.6 else body
            put(folder, f"{r['id']}.json", json.dumps(body, ensure_ascii=rng.random() < 0.5, sort_keys=True))
        inputs.append(folder)
        # the text ends in a newline: HUB's reader (inputs.py) takes a text file with none for a broken document, its checker (lint.py)
        # for text (docs/notes.md, "Following revision 3")
        text = put(work, "guidance.txt", "\n".join(rng.choice(NASTY + ["A line of guidance."]) for _ in range(rng.randrange(0, 8))) + "\n")
        inputs.append(text)
        for n in range(rng.randrange(0, 4)):
            kind = rng.choice(["proposal", "decision", "outcome", "issue", "junk", "toml", "catalogue", "doc"])
            name = f"{kind}-{n}"
            if kind == "junk":
                put(work, name + rng.choice([".bin", ".json", ".toml", ".md", ""]), blob(rng) if rng.random() < 0.5 else str(junk(rng)))
            elif kind == "toml":
                put(work, name + ".toml", rng.choice(NASTY) + "\n[x\n")
            elif kind == "catalogue":
                body = {"schema": "library-catalogue/1", "library": rng.choice(["hunt", "learn", "nope", "attackhunt"]), "version": "1", "content_sha256": "0" * 64,
                        "items": [mutate(rng, {"id": "T1", "kind": "k", "title": "t", "sections": [], "status": None, "sha256": "0" * 64}) for _ in range(rng.randrange(0, 3))], "vocab": {}}
                put(work, name + ".json", json.dumps(mutate(rng, body)))
            elif kind == "doc":
                base = phasedoc.parse(s.document(self, [folder], made_at=s.T1)[0])[0]
                path = put(work, f"S2T_{n}.md", phasedoc.render(base))
                if rng.random() < 0.5:
                    path.write_text(path.read_text(encoding="utf-8").replace('"library":"s2t"', '"library":"s2x"', 1) if rng.random() < 0.5 else
                                    path.read_text(encoding="utf-8").replace("## 3.", "## 3. edited", 1), encoding="utf-8")
            else:
                form = records.form(kind, library="s2t", id="T-01", sha256="0" * 64, file="guidance.txt", text=rng.choice(NASTY), phase="s2t")
                form = form.replace('""', json.dumps(rng.choice(NASTY)), rng.randrange(0, 4))
                if kind == "decision":          # an ID that is no plain token cannot be read back by any module (the contract is silent)
                    form = "\n".join(f'id = "dec-{n}"' if line.startswith("id = ") else line for line in form.split("\n"))
                put(work, name + ".toml", form)
        for path in work.iterdir():
            if path.name.startswith(("junk", "proposal", "decision", "outcome", "issue", "toml", "catalogue", "S2T_")):
                inputs.append(path)
        rng.shuffle(inputs)
        return work, inputs

    def run_one(self, seed):
        work, inputs = self.one(seed)
        out, err = io.StringIO(), io.StringIO()
        out_dir = self.tmp()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["phase", *map(str, inputs), "--case", "C-1", "--made-at", s.T2, "--out", str(out_dir)])
        self.assertIn(code, (0, 3), (seed, err.getvalue()[:300]))
        path = out_dir / phasedoc.file_name("s2t", s.T2)
        data, notes = phasedoc.parse(path)
        self.assertIsNotNone(data, (seed, notes))
        self.assertEqual(data["sha256"], phasedoc.data_hash(data), seed)
        self.assertEqual(code, phasedoc.exit_code(data), seed)
        problems, notes = phasedoc.check(path, [str(i) for i in inputs] if False else None, registry=spine_registry.default())
        self.assertEqual(problems, [], seed)
        return path, inputs, data

    def test_whatever_it_is_handed_it_answers_with_a_document_that_passes_its_own_check(self):
        for seed in range(ROUNDS):
            with self.subTest(seed=seed):
                self.run_one(seed)

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_and_the_independent_checker_finds_no_problem_alone_or_with_the_inputs(self):
        for seed in range(0, ROUNDS, max(1, ROUNDS // 12)):
            with self.subTest(seed=seed):
                path, inputs, data = self.run_one(seed)
                problems, notes, text = s.lint(path)
                self.assertEqual(problems, [], (seed, text))
                problems, notes, text = s.lint(path, *inputs)
                self.assertEqual(problems, [], (seed, text))

    def test_the_same_hostile_inputs_give_the_same_bytes_in_any_order(self):
        for seed in range(0, ROUNDS, 6):
            with self.subTest(seed=seed):
                work, inputs = self.one(seed)
                a = s.inproc(*inputs, "--made-at", s.T1, "--json")
                b = s.inproc(*reversed(inputs), "--made-at", s.T1, "--json")
                self.assertEqual(a, b, seed)


if __name__ == "__main__":
    unittest.main()
