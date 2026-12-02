#!/usr/bin/env python3
"""Unit tests for the opt-in timing pass of `forge.py gate-plan --time [--cap <s>]`
(spec docs/factory/2026-12-03-forge-gate-plan-spec.md, R4). stdlib only, offline.

Each test builds a scratch git repo with a tiny verify skill and writes a task-plan
envelope whose verify commands are short sleepers. Caps stay at 1-2 s so the suite runs
in a few seconds. Covers PlanKind.plain x timed, PlanKind.intake x timed and
PlanKind.idea x timed.

The default cap must equal factory-conductor's VERIFY_TIMEOUT. conductor.py lives in
another skill of this repository; when it is absent (a skill installed on its own) that
test skips with a reason that names the path."""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gate_plan as G  # noqa: E402
from test_gate_plan import Base, git, run, write  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
CONDUCTOR = os.path.join(REPO, "factory-conductor", "assets", "conductor.py")

SLEEP3 = ["sleep", "3"]
FAST = ["{python}", "-c", "pass"]


def task(tid, *commands):
    return {"id": tid, "features": [], "depends_on": [], "where": "src/other.py",
            "verify": [{"text": "x", "command": c} for c in commands]}


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class TimeBase(Base):
    def setUp(self):
        super().setUp()
        self.marks = os.path.join(self.tmp, "marks")
        os.makedirs(self.marks)
        patcher = mock.patch.dict(os.environ, {"GP_MARKS": self.marks})
        patcher.start()
        self.addCleanup(patcher.stop)

    def snapshot(self):
        return [git(self.root, *a).stdout for a in (
            ("status", "--porcelain", "--ignored", "--untracked-files=all"),
            ("for-each-ref",), ("worktree", "list", "--porcelain"),
            ("rev-parse", "HEAD"))] + [sorted(os.listdir(os.path.join(self.root, ".git")))]

    def timed(self, *extra):
        return self.gate("--time", *extra)


