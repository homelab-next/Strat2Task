"""Only a person answers: what an agent may reach imports nothing that records an answer or a confirmation."""

import ast
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "strat2task"
AGENT = ("suggest.py", "questions.py", "draft.py", "brief.py", "mcp.py", "reply.py", "describe.py")
ANSWERING = frozenset({"answers", "ask", "confirm"})
# the writers of confirmations and answers that live in a module an agent's side may read from
WRITERS = frozenset({("links", "add"), ("links", "declare"), ("migrate", "run"), ("gaps", "accept"), ("gaps", "note"),
                     ("suggest", "add"), ("documents", "set"), ("documents", "add_link"),
                     ("documents", "recite_write"), ("sources", "intake"), ("sources", "write_records"), ("export_case", "write")})


def faults(path):
    found = []
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = {part for a in node.names for part in a.name.split(".")}
            if isinstance(node, ast.ImportFrom):
                names |= set((node.module or "").split("."))
                found += [f"{node.lineno}: imports {node.module}.{a.name}" for a in node.names
                          if (node.module or "", a.name) in WRITERS]
            found += [f"{node.lineno}: imports {name}" for name in sorted(names & ANSWERING)]
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and (node.value.id, node.attr) in WRITERS:
            found.append(f"{node.lineno}: uses {node.value.id}.{node.attr}")
    return found


class OnlyPeople(unittest.TestCase):
    def test_the_modules_an_agent_reaches(self):
        for name in AGENT:
            if (PACKAGE / name).exists():
                with self.subTest(name=name):
                    self.assertEqual(faults(PACKAGE / name), [])

    def test_a_planted_file_is_found(self):
        for source in ("from . import confirm\n", "from .answers import record\n", "import strat2task.ask\n",
                       "from . import links\nlinks.add(1, 2, 3, 4)\n", "from .links import add\n",
                       "def f():\n    from . import answers\n"):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "planted.py"
                path.write_text(source, encoding="utf-8")
                self.assertTrue(faults(path))


if __name__ == "__main__":
    unittest.main()
