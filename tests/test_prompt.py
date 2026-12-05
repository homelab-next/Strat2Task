import unittest

import support

from strat2task import prompt, tasking

PARTS = ("Role:", "Task:", "Why", "Avoid:", "You will be measured by:", "Material:", "Not available:")
SENTENCE = "do not improvise a method for these; report them"


class Prompt(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def of(self, task="T-01", folder=None):
        found, chain, catalogues = support.built(folder or self.folder, task)
        self.assertEqual(found["prompt"], prompt.build(found))
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        return found["prompt"]

    def test_the_fixed_order(self):
        text = self.of()
        places = [text.index("\n" + part) if text.index(part) else 0 for part in PARTS]
        self.assertEqual(places, sorted(places))
        self.assertTrue(text.startswith("Role: PD-WRL-006 Threat Analysis"))
        self.assertIn("cited S1:L3", text)
        self.assertIn("Analysts spend the week", text)

    def test_what_is_not_available(self):
        text = self.of("T-04")
        missing = text[text.index("Not available:"):]
        self.assertIn("harden M1026", missing)
        self.assertIn(SENTENCE, missing)
        self.assertNotIn(SENTENCE, self.of())

    def test_a_match_below_reviewed_is_a_lead(self):
        self.assertIn("read it as a lead", self.of())
        data = support.example_catalogues()
        data["hunt"]["items"][2]["status"] = {"windows": "reviewed"}
        folder = support.confirm_example(support.folder_in(self, catalogues=data))
        self.assertNotIn("read it as a lead", self.of(folder=folder))

    def test_not_confirmed_comes_first(self):
        self.assertTrue(self.of("T-05").startswith("NOT CONFIRMED"))
        self.assertNotIn("NOT CONFIRMED", self.of())

    def test_every_pull_command(self):
        text = self.of()
        for section in ("hypothesis", "steps", "benign"):
            self.assertIn(f"hunt get T1053.005 --section {section} --platform windows", text)
        self.assertIn("clearplan get T1053.005", self.of("T-02"))
        self.assertIn("pivot routes --start host --goal account", self.of("T-03"))

    def test_why_when_not_traced_to_a_strategy(self):
        data = support.example()
        del support.record(data["chain"], "O-01")["supports"]
        folder = support.confirm_example(support.folder_in(self, chain=data["chain"]))
        text = self.of(folder=folder)
        self.assertIn("\nWhy: not traced to a strategy. Highest stated reason: O-01 ", text)
        self.assertNotIn("Stolen staff", text)


if __name__ == "__main__":
    unittest.main()
