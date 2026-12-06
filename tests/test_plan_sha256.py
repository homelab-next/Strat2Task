"""HUNT's plan_sha256 is carried from its snapshot into the tasking, so that a hunt's result can be joined to it."""

import copy
import unittest

import support

from strat2task import catalogue, render, tasking

PLAN = "ab" * 32


def with_plan(value=PLAN):
    found = support.example_catalogues()
    next(i for i in found["hunt"]["items"] if i["id"] == "T1053.005")["plan_sha256"] = value
    return found


class PlanHash(unittest.TestCase):
    def folder(self, catalogues):
        return support.confirm_example(support.folder_in(self, catalogues=catalogues))

    def test_the_match_carries_the_snapshot_s_plan_sha256(self):
        found, _, _ = support.built(self.folder(with_plan()))
        self.assertEqual([m.get("plan_sha256") for m in found["matches"]], [PLAN])
        self.assertIn(f"  plan_sha256 {PLAN}", render.text(found, "matches"))

    def test_an_item_that_states_none_gives_null(self):
        found, _, _ = support.built(self.folder(support.example_catalogues()))
        (match,) = found["matches"]
        self.assertEqual(match.get("plan_sha256", "absent"), None)
        self.assertNotIn("plan_sha256", render.text(found, "matches"))

    def test_the_linter_refuses_another_plan_hash(self):
        found, chain, catalogues = support.built(self.folder(with_plan()))
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        for value in ("cd" * 32, None):
            with self.subTest(value=value):
                broken = copy.deepcopy(found)
                broken["matches"][0]["plan_sha256"] = value
                broken["header"]["tasking_sha256"] = tasking.sha256(broken)
                self.assertTrue(any(p.startswith("match:") for p in tasking.problems(broken, chain, catalogues)))

    def test_a_plan_hash_that_is_not_one_is_refused(self):
        for value in ("$(id)", "ab" * 31, 7, None):
            with self.subTest(value=value):
                problems = catalogue.problems(support.sealed(with_plan(value)["hunt"]))
                self.assertTrue(any("plan_sha256" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
