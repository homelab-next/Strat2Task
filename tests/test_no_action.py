"""Strat2Task takes no action: only a named module may reach a network or start a process, and only in the way
named for it."""
import ast
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "strat2task"
# each directly in the package, with the only libraries of the list it may import; nothing else is let through
ALLOWED = {"llm.py": ("http", "urllib"),              # the draft's one request to the endpoint a person names
           "pdf.py": ("subprocess",),                 # pdftotext, if the machine has it, to read a PDF
           # HUB's checker, vendored unchanged, reads the machine's own name to be sure a document never says it; it connects to nothing
           "spine/phasedoc.py": ("socket",)}
# the plan's list, and the other ways of the standard library to the same two things
FORBIDDEN = frozenset({
    "urllib", "http", "socket", "subprocess", "ssl", "ftplib", "smtplib", "asyncio", "ctypes",
    "_ctypes", "_posixsubprocess", "_socket", "_ssl", "builtins", "concurrent", "imaplib", "importlib",
    "multiprocessing", "nt", "poplib", "posix", "pty", "socketserver", "webbrowser", "wsgiref", "xmlrpc"})
OS_CALLS = frozenset({"system", "popen", "startfile", "fork", "forkpty", "kill", "killpg"})
BUILTINS = frozenset({"__import__", "eval", "exec"})


def _acting(name):
    """Whether os.<name> starts, replaces or signals a process."""
    return name in OS_CALLS or name.startswith(("exec", "spawn", "posix_spawn"))


def faults(path):
    """What in one Python file could act: a list of "<line>: <what>"."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    found = []
    # every name the os module is bound to, and the places where it is used as os.<something>
    os_names = {"os"} | {a.asname for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
                         if a.name == "os" and a.asname}
    bases = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(node.lineno, f"imports {a.name.split('.')[0]}") for a in node.names
                      if a.name.split(".")[0] in FORBIDDEN]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            root = node.module.split(".")[0]
            if root in FORBIDDEN:
                found.append((node.lineno, f"imports {root}"))
            elif root == "os":
                found += [(node.lineno, f"imports os.{a.name}") for a in node.names if _acting(a.name) or a.name == "*"]
        elif isinstance(node, ast.Attribute):
            base = node.value
            name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else None
            if name in os_names and _acting(node.attr):
                found.append((node.lineno, f"uses os.{node.attr}"))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id in BUILTINS:
                found.append((node.lineno, f"uses {node.id}"))
            elif node.id in os_names and id(node) not in bases:
                # os handed on as a value: what is done with it cannot be seen here
                found.append((node.lineno, "passes os on"))
    return [f"{line}: {what}" for line, what in sorted(found)]


def package_faults(package):
    out = []
    for path in sorted(package.rglob("*.py")):
        let = {f"imports {name}" for name in ALLOWED.get(path.relative_to(package).as_posix(), ())}
        out += [f"{path.relative_to(package)}:{fault}" for fault in faults(path)
                if fault.partition(": ")[2] not in let]
    return out


class NoAction(unittest.TestCase):
    def found(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "planted.py"
            path.write_text(source, encoding="utf-8")
            return faults(path)

    def test_the_package_cannot_act(self):
        self.assertTrue(list(PACKAGE.glob("*.py")))
        self.assertEqual(package_faults(PACKAGE), [])

    def test_a_planted_import_is_found(self):
        self.assertEqual(self.found("import subprocess\n"), ["1: imports subprocess"])

    def test_every_forbidden_library_and_form_of_import(self):
        for name in ("urllib", "http", "socket", "subprocess", "ssl", "ftplib", "smtplib", "asyncio", "ctypes",
                     "multiprocessing", "socketserver", "importlib"):
            for source in (f"import {name}\n", f"import {name}.part as x\n", f"from {name} import part\n",
                           f"def f():\n    from {name}.part import other\n"):
                with self.subTest(source=source):
                    self.assertTrue(self.found(source))

    def test_every_forbidden_call_on_os(self):
        for source in ("import os\nos.system('x')\n", "import os\nos.popen('x')\n", "import os\nos.execv('x', [])\n",
                       "import os\nos.spawnl(0, 'x')\n", "import os as o\no.system('x')\n",
                       "from os import system\n", "from os import execvp as run\n", "import os\nrun = os.system\n",
                       "import os\nos.posix_spawn('x', [], {})\n", "import os\nos.fork()\n",
                       "import os\ngetattr(os, 'system')\n", "__import__('socket')\n", "eval('1')\n", "exec('1')\n"):
            with self.subTest(source=source):
                self.assertTrue(self.found(source))

    def test_harmless_code_passes(self):
        self.assertEqual(self.found("import os\nimport json, re\nfrom pathlib import Path\nos.environ.get('A')\n"
                                    "re.compile('x').search('y')\nfrom . import model\nfrom .model import same\n"), [])

    def test_only_the_named_module_and_only_its_own_way(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            (package / "sub").mkdir()
            (package / "llm.py").write_text("import urllib.request\nimport subprocess\n", encoding="utf-8")
            (package / "pdf.py").write_text("import subprocess\nimport socket\nimport os\nos.system('x')\n",
                                            encoding="utf-8")
            (package / "other.py").write_text("import subprocess\n", encoding="utf-8")
            (package / "sub" / "pdf.py").write_text("import subprocess\n", encoding="utf-8")
            self.assertEqual(package_faults(package),
                             ["llm.py:2: imports subprocess", "other.py:1: imports subprocess",
                              "pdf.py:2: imports socket", "pdf.py:4: uses os.system",
                              "sub/pdf.py:1: imports subprocess"])

    def test_the_one_program_is_started_without_a_shell(self):
        tree = ast.parse((PACKAGE / "pdf.py").read_text(encoding="utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"]
        self.assertEqual([c.func.attr for c in calls], ["Popen"])
        self.assertEqual({k.arg: getattr(k.value, "value", None) for k in calls[0].keywords}.get("shell", 0), False)

if __name__ == "__main__":
    unittest.main()
