"""docs/contract.md is the text the libraries share, with the number the code answers with."""

import unittest
from pathlib import Path

from strat2task import contract

TEXT = Path(__file__).resolve().parent.parent / "docs" / "contract.md"


class Text(unittest.TestCase):
    def test_the_number(self):
        self.assertIn(f"Contract number: **{contract.CONTRACT}**.", TEXT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
