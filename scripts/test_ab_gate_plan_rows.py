#!/usr/bin/env python3
"""The A/B rows for verification-skill-forge's `forge.py gate-plan` (R7).

Checks that scripts/ab-validate.py carries SINCE_GATE_PLAN and the three rows labelled
`verification-skill-forge (gate plan)`, and that each row's probe gives FAIL, PASS and
FAIL on this tree. The probes build their fixtures in temp dirs, so the run takes
seconds and writes nothing to the repo. stdlib only, offline.
"""
import importlib.util
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
AB = os.path.join(HERE, "ab-validate.py")
LABEL = "verification-skill-forge (gate plan)"


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_gate_plan", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GatePlanRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_GATE_PLAN = "[0-9a-f]{7,40}"')
        self.assertTrue(re.fullmatch(r"[0-9a-f]{7,40}", self.ab.SINCE_GATE_PLAN))

    def test_three_rows_and_wired(self):
        self.assertIn('s = "%s"' % LABEL, self.text)
        body = self.text.split("def check_gate_plan(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row(s, "), 3)
        self.assertEqual(body.count("since=SINCE_GATE_PLAN"), 3)
        self.assertIn("        check_gate_plan(old, REPO)\n", self.text)

    def _probe(self, fn):
        m = fn(REPO)
        self.assertNotIn("_error", m, m)
        self.assertEqual(m["no_command"], 0, m)
        return m

    def test_run1_fails(self):
        m = self._probe(self.ab.gate_plan_run1)
        self.assertEqual((m["rc"], m["result"]), (1, "FAIL"), m)
        self.assertEqual(len(m["fails"]), 1, m)
        self.assertTrue(m["fails"][0].startswith(
            "FAIL: T1 will have to prove postmortem-ontology"), m)

    def test_fixed_passes(self):
        m = self._probe(self.ab.gate_plan_fixed)
        self.assertEqual((m["rc"], m["result"], m["fails"]), (0, "PASS", []), m)

    def test_timeout_fails(self):
        m = self._probe(self.ab.gate_plan_timeout)
        self.assertEqual((m["rc"], m["result"]), (1, "FAIL"), m)
        self.assertEqual(len(m["fails"]), 1, m)
        self.assertIn("did not finish inside 1 s", m["fails"][0])

    def test_rows_improved_against_a_tree_without_gate_plan(self):
        # A stand-in baseline: a forge.py whose argparse has no gate-plan command.
        import tempfile
        tree = tempfile.mkdtemp(prefix="ab-gp-base-")
        assets = os.path.join(tree, "verification-skill-forge", "assets")
        os.makedirs(assets)
        with open(os.path.join(assets, "forge.py"), "w", encoding="utf-8") as f:
            f.write("import argparse\np = argparse.ArgumentParser()\n"
                    "p.add_subparsers(dest='cmd').add_parser('lint')\np.parse_args()\n")
        self.ab.ROWS.clear()
        self.ab.check_gate_plan(tree, REPO)
        rows = [r for r in self.ab.ROWS if r["skill"] == LABEL]
        self.assertEqual(len(rows), 3)
        # A base with no SINCE_GATE_PLAN in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 3, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
