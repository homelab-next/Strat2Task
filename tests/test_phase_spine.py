"""The vendored spine code is HUB's, unchanged; the registry is a consistent part of HUB's and the contract document is HUB's while
both say the same revision and patch of part 17 (HUB's docs/adopting.md section 10); only the standard library and the package are imported."""

import ast
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

import phase_support as s
from phase_support import HUB, HUB_THERE, REPO
from strat2task import describe, model, phase_input
from strat2task.spine import registry

SPINE = REPO / "strat2task" / "spine"
FILES = ("phasedoc.py", "records.py", "inputs.py", "canon.py", "text.py", "danger.py", "registry.py")


def registry_problems(copy, hub):
    """What is wrong with a library's registry copy against HUB's: every table or entry the copy holds must equal HUB's of the same
    name (a module entry is named by its token). HUB may hold more; an entry HUB lacks, or holds differently, is a problem."""
    problems = []
    for key, value in copy.items():
        if isinstance(value, list) and all(isinstance(item, dict) and "token" in item for item in value):
            held = {item.get("token"): item for item in hub.get(key, []) if isinstance(item, dict)}
            for item in value:
                if item["token"] not in held:
                    problems.append(f"{key} {item['token']}: HUB does not hold it")
                else:
                    for field, said in item.items():
                        there = held[item["token"]].get(field)
                        # a list or a table HUB's entry has grown (a new schema, alias or kind) still holds every item of the copy's
                        ok = (all(x in there for x in said) if isinstance(said, list) and isinstance(there, list)
                              else all(there.get(k) == v for k, v in said.items()) if isinstance(said, dict) and isinstance(there, dict)
                              else there == said)
                        if not ok:
                            problems.append(f"{key} {item['token']}: {field} differs from HUB's")
        elif key not in hub:
            problems.append(f"{key}: HUB does not hold it")
        elif hub[key] != value:
            problems.append(f"{key}: differs from HUB's")
    return problems


