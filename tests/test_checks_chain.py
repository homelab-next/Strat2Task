import os
import tempfile
import unittest
from pathlib import Path

import support

from strat2task import checks


class Base(unittest.TestCase):
    def run_checks(self, chain=None, roles=None, mutate=None):
        data = support.example()
        chain = data["chain"] if chain is None else chain
        if mutate:
            mutate(chain)
        with tempfile.TemporaryDirectory() as tmp:
            folder = support.make_folder(tmp, chain=chain, roles=roles)
            loaded, problems = checks.load_chain(folder)
            known, more = checks.load_roles(folder)
            self.assertEqual(more, [])
            return problems + checks.chain_problems(loaded, known)

    def assertNamed(self, problems, *words):
        self.assertTrue(any(all(w in p for w in words) for p in problems), f"no problem names {words}: {problems}")


def record(chain, rid):
    return next(r for entries in chain.values() for r in entries if r["id"] == rid)


def change(rid, **values):
    def apply(chain):
        for key, value in values.items():
            if value is None:
                del record(chain, rid)[key]
            else:
                record(chain, rid)[key] = value
    return apply


class Structure(Base):
    def refused(self, rid, mutate, *words):
        self.assertNamed(self.run_checks(mutate=mutate), rid, *words)

    def test_the_example_is_clean(self):
        self.assertEqual(self.run_checks(), [])
        with tempfile.TemporaryDirectory() as tmp:
            chain, _ = checks.load_chain(support.make_folder(tmp))
        self.assertEqual([len(chain[k]) for k in ("strategy", "objective", "effect", "task")], [1, 1, 2, 5])

    def test_unknown_and_missing_keys(self):
        self.refused("T-01", change("T-01", team="blue"), "team")
        self.refused("S-01", change("S-01", derived=True), "derived")
        for rid, key in (("S-01", "statement"), ("E-01", "kind"),
                         ("T-01", "basis"), ("T-01", "role"), ("T-01", "kind")):
            with self.subTest(rid=rid, key=key):
                self.refused(rid, change(rid, **{key: None}), key)
        self.refused("T-01", lambda c: record(c, "T-01")["measure"][0].pop("question"), "question")
        self.refused("T-01", lambda c: record(c, "T-01")["match"][0].update(extra="x"), "extra")

    def test_wrong_types_are_problems_not_crashes(self):
        for key, value in (("statement", 4), ("creates", "E-01"), ("creates", 1), ("kind", "hunt"),
                           ("measure", ["x"]), ("match", "x")):
            with self.subTest(key=key, value=value):
                self.refused("T-01", change("T-01", **{key: value}), key)

    def test_id_matches_its_kind(self):
        for bad in ("E-01x", "O-01", "T-1", "T-00001", "t-09"):
            with self.subTest(bad=bad):
                self.assertNamed(self.run_checks(mutate=change("T-05", id=bad)), bad, "id")

    def test_duplicate_id_across_files(self):
        def mutate(chain):
            chain["extra"] = []
        with tempfile.TemporaryDirectory() as tmp:
            folder = support.make_folder(tmp)
            (folder / "chain" / "more.toml").write_text(
                support.chain_toml("task", [support.CHAIN["task"][0]]), encoding="utf-8")
            _, problems = checks.load_chain(folder)
        self.assertNamed(problems, "T-01", "id", "more.toml")

    def test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = support.make_folder(tmp)
            chain = folder / "chain"
            (chain / "broken.toml").write_text("[[task", encoding="utf-8")
            (chain / "schema.toml").write_text('schema = "other/1"\n', encoding="utf-8")
            (chain / "deep.toml").write_text("a = " + "[" * 5000 + "]" * 5000, encoding="utf-8")
            (chain / "top.toml").write_text('schema = "s2t-chain/1"\n[[gap]]\nid = "x"\n', encoding="utf-8")
            (Path(tmp) / "outside.toml").write_text(support.chain_toml("task", []), encoding="utf-8")
            os.symlink(Path(tmp) / "outside.toml", chain / "link.toml")
            _, problems = checks.load_chain(folder)
        for name in ("broken.toml", "schema.toml", "deep.toml", "top.toml", "link.toml"):
            self.assertNamed(problems, name)

    def test_vocabularies(self):
        self.refused("S-01", change("S-01", basis="proposed"), "basis")
        self.refused("O-01", change("O-01", basis="guessed"), "basis")
        self.refused("E-01", change("E-01", kind="wanted"), "kind")
        self.refused("T-01", change("T-01", kind=["fish"]), "kind")
        self.refused("T-01", change("T-01", kind=[]), "kind")
        self.refused("T-01", lambda c: record(c, "T-01")["measure"][0].update(kind="kpi"), "kind")
        self.refused("T-01", lambda c: record(c, "T-01")["match"][0].update(library="other"), "library")

    def test_links(self):
        self.refused("T-01", change("T-01", creates=["E-09"]), "creates", "E-09")
        self.refused("E-01", change("E-01", supports=["T-01"]), "supports", "T-01")
        self.refused("O-01", change("O-01", supports=["E-01"]), "supports", "E-01")
        self.refused("T-01", change("T-01", creates=["E-02"]), "creates", "undesired")
        self.assertEqual(self.run_checks(mutate=change("T-01", creates=["E-01", "E-02"])), [])

    def test_links_upward_are_optional_and_may_skip_a_level(self):
        for rid, key in (("T-01", "creates"), ("E-01", "supports"), ("O-01", "supports")):
            for value in (None, []):
                with self.subTest(rid=rid, value=value):
                    self.assertEqual(self.run_checks(mutate=change(rid, **{key: value})), [])
        for rid, key, parent in (("T-01", "creates", "S-01"), ("T-01", "creates", "O-01"),
                                 ("E-01", "supports", "S-01")):
            with self.subTest(rid=rid, parent=parent):
                self.assertEqual(self.run_checks(mutate=change(rid, **{key: [parent]})), [])

    def linked(self, *links, mutate=None):
        def apply(chain):
            if mutate:
                mutate(chain)
            chain["link"] = [dict(zip(("child", "parent", "author"), one)) for one in links]
        return self.run_checks(mutate=apply)

    def test_link_tables(self):
        bare = change("T-01", creates=None)
        self.assertEqual(self.linked(("T-01", "E-01"), mutate=bare), [])
        self.assertEqual(self.linked(("T-01", "S-01"), mutate=bare), [])
        self.assertNamed(self.linked(("T-01", "E-09")), "T-01", "link", "E-09")
        self.assertNamed(self.linked(("T-09", "E-01")), "T-09", "link")
        self.assertNamed(self.linked(("S-01", "O-01")), "S-01", "O-01", "link")
        self.assertNamed(self.linked(("E-01", "T-01")), "E-01", "T-01", "link")
        self.assertNamed(self.linked(("E-01", "E-02")), "E-01", "E-02", "link")
        self.assertNamed(self.linked(("O-01", "O-01")), "O-01", "cycle")
        self.assertNamed(self.linked(("T-01", "E-02"), mutate=bare), "T-01", "undesired")
        self.assertNamed(self.linked(("T-01", "E-01", "somebody")), "T-01", "author")
        self.assertNamed(self.run_checks(mutate=lambda c: c.update(link=[{"child": "T-01"}])), "parent")

    def nest(self, count):
        def apply(chain):
            for n in range(2, count + 1):
                chain["objective"].append(dict(chain["objective"][0], id=f"O-0{n}", supports=[f"O-0{n - 1}"]))
        return apply

    def test_objective_depth(self):
        self.assertEqual(self.run_checks(mutate=self.nest(3)), [])
        self.assertNamed(self.run_checks(mutate=self.nest(4)), "O-04", "supports", "deep")

    def test_a_cycle_is_named(self):
        def apply(chain):
            self.nest(2)(chain)
            record(chain, "O-01")["supports"] = ["O-02"]
        self.assertNamed(self.run_checks(mutate=apply), "O-01", "O-02", "cycle", "supports")

    def test_measures(self):
        self.refused("E-01", lambda c: record(c, "E-01")["measure"][0].update(kind="mop"), "mop")
        self.refused("T-01", lambda c: record(c, "T-01")["measure"][0].update(kind="moe"), "moe")
        self.refused("E-01", change("E-01", measure=None), "measure")
        self.refused("T-01", change("T-01", measure=None), "measure")
        self.refused("S-01", change("S-01", measure=[dict(support.CHAIN["task"][0]["measure"][0])]), "measure")
        self.refused("T-01", lambda c: record(c, "T-01")["measure"].append(dict(record(c, "T-01")["measure"][0])),
                     "measure", "twice")

    def test_roles(self):
        self.refused("T-01", change("T-01", role="PD-WRL-999"), "role", "PD-WRL-999")
        self.refused("S-01", change("S-01", owner_role="boss"), "owner_role", "boss")

    def test_caps(self):
        for rid, key in (("T-01", "statement"), ("T-01", "conditions"), ("T-03", "asked")):
            limit = {"statement": 240, "conditions": 300, "asked": 200}[key]
            with self.subTest(key=key):
                self.assertEqual(self.run_checks(mutate=change(rid, **{key: "Hunt " + "x" * (limit - 5)})), [])
                self.refused(rid, change(rid, **{key: "Hunt " + "x" * (limit - 4)}), key)
        for key in ("question", "indicator"):
            with self.subTest(key=key):
                self.assertEqual(self.run_checks(mutate=lambda c: record(c, "T-01")["measure"][0].update(
                    {key: "y" * 200})), [])
                self.refused("T-01", lambda c: record(c, "T-01")["measure"][0].update({key: "y" * 201}), key)

    def test_count_caps(self):
        def measures(count):
            def apply(chain):
                one = record(chain, "T-01")["measure"][0]
                record(chain, "T-01")["measure"] = [dict(one, id=f"m{n}") for n in range(count)]
            return apply

        def matches(count):
            def apply(chain):
                record(chain, "T-01")["match"] = [{"library": "hunt", "id": f"T10{n:02}"} for n in range(count)]
            return apply

        def tasks(count):
            def apply(chain):
                one = chain["task"][4]
                chain["task"] = [dict(one, id=f"T-{n:03}") for n in range(count)]
            return apply

        self.assertEqual(self.run_checks(mutate=measures(6)), [])
        self.refused("T-01", measures(7), "measure")
        self.assertEqual(self.run_checks(mutate=matches(8)), [])
        self.refused("T-01", matches(9), "match")
        self.assertEqual(self.run_checks(mutate=tasks(400)), [])
        self.assertNamed(self.run_checks(mutate=tasks(401)), "task", "400")

    def test_denied_term(self):
        self.refused("T-01", change("T-01", statement="Hunt with Splunk for persistence."), "splunk")

    def test_nothing_shaped_like_an_address_a_host_or_a_mail(self):
        for text in ("host 192.0.2.7", "host 2001:db8::1", "files.example.com", "a.rivera@example.com"):
            with self.subTest(text=text):
                self.refused("T-01", change("T-01", statement=f"Hunt on {text} now."), "statement")
        self.refused("T-01", change("T-01", conditions="see files.example.org"), "conditions")
        self.assertEqual(self.run_checks(mutate=change("T-01", conditions="e.g. weekly, T1053.005.")), [])

    def test_no_line_breaks_or_control_characters(self):
        for bad in ("Hunt\\nstatus: confirmed", "Hunt\\u2028x", "Hunt \\u001b[2J", "Hunt \\u202e x"):
            text = bad.encode().decode("unicode_escape")
            with self.subTest(bad=bad):
                self.refused("T-01", change("T-01", statement=text), "statement")

    def test_a_task_does_not_start_with_an_article(self):
        for start in ("The ", "Our "):
            with self.subTest(start=start):
                self.refused("T-01", change("T-01", statement=start + "hunt happens."), "statement")

    def test_other_has_no_match(self):
        self.refused("T-04", change("T-04", kind=["other"]), "match", "other")

    def test_a_match_is_of_one_of_the_tasks_libraries(self):
        self.refused("T-01", change("T-01", match=[{"library": "clear", "id": "T1053.005"}]), "library", "clear")

    def test_match_keys(self):
        self.refused("T-01", change("T-01", match=[{"library": "hunt"}]), "match", "id")
        self.refused("T-03", change("T-03", match=[{"library": "path", "starts": ["host"]}]), "match", "goals")
        self.refused("T-01", change("T-01", match=[{"library": "hunt", "id": "x; rm -rf ~"}]), "match", "id")
        self.refused("T-01", change("T-01", match=[{"library": "hunt", "id": "T1053.005", "starts": ["host"]}]),
                     "match", "starts")

    def test_attack_and_csf_tags(self):
        self.refused("E-01", change("E-01", attack=["T9999"]), "attack", "T9999")
        self.assertEqual(self.run_checks(mutate=change("E-01", csf=["DE.CM-09"])), [])
        self.refused("E-01", change("E-01", csf=["everything"]), "csf")

    def test_warnings(self):
        for words in (" by ensuring review.", " using logs.", " through review."):
            data = support.example()
            data["chain"]["objective"][0]["statement"] = "Persistence is found" + words
            with self.subTest(words=words), tempfile.TemporaryDirectory() as tmp:
                folder = support.make_folder(tmp, chain=data["chain"])
                chain, _ = checks.load_chain(folder)
                warnings = checks.chain_warnings(chain)
                self.assertNamed(warnings, "O-01", "statement", "ways-and-means")
                self.assertEqual(checks.chain_problems(chain, checks.load_roles(folder)[0]), [])

    def test_shuffled_tables_give_the_same_problems(self):
        def broken(chain):
            record(chain, "T-01")["role"] = "nobody"
            record(chain, "T-03")["creates"] = ["E-09"]

        def shuffled(chain):
            broken(chain)
            chain["task"].reverse()
            chain["effect"].reverse()

        first = self.run_checks(mutate=broken)
        self.assertEqual(len(first), 2)
        self.assertEqual(self.run_checks(mutate=shuffled), first)


class Roles(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "roles.toml").write_text(text, encoding="utf-8")
            return checks.load_roles(Path(tmp))

    def test_bad_roles_files(self):
        for text in ("[roles", 'extra = 1\n', '[roles."a"]\n', '[roles."a"]\ntitle="A"\n[people."x"]\nroles=["b"]\n',
                     '[roles."a"]\ntitle="A"\n[may_confirm]\nplan=["a"]\n',
                     '[roles."a"]\ntitle="A"\n[people."model:x"]\nroles=["a"]\n'):
            with self.subTest(text=text):
                self.assertTrue(self.load(text)[1])

    def test_defaults(self):
        roles, problems = self.load('[roles."a"]\ntitle="A"\n[roles."leader"]\ntitle="L"\n')
        self.assertEqual(problems, [])
        self.assertEqual(roles["may_confirm"]["strategy"], ["leader", "policy-owner"])
        self.assertEqual(roles["may_confirm"]["task"], ["a", "leader"])
        self.assertIs(roles["synthetic"], False)
        self.assertIs(roles["forbid_remote_models"], False)


if __name__ == "__main__":
    unittest.main()