class TimingTests(TimeBase):
    def test_sleeper_over_cap_fails_naming_the_command(self):
        self.envelope([task("T1", SLEEP3)])
        before = self.snapshot()
        start = time.monotonic()
        rc, out, err = self.timed("--cap", "1")
        self.assertLess(time.monotonic() - start, 2.8, "the sleeper was not stopped")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("FAIL: T1 sleep 3 did not finish inside 1 s\n", out)
        self.assertRegex(out, r"TIME: T1 1\.\d\ds sleep 3 \(stopped at the cap\)")
        self.assertTrue(out.endswith("GATE_PLAN: FAIL (1 findings)\n"), out)
        self.assertEqual(self.snapshot(), before)

    def test_fast_command_prints_time_and_passes(self):
        self.envelope([task("T1", FAST)])
        rc, out, err = self.timed("--cap", "2")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"TIME: T1 \d+\.\d\ds \{python\} -c pass \(exit 0\)\n")
        self.assertNotIn("WARN", out)
        self.assertTrue(out.endswith("GATE_PLAN: PASS (0 findings)\n"), out)

    def test_exit_code_not_judged(self):
        self.envelope([task("T1", ["false"])])
        rc, out, _ = self.timed("--cap", "2")
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"TIME: T1 \d+\.\d\ds false \(exit 1\)")

    def test_eighty_percent_warns(self):
        self.envelope([task("T1", ["sleep", "1.7"])])
        rc, out, err = self.timed("--cap", "2")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"WARN: T1 sleep 1\.7 took 1\.\d\d s, over 80% of the 2 s cap")
        self.assertTrue(out.endswith("GATE_PLAN: PASS (1 findings)\n"), out)

    def test_warn_threshold_is_inclusive(self):
        self.assertTrue(G.over_warn_share(0.8, 1))
        self.assertTrue(G.over_warn_share(480, 600))
        self.assertFalse(G.over_warn_share(0.79, 1))

    def test_skill_dir_command_warns_and_is_not_run(self):
        mark = os.path.join(self.marks, "ran")
        cmd = ["{python}", "{skill_dir:verify-app}/x.py"]
        self.envelope([task("T1", cmd)])
        with mock.patch.object(G, "time_command") as tc:
            rc, out, err = self.timed("--cap", "1")
        tc.assert_not_called()
        self.assertFalse(os.path.exists(mark))
        self.assertEqual(rc, 0, out + err)
        self.assertIn("WARN: T1 {python} {skill_dir:verify-app}/x.py not timed: it uses "
                      "a {skill_dir} placeholder\n", out)

    def test_c6_breaking_commands_fail_and_do_not_run(self):
        mark = os.path.join(self.marks, "ran")
        code = "import os; open(os.path.join(os.environ['GP_MARKS'], 'ran'), 'w')"
        bad = [["python3", "-c", code], ["/bin/sh", "-c", "touch x"],
               ["cat", "/etc/hosts"], ["{python}", "{root}/x.py"]]
        self.envelope([task("T1", *bad)])
        rc, out, _ = self.timed("--cap", "1")
        self.assertEqual(rc, 1, out)
        self.assertFalse(os.path.exists(mark), "a C6-breaking command ran")
        self.assertNotIn("TIME:", out)
        self.assertEqual(out.count("breaks the skill-contract command rule (C6)"), 4, out)
        self.assertIn("FAIL: T1 python3 -c", out)
        self.assertIn("FAIL: T1 /bin/sh -c 'touch x' breaks", out)
        self.assertTrue(out.endswith("GATE_PLAN: FAIL (4 findings)\n"), out)

    def test_python_placeholder_is_the_running_interpreter(self):
        """{python} must become sys.executable, not a name looked up on PATH: a stub
        python/python3 first on PATH writes 'stub' instead."""
        stubs = os.path.join(self.tmp, "stubs")
        os.makedirs(stubs)
        for name in ("python", "python3", "py"):
            write(stubs, name, '#!/bin/sh\nprintf stub > "$GP_MARKS/exe"\n')
            os.chmod(os.path.join(stubs, name), 0o755)
        code = ("import os, sys; open(os.path.join(os.environ['GP_MARKS'], 'exe'), 'w')"
                ".write(sys.executable)")
        self.envelope([task("T1", ["{python}", "-c", code])])
        path = stubs + os.pathsep + os.environ.get("PATH", "")
        with mock.patch.dict(os.environ, {"PATH": path}):
            rc, out, _ = self.timed("--cap", "15")
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.marks, "exe")) as f:
            got = f.read()
        self.assertNotEqual(got, "stub", "{python} resolved through PATH")
        self.assertEqual(os.path.realpath(got), os.path.realpath(sys.executable))

    def test_python_stub_detects_a_path_lookup(self):
        """Negative control: the stub catches a {python} that becomes bare python3.
        The wide cap is for the first run of a new script, which macOS can delay."""
        stubs = os.path.join(self.tmp, "stubs")
        os.makedirs(stubs)
        write(stubs, "python3", '#!/bin/sh\nprintf stub > "$GP_MARKS/exe"\n')
        os.chmod(os.path.join(stubs, "python3"), 0o755)
        self.envelope([task("T1", ["{python}", "-c", "pass"])])
        real = G.time_command

        def bare(argv, cwd, cap):
            return real(["python3"] + argv[1:], cwd, cap)
        path = stubs + os.pathsep + os.environ.get("PATH", "")
        with mock.patch.dict(os.environ, {"PATH": path}), \
                mock.patch.object(G, "time_command", bare):
            rc, out, err = self.timed("--cap", "15")
        self.assertTrue(os.path.exists(os.path.join(self.marks, "exe")), out + err)
        with open(os.path.join(self.marks, "exe")) as f:
            self.assertEqual(f.read(), "stub")

    def test_runs_in_a_removed_clone_of_base_outside_the_repo(self):
        write(self.root, "base.txt", "at base\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        base = git(self.root, "rev-parse", "HEAD").stdout.strip()
        write(self.root, "base.txt", "after base\n")
        git(self.root, "commit", "-q", "-am", "later")
        write(self.root, "dirty.txt", "untracked\n")
        code = ("import os; d = os.environ['GP_MARKS']; "
                "open(os.path.join(d, 'cwd'), 'w').write(os.getcwd()); "
                "open(os.path.join(d, 'base'), 'w').write(open('base.txt').read()); "
                "open('written-by-command.txt', 'w').write('x'); "
                "os.path.exists('dirty.txt') and open(os.path.join(d, 'dirty'), 'w')")
        self.envelope([task("T1", ["{python}", "-c", code])])
        before = self.snapshot()
        rc, out, err = self.timed("--cap", "2", "--base", base)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("temporary clone at %s" % base[:12], out)
        with open(os.path.join(self.marks, "cwd")) as f:
            cwd = os.path.realpath(f.read())
        with open(os.path.join(self.marks, "base")) as f:
            self.assertEqual(f.read(), "at base\n")
        self.assertFalse(os.path.exists(os.path.join(self.marks, "dirty")))
        self.assertFalse(cwd.startswith(os.path.realpath(self.root) + os.sep), cwd)
        self.assertFalse(os.path.exists(cwd), "the temporary clone was not removed")
        self.assertFalse(os.path.exists(os.path.dirname(cwd)))
        self.assertEqual(self.snapshot(), before)

    def test_clone_removed_and_group_killed_on_timeout(self):
        code = ("import os, subprocess, time; d = os.environ['GP_MARKS']; "
                "p = subprocess.Popen(['sleep', '30']); "
                "open(os.path.join(d, 'pid'), 'w').write(str(p.pid)); "
                "open(os.path.join(d, 'cwd'), 'w').write(os.getcwd()); time.sleep(30)")
        self.envelope([task("T1", ["{python}", "-c", code])])
        rc, out, _ = self.timed("--cap", "1")
        self.assertEqual(rc, 1, out)
        self.assertIn("did not finish inside 1 s", out)
        with open(os.path.join(self.marks, "pid")) as f:
            pid = int(f.read())
        with open(os.path.join(self.marks, "cwd")) as f:
            cwd = f.read()
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.05)
        self.assertFalse(alive(pid), "the grandchild outlived the cap")
        self.assertFalse(os.path.exists(cwd))

    def spy_mkdtemp(self):
        made, real = [], tempfile.mkdtemp

        def spy(*a, **k):
            made.append(real(*a, **k))
            return made[-1]
        return made, mock.patch.object(G.tempfile, "mkdtemp", spy)

    def test_clone_removed_on_error(self):
        made, spy = self.spy_mkdtemp()
        self.envelope([task("T1", FAST)])
        with spy, mock.patch.object(G, "time_command", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.timed("--cap", "1")
        self.assertEqual(len(made), 1)
        self.assertFalse(os.path.exists(made[0]))

    def test_clone_removed_on_interrupt_during_clone(self):
        made, spy = self.spy_mkdtemp()
        real_run = G.subprocess.run

        def interrupt_clone(argv, *a, **k):
            if argv[:2] == ["git", "clone"]:
                real_run(argv, *a, **k)   # the clone is on disk when the interrupt lands
                raise KeyboardInterrupt
            return real_run(argv, *a, **k)
        self.envelope([task("T1", FAST)])
        with spy, mock.patch.object(G.subprocess, "run", interrupt_clone):
            with self.assertRaises(KeyboardInterrupt):
                self.timed("--cap", "1")
        self.assertEqual(len(made), 1)
        self.assertFalse(os.path.exists(made[0]), "an interrupted clone was left behind")

    def test_interrupt_kills_the_command_group(self):
        """An interrupt while a command runs (KeyboardInterrupt from wait) stops its
        whole process group, grandchild included, before it propagates."""
        code = ("import os, subprocess, time; d = os.environ['GP_MARKS']; "
                "p = subprocess.Popen(['sleep', '30']); "
                "open(os.path.join(d, 'pid'), 'w').write(str(p.pid)); time.sleep(30)")
        self.envelope([task("T1", ["{python}", "-c", code])])
        pidfile = os.path.join(self.marks, "pid")
        real_wait = subprocess.Popen.wait

        def wait(proc, timeout=None):
            if timeout == 5:   # the cap: let the command start, then interrupt
                for _ in range(100):
                    if os.path.exists(pidfile) and os.path.getsize(pidfile):
                        break
                    time.sleep(0.05)
                raise KeyboardInterrupt
            return real_wait(proc, timeout=timeout)
        with mock.patch.object(subprocess.Popen, "wait", wait):
            with self.assertRaises(KeyboardInterrupt):
                self.timed("--cap", "5")
        with open(pidfile) as f:
            pid = int(f.read())
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.05)
        self.assertFalse(alive(pid), "the command outlived the interrupt")

    def test_sigint_to_gate_plan_kills_the_command_group(self):
        """The same with a real SIGINT sent to a gate-plan process."""
        code = ("import os, subprocess, time; d = os.environ['GP_MARKS']; "
                "p = subprocess.Popen(['sleep', '30']); "
                "open(os.path.join(d, 'cwd'), 'w').write(os.getcwd()); "
                "open(os.path.join(d, 'pid'), 'w').write(str(p.pid)); time.sleep(30)")
        self.envelope([task("T1", ["{python}", "-c", code])])
        pidfile = os.path.join(self.marks, "pid")
        # A process started in the background can inherit SIGINT as ignored, and Python
        # then keeps it ignored; restore the default handler before forge runs.
        launch = ("import runpy, signal, sys; "
                  "signal.signal(signal.SIGINT, signal.default_int_handler); "
                  "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')")
        proc = subprocess.Popen(
            [sys.executable, "-c", launch, os.path.join(HERE, "forge.py"), "gate-plan",
             self.plan, "--root", self.root, "--time", "--cap", "20"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(200):
                if os.path.exists(pidfile) and os.path.getsize(pidfile):
                    break
                time.sleep(0.05)
            self.assertTrue(os.path.exists(pidfile), "the command never started")
            proc.send_signal(signal.SIGINT)
            self.assertNotEqual(proc.wait(timeout=15), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
        with open(pidfile) as f:
            pid = int(f.read())
        with open(os.path.join(self.marks, "cwd")) as f:
            cwd = f.read()
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.05)
        self.assertFalse(alive(pid), "the command outlived SIGINT to gate-plan")
        self.assertFalse(os.path.exists(cwd), "the clone outlived SIGINT to gate-plan")

    def test_distinct_command_runs_once(self):
        code = ("import os; open(os.path.join(os.environ['GP_MARKS'], 'count'), 'a')"
                ".write('x')")
        cmd = ["{python}", "-c", code]
        self.envelope([task("T1", cmd), task("T2", cmd, FAST)])
        rc, out, _ = self.timed("--cap", "2")
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.marks, "count")) as f:
            self.assertEqual(f.read(), "x")
        self.assertEqual(out.count("TIME: "), 2, out)
        self.assertRegex(out, r"TIME: T1 [^\n]*\(exit 0\) \(also T2\)\n")
        self.assertIn("reported against the first task that uses it", out)

    def test_static_findings_add_to_the_count(self):
        t = task("T1", SLEEP3)
        t["features"] = ["no-such-feature"]
        self.envelope([t])
        rc, out, _ = self.timed("--cap", "1")
        self.assertEqual(rc, 1, out)
        lines = out.splitlines()
        self.assertEqual(lines[0], "FAIL: T1 declares no-such-feature, which has no "
                                   "feature file")
        self.assertEqual(lines[-1], "GATE_PLAN: FAIL (2 findings)")

    def test_plan_without_verification_block_is_still_timed(self):
        self.envelope([task("T1", SLEEP3)], verification=False)
        rc, out, _ = self.timed("--cap", "1")
        self.assertEqual(rc, 1, out)
        self.assertIn("INFO: the plan has no verification block", out)
        self.assertIn("FAIL: T1 sleep 3 did not finish inside 1 s", out)

    def test_without_time_nothing_runs(self):
        self.envelope([task("T1", SLEEP3)])
        with mock.patch.object(G, "time_command") as tc:
            rc, out, _ = self.gate()
        tc.assert_not_called()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("TIME:", out)


