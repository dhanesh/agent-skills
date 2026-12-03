#!/usr/bin/env python3
"""The A/B rows for the replay-and-pins run (R10 of
docs/factory/2026-12-04-replay-and-pins-spec.md).

Checks that scripts/ab-validate.py carries SINCE_REPLAY_PINS and the six rows of
check_replay_pins, and that each row's probe gives the head value on this tree:

- spec-first-planning: spec_lint --survey lists each spec's FAIL lines with totals;
- spec-first-planning: spec_lint --unattended FAILs an escaped version pin;
- spec-first-planning: it prints one PIN-RECIPE line for a recipe pin and still passes;
- spec-first-planning: the installed check reads master in a master-only repository;
- spec-first-planning: spec_to_tasks --envelope writes the plan's critical list;
- factory-conductor: init refuses a plan whose critical list names an unknown field.

Then it runs the six rows against the tree before the change (`SINCE_REPLAY_PINS^1`,
extracted with `git archive` into a temp dir) and expects six IMPROVED marks. The probes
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
LABELS = ["spec-first-planning"] * 5 + ["factory-conductor"]
SKILLS = ["spec-first-planning", "factory-conductor"]


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_replay_pins", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReplayPinsRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()
        cls.fx = cls.ab.replay_pins_fixture(REPO)

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_REPLAY_PINS = "[0-9a-f]{7,40}"  # ')
        self.assertTrue(re.fullmatch(r"[0-9a-f]{7,40}", self.ab.SINCE_REPLAY_PINS))

    def test_six_rows_and_wired(self):
        body = self.text.split("def check_replay_pins(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row("), 6)
        self.assertEqual(body.count("since=SINCE_REPLAY_PINS"), 6)
        self.assertEqual(body.count("row(s, "), 5)
        self.assertIn('s = "spec-first-planning"', body)
        self.assertIn('row("factory-conductor", ', body)
        self.assertIn("        check_replay_pins(old, REPO)\n", self.text)

    def _probe(self, fn, *args):
        m = fn(REPO, *args)
        self.assertNotIn("_error", m, m)
        return m

    def test_fixture(self):
        self.assertNotIn("_error", self.fx, self.fx)
        self.assertNotEqual(self.fx["full"], self.fx["failing"])
        self.assertIn(self.fx["base_req"], self.fx["full"])

    def test_survey(self):
        m = self._probe(self.ab.replay_pins_survey, self.fx)
        self.assertEqual((m["rc"], m["usage"], len(m["survey"])), (0, 0, 1), m)
        self.assertTrue(m["survey"][0].startswith("SURVEY: docs/b-fail.md: FAIL: "), m)
        self.assertEqual(m["survey_result"],
                         "SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s)")

    def test_escaped_pin_fails(self):
        m = self._probe(self.ab.replay_pins_escaped, self.fx)
        self.assertEqual((m["rc"], m["result"], len(m["fails"])), (1, "FAIL", 1), m)
        self.assertIn("R1 bumps scratch/SKILL.md from 1.2.0 to 1.3.0", m["fails"][0])
        self.assertIn("scratch/assets/test_pin.py", m["fails"][0])

    def test_recipe_pin_notes_and_passes(self):
        m = self._probe(self.ab.replay_pins_recipe, self.fx)
        self.assertEqual((m["rc"], m["result"], m["fails"]), (0, "PASS", []), m)
        self.assertEqual(m["recipes"], [self.ab._RP_RECIPE_LINE])

    def test_master_only_repository(self):
        m = self._probe(self.ab.replay_pins_master, self.fx)
        self.assertEqual((m["rc"], m["notes"], m["stale"]),
                         (0, [], [self.ab._RP_MASTER_STALE]), m)

    def test_critical_list(self):
        m = self._probe(self.ab.replay_pins_critical, self.fx)
        self.assertEqual((m["rc"], m["envelopes"], m["has_key"], m["critical"]),
                         (0, 1, 1, ["tasks[].cells", "verification"]), m)

    def test_conductor_refuses_unknown_critical_field(self):
        m = self._probe(self.ab.replay_pins_conductor)
        self.assertEqual((m["rc"], m["run"], m["run_dirs"], m["new_branches"]),
                         (2, 0, 0, []), m)
        self.assertEqual(len(m["fails"]), 1, m)
        self.assertTrue(m["fails"][0].startswith(
            "FAIL: plan field tasks[].future_hint is critical and unknown to "
            "factory-conductor %s; " % m["version"]), m)
        self.assertIn(self.ab._RP_FIELD_URL, m["fails"][0])

    def test_rows_improved_against_the_tree_before_the_change(self):
        parent = self.ab.SINCE_REPLAY_PINS + "^1"
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet",
                            parent + "^{commit}"], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("%s is not in this clone (shallow?)" % parent)
        tree = tempfile.mkdtemp(prefix="ab-rp-base-")
        try:
            arc = subprocess.run(["git", "-C", REPO, "archive", parent, *SKILLS],
                                 capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", tree], input=arc.stdout, check=True)
            self.ab.ROWS.clear()
            del self.ab.PROBE_ERRORS[:]
            self.ab.check_replay_pins(tree, REPO)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["since"] == self.ab.SINCE_REPLAY_PINS]
        self.assertEqual([r["skill"] for r in rows], LABELS)
        # A base without SINCE_REPLAY_PINS in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 6, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
