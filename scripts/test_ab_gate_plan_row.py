#!/usr/bin/env python3
"""The A/B row "gate-plan --time --cmd times commands with no plan" (R1 of
docs/factory/2026-12-04-pins-and-monitor-spec.md).

Both arms of the row print their value through one formatter, `_ff_gp_shown`. So:

- when the base and the head behave the same, the row reads HELD*;
- when the head's gate-plan stops printing the TIME line of the command that exits
  inside the 1 s cap, the row still reads WORSE.

The test runs only this row: it stubs the spec-lint fixture of check_feedback_fixes, so
the three spec_lint rows are skipped, and it never runs a full ab-validate. The planted
head is a copy of verification-skill-forge in a temp dir. The probe builds its scratch
repository in a temp dir and points HOME at it. stdlib only, offline.
"""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
AB = os.path.join(HERE, "ab-validate.py")
SKILL = "verification-skill-forge"
DIMENSION = "gate-plan --time --cmd times commands with no plan"
# The TIME line that gate_plan.py writes for a command that finished inside the cap.
FAST_TIME_WRITE = 'out.write("TIME: %s %.2fs %s (%s)%s\\n" % (tid, elapsed, show(cmd), status,'


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_gate_plan_row", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GatePlanRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ab = load()
        # Skip the three spec_lint rows: an errored fixture makes check_feedback_fixes
        # run only the gate-plan row.
        cls.ab.feedback_fixes_fixture = lambda tree: {"_error": "skipped by this test"}
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        cls.base = r.stdout.strip()
        if r.returncode != 0 or not cls.base:
            raise unittest.SkipTest("not a git checkout")
        if not cls.ab._is_ancestor(cls.ab.SINCE_FEEDBACK_FIXES, cls.base):
            raise unittest.SkipTest("SINCE_FEEDBACK_FIXES is not in this clone (shallow?)")

    def _row(self, old, new):
        self.ab.ROWS.clear()
        del self.ab.PROBE_ERRORS[:]
        self.ab.check_feedback_fixes(old, new)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["dimension"] == DIMENSION]
        self.assertEqual(len(rows), 1, self.ab.ROWS)
        r = rows[0]
        self.assertEqual(r["skill"], SKILL)
        self.assertEqual(r["since"], self.ab.SINCE_FEEDBACK_FIXES)
        return r, self.ab.classify_row(r, self.base)[0]

    def test_one_formatter(self):
        f = self.ab._ff_gp_shown
        self.assertEqual(f({"usage": 1, "rc": 2, "result": "none", "times": []}),
                         "exit 2, usage error")
        self.assertEqual(f({"usage": 0, "rc": 1, "result": "FAIL", "times": ["a", "b"]}),
                         "exit 1, FAIL, 2 TIME")

    def test_same_tree_reads_held_star(self):
        for _ in range(2):
            r, mark = self._row(REPO, REPO)
            self.assertEqual(r["old"], "exit 1, FAIL, 2 TIME", r)
            self.assertEqual(r["old"], r["new"], r)
            self.assertEqual(mark, "HELD*", r)

    def test_dropped_fast_time_line_reads_worse(self):
        tmp = tempfile.mkdtemp(prefix="ab-gp-row-")
        try:
            dst = os.path.join(tmp, SKILL)
            shutil.copytree(os.path.join(REPO, SKILL), dst,
                            ignore=shutil.ignore_patterns("__pycache__"))
            path = os.path.join(dst, "assets", "gate_plan.py")
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertEqual(src.count(FAST_TIME_WRITE), 1,
                             "gate_plan.py changed: update FAST_TIME_WRITE in this test")
            src = src.replace(FAST_TIME_WRITE, "(None if 1 else (tid, elapsed, show(cmd), "
                              "status,", 1)
            with open(path, "w", encoding="utf-8") as f:
                f.write(src)
            r, mark = self._row(REPO, tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(r["old"], "exit 1, FAIL, 2 TIME", r)
        self.assertEqual(r["new"], "exit 1, FAIL, 1 TIME", r)
        self.assertEqual(mark, "WORSE", r)


if __name__ == "__main__":
    unittest.main()
