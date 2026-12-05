#!/usr/bin/env python3
"""The A/B rows for the pins-and-monitor run (R9 of
docs/factory/2026-12-04-pins-and-monitor-spec.md).

Checks that scripts/ab-validate.py carries SINCE_PINS_MONITOR and the six rows of
check_pins_monitor, and that each row's probe gives the head value on this tree:

- spec-first-planning: a stale pin that only another requirement's where list names FAILs;
- spec-first-planning: a prose version in a recipe prints one PIN-RECIPE line;
- spec-first-planning: a recipe in the skill's own folder prints one PIN-RECIPE line;
- spec-first-planning: --survey prints an installed-copy STALE line once;
- scripts (ab-monitor): ab_monitor.py check names a WORSE row that is new since record;
- scripts (ab-validate --only): --only picks a subset and refuses an unknown skill.

Then it runs the six rows against the tree before the change (`SINCE_PINS_MONITOR^1`,
extracted with `git archive` into a temp dir) and expects six IMPROVED marks, and runs
them with this tree in both arms and expects six HELD* marks, so each row uses one
formatter for both arms. No test runs an A/B. The probes build their fixtures in temp
dirs and point HOME and SPEC_LINT_SKILL_ROOTS at temp dirs, so the run reads no installed
skill and writes nothing to the repo. stdlib only, offline.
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
LABELS = (["spec-first-planning"] * 4
          + ["scripts (ab-monitor)", "scripts (ab-validate --only)"])
PATHS = ["spec-first-planning", "scripts"]


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_pins_monitor", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PinsMonitorRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()
        cls.fx = cls.ab.pins_monitor_fixture(REPO)

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_PINS_MONITOR = "[0-9a-f]{7,40}"  # ')
        self.assertTrue(re.fullmatch(r"[0-9a-f]{7,40}", self.ab.SINCE_PINS_MONITOR))

    def test_six_rows_mapped_and_wired(self):
        body = self.text.split("def check_pins_monitor(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row("), 6)
        self.assertEqual(body.count("since=SINCE_PINS_MONITOR"), 6)
        self.assertEqual(body.count("row(s, "), 4)
        self.assertIn('s = "spec-first-planning"', body)
        self.assertIn('row("scripts (ab-monitor)", ', body)
        self.assertIn('row("scripts (ab-validate --only)", ', body)
        self.assertEqual(set(self.ab.CHECK_LABELS["check_pins_monitor"]), set(LABELS))
        # A later run's check may follow check_pins_monitor; it comes after the
        # replay-pins and bench-briefs checks.
        order = list(self.ab.CHECK_LABELS)
        self.assertGreater(order.index("check_pins_monitor"),
                           order.index("check_replay_pins"))
        self.assertGreater(order.index("check_pins_monitor"),
                           order.index("check_bench_briefs"))
        self.assertIn("        check_replay_pins(old, REPO)\n"
                      "        check_pins_monitor(old, REPO)\n", self.text)

    def _probe(self, fn, *args):
        m = fn(REPO, *args)
        self.assertNotIn("_error", m, m)
        return m

    def test_fixture(self):
        self.assertNotIn("_error", self.fx, self.fx)
        two = self.fx["two_req"]
        self.assertIn("[where: scratch/SKILL.md]", two)
        self.assertIn("[where: scratch/assets/test_pin.py]", two)
        self.assertIn("reqs: R1, R2;", two)

    def test_stale_pin_in_another_where_list_fails(self):
        m = self._probe(self.ab.pins_monitor_other_where, self.fx)
        self.assertEqual((m["rc"], m["result"], len(m["fails"])), (1, "FAIL", 1), m)
        self.assertIn("R1 bumps scratch/SKILL.md from 1.2.0 to 1.3.0", m["fails"][0])
        self.assertIn("scratch/assets/test_pin.py;", m["fails"][0])
        self.assertIn("add each to R1's where list", m["fails"][0])

    def test_prose_recipe_notes_and_passes(self):
        m = self._probe(self.ab.pins_monitor_prose, self.fx)
        self.assertEqual((m["rc"], m["result"], m["fails"]), (0, "PASS", []), m)
        self.assertEqual(m["recipes"], [self.ab._pm_recipe_line(self.ab._PM_PROSE_RECIPE)])

    def test_own_folder_recipe_notes_and_passes(self):
        m = self._probe(self.ab.pins_monitor_own_folder, self.fx)
        self.assertEqual((m["rc"], m["result"], m["fails"]), (0, "PASS", []), m)
        self.assertEqual(m["recipes"], [self.ab._pm_recipe_line(self.ab._PM_OWN_RECIPE)])

    def test_survey_prints_stale_once(self):
        m = self._probe(self.ab.pins_monitor_survey, self.fx)
        self.assertEqual((m["rc"], m["survey"]), (0, [self.ab._PM_SURVEY_STALE]), m)
        self.assertEqual(m["survey_result"],
                         "SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s)")

    def test_ab_monitor(self):
        m = self._probe(self.ab.pins_monitor_ab_monitor)
        self.assertEqual((m["present"], m["record_rc"], m["check_rc"], m["next"]),
                         (1, 0, 3, 1), m)
        self.assertEqual(m["monitor"], ["MONITOR: new WORSE demo :: a new row"])

    def test_only(self):
        m = self._probe(self.ab.pins_monitor_only)
        self.assertEqual((m["rc"], m["usage"], m["names"], m["skip"], m["subset"]),
                         (2, 1, 1, 0, 1), m)

    def _rows(self, old):
        self.ab.ROWS.clear()
        del self.ab.PROBE_ERRORS[:]
        self.ab.check_pins_monitor(old, REPO)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["since"] == self.ab.SINCE_PINS_MONITOR]
        self.assertEqual([r["skill"] for r in rows], LABELS)
        return rows

    def test_rows_improved_against_the_tree_before_the_change(self):
        parent = self.ab.SINCE_PINS_MONITOR + "^1"
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet",
                            parent + "^{commit}"], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("%s is not in this clone (shallow?)" % parent)
        tree = tempfile.mkdtemp(prefix="ab-pm-base-")
        try:
            arc = subprocess.run(["git", "-C", REPO, "archive", parent, *PATHS],
                                 capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", tree], input=arc.stdout, check=True)
            rows = self._rows(tree)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        # A base without SINCE_PINS_MONITOR in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 6, [(r["old"], r["new"]) for r in rows])

    def test_rows_held_when_both_arms_are_this_tree(self):
        head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        if not self.ab._is_ancestor(self.ab.SINCE_PINS_MONITOR, head):
            self.skipTest("SINCE_PINS_MONITOR is not an ancestor of HEAD")
        rows = self._rows(REPO)
        # Once the change lands, both arms measure the same: one formatter, HELD*.
        marks = [self.ab.classify_row(r, head)[0] for r in rows]
        self.assertEqual(marks, ["HELD*"] * 6, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