class RefusalTests(TimeBase):
    def assert_refused(self, kind, extra):
        mark = os.path.join(self.marks, "ran")
        code = "import os; open(os.path.join(os.environ['GP_MARKS'], 'ran'), 'w')"
        self.envelope([task("T1", ["{python}", "-c", code])], extra=extra)
        before = self.snapshot()
        rc, out, err = self.timed("--cap", "1")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("--time refuses an %s plan" % kind, err)
        self.assertIn("without --time", err)
        self.assertFalse(os.path.exists(mark), "an %s plan's command ran" % kind)
        self.assertEqual(self.snapshot(), before)
        rc, out, _ = self.gate()   # the static checks still run on this plan kind
        self.assertEqual(rc, 0, out)
        self.assertIn("GATE_PLAN: PASS", out)

    def test_intake_plan_exits_2(self):
        self.assert_refused("intake", {"intake_items": [{"id": "I1"}]})

    def test_idea_plan_exits_2(self):
        self.assert_refused("idea", {"ideas": [{"id": "idea-1"}]})

    def test_bad_cap_exits_2(self):
        self.envelope([task("T1", FAST)])
        for cap in ("0", "-1", "nan", "inf"):
            rc, _, err = self.timed("--cap", cap)
            self.assertEqual(rc, 2, cap)
            self.assertIn("pass a cap above 0", err)

    def test_cap_without_time_exits_2(self):
        self.envelope([task("T1", FAST)])
        rc, _, err = self.gate("--cap", "1")
        self.assertEqual(rc, 2)
        self.assertIn("pass --time", err)

    def test_temp_dir_inside_repo_is_refused(self):
        self.envelope([task("T1", FAST)])
        inside = os.path.join(self.root, "tmpdir")
        os.makedirs(inside)
        with mock.patch.object(tempfile, "tempdir", inside):
            rc, _, err = self.timed("--cap", "1")
        self.assertEqual(rc, 2)
        self.assertIn("set TMPDIR", err)
        self.assertEqual(os.listdir(inside), [])


class DefaultCapTests(TimeBase):
    def test_default_cap_equals_conductor_verify_timeout(self):
        if not os.path.isfile(CONDUCTOR):
            self.skipTest("factory-conductor is not installed next to this skill (%s)"
                          % CONDUCTOR)
        with open(CONDUCTOR, encoding="utf-8") as f:
            m = re.search(r"^VERIFY_TIMEOUT = (\d+)\s*$", f.read(), re.M)
        self.assertIsNotNone(m, "VERIFY_TIMEOUT not found in %s" % CONDUCTOR)
        self.assertEqual(G.DEFAULT_CAP, int(m.group(1)))
        # and the default is what reaches the timing pass through forge's flags
        self.envelope([task("T1", FAST)])
        rc, out, _ = self.timed()
        self.assertEqual(rc, 0, out)
        self.assertIn("cap %s s;" % m.group(1), out)


if __name__ == "__main__":
    unittest.main()