def part17_said(cwd, module):
    """(part17_revision, part17_patch) said by `describe --json` of `module`, run in `cwd` (no bytecode is written there)."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    out = subprocess.run([sys.executable, "-m", module, "describe", "--json"], cwd=cwd, env=env, capture_output=True, text=True, check=True)
    said = json.loads(out.stdout)
    return said.get("part17_revision"), said.get("part17_patch")


class Spine(unittest.TestCase):
    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_each_vendored_file_equals_hubs(self):
        for name in FILES:
            with self.subTest(name):
                self.assertEqual((SPINE / name).read_bytes(), (HUB / "hublib" / name).read_bytes())

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_the_registry_is_a_consistent_part_of_hubs(self):
        copy = tomllib.loads((SPINE / "data" / "registry.toml").read_text(encoding="utf-8"))
        hub = tomllib.loads((HUB / "hublib" / "data" / "registry.toml").read_text(encoding="utf-8"))
        self.assertEqual(registry_problems(copy, hub), [])

    def test_a_registry_entry_hub_lacks_or_holds_differently_fails(self):
        text = (SPINE / "data" / "registry.toml").read_text(encoding="utf-8")
        hub = tomllib.loads(text)
        with tempfile.TemporaryDirectory() as tmp:
            extra = Path(tmp) / "extra.toml"
            extra.write_text(text + '\n[[module]]\ntoken = "zz-not-in-hub"\nname = "ZZ"\n', encoding="utf-8")
            self.assertEqual(len(registry_problems(tomllib.loads(extra.read_text(encoding="utf-8")), hub)), 1)
            changed = Path(tmp) / "changed.toml"
            changed.write_text(text.replace('title = "', 'title = "Changed: ', 1), encoding="utf-8")
            self.assertEqual(len(registry_problems(tomllib.loads(changed.read_text(encoding="utf-8")), hub)), 1)
        grown = {"module": [dict(m, schemas=m["schemas"] + ["zz-new/1"]) if m["schemas"] else m for m in hub["module"]]}
        self.assertEqual(registry_problems(hub, grown), [])
        self.assertEqual(len(registry_problems(grown, hub)), sum(1 for m in hub["module"] if m["schemas"]))

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_contract_17_is_hubs_while_both_say_the_same_revision_and_patch(self):
        mine, theirs = part17_said(REPO, "strat2task"), part17_said(HUB, "hublib")
        if mine != theirs:
            self.skipTest(f"contract-17.md not compared: this library says part 17 {mine}, HUB says {theirs}")
        self.assertEqual((REPO / "docs" / "contract-17.md").read_bytes(), (HUB / "docs" / "contract-17.md").read_bytes())

    def test_the_spine_and_the_contract_are_present(self):
        for name in FILES:
            self.assertTrue((SPINE / name).is_file(), name)
        self.assertTrue((SPINE / "data" / "registry.toml").is_file())
        self.assertTrue((REPO / "docs" / "contract-17.md").is_file())

    def test_the_registry_the_spine_reads_is_this_modules(self):
        module = registry.default().find("strat2task")
        self.assertEqual((module["token"], module["package"], module["command"], module["status"]), ("s2t", "strat2task", "s2t", "built"))
        self.assertEqual(set(module["kinds"]), {"strategy", "objective", "effect", "task", "word"})

    def test_describe_and_the_registry_say_the_same_kinds_and_shapes(self):
        said = describe.build()["phase"]
        kinds = registry.default().find("s2t")["kinds"]
        self.assertEqual((said["item_kinds"], said["id_shape"]), (list(kinds), dict(kinds)))
        self.assertEqual(set(said["same_thing"]), set(kinds))

    def test_describe_says_what_an_operator_can_do_as_the_registry_does(self):
        said = describe.build()["phase"]["kinds"]
        table = registry.default().find("s2t")
        self.assertEqual({row["kind"]: row["acts"] for row in said}, table["acts"])
        self.assertEqual(sorted(table["acts"]), sorted(table["kinds"]))
        self.assertEqual({k for k, v in table["acts"].items() if v}, {"task"})

    def test_a_records_own_ids_fit_the_registrys_shapes(self):
        import re
        kinds = registry.default().find("s2t")["kinds"]
        for kind in model.KINDS:
            self.assertTrue(re.fullmatch(kinds[kind], f"{model.PREFIX[kind]}-01"))
            self.assertTrue(re.fullmatch(kinds[kind], f"{model.PREFIX[kind]}-9999"))
            self.assertTrue(phase_input.SHAPE[kind].fullmatch(f"{model.PREFIX[kind]}-12"))

    def test_the_libraries_a_snapshot_or_a_concern_may_name_are_the_registrys_tokens_and_aliases(self):
        reg = registry.default()
        family = {m for m in reg.modules if m not in ("s2t", "hub", "notes")}
        self.assertEqual(set(model.FAMILY_LIBRARIES), family)
        self.assertEqual({a: reg.find(a)["token"] for a in model.FAMILY_ALIASES},
                         {a: m["token"] for m in map(reg.find, family) for a in m["aliases"]})
        self.assertEqual(set(model.FAMILY_ALIASES.values()) - family, set())

    def test_only_the_standard_library_and_the_package_are_imported(self):
        std = set(sys.stdlib_module_names)
        here = {p.stem for p in (REPO / "tests").glob("*.py")} | {"make", "hublib", "support", "strat2task"}
        for path in sorted((REPO / "strat2task").rglob("*.py")) + sorted((REPO / "tests").glob("test_phase*.py")) \
                + [REPO / "tests" / "phase_support.py", REPO / "examples" / "make.py"]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
                for name in names:
                    top = name.split(".")[0]
                    with self.subTest(f"{path.name}: {name}"):
                        self.assertTrue(top in std or top in here, name)
                        if path.is_relative_to(REPO / "strat2task"):
                            self.assertTrue(top in std or top == "strat2task", name)

    def test_the_package_ships_the_spine_and_its_data(self):
        text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"strat2task.spine"', text)
        self.assertIn('"strat2task.spine" = ["data/*"]', text)


if __name__ == "__main__":
    unittest.main()
