"""The queue of questions: computed from the folder, read-only, and everything a screen needs as plain data."""

import json
import unittest

import support
from test_cli_chain import run

from strat2task import questions, status
from strat2task.chain import Chain
from strat2task.model import Refused


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Queue(unittest.TestCase):
    def of(self, folder, **kwargs):
        return questions.queue(folder, **kwargs)["questions"]

    def test_the_four_questions_of_the_design_in_order(self):
        folder = support.design_1110(self)
        found = self.of(folder)
        self.assertEqual([(q["kind"], q["subjects"]) for q in found],
                         [("parent", ["E-03"]), ("link", ["T-06", "E-03"]),
                          ("target", ["E-02", "benign-explained-per-week"]), ("conflict", ["C-01"])])
        self.assertEqual([q["options"] for q in found],
                         [["accept", "edit", "skip"], ["accept", "skip"], ["accept", "edit", "skip"],
                          ["accept", "edit", "skip"]])
        self.assertEqual([q["suggested"] for q in found][2:], ["5", "O-01"])
        self.assertEqual(found[2]["why"], "one a working day")
        self.assertTrue(all(len(q["key"]) == 16 and q["text"] and q["context"] for q in found))
        for question in found:                          # a model's words are labelled
            self.assertIn("model:local-example", question["text"] + " ".join(question["context"]), question["kind"])
        self.assertEqual(self.of(folder, kinds=["target"]), found[2:3])
        self.assertEqual([q["kind"] for q in self.of(folder, under="E-03")], ["parent", "link"])
        self.assertEqual(self.of(folder, limit=1), found[:1])
        self.assertEqual(questions.queue(folder, limit=1)["left"], 4)
        chain = Chain(folder)
        self.assertEqual(questions.open(chain, status.records(folder), []), found)

    def test_what_is_still_to_confirm(self):
        folder = support.design_1110(self, confirm=[*support.CONFIRMED, "O-02", "T-06"])
        found = [(q["kind"], q["subjects"]) for q in self.of(folder, kinds=["confirm", "link"])]
        self.assertEqual(found, [("link", ["T-06", "E-03"]), ("confirm", ["T-05"])])
        (confirm,) = self.of(folder, kinds=["confirm"])
        self.assertIn("chain/task.toml:", " ".join(confirm["context"]))

    def test_thirty_under_one_objective(self):
        data = support.example()
        effect = {k: v for k, v in data["chain"]["effect"][0].items() if k != "measure"}
        data["chain"]["effect"] += [dict(effect, id=f"E-{n}", measure=data["chain"]["effect"][0]["measure"])
                                    for n in range(10, 40)]
        folder = support.confirm_example(support.folder_in(self, chain=data["chain"]),
                                         [*support.CONFIRMED, "T-05"])
        found = questions.queue(folder, kinds=["confirm"])
        self.assertEqual(found["left"], 30)
        self.assertEqual([(g["kind"], g["group"], len(g["shown"]), g["more"]) for g in found["groups"]],
                         [("confirm", "O-01", 20, 10)])
        code, out, err = run("--data", folder, "questions", "--kind", "confirm")
        self.assertEqual(code, 0, err)
        self.assertIn("20 shown, 10 more", out)

    def test_details(self):
        folder = support.design_1110(self)
        key = self.of(folder)[3]["key"]
        found = questions.details(folder, key)
        self.assertEqual([one["id"] for one in found["trace"]][:2], ["O-01", "S-01"])
        self.assertIn({"locator": "S2:L4", "text": support.SOURCE2.splitlines()[3]}, found["lines"])
        json.dumps(found)

    def test_reading_is_all_the_command_does(self):
        folder = support.design_1110(self)
        before = files(folder)
        first = run("--data", folder, "questions", "--json")
        self.assertEqual(first[0], 0, first[2])
        self.assertEqual(run("--data", folder, "questions", "--json"), first)
        found = json.loads(first[1])
        self.assertEqual((found["command"], found["private"], found["data"]), ("questions", True,
                                                                              questions.queue(folder)))
        self.assertEqual(run("--data", folder, "questions")[0], 0)
        self.assertEqual(files(folder), before)

    def test_a_chain_that_fails_its_checks_is_refused_not_crashed(self):
        folder = support.design_1110(self)
        path = folder / "chain" / "objective.toml"
        text = path.read_text(encoding="utf-8")
        path.write_text("".join(line for line in text.splitlines(True) if not line.startswith("statement")),
                        encoding="utf-8")
        with self.assertRaises(Refused):
            questions.queue(folder)
        for argv in (["questions"], ["documents"], ["recite"], ["list"]):
            with self.subTest(argv=argv):
                self.assertIn(run("--data", folder, *argv)[0], (0, 1))


if __name__ == "__main__":
    unittest.main()
