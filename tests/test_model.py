import unittest

import support
from test_cli_chain import run

from strat2task import model, render, targets


class Vocabularies(unittest.TestCase):
    def test_every_kind_has_a_prefix(self):
        self.assertEqual(set(model.PREFIX), {"strategy", "objective", "effect", "task"})
        self.assertEqual(set(model.PREFIX), set(model.KINDS))

    def test_every_kind_library_is_known_or_none(self):
        self.assertTrue(model.KIND_LIBRARY)
        for value in model.KIND_LIBRARY.values():
            self.assertTrue(value is None or value in model.LIBRARIES, value)

    def test_nothing_is_declared_that_nothing_uses(self):
        for module, names in ((model, ("LINK_STATES", "GATES", "TARGET_STATES")), (targets, ("unused",))):
            for name in names:
                self.assertFalse(hasattr(module, name), name)
        self.assertNotIn("outcome", model.SCHEMAS)
        self.assertEqual(set(render.SECTIONS) & {"case", "path"}, set())


class Settings(unittest.TestCase):
    def test_check_says_that_nothing_reads_the_remote_models_setting(self):
        for value, said in ((True, True), (False, False)):
            roles = dict(support.ROLES, forbid_remote_models=value)
            code, out, _ = run("--data", support.folder_in(self, roles=roles), "check")
            self.assertEqual(code, 0, out)
            self.assertEqual("warning: roles.toml: forbid_remote_models: nothing reads it yet" in out, said, out)


if __name__ == "__main__":
    unittest.main()
