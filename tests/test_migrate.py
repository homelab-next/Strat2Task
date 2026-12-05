import shutil
import tempfile
import unittest
from pathlib import Path

import support
from test_cli_chain import run

from strat2task import cli, confirm, links, migrate, status, tomlout
from strat2task.chain import Chain

V1 = support.FIXTURES / "v1-folder"
IDS = ("S-01", "O-01", "E-01", "E-02", "T-01", "T-02", "T-03", "T-04", "T-05")
# what the code before the migration gave on this folder
BUILT = dict.fromkeys(IDS, "confirmed") | {"T-05": "proposed"}


def statuses(folder):
    chain, records = Chain(folder), status.records(folder)
    return {rid: status.of(chain, records, rid) for rid in IDS}


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Migrate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "v1"
        shutil.copytree(V1, self.folder)

    def entries(self, name):
        return status.records(self.folder)[name]

    def edit(self, path, old, new):
        path = self.folder / path
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def test_the_frozen_folder_is_a_version_one_folder(self):
        self.assertNotIn(b"scheme", (self.folder / "records" / "confirm.toml").read_bytes())
        chain = Chain(self.folder)
        self.assertEqual([e["sha256"] == chain.sha256_v1(e["id"]) for e in confirm.read(self.folder)], [True] * 8)
        self.assertNotEqual(chain.sha256("T-01"), chain.sha256_v1("T-01"))

    def test_the_same_statuses_before_and_after(self):
        self.assertEqual(statuses(self.folder), BUILT)
        before = files(self.folder)
        self.assertTrue(migrate.run(self.folder))
        self.assertEqual(statuses(self.folder), BUILT)
        after = files(self.folder)
        self.assertEqual({n for n in after if after[n] != before.get(n)},
                         {"records/confirm.toml", "records/links.toml"})

    def test_a_second_run_writes_nothing(self):
        self.assertTrue(migrate.run(self.folder))
        first = files(self.folder)
        self.assertEqual(migrate.run(self.folder), [])
        self.assertEqual(files(self.folder), first)

    def test_one_link_confirmation_per_parent_marked_migrated(self):
        migrate.run(self.folder)
        found = links.read(self.folder)
        self.assertEqual([(e["child"], e["parent"]) for e in found],
                         [("E-01", "O-01"), ("E-02", "O-01"), ("O-01", "S-01"),
                          *((f"T-0{n}", "E-01") for n in range(1, 5))])
        self.assertTrue(all(e["migrated"] is True and e["by"] == "a.rivera" and e["date"] == support.DATE
                            for e in found))
        chain, records = Chain(self.folder), status.records(self.folder)
        self.assertEqual({links.state(chain, records, e["child"], e["parent"]) for e in found}, {"confirmed"})

    def test_an_entry_that_was_stale_is_left_and_stays_stale(self):
        self.edit("chain/tasks.toml", "Hunt for scheduled-task persistence on workstations.",
                  "Hunt for scheduled-task persistence.")
        old = [e for e in confirm.read(self.folder) if e["id"] == "T-01"]
        self.assertEqual(statuses(self.folder)["T-01"], "stale")
        migrate.run(self.folder)
        self.assertEqual([e for e in confirm.read(self.folder) if e["id"] == "T-01"], old)
        self.assertEqual(statuses(self.folder), BUILT | {"T-01": "stale"})
        self.assertNotIn("T-01", [e["child"] for e in links.read(self.folder)])

    def test_a_change_above_was_stale_below_and_still_is(self):
        self.edit("chain/objectives.toml", "is found within 24 hours.", "is found")
        wanted = BUILT | dict.fromkeys(("O-01", "E-01", "E-02", "T-01", "T-02", "T-03", "T-04"), "stale")
        self.assertEqual(statuses(self.folder), wanted)
        migrate.run(self.folder)
        self.assertEqual(statuses(self.folder), wanted)

    def test_a_new_confirmation_does_not_lose_the_old_ones(self):
        confirm.add(self.folder, ["T-05"], "a.rivera", support.DATE)
        self.assertEqual(statuses(self.folder), dict.fromkeys(IDS, "confirmed"))
        migrate.run(self.folder)
        self.assertEqual(statuses(self.folder), dict.fromkeys(IDS, "confirmed"))

    def test_reviews_keep_counting_and_keep_their_order(self):
        chain = Chain(self.folder)
        entries = [{"id": rid, "sha256": chain.sha256_v1(rid), "by": "m.okafor", "date": support.DATE,
                    "verdict": verdict, "notes": "read"} for rid, verdict in (("T-01", "pass"), ("T-02", "fail"))]
        (self.folder / "records" / "review.toml").write_text(tomlout.dumps({"review": entries}), encoding="utf-8")
        wanted = BUILT | {"T-01": "reviewed"}
        self.assertEqual(statuses(self.folder), wanted)
        confirm.review(self.folder, "T-02", "m.okafor", support.DATE, "pass", "fixed")
        self.assertEqual(statuses(self.folder)["T-02"], "reviewed")
        migrate.run(self.folder)
        self.assertEqual(statuses(self.folder), wanted | {"T-02": "reviewed"})

    def test_the_command(self):
        code, out, err = run("--data", self.folder, "migrate")
        self.assertEqual(code, 0, err)
        self.assertIn("T-04", out)
        self.assertEqual(run("--data", self.folder, "migrate")[:2], (0, "nothing to migrate\n"))
        self.assertEqual(run("--data", cli.EXAMPLE, "migrate")[0], 1)


if __name__ == "__main__":
    unittest.main()
