import unittest

from strat2task import model


class Vocabularies(unittest.TestCase):
    def test_every_kind_has_a_prefix(self):
        self.assertEqual(set(model.PREFIX), {"strategy", "objective", "effect", "task"})
        self.assertEqual(set(model.PREFIX), set(model.KINDS))

    def test_every_kind_library_is_known_or_none(self):
        self.assertTrue(model.KIND_LIBRARY)
        for value in model.KIND_LIBRARY.values():
            self.assertTrue(value is None or value in model.LIBRARIES, value)


if __name__ == "__main__":
    unittest.main()
