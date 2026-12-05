"""Inside its own caps the tool answers in seconds: the chain and the records are read once per command."""

import time
import unittest
from unittest import mock

import support
from test_cli_chain import at_terminal, run

from strat2task import confirm, links, status
from strat2task.chain import Chain

MANY = 400                              # model.CAPS["records_per_kind"]


def many(count):
    """One strategy and `count` each of objective, effect and task, a chain under each objective."""
    objective = {"basis": "proposed", "author": "person:a.rivera"}
    chain = {"strategy": [support.CHAIN["strategy"][0]], "objective": [], "effect": [], "task": []}
    for number in range(1, count + 1):
        n = f"{number:04}"
        chain["objective"].append({"id": f"O-{n}", "supports": ["S-01"], "statement": "Persistence is found.",
                                   **objective})
        chain["effect"].append({"id": f"E-{n}", "supports": [f"O-{n}"], "kind": "desired",
                                "statement": "Every new scheduled task is known.", **objective,
                                "measure": [support._measure(f"unknown-{n}", "moe", "How many?", "a count", "0")]})
        chain["task"].append(support._task(f"T-{n}", "Hunt for scheduled-task persistence.", "PD-WRL-006", ["hunt"],
                                           support._measure("hunts-run", "mop", "Run?", "runs per week", "1"),
                                           [{"library": "hunt", "id": "T1053.005"}]))
        chain["task"][-1]["creates"] = [f"E-{n}"]
    return chain


class ReadOnce(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def loads(self, work):
        with mock.patch.object(Chain, "__init__", autospec=True, side_effect=Chain.__init__) as chains, \
                mock.patch.object(status, "records", wraps=status.records) as records:
            work()
        return chains.call_count, records.call_count

    def test_confirm_loads_the_chain_once(self):
        folder = support.folder_in(self)
        ids = ["S-01", "O-01", "E-01", "E-02", "T-01", "T-02"]
        self.assertEqual(self.loads(lambda: confirm.add(folder, ids, "a.rivera", support.DATE))[0], 1)
        pairs = [("O-01", "S-01"), ("E-01", "O-01"), ("T-01", "E-01")]
        self.assertEqual(self.loads(lambda: links.add(folder, pairs, "a.rivera", support.DATE))[0], 1)

    def test_a_command_reads_the_records_once(self):
        out = self.folder.parent / "out"
        # tasking: once for what is built and once for the linter that looks at it
        for argv, wanted in ((["gaps"], 1), (["coverage"], 1), (["list"], 1), (["tasking", "--all", "--out", out], 2)):
            with self.subTest(argv=argv):
                self.assertEqual(self.loads(lambda: self.assertEqual(run("--data", self.folder, *argv)[0], 0)),
                                 (1, wanted))


class AtTheCaps(unittest.TestCase):
    def test_four_hundred_of_each_kind(self):
        folder = support.folder_in(self, chain=many(MANY))

        def timed(limit, argv, command=run):
            start = time.monotonic()
            code, _, err = command("--data", folder, *argv)
            self.assertEqual(code, 0, err)
            self.assertLess(time.monotonic() - start, limit, argv)

        timed(10, ["confirm", "S-01", "--subtree", "--by", "a.rivera", "--date", support.DATE], at_terminal)
        self.assertEqual(len(confirm.read(folder)), 3 * MANY + 1)
        timed(10, ["gaps"])
        timed(10, ["coverage"])
        timed(60, ["tasking", "--all", "--out", folder.parent / "out"])
        self.assertEqual(len(list((folder.parent / "out").glob("*.json"))), MANY)


if __name__ == "__main__":
    unittest.main()
