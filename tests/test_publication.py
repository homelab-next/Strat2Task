"""What a public reader of the repository must find stated."""
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SENTENCE = "This work is reproduced and distributed with the permission of The MITRE Corporation."


def read(name):
    return (REPO / name).read_text(encoding="utf-8")


class Publication(unittest.TestCase):
    def test_notice_and_readme_carry_mitre_sentence(self):
        for name in ("NOTICE", "README.md"):
            self.assertIn(SENTENCE, read(name), name)
            self.assertIn("https://attack.mitre.org", read(name), name)

    def test_no_line_calls_the_repository_private(self):
        for name in ("README.md", "docs/decisions.md", "docs/design.md", "docs/context.md"):
            text = read(name).lower()
            self.assertNotIn("private repository.", text, name)
            self.assertNotIn("private repository to start", text, name)

    def test_readme_says_what_is_not_safe(self):
        text = read("README.md")
        self.assertIn("## What is not safe", text)
        for phrase in ("suggestion only", "authenticated terminal", "stopgap", "remote model"):
            self.assertIn(phrase, text)

    def test_readme_names_the_sibling_libraries(self):
        text = read("README.md")
        for name in ("HUNT", "CLEAR", "HARDEN", "ASSESS"):
            self.assertIn(name, text)
        self.assertNotIn("ASSESS (planned)", text)
        self.assertIn("FAMILY_PRIVATE_DIR", text)

    def test_notice_credits_the_quoted_sources(self):
        text = read("NOTICE")
        for phrase in ("RAND", "MR-300-AF", "JP 5-0", "NIST", "public domain"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
