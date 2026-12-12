#!/usr/bin/env python3
"""Tests of check_frozen_plan.py (workflow-file spec R16). Stdlib only, offline.

Each test writes a decision log and, when it needs one, a runs folder into a temporary
folder outside the repository, then runs the checker as a program.
"""
import calendar
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(HERE, "check_frozen_plan.py")

GOOD = """# Decisions

- 2026-12-20 10:00 IST, frozen bench plan (workflow-file spec R16, the owner's):
  arm (a): 1a2b3c4 (main before stage 1 merges)
  arm (b): f08ad3e (lean body, no tool)
  arm (c): 9f8e7d6 (bench/workflow-c)
  arm (d): no factory skill
  sessions: 5 per arm; task: t1g away
  cap: $90
  thresholds vs arm (d): cost per success at most 3x; wall per success at most 2x
"""


class FrozenPlan(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="frozen-plan-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, text, *extra):
        path = os.path.join(self.tmp, "decisions.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return subprocess.run([sys.executable, CHECK, path, *extra], capture_output=True,
                              text=True, timeout=60)

    def runs(self, epoch):
        folder = os.path.join(self.tmp, "runs", "r1")
        os.makedirs(folder)
        record = os.path.join(folder, "run.json")
        with open(record, "w", encoding="utf-8") as fh:
            fh.write("{}")
        os.utime(record, (epoch, epoch))
        return os.path.dirname(folder)

    def test_a_complete_entry_passes(self):
        p = self.check(GOOD)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("FROZEN_PLAN: ok 2026-12-20 10:00 IST", p.stdout)

    def test_no_entry_fails(self):
        p = self.check("# Decisions\n\n- 2026-12-20 10:00 IST, something else\n")
        self.assertEqual(p.returncode, 1)
        self.assertIn("FAIL: no frozen bench plan entry", p.stdout)

    def test_each_missing_part_fails_and_is_named(self):
        cases = {
            "arm (a)": ("  arm (a): 1a2b3c4 (main before stage 1 merges)\n", ""),
            "arm (b)": ("  arm (b): f08ad3e (lean body, no tool)\n", ""),
            "arm (c)": ("  arm (c): 9f8e7d6 (bench/workflow-c)\n", ""),
            "arm (d)": ("  arm (d): no factory skill\n", ""),
            "cap": ("  cap: $90\n", ""),
            "cost per success": ("cost per success at most 3x; ", ""),
            "wall per success": ("; wall per success at most 2x", ""),
        }
        for part, (old, new) in cases.items():
            with self.subTest(part):
                self.assertIn(old, GOOD)
                p = self.check(GOOD.replace(old, new))
                self.assertEqual(p.returncode, 1, p.stdout)
                self.assertIn(part, p.stdout)

    def test_an_arm_without_a_commit_fails(self):
        p = self.check(GOOD.replace("arm (c): 9f8e7d6", "arm (c): later"))
        self.assertEqual(p.returncode, 1)
        self.assertIn("FAIL: arm (c) pins no commit", p.stdout)

    def test_arm_b_must_be_f08ad3e(self):
        p = self.check(GOOD.replace("arm (b): f08ad3e", "arm (b): 1234567"))
        self.assertEqual(p.returncode, 1)
        self.assertIn("FAIL: arm (b) must pin f08ad3e", p.stdout)

    # The entry time is IST, UTC+05:30 with no daylight time.
    ENTRY = calendar.timegm(time.strptime("2026-12-20 10:00", "%Y-%m-%d %H:%M")) - 19800

    def test_a_run_before_the_entry_fails(self):
        p = self.check(GOOD, "--runs", self.runs(self.ENTRY - 3600))
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("FAIL: run folder", p.stdout)

    def test_runs_after_the_entry_pass(self):
        p = self.check(GOOD, "--runs", self.runs(self.ENTRY + 3600))
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_usage_error_exits_2(self):
        p = subprocess.run([sys.executable, CHECK], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 2)
        p = subprocess.run([sys.executable, CHECK, os.path.join(self.tmp, "none.md")],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
