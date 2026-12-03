#!/usr/bin/env python3
"""The A/B rows for the ontology chain (R9 of docs/factory/2026-12-03-ontology-chain-spec.md).

Checks that scripts/ab-validate.py carries SINCE_ONTOLOGY_CHAIN and the four rows of
check_ontology_chain, and that each row's probe gives the head value on this tree:

- spec-first-planning: spec_to_tasks --json gives the covering task a `cells` list;
- verification-skill-forge: gate-plan FAILs a task cell that no declared feature lists;
- factory-conductor: the evidence gate rejects the task as cell-unproven;
- spec-first-planning (grant ontology): write_grant --ontology grants a USE spec.

Then it runs the four rows against the tree before the change (`SINCE_ONTOLOGY_CHAIN^1`,
extracted with `git archive` into a temp dir) and expects four IMPROVED marks. The probes
build their fixtures in temp dirs, so the run takes seconds and writes nothing to the repo.
stdlib only, offline.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
AB = os.path.join(HERE, "ab-validate.py")
LABELS = ["spec-first-planning", "verification-skill-forge", "factory-conductor",
          "spec-first-planning (grant ontology)"]
SKILLS = ["spec-first-planning", "verification-skill-forge", "factory-conductor"]


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_ontology_chain", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class OntologyChainRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_ONTOLOGY_CHAIN = "[0-9a-f]{7,40}"')
        self.assertTrue(re.fullmatch(r"[0-9a-f]{7,40}", self.ab.SINCE_ONTOLOGY_CHAIN))

    def test_four_rows_and_wired(self):
        body = self.text.split("def check_ontology_chain(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row("), 4)
        self.assertEqual(body.count("since=SINCE_ONTOLOGY_CHAIN"), 4)
        for label in LABELS:
            self.assertIn('row("%s", ' % label, body)
        self.assertIn("        check_ontology_chain(old, REPO)\n", self.text)

    def _probe(self, fn, *args):
        m = fn(REPO, *args)
        self.assertNotIn("_error", m, m)
        return m

    def test_compiler_emits_cells(self):
        m = self._probe(self.ab.ontology_chain_spec_cells)
        self.assertEqual((m["rc"], m["t1"], m["t2_key"]),
                         (0, ["Backend.file x reopen", "Backend.file x query"], 0), m)

    def test_gate_plan_fails_the_unlisted_cell(self):
        m = self._probe(self.ab.ontology_chain_gate_plan)
        self.assertEqual((m["rc"], m["result"], len(m["fails"])), (1, "FAIL", 1), m)
        self.assertTrue(m["fails"][0].startswith(
            "FAIL: T1 covers Backend.s3 x reopen, but no feature it declares lists"), m)

    def test_evidence_gate_rejects_cell_unproven(self):
        m = self._probe(self.ab.ontology_chain_evidence)
        self.assertEqual(
            (m["rc"], m["verdict"]),
            (3, "EVIDENCE: T1 reject cell-unproven Note.untitled x api"), m)

    def test_write_grant_grants_with_ontology(self):
        fx = self._probe(self.ab.ontology_chain_grant_fixture)
        m = self._probe(self.ab.ontology_chain_grant, fx)
        self.assertEqual((m["rc"], m["result"]), (0, "GRANT"), m)

    def test_rows_improved_against_the_tree_before_the_change(self):
        parent = self.ab.SINCE_ONTOLOGY_CHAIN + "^1"
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet",
                            parent + "^{commit}"], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("%s is not in this clone (shallow?)" % parent)
        tree = tempfile.mkdtemp(prefix="ab-oc-base-")
        try:
            arc = subprocess.run(["git", "-C", REPO, "archive", parent, *SKILLS],
                                 capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", tree], input=arc.stdout, check=True)
            self.ab.ROWS.clear()
            del self.ab.PROBE_ERRORS[:]
            self.ab.check_ontology_chain(tree, REPO)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["since"] == self.ab.SINCE_ONTOLOGY_CHAIN]
        self.assertEqual([r["skill"] for r in rows], LABELS)
        # A base without SINCE_ONTOLOGY_CHAIN in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 4, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
