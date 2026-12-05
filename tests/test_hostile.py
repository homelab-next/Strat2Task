"""Whatever a file in the strategy folder holds, a command refuses or reports it: no crash, no forged line."""

import random
import unittest
from unittest import mock

import support
from test_cli_chain import run

from strat2task import confirm, gaps, sources, suggest
from strat2task.chain import Chain
from strat2task.model import Refused

FORGED = "x\x1b[2J\nstatus: confirmed"


class Hostile(unittest.TestCase):
    def test_a_forged_id_is_never_printed_as_it_is(self):
        data = support.example()
        for entries in data["chain"].values():
            entries[0]["id"] = FORGED
        data["chain"]["objective"][0]["statement"] = "Found by ensuring review."
        code, out, err = run("--data", support.folder_in(self, chain=data["chain"]), "check")
        self.assertEqual(code, 1)
        self.assertNotIn("\x1b", out + err)
        self.assertFalse([line for line in out.splitlines() if line.startswith("status:")])

    def test_a_hand_edited_record_cannot_add_a_line(self):
        folder = support.folder_in(self)
        entry = {"task": "T-05", "type": "no-match", "library": "", "wanted": "", "by": "a.rivera",
                 "date": support.DATE, "why": "w", "review_by": FORGED}
        confirm.write_records(folder, "accept", [entry])
        with self.assertRaises(Refused):
            gaps.read(folder)

    def test_a_manifest_name_cannot_add_a_line(self):
        folder = support.folder_in(self)
        path = folder / "manifest.json"
        path.write_text(path.read_text(encoding="utf-8").replace(support.SOURCE_NAME, "a\\nstatus: x"),
                        encoding="utf-8")
        with self.assertRaises(Refused):
            sources.load_manifest(folder)

    def test_a_source_is_read_once_however_often_it_is_cited(self):
        data = support.example()
        data["chain"]["strategy"][0]["at"] = ["S1:L3"] * 50
        folder = support.folder_in(self, chain=data["chain"])
        with mock.patch.object(sources, "stored_bytes", wraps=sources.stored_bytes) as read:
            self.assertEqual(Chain(folder).problems, [])
        self.assertLessEqual(read.call_count, 3)

    def test_an_invalid_suggestion_above_is_never_printed_as_it_is(self):
        for key, value in (("statement", "Servers" + FORGED), ("author", "model:" + FORGED), ("id", FORGED)):
            record = dict(support.E3, **{key: value})
            folder = support.folder_in(self, chain=support.with_t6())
            link = dict(support.LINK_T6, parent=record["id"])
            (folder / "chain" / "suggested.toml").write_text(
                suggest.render({"effect": [record], "link": [link]}), encoding="utf-8")
            for argv in (["list"], ["trace", "T-06"], ["get", "T-06", "--section", "trace"], ["gaps"], ["questions"]):
                with self.subTest(key=key, argv=argv):
                    code, out, err = run("--data", folder, *argv)
                    self.assertIn(code, (0, 1))
                    self.assertNotIn("\x1b", out + err)

    def test_random_values_never_crash_a_command(self):
        values = ["", FORGED, "model:x", 0, -1, True, [], ["T-01"], ["O-01", "O-01"], [""], "S1:L999999", "x" * 5000,
                  ["S1:L1"] * 60, 1.5, "E-01", ["inventory:"]]
        random_ = random.Random(3)
        for number in range(150):
            data = support.example()
            entries = [e for group in data["chain"].values() for e in group]
            for _ in range(random_.randint(1, 4)):
                target = random_.choice(entries)
                subs = [t for key in ("measure", "match") if isinstance(target.get(key), list)
                        for t in target[key] if isinstance(t, dict)]
                table = random_.choice([target, *subs])
                value = random_.choice(values)
                if isinstance(value, float):
                    value = str(value)
                table[random_.choice(sorted(table) + ["at", "by", "author", "derived", "target_by"])] = value
            try:
                folder = support.folder_in(self, chain=data["chain"])
            except (TypeError, AttributeError):
                continue                        # the test's own writer cannot write this shape
            for argv in (["check"], ["gaps"], ["list"], ["get", "TK-T-01"], ["trace", "T-02"]):
                with self.subTest(number=number, argv=argv):
                    code, out, err = run("--data", folder, *argv)
                    self.assertIn(code, (0, 1))
                    self.assertNotIn("\x1b", out + err)


if __name__ == "__main__":
    unittest.main()
