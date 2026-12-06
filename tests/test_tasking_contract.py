"""The keys the library contract reserves on a document, and what a tasking says of each snapshot."""

import json
import unittest

import support

from strat2task import __version__, tasking


class Reserved(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def test_library_and_version(self):
        found, chain, catalogues = support.built(self.folder)
        self.assertEqual((found.get("library"), found.get("version")), ("s2t", __version__))
        self.assertEqual(found["version"], found["header"]["s2t_version"])
        self.assertEqual(found["header"]["tasking_sha256"], tasking.sha256(found))
        self.assertEqual(tasking.problems(found, chain, catalogues), [])


if __name__ == "__main__":
    unittest.main()
