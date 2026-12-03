#!/usr/bin/env python3
"""The A/B rows for the feedback fixes (R9 of docs/factory/2026-12-03-feedback-fixes-spec.md).

Checks that scripts/ab-validate.py carries SINCE_FEEDBACK_FIXES and the four rows of
check_feedback_fixes, and that each row's probe gives the head value on this tree:

- spec-first-planning: spec_lint --unattended FAILs an installed skill older than main;
- spec-first-planning: it FAILs D14 and D15 of the ontology-chain spec, which cite names
  found in tracked code, with no [checked: <argv>] hint;
- spec-first-planning: it FAILs a version bump whose old-version pin is in no where list;
- verification-skill-forge: gate-plan --time --cmd times commands with no plan.

Then it runs the four rows against the tree before the change (`SINCE_FEEDBACK_FIXES^1`,
extracted with `git archive` into a temp dir) and expects four IMPROVED marks. The probes
build their fixtures in temp dirs and point HOME and SPEC_LINT_SKILL_ROOTS at temp dirs,
so the run reads no installed skill and writes nothing to the repo. stdlib only, offline.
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
LABELS = ["spec-first-planning", "spec-first-planning", "spec-first-planning",
          "verification-skill-forge"]
SKILLS = ["spec-first-planning", "verification-skill-forge"]


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_feedback_fixes", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FeedbackFixesRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()
        cls.fx = cls.ab.feedback_fixes_fixture(REPO)

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_FEEDBACK_FIXES = "[0-9a-f]{7,40}"')
        self.assertTrue(re.fullmatch(r"[0-9a-f]{7,40}", self.ab.SINCE_FEEDBACK_FIXES))

    def test_four_rows_and_wired(self):
        body = self.text.split("def check_feedback_fixes(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row("), 4)
        self.assertEqual(body.count("since=SINCE_FEEDBACK_FIXES"), 4)
        self.assertEqual(body.count("row(s, "), 3)
        self.assertIn('s = "spec-first-planning"', body)
        self.assertIn('row("verification-skill-forge", ', body)
        self.assertIn("        check_feedback_fixes(old, REPO)\n", self.text)

    def _probe(self, fn, *args):
        m = fn(REPO, *args)
        self.assertNotIn("_error", m, m)
        return m

    def test_fixture(self):
        self.assertNotIn("_error", self.fx, self.fx)
        self.assertIn(self.fx["base_decision"], self.fx["full"])
        self.assertIn(self.fx["base_req"], self.fx["full"])

    def test_stale_installed_skill_fails(self):
        m = self._probe(self.ab.feedback_fixes_stale, self.fx)
        self.assertEqual((m["rc"], m["result"], m["fails"]),
                         (1, "FAIL", [self.ab._FF_STALE]), m)

    def test_unchecked_decisions_fail(self):
        m = self._probe(self.ab.feedback_fixes_checked, self.fx)
        self.assertEqual((m["rc"], m["result"], len(m["fails"])), (1, "FAIL", 2), m)
        self.assertTrue(m["fails"][0].startswith(
            "FAIL: D14 cites `evidence-failed`, found in tracked code (conductor.py)"), m)
        self.assertTrue(m["fails"][1].startswith(
            "FAIL: D15 cites `ontology_grammar.parse_cell`, found in tracked code "
            "(ontology_grammar.py)"), m)

    def test_unlisted_pin_fails(self):
        m = self._probe(self.ab.feedback_fixes_pins, self.fx)
        self.assertEqual((m["rc"], m["result"], len(m["fails"])), (1, "FAIL", 1), m)
        self.assertIn("R1 bumps scratch/SKILL.md from 1.2.0 to 1.3.0", m["fails"][0])
        self.assertIn("scratch/assets/test_tool.py", m["fails"][0])

    def test_gate_plan_cmd_times(self):
        m = self._probe(self.ab.feedback_fixes_gate_plan_cmd)
        self.assertEqual((m["rc"], m["result"], m["usage"], len(m["times"])),
                         (1, "FAIL", 0, 2), m)
        self.assertRegex(m["times"][0], r"^TIME: - \d+\.\d\ds \{python\} -c pass \(exit 0\)$")
        self.assertTrue(m["times"][1].endswith("(stopped at the cap)"), m)
        self.assertEqual(len(m["fails"]), 1, m)
        self.assertIn("did not finish inside 1 s", m["fails"][0])

    def test_rows_improved_against_the_tree_before_the_change(self):
        parent = self.ab.SINCE_FEEDBACK_FIXES + "^1"
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet",
                            parent + "^{commit}"], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("%s is not in this clone (shallow?)" % parent)
        tree = tempfile.mkdtemp(prefix="ab-ff-base-")
        try:
            arc = subprocess.run(["git", "-C", REPO, "archive", parent, *SKILLS],
                                 capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", tree], input=arc.stdout, check=True)
            self.ab.ROWS.clear()
            del self.ab.PROBE_ERRORS[:]
            self.ab.check_feedback_fixes(tree, REPO)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["since"] == self.ab.SINCE_FEEDBACK_FIXES]
        self.assertEqual([r["skill"] for r in rows], LABELS)
        # A base without SINCE_FEEDBACK_FIXES in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 4, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
