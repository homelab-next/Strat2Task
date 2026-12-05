import contextlib
import io
import os
import unittest
from pathlib import Path
from unittest import mock

import support

from strat2task import checks, cli, confirm, sources


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class Terminal(io.StringIO):
    """A stand-in for the terminal a person sits at, put in place of standard input and output."""

    def isatty(self):
        return True


def at_terminal(*argv, stdin=None, stdout=None):
    """run(), as a person at a terminal runs it. A command that records a person's decision works no other way."""
    out, err = stdout if stdout is not None else Terminal(), io.StringIO()
    with mock.patch("sys.stdin", stdin if stdin is not None else Terminal()), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


# what the packaged example has confirmed: everything a person wrote but T-05
SHIPPED = [*support.CONFIRMED, "O-02", "T-06"]


class Packaged(unittest.TestCase):
    """The invented folder the package ships is the one the tests build from dicts."""

    def test_it_is_the_worked_example(self):
        shipped, problems = checks.load_chain(cli.EXAMPLE)
        folder = support.design_1110(self, confirm=SHIPPED)
        built, _ = checks.load_chain(folder)
        self.assertEqual(problems, [])
        self.assertEqual((cli.EXAMPLE / "sources" / "S2.txt").read_text(encoding="utf-8"), support.SOURCE2)
        self.assertEqual(shipped, built)
        self.assertEqual(checks.load_roles(cli.EXAMPLE)[0], checks.load_roles(folder)[0])
        self.assertEqual((cli.EXAMPLE / "sources" / "S1.txt").read_text(encoding="utf-8"), support.SOURCE)

    def test_all_but_t05_are_confirmed(self):
        self.assertEqual(sorted({e["id"] for e in confirm.read(cli.EXAMPLE)}), sorted(SHIPPED))

    def test_check_is_clean(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("S2T_DATA", None)
            self.assertEqual(run("check")[:2], (0, "clean\n"))


class Commands(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def run_in(self, *argv):
        return run("--data", self.folder, *argv)

    def test_check_prints_each_problem(self):
        data = support.example()
        support.record(data["chain"], "T-01")["role"] = "nobody"
        support.record(data["chain"], "T-02")["role"] = "nobody"
        support.rewrite(self.folder, data["chain"])
        code, out, _ = self.run_in("check")
        self.assertEqual(code, 1)
        self.assertEqual([line.split(":")[0] for line in out.splitlines()], ["T-01", "T-02"])

    def test_data_from_the_environment(self):
        with mock.patch.dict(os.environ, {"S2T_DATA": str(self.folder / "nowhere")}):
            code, out, _ = run("check")
        self.assertEqual(code, 1)
        self.assertNotIn(str(self.folder), out)

    def test_trace(self):
        code, out, _ = self.run_in("trace", "T-01")
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual([line.split()[0] for line in lines], ["T-01", "E-01", "O-01", "S-01"])
        self.assertTrue(all("confirmed" in line for line in lines))
        self.assertIn("cited S1:L6", lines[2])
        self.assertIn("cited S1:L3", lines[3])

    def test_list(self):
        code, out, _ = self.run_in("list", "--status", "proposed")
        self.assertEqual((code, [line.split()[0] for line in out.splitlines()]), (0, ["T-05"]))
        self.assertEqual([line.split()[0] for line in self.run_in("list", "--level", "effect")[1].splitlines()],
                         ["E-01", "E-02"])
        self.assertEqual([line.split()[0] for line in self.run_in("list", "--role", "PD-WRL-003")[1].splitlines()],
                         ["T-02"])

    def test_an_unknown_id_names_the_nearest(self):
        code, out, err = self.run_in("trace", "T-1")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("T-01", err)

    def test_usage(self):
        self.assertEqual(self.run_in("frobnicate")[0], 2)
        self.assertEqual(run()[0], 2)
        self.assertEqual(self.run_in("list", "--status", "fine")[0], 2)

    def decide(self, *argv):
        return at_terminal("--data", self.folder, *argv)

    def test_confirm_and_review(self):
        code, out, _ = self.decide("confirm", "T-05", "--by", "a.rivera", "--date", support.DATE)
        self.assertEqual(code, 0)
        self.assertIn("T-05", out)
        self.assertEqual(self.run_in("list", "--status", "proposed")[1], "")
        code, _, _ = self.decide("review", "T-05", "--by", "m.okafor", "--date", support.DATE, "--verdict", "pass",
                                 "--notes", "plausible")
        self.assertEqual(code, 0)
        self.assertIn("T-05", self.run_in("list", "--status", "reviewed")[1])
        code, _, err = self.decide("confirm", "S-01", "--by", "m.okafor", "--date", support.DATE)
        self.assertEqual(code, 1)
        self.assertIn("m.okafor", err)

    def test_confirm_a_subtree(self):
        folder = support.folder_in(self)
        code, _, _ = at_terminal("--data", folder, "confirm", "E-01", "--subtree", "--by", "a.rivera", "--date", support.DATE)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(e["id"] for e in confirm.read(folder)),
                         ["E-01", "T-01", "T-02", "T-03", "T-04", "T-05"])

    def test_intake_and_new(self):
        folder = Path(self.folder).parent / "fresh"
        original = Path(self.folder).parent / "plan.md"
        original.write_text("We will be safe.\n", encoding="utf-8")
        code, out, _ = run("--data", folder, "intake", original)
        self.assertEqual(code, 0)
        self.assertIn("S1", out)
        self.assertEqual(sources.load_manifest(folder)["sources"][0]["name"], "plan.md")
        self.assertEqual(run("--data", folder, "new")[0], 0)
        self.assertEqual(run("--data", folder, "check")[:2], (0, "clean\n"))
        written = (folder / "chain" / "tasks.toml").read_text(encoding="utf-8")
        (folder / "chain" / "tasks.toml").write_text(written + "# mine\n", encoding="utf-8")
        run("--data", folder, "new")
        self.assertTrue((folder / "chain" / "tasks.toml").read_text(encoding="utf-8").endswith("# mine\n"))

    def test_the_packaged_example_is_never_written(self):
        before = (cli.EXAMPLE / "records" / "confirm.toml").read_bytes()
        code, _, err = at_terminal("--data", cli.EXAMPLE, "confirm", "T-05", "--by", "a.rivera", "--date", support.DATE)
        self.assertEqual(code, 1)
        self.assertIn("example", err)
        self.assertEqual((cli.EXAMPLE / "records" / "confirm.toml").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
