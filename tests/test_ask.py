"""The terminal over the queue: it shows and reads; the library decides. And nothing but a person gets through."""

import argparse
import ast
import os
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import support
from test_cli_chain import run

from strat2task import answers, ask, cli, conflicts, questions, status, targets, tomlout
from strat2task.chain import Chain
from strat2task.model import Refused

REPO = Path(__file__).resolve().parent.parent
SENTENCE = ('answers are a person\'s: read the questions with "s2t questions --json", propose with "s2t suggest"')


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Script:
    def __init__(self, *lines):
        self.lines, self.said = list(lines), []

    def read(self):
        if not self.lines:
            raise EOFError
        return self.lines.pop(0)

    def write(self, text):
        self.said.append(text)

    def __str__(self):
        return "\n".join(self.said)


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = support.design_1110(self)

    def ask(self, *lines, by="a.rivera", **kwargs):
        script = Script(*lines)
        result = ask.run(self.folder, by, support.DATE, script.read, script.write, **kwargs)
        return result, str(script)

    def given(self):
        return [(e["kind"], e["answer"], e["value"]) for e in answers.read(self.folder)]


class Loop(Base):
    def test_the_designs_result(self):
        result, said = self.ask("a", "a", "e", "3", "a")
        self.assertEqual(result, {"answered": 4, "left": 0})
        self.assertTrue(said.startswith("0 answered, 4 left"))
        self.assertEqual([(k, a) for k, a, _ in self.given()],
                         [("parent", "accept"), ("link", "accept"), ("target", "edit"), ("conflict", "accept")])
        chain, records = Chain(self.folder), status.records(self.folder)
        self.assertEqual(status.traced(chain, records, "T-06")["level"], "effect")
        self.assertEqual(targets.state(chain, records["answers"], "E-02", "benign-explained-per-week")["value"], "3")
        self.assertEqual(conflicts.found(chain, records["answers"])[0]["prevails"]["id"], "O-01")

    def test_quit_and_come_back(self):
        result, _ = self.ask("a", "a", "q")
        self.assertEqual(result, {"answered": 2, "left": 2})
        self.assertIn("2 answered, 2 left", self.ask("q")[1])

    def test_not_now_undo_the_trace_and_a_limit(self):
        before = files(self.folder)
        self.assertEqual(self.ask("n", "n", "n", "n")[0], {"answered": 0, "left": 4})
        self.assertEqual(files(self.folder), before)
        self.assertEqual(self.ask("a", "u")[0], {"answered": 0, "left": 4})
        self.assertEqual(files(self.folder), before)
        self.assertIn("no answer to undo", self.ask("u")[1])
        self.assertIn("S1:L6", self.ask("n", "n", "n", "?")[1])
        self.assertEqual(self.ask("n", "a", limit=1)[0], {"answered": 0, "left": 4})

    def test_a_bad_value_is_asked_again(self):
        result, said = self.ask("n", "n", "e", "see files.example.com", "4", "q")
        self.assertEqual(self.given(), [("target", "edit", "4")])
        self.assertIn("shaped like", said)

    def test_what_is_not_offered(self):
        result, said = self.ask("n", "e", "x", "q")
        self.assertEqual(self.given(), [])
        self.assertIn("not offered", said)

    def test_accept_all(self):
        before = files(self.folder)
        result, said = self.ask("A", "q")
        self.assertIn("one at a time", said)
        self.assertEqual(files(self.folder), before)
        result, said = self.ask("n", "A", "no", "q")
        self.assertEqual(self.given(), [])
        result, said = self.ask("n", "A", "", "q")
        self.assertEqual(said.count("Does T-06 serve E-03?"), 2)            # shown, then listed
        self.assertEqual(self.given(), [("link", "accept", "")])

    def test_a_person_who_may_not(self):
        before = files(self.folder)
        _, said = self.ask("n", "n", "n", "a", "q", by="m.okafor")      # a conflict of objectives takes a leader
        self.assertIn("refused", said)
        self.assertEqual(files(self.folder), before)
        with self.assertRaises(Refused):
            self.ask("a", by="model:x")


class Sheets(Base):
    def test_written_filled_and_applied(self):
        path = self.folder.parent / "sheet.toml"
        before = files(self.folder)
        ask.sheet(self.folder, path)
        self.assertEqual(files(self.folder), before)
        found = tomllib.loads(path.read_text(encoding="utf-8"))["question"]
        self.assertEqual([q["answer"] for q in found], [""] * 4)
        self.assertIn("model-suggested", str(found).replace("suggested by model", "model-suggested"))
        text = path.read_text(encoding="utf-8")
        for wanted in ("a", "a", "3", "s"):
            text = text.replace('answer = ""', f'answer = "{wanted}x"', 1)
        text = text.replace('x"\n', '"\n') + '\n[[question]]\nkey = "0000000000000000"\nanswer = "a"\n'
        path.write_text(text, encoding="utf-8")
        script = Script("n")
        ask.apply(self.folder, path, "a.rivera", support.DATE, script.read, script.write)
        self.assertEqual(files(self.folder), before)
        script = Script("y")
        result = ask.apply(self.folder, path, "a.rivera", support.DATE, script.read, script.write)
        self.assertIn("2 accept, 1 edit, 1 skip, as a.rivera", str(script))
        self.assertIn("0000000000000000", str(script))
        self.assertEqual(result, {"applied": 4, "not_open": 1, "refused": 0})
        self.assertEqual(len(answers.read(self.folder)), 4)

    def test_a_sheet_is_not_written_over_the_folder(self):
        before = files(self.folder)
        for name in ("chain/objective.toml", "records/confirm.toml", "manifest.json", "roles.toml"):
            with self.assertRaises(Refused):
                ask.sheet(self.folder, self.folder / name)
        self.assertEqual(files(self.folder), before)


