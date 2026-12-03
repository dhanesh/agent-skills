#!/usr/bin/env python3
"""The outcome eval grades gate-plan (spec docs/factory/2026-12-03-forge-gate-plan-spec.md,
R3). Runs eval/run_eval.py as a subprocess and checks that it prints one passing CHECK
line per gate-plan fixture and ends with EVAL_RESULT: PASS. stdlib only, offline."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL = os.path.join(os.path.dirname(HERE), "eval", "run_eval.py")

# One CHECK name per gate-plan fixture; run_eval.py prints each exactly once.
GATE_PLAN_CHECKS = (
    "gate-plan: the run 1 plan against the map before the fix FAILs naming T1 and "
    "postmortem-ontology",
    "gate-plan: the run 1 plan against the fixed map PASSes",
    "gate-plan negative: a declared feature with no feature file FAILs",
    "gate-plan negative: --time --cap 1 FAILs a verify command that outlives the cap",
    "gate-plan negative: --time refuses an intake plan (exit 2)",
)


class EvalGradesGatePlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run([sys.executable, EVAL], capture_output=True, text=True,
                           encoding="utf-8", timeout=180)
        cls.rc, cls.out = r.returncode, r.stdout
        cls.lines = r.stdout.splitlines()

    def test_each_gate_plan_fixture_has_one_passing_check(self):
        for name in GATE_PLAN_CHECKS:
            with self.subTest(check=name):
                hits = [ln for ln in self.lines if ln.startswith("CHECK: %s — " % name)]
                self.assertEqual(len(hits), 1, "want one CHECK line for %r\n%s"
                                 % (name, self.out))
                self.assertIn(" — PASS (", hits[0])

    def test_eval_passes(self):
        last = self.lines[-1] if self.lines else ""
        self.assertTrue(last.startswith("EVAL_RESULT: PASS ("), self.out)
        self.assertEqual(self.rc, 0, self.out)


if __name__ == "__main__":
    unittest.main()
