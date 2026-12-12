"""The documents say the contract revision the code states: every "revision N, patch M" and every part17_revision / part17_patch value
in the README and docs/phase-document.md is the one in the spine's phasedoc.py."""
import re
import unittest
from pathlib import Path

from strat2task.spine import phasedoc

ROOT = Path(__file__).resolve().parent.parent
FILES = ["README.md", "docs/phase-document.md"]


class ContractRevisionStated(unittest.TestCase):
    def test_docs_state_the_revision_and_patch_of_the_code(self):
        seen = 0
        for name in FILES:
            text = (ROOT / name).read_text(encoding="utf-8")
            for m in re.finditer(r"revision (\d+),? patch (\d+)", text, re.I):
                seen += 1
                self.assertEqual((int(m[1]), int(m[2])), (phasedoc.REVISION, phasedoc.PATCH), f"{name}: {m[0]}")
            for m in re.finditer(r"part17_revision: (\d+)", text):
                seen += 1
                self.assertEqual(int(m[1]), phasedoc.REVISION, f"{name}: {m[0]}")
            for m in re.finditer(r"part17_patch: (\d+)", text):
                seen += 1
                self.assertEqual(int(m[1]), phasedoc.PATCH, f"{name}: {m[0]}")
        self.assertGreaterEqual(seen, 1, "the documents state no revision at all")


if __name__ == "__main__":
    unittest.main()
