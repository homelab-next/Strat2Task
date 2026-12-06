import random
import unittest

import support

from strat2task import catalogue, match
from strat2task.chain import Chain
from strat2task.model import Refused


class Resolve(unittest.TestCase):
    def of(self, chain=None, catalogues=None):
        folder = support.folder_in(self, chain=chain, catalogues=catalogues)
        found = catalogue.load(folder)
        return match.resolve(Chain(folder), found), found

    def test_the_example(self):
        matches, found = self.of()
        self.assertEqual(sorted(matches), ["T-01", "T-02", "T-03", "T-04", "T-05"])
        (one,) = matches["T-01"]
        self.assertEqual((one["library"], one["id"], one["platform"], one["status"], one["taken"], one["route"]),
                         ("hunt", "T1053.005", "windows", "drafted", "2026-12-05", None))
        self.assertEqual(one["sections"], ["hypothesis", "steps", "benign"])
        self.assertEqual(one["item_sha256"], found["hunt"].item("T1053.005")["sha256"])
        self.assertEqual(one["snapshot_sha256"], found["hunt"].sha256)
        self.assertEqual(one["action_effect"], "read-only")
        self.assertEqual([m["library"] for m in matches["T-03"]], ["case", "path"])
        path = matches["T-03"][1]
        self.assertEqual((path["starts"], path["goals"], path["route"]), (["host"], ["account"], "reachable"))
        self.assertEqual((matches["T-04"], matches["T-05"]), ([], []))

    def test_a_hunt_nobody_can_run_is_not_coverage(self):
        for word in ("external", "rejected"):
            with self.subTest(word=word):
                data = support.example_catalogues()
                item = next(i for i in data["hunt"]["items"] if i["id"] == "T1053.005")
                item["status"] = {"windows": word}
                folder = support.folder_in(self, catalogues=data)
                _, _, matches, found = support.resolved(folder)
                self.assertEqual((matches["T-01"][0]["status"], matches["T-01"][0]["weak"]), (word, True))
                self.assertIn("weak-item", [g["type"] for g in found if g["task"] == "T-01"])

    def test_an_item_that_states_no_status_is_not_weak(self):
        data = support.example_catalogues()
        next(i for i in data["hunt"]["items"] if i["id"] == "T1053.005")["status"] = None
        chain = support.example()["chain"]
        del support.record(chain, "T-01")["match"][0]["platform"]
        folder = support.folder_in(self, chain=chain, catalogues=data)
        self.assertEqual(catalogue.load(folder).problems, [])
        _, _, matches, found = support.resolved(folder)
        self.assertEqual((matches["T-01"][0]["status"], matches["T-01"][0]["weak"]), ("none stated", False))
        self.assertNotIn("weak-item", [g["type"] for g in found if g["task"] == "T-01"])
        asked = match.evaluate(support.record(support.example()["chain"], "T-01")["match"][0],
                               catalogue.load(folder))
        self.assertEqual(asked, (None, [("no-platform", "T1053.005 windows", "T1053.005 states no platforms")]))

    def test_a_route_is_unknown_without_a_type_graph(self):
        data = support.example_catalogues()
        del data["path"]["vocab"]["reach"]
        self.assertEqual(self.of(catalogues=data)[0]["T-03"][1]["route"], "unknown")

    def test_a_failing_chain_is_not_matched(self):
        data = support.example()
        support.record(data["chain"], "T-01")["role"] = "nobody"
        with self.assertRaises(Refused):
            self.of(chain=data["chain"])

    def test_no_match_names_an_item_its_catalogue_lacks(self):
        """50 seeded mutations of the example's match keys."""
        choices = {"id": ["T1053.005", "t1053.005", "T1053", "T9999", "investigation", "Investigation", "planner"],
                   "platform": ["windows", "linux", "Windows"], "section": [["steps"], ["nothing"], []],
                   "starts": [["host"], ["planet"]], "goals": [["account"], ["address"], ["inventory:none"]]}
        random_ = random.Random(7)
        resolved = 0
        for number in range(50):
            data = support.example()
            for task in data["chain"]["task"]:
                for key in task.get("match", []):
                    name = random_.choice(sorted(key.keys() - {"library"}))
                    key[name] = random_.choice(choices[name])
            matches, found = self.of(chain=data["chain"])
            for entry in (m for group in matches.values() for m in group):
                resolved += 1
                cat = found[entry["library"]]
                with self.subTest(number=number, entry=entry):
                    if entry["library"] == "path":
                        for t in entry["starts"] + entry["goals"]:
                            known = cat.item(t[10:]) if t.startswith("inventory:") else t in cat.vocab["types"]
                            self.assertTrue(known)
                    else:
                        item = cat.item(entry["id"])
                        self.assertEqual(item["id"], entry["id"])
                        self.assertLessEqual(set(entry["sections"]), set(item["sections"]))
        self.assertGreater(resolved, 20)


if __name__ == "__main__":
    unittest.main()