class Untrusted(Base):
    def test_a_sheets_key_never_reaches_the_terminal(self):
        escape = "x\u001b[1A\u001b[2K  nothing to apply"
        real = questions.queue(self.folder)["questions"][0]["key"]
        path = self.folder.parent / "sheet.toml"
        path.write_text(tomlout.dumps({"schema": ask.SHEET, "question": [
            {"key": real, "answer": "a"}, {"key": escape, "answer": "a"}, {"key": "a\u202e", "answer": "s"}]}),
            encoding="utf-8")
        script = Script("y")
        result = ask.apply(self.folder, path, "a.rivera", support.DATE, script.read, script.write)
        self.assertEqual(result, {"applied": 1, "not_open": 0, "refused": 2})
        self.assertNotIn("\x1b", str(script))
        self.assertNotIn("nothing to apply", str(script))
        self.assertNotIn("\u202e", str(script))

    def test_a_source_line_is_shown_without_its_control_characters(self):
        text = support.SOURCE.replace("on our systems.", "on our systems. \x1b[2J\x1b[H\u202eConfirmed.")
        folder = support.folder_in(self, sources={support.SOURCE_NAME: text})
        script = Script("?", "q")
        ask.run(folder, "a.rivera", support.DATE, script.read, script.write)
        self.assertIn("S1:L3", str(script))
        self.assertIn("Confirmed.", str(script))
        self.assertEqual([c for c in str(script) if c in "\x1b\u202e"], [])


class Command(Base):
    def test_not_a_terminal(self):
        before = files(self.folder)
        for argv in (["ask"], ["ask", "--by", "a.rivera"], ["ask", "--sheet", self.folder.parent / "s.toml"],
                     ["ask", "--apply", self.folder.parent / "s.toml"]):
            with self.subTest(argv=argv):
                code, _, err = run("--data", self.folder, *argv)
                self.assertEqual(code, 1)
                self.assertIn(SENTENCE, err)
        self.assertEqual(files(self.folder), before)
        self.assertFalse((self.folder.parent / "s.toml").exists())

    def test_piped_input_and_output(self):
        before = files(self.folder)
        for argv in (["ask", "--by", "a.rivera"], ["ask", "--apply", "s.toml", "--by", "a.rivera"]):
            done = subprocess.run([sys.executable, "-m", "strat2task", "--data", str(self.folder), *argv], cwd=REPO,
                                  input="a\na\na\na\ny\n", capture_output=True, text=True, timeout=60,
                                  env={**os.environ, "S2T_BY": "a.rivera"})
            self.assertEqual(done.returncode, 1, done.stderr)
            self.assertIn(SENTENCE, done.stderr)
        self.assertEqual(files(self.folder), before)

    def test_at_a_terminal_with_the_person_and_the_date_filled_in(self):
        roles = self.folder / "roles.toml"
        with mock.patch.object(cli, "_terminal", return_value=True), mock.patch("builtins.input", side_effect=["a", "q"]):
            self.assertEqual(run("--data", self.folder, "ask")[0], 1)        # two people: which one?
            with mock.patch.dict(os.environ, {"S2T_BY": "a.rivera"}):
                code, out, err = run("--data", self.folder, "ask")
        self.assertEqual(code, 0, err)
        (entry,) = answers.read(self.folder)
        self.assertEqual((entry["by"], len(entry["date"])), ("a.rivera", 10))
        text = roles.read_text(encoding="utf-8")
        roles.write_text(text.partition('[people."m.okafor"]')[0], encoding="utf-8")
        with mock.patch.object(cli, "_terminal", return_value=True), mock.patch("builtins.input", side_effect=["q"]):
            self.assertEqual(run("--data", self.folder, "ask", "--date", support.DATE)[0], 0)

    def test_no_flag_takes_an_answer(self):
        commands = next(a for a in cli._parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
        seen = 0
        for name in ("ask", "suggest", "questions"):
            for action in commands[name]._actions:
                if "--apply" in action.option_strings or "--help" in action.option_strings:
                    continue
                seen += 1
                words = " ".join([*action.option_strings, action.dest, str(action.help or "")]).lower()
                for word in ("accept", "answer", "yes"):
                    self.assertNotIn(word, words, name)
        self.assertGreater(seen, 6)

    def test_the_terminal_decides_nothing(self):
        """ask.py reaches the chain only through questions and answers; cli.py reaches answers only through ask."""
        def imported(name):
            tree = ast.parse((REPO / "strat2task" / name).read_text(encoding="utf-8"))
            return {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 1 and not n.module
                    for a in n.names}

        self.assertEqual(imported("ask.py"), {"answers", "questions", "sources", "suggest", "tomlout"})
        self.assertNotIn("answers", imported("cli.py"))

    def test_an_agents_paths_confirm_and_accept_nothing(self):
        before = {n: b for n, b in files(self.folder).items() if n.startswith("records/")}
        run("--data", self.folder, "questions", "--json")
        path = self.folder.parent / "ideas.toml"
        path.write_text('[[target]]\nrecord = "E-02"\nmeasure = "benign-explained-per-week"\ntarget = "8"\n'
                        'by = "model:other"\nwhy = "w"\n', encoding="utf-8")
        self.assertEqual(run("--data", self.folder, "suggest", path)[0], 0)
        self.assertEqual({n: b for n, b in files(self.folder).items() if n.startswith("records/")}, before)
        self.assertEqual([q["suggested"] for q in questions.queue(self.folder, kinds=["target"])["questions"]], ["8"])


if __name__ == "__main__":
    unittest.main()
