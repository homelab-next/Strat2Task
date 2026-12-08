"""The vendored spine is HUB's, unchanged; the contract documents are HUB's; the registry differs only in this module's own table; only
the standard library and the package are imported."""

import ast
import json
import sys
import tomllib
import unittest
from pathlib import Path

import phase_support as s
from phase_support import HUB, HUB_THERE, REPO
from strat2task import describe, model, phase_input
from strat2task.spine import registry

SPINE = REPO / "strat2task" / "spine"
FILES = ("phasedoc.py", "records.py", "inputs.py", "canon.py", "text.py", "danger.py", "registry.py")


class Spine(unittest.TestCase):
    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_each_vendored_file_equals_hubs(self):
        for name in FILES:
            with self.subTest(name):
                self.assertEqual((SPINE / name).read_bytes(), (HUB / "hublib" / name).read_bytes())

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_the_contract_document_is_hubs(self):
        self.assertEqual((REPO / "docs" / "contract-17.md").read_bytes(), (HUB / "docs" / "contract-17.md").read_bytes())

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_the_registry_differs_from_hubs_only_in_this_modules_table(self):
        ours = tomllib.loads((SPINE / "data" / "registry.toml").read_text(encoding="utf-8"))["module"]
        theirs = tomllib.loads((HUB / "hublib" / "data" / "registry.toml").read_text(encoding="utf-8"))["module"]
        self.assertEqual([m["token"] for m in ours], [m["token"] for m in theirs])
        for mine, hub in zip(ours, theirs):
            if mine["token"] != "s2t":
                self.assertEqual(mine, hub)
        mine, hub = (next(m for m in group if m["token"] == "s2t") for group in (ours, theirs))
        self.assertEqual(set(mine["schemas"]) - set(hub["schemas"]), {"s2t-record/1"})
        self.assertEqual(set(mine["kinds"]) - set(hub["kinds"]), {"word"})
        self.assertEqual({k: v for k, v in mine["kinds"].items() if k in hub["kinds"]}, hub["kinds"])
        self.assertEqual({k: v for k, v in mine.items() if k not in ("schemas", "kinds")}, {k: v for k, v in hub.items() if k not in ("schemas", "kinds")})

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
