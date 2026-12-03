#!/usr/bin/env python3
"""Unit tests for `forge.py gate-plan --time --cmd <command>` (spec
docs/factory/2026-12-03-feedback-fixes-spec.md, R5). stdlib only, offline.

Each test builds a scratch git repo (test_gate_plan.Base) and times short commands with
no plan. Caps stay at 1 s so the suite runs in a few seconds."""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gate_plan as G  # noqa: E402
from test_gate_plan import Base, git, run, write  # noqa: E402


class CmdBase(Base):
    def cmd(self, *args):
        return run(["gate-plan", "--root", self.root, *args])

    def snapshot(self):
        return [git(self.root, *a).stdout for a in (
            ("status", "--porcelain", "--ignored", "--untracked-files=all"),
            ("for-each-ref",), ("worktree", "list", "--porcelain"),
            ("rev-parse", "HEAD"))] + [sorted(os.listdir(os.path.join(self.root, ".git")))]


class CmdTimingTests(CmdBase):
    def test_fast_command_and_sleeper_past_cap(self):
        before = self.snapshot()
        start = time.monotonic()
        rc, out, err = self.cmd("--time", "--cap", "1", "--cmd", "{python} -c pass",
                                "--cmd", "sleep 3")
        self.assertLess(time.monotonic() - start, 2.8, "the sleeper was not stopped")
        self.assertEqual(rc, 1, out + err)
        self.assertRegex(out, r"(?m)^TIME: - \d+\.\d\ds \{python\} -c pass \(exit 0\)$")
        self.assertRegex(out, r"(?m)^TIME: - 1\.\d\ds sleep 3 \(stopped at the cap\)$")
        self.assertIn("FAIL: - sleep 3 did not finish inside 1 s\n", out)
        self.assertTrue(out.endswith("GATE_PLAN: FAIL (1 findings)\n"), out)
        self.assertEqual(self.snapshot(), before)

    def test_passing_command_passes_and_exit_is_reported_not_judged(self):
        rc, out, err = self.cmd("--time", "--cmd", "{python} -c 'import sys; sys.exit(3)'")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^TIME: - \d+\.\d\ds \{python\} -c "
                              r"'import sys; sys\.exit\(3\)' \(exit 3\)$")
        self.assertTrue(out.endswith("GATE_PLAN: PASS (0 findings)\n"), out)

    def test_python_is_substituted_and_runs_in_a_clone_of_head(self):
        write(self.root, "probe.py", "import os, sys\n"
              "sys.exit(0 if os.path.isfile('src/api.py') "
              "and not os.path.exists('uncommitted.txt') else 5)\n")
        git(self.root, "add", "probe.py")
        git(self.root, "commit", "-q", "-m", "probe")
        write(self.root, "uncommitted.txt", "x\n")
        rc, out, err = self.cmd("--time", "--cmd", "{python} probe.py")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^TIME: - \S+s \{python\} probe\.py \(exit 0\)$")

    def test_command_rule_breach_fails_and_is_not_run(self):
        mark = os.path.join(self.tmp, "ran")
        rc, out, err = self.cmd("--time", "--cmd", "python3 -c 'open(%r, \"w\")'" % mark,
                                "--cmd", "/bin/echo hi")
        self.assertEqual(rc, 1, out + err)
        self.assertFalse(os.path.exists(mark), "a C6 breach was run")
        self.assertIn("breaks the skill-contract command rule (C6)", out)
        self.assertEqual(out.count("breaks the skill-contract command rule (C6)"), 2, out)
        self.assertNotIn("TIME:", out)
        self.assertTrue(out.endswith("GATE_PLAN: FAIL (2 findings)\n"), out)

    def test_repeated_command_is_timed_once(self):
        rc, out, err = self.cmd("--time", "--cmd", "{python} -c pass",
                                "--cmd", "{python} -c pass")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(out.count("TIME:"), 1, out)

    def test_run_cmds_direct(self):
        import io
        out, err = io.StringIO(), io.StringIO()
        rc = G.run_cmds(["{python} -c pass"], root=self.root, out=out, err=err)
        self.assertEqual(rc, 0, err.getvalue())
        self.assertIn("GATE_PLAN: PASS (0 findings)", out.getvalue())


class CmdRefusalTests(CmdBase):
    def assertRefused(self, rc, out, err, needle):
        self.assertEqual(rc, 2, out + err)
        self.assertIn(needle, err)
        self.assertNotIn("TIME:", out)
        self.assertNotIn("GATE_PLAN:", out)

    def test_cmd_with_plan_argument_exits_2(self):
        self.envelope([])
        rc, out, err = run(["gate-plan", self.plan, "--root", self.root, "--time",
                            "--cmd", "{python} -c pass"])
        self.assertRefused(rc, out, err, "not both")

    def test_cmd_without_time_exits_2(self):
        rc, out, err = self.cmd("--cmd", "{python} -c pass")
        self.assertRefused(rc, out, err, "pass --time with --cmd")

    def test_no_plan_and_no_cmd_exits_2(self):
        rc, out, err = self.cmd("--time")
        self.assertRefused(rc, out, err, "--time --cmd")

    def test_unsplittable_or_empty_cmd_exits_2(self):
        for bad, needle in (("{python} -c 'pass", "cannot be split"),
                            ("   ", "is empty")):
            with self.subTest(bad=bad):
                rc, out, err = self.cmd("--time", "--cmd", bad)
                self.assertRefused(rc, out, err, needle)

    def test_bad_cap_and_base_exit_2(self):
        rc, out, err = self.cmd("--time", "--cap", "0", "--cmd", "{python} -c pass")
        self.assertRefused(rc, out, err, "--cap")
        rc, out, err = self.cmd("--time", "--base", "no-such-ref", "--cmd",
                                "{python} -c pass")
        self.assertRefused(rc, out, err, "--base no-such-ref")


if __name__ == "__main__":
    unittest.main()
