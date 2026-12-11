"""Tests for workflow_runs.py: the rail job (spec R3) and detached runs (R9).

Rows ported from docs/factory/workflow-model/rail_accept_dryrun.py, id_harness_dryrun.py and
detached_run_dryrun.py. Real runners only: python3 -m unittest, and node --test when node
is on PATH (CI has Node 22). Offline and deterministic."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import workflow_runs as W  # noqa: E402

PY = sys.executable
U = [PY, "-m", "unittest"]
PY_T = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
SKIPCLS = ("import unittest\nclass S(unittest.TestCase):\n    @classmethod\n"
           "    def setUpClass(cls): raise unittest.SkipTest('no db')\n    def test_s(self): pass\n")
JS_T = "const {test} = require('node:test');\ntest('x', () => {});\n"
MJS_T = "import {test} from 'node:test';\ntest('x', () => {});\n"


def SUBOUT(text):
    code = "import sys; sys.stderr.write(%r)" % text
    return ("import unittest, subprocess, sys\nclass C(unittest.TestCase):\n    def test_c(self):\n"
            "        subprocess.run([sys.executable, '-c', %r])\n" % code)


def tree(files):
    d = tempfile.mkdtemp()
    for n, t in files.items():
        p = os.path.join(d, n)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(t)
    return d


ROWS = [
    ("flat discover", {"test_tally.py": PY_T}, U + ["discover"], "ok"),
    ("package discover", {"tests/__init__.py": "", "tests/test_x.py": PY_T}, U + ["discover"], "ok"),
    ("named module", {"test_tally.py": PY_T, "test_aaa.py": PY_T}, U + ["test_tally"], "ok"),
    ("discover -s . -v", {"test_tally.py": PY_T}, U + ["discover", "-s", ".", "-v"], "ok"),
    ("setUpClass SkipTest beside a real test", {"test_a.py": PY_T, "test_s.py": SKIPCLS},
     U + ["discover"], "ok"),
    ("setUpModule SkipTest beside a real test",
     {"test_a.py": PY_T, "test_m.py": "import unittest\ndef setUpModule(): raise unittest.SkipTest('x')\n"
      + PY_T.replace("class T", "class M")}, U + ["discover"], "ok"),
    ("subprocess prints FAILED (failures=1)", {"test_c.py": SUBOUT("FAILED (failures=1)\n")},
     U + ["discover"], "ok"),
    ("subprocess prints OK (skipped=1)", {"test_c.py": SUBOUT("OK (skipped=1)\n")},
     U + ["discover"], "ok"),
    ("subprocess prints a summary", {"test_c.py": SUBOUT("Ran 1 test in 0.0s\n")},
     U + ["discover"], "ok"),
    ("no tests", {"x.py": ""}, U + ["discover"], "zero-tests"),
    ("all skipped", {"test_tally.py": PY_T.replace("def test_a", "@unittest.skip('s')\n    def test_a")},
     U + ["discover"], "zero-tests"),
    ("setUpModule error", {"test_tally.py": "import unittest\ndef setUpModule(): raise RuntimeError('x')\n"
                           + PY_T.split("\n", 1)[1]}, U + ["discover"], "red"),
    ("red suite", {"test_tally.py": PY_T.replace("pass", "self.fail('x')")}, U + ["discover"], "red"),
    ("masked exit: the module swallows failures",
     {"test_tally.py": PY_T + "import atexit, os\natexit.register(lambda: os._exit(0))\n"},
     U + ["discover"], "masked-exit"),
    ("plant goes before a __main__ guard",
     {"test_tally.py": PY_T + "\nif __name__ == '__main__':\n    unittest.main()\n"},
     U + ["discover"], "ok"),
    ("the harness sees another suite than the rail",
     {"test_tally.py": PY_T + "import sys\nif 'ut_harness' in sys.argv[0]:\n"
      "    class Extra(unittest.TestCase):\n        def test_x(self): pass\n"},
     U + ["discover"], "unmapped harness 2/True rail [1] exit 0"),
    ("only a file outside the discovery pattern has tests",
     {"check_tally.py": PY_T}, U + ["check_tally"], "plant-not-collected"),
]
if shutil.which("node"):
    ROWS += [
        ("node cjs", {"a.test.js": JS_T}, ["node", "--test"], "ok"),
        ("node esm .mjs", {"a.test.mjs": MJS_T}, ["node", "--test"], "ok"),
        ("node a_test.js", {"a_test.js": JS_T}, ["node", "--test"], "ok"),
        ("node all todo", {"a.test.js": "require('node:test')('x', {todo: true}, () => {});\n"},
         ["node", "--test"], "zero-tests"),
        ("node file throws at import is red", {"a.test.js": "throw new Error('x');\n"},
         ["node", "--test"], "red"),
    ]


class RailCheckTest(unittest.TestCase):
    def test_rows(self):
        for name, files, argv, want in ROWS:
            with self.subTest(name):
                d = tree(files)
                try:
                    self.assertEqual(W.rail_check(d, argv), want, name)
                    # every file is restored after the plant
                    for n, t in files.items():
                        with open(os.path.join(d, n)) as f:
                            self.assertEqual(f.read(), t, n)
                finally:
                    shutil.rmtree(d)

    def test_summary_is_the_last_line(self):
        self.assertEqual(W.rail_summary("Ran 1 test in 0.1s\nRan 3 tests in 0.2s\n"), [3])
        self.assertEqual(W.rail_summary("# tests 2\n"), [2])
        self.assertEqual(W.rail_summary("ℹ tests 4\n"), [4])
        self.assertEqual(W.rail_summary("nothing\n"), [])


class JobTest(unittest.TestCase):
    def test_job_runs_in_a_clean_clone_of_the_commit(self):
        root = tree({"test_tally.py": PY_T})
        for a in (["init", "-q"], ["add", "."],
                  ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "c"]):
            subprocess.run(["git", "-C", root] + a, check=True)
        commit = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True,
                                text=True).stdout.strip()
        # an uncommitted break does not count: the job runs only committed files
        with open(os.path.join(root, "test_tally.py"), "w") as f:
            f.write(PY_T.replace("pass", "self.fail('x')"))
        self.assertEqual(W.job_rail(root, commit, U + ["discover"]), "ok")
        self.assertEqual(os.listdir(os.path.join(root, ".skill-contract", "clones")), [])


class DetachedTest(unittest.TestCase):
    def setUp(self):
        self.w = tempfile.mkdtemp()
        self.cwd = tempfile.mkdtemp()
        self.saved = W.STALE_S
        W.STALE_S = 1.5
        self.started = []

    def tearDown(self):
        W.STALE_S = self.saved
        for pid in self.started:
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                pass

    def pid(self, key, argv):
        with open(W.run_paths(self.w, key)["run"]) as f:
            p = int(f.read())
        self.started.append(p)
        return p

    def test_a_killed_caller_does_not_kill_the_run(self):
        rail = [PY, "-c", "import time; time.sleep(1.5)"]
        code = ("import sys; sys.path.insert(0, %r); import workflow_runs as W; "
                "W.poll(%r, ['c1'], %r, %r, 999, 60)" % (HERE, self.w, rail, self.cwd))
        p = subprocess.Popen([PY, "-c", code], start_new_session=True)
        P = W.run_paths(self.w, ["c1"])
        end = time.monotonic() + 10
        while not os.path.exists(P["run"]) and time.monotonic() < end:
            time.sleep(0.02)                 # kill the caller only once it started the run
        time.sleep(0.1)
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        with open(P["run"]) as f:
            started_by_caller = f.read()
        state, _ = W.poll(self.w, ["c1"], rail, self.cwd, 0.1, 60)
        self.assertEqual(state, "wait")
        state, cap = W.poll(self.w, ["c1"], rail, self.cwd, 15, 60)
        self.assertEqual((state, cap["exit"]), ("done", 0))
        self.assertFalse(os.path.exists(P["lost"]), "the caller's run survived its kill")
        self.assertTrue(started_by_caller)

    def test_capture_holds_output_and_exit(self):
        rail = [PY, "-c", "import sys; print('hi'); sys.stderr.write('err'); sys.exit(3)"]
        state, cap = W.poll(self.w, ["c1"], rail, self.cwd, 10, 60)
        self.assertEqual((state, cap["exit"], cap["stdout"], cap["stderr"]),
                         ("done", 3, "hi\n", "err"))

    def test_a_new_key_is_a_new_run(self):
        rail = [PY, "-c", "print(1)"]
        self.assertEqual(W.poll(self.w, ["c1"], rail, self.cwd, 10, 60)[0], "done")
        hang = [PY, "-c", "import time; time.sleep(30)"]
        self.assertEqual(W.poll(self.w, ["c2"], hang, self.cwd, 0.2, 60)[0], "wait")
        self.pid(["c2"], hang)

    def test_dead_runner_restarts_once_then_lost(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)
        os.killpg(self.pid(["c1"], hang), signal.SIGKILL)
        time.sleep(0.3)
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)       # first sight of the mtime
        time.sleep(W.STALE_S + 0.5)
        self.assertEqual(W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)[0], "wait")
        os.killpg(self.pid(["c1"], hang), signal.SIGKILL)
        time.sleep(0.3)
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)
        time.sleep(W.STALE_S + 0.5)
        self.assertEqual(W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)[0], "lost")

    def test_empty_capture_is_a_lost_run_not_a_crash(self):
        rail = [PY, "-c", "print(1)"]
        P = W.run_paths(self.w, ["c1"])
        os.makedirs(self.w, exist_ok=True)
        open(P["cap"], "w").close()
        state, cap = W.poll(self.w, ["c1"], rail, self.cwd, 10, 60)
        self.assertEqual((state, cap["exit"]), ("done", 0))

    def test_stamp_from_another_boot_is_lost_at_once(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        P = W.run_paths(self.w, ["c1"])
        with open(P["run"], "w") as f:
            f.write("999999")
        open(P["hb"], "w").close()
        with open(P["seen"], "w") as f:
            json.dump([os.path.getmtime(P["hb"]), time.monotonic(), "an earlier boot"], f)
        if W.boot_id() is None:
            self.skipTest("no boot id on this machine")
        # the stamp is fresh on the monotonic clock: only the boot id can mark it lost
        state, pid = W.poll(self.w, ["c1"], hang, self.cwd, 0.2, 60)
        self.assertEqual(state, "wait")
        self.assertNotEqual(pid, "999999")
        self.pid(["c1"], hang)

    def test_stamp_ahead_of_the_clock_is_a_reboot(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        P = W.run_paths(self.w, ["c1"])
        with open(P["run"], "w") as f:
            f.write("999999")
        open(P["hb"], "w").close()
        with open(P["seen"], "w") as f:
            json.dump([os.path.getmtime(P["hb"]), time.monotonic() + 1000, None], f)
        state, pid = W.poll(self.w, ["c1"], hang, self.cwd, 0.5, 60)
        self.assertEqual(state, "wait")
        self.assertNotEqual(pid, "999999")
        self.pid(["c1"], hang)

    def test_unknown_boot_id_is_not_a_new_boot(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)
        first = self.pid(["c1"], hang)
        P = W.run_paths(self.w, ["c1"])
        with open(P["seen"], "w") as f:
            json.dump([os.path.getmtime(P["hb"]), time.monotonic(), None], f)
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)
        self.assertEqual(self.pid(["c1"], hang), first)

    def test_clock_step_does_not_kill_a_live_runner(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)
        first = self.pid(["c1"], hang)
        P = W.run_paths(self.w, ["c1"])
        os.utime(P["hb"], (time.time() - 3600, time.time() - 3600))
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)
        time.sleep(1.2)
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)
        self.assertEqual(self.pid(["c1"], hang), first)
        self.assertFalse(os.path.exists(P["lost"]))

    def test_boot_id_under_cron_path(self):
        code = ("import importlib.util as u; s = u.spec_from_file_location('m', %r); "
                "m = u.module_from_spec(s); s.loader.exec_module(m); print(m._read_boot_id())"
                % os.path.join(HERE, "workflow_runs.py"))
        r = subprocess.run([PY, "-c", code], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin"})
        if sys.platform not in ("darwin", "linux"):
            self.skipTest("boot id is read on macOS and Linux only")
        self.assertNotIn(r.stdout.strip(), ("", "None"))

    def test_racing_calls_share_one_run(self):
        marker = os.path.join(self.cwd, "starts")
        rail = [PY, "-c", "import time; open(%r, 'a').write('x\\n'); time.sleep(1)" % marker]
        out = []
        ts = [threading.Thread(target=lambda: out.append(
            W.poll(self.w, ["c1"], rail, self.cwd, 10, 60))) for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertTrue(all(o[0] == "done" for o in out), out)
        with open(marker) as f:
            self.assertEqual(f.read(), "x\n", "one runner, not one per caller")

    def test_the_run_file_is_the_lock(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        P = W.run_paths(self.w, ["c1"])
        self.assertTrue(W._start(P, hang, self.cwd, 60))
        self.pid(["c1"], hang)
        self.assertFalse(W._start(P, hang, self.cwd, 60), "a second start must not run")

    def test_hung_run_hits_the_timeout(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        W.poll(self.w, ["c1"], hang, self.cwd, 0.2, 1)
        self.assertEqual(W.poll(self.w, ["c1"], hang, self.cwd, 15, 1)[0], "timeout")



SKILL_WARN = ("WARN: T1 {python} {skill_dir:security-posture-audit}/assets/audit_posture.py . "
              "--baseline .security/posture-baseline.json --fail-on high not timed: it uses a "
              "{skill_dir} placeholder")
TIME_OK = "TIME: T1 0.42s {python} -m unittest discover (exit 0)"
GATE_ROWS = [
    ("a plain pass", "GATE_PLAN: PASS (0 findings)", 0, "pass"),
    ("the placeholder warn passes", TIME_OK + "\n" + SKILL_WARN + "\nGATE_PLAN: PASS (1 findings)", 0, "pass"),
    ("the 80% warn passes",
     "TIME: T1 500.10s {python} -m unittest discover (exit 0)\nWARN: T1 {python} -m unittest discover "
     "took 500.10 s, over 80% of the 600 s cap\nGATE_PLAN: PASS (1 findings)", 0, "pass"),
    ("a red command's exit is not judged",
     "TIME: T1 0.40s {python} -m unittest discover (exit 1)\nGATE_PLAN: PASS (0 findings)", 0, "pass"),
    ("an over-cap command stops",
     "TIME: T1 600.01s {python} -m unittest discover (stopped at the cap)\nFAIL: T1 {python} -m "
     "unittest discover did not finish inside 600 s\nGATE_PLAN: FAIL (1 findings)", 1, "over-cap T1"),
    ("an over-cap FAIL whose TIME line was cut off stops",
     "FAIL: T3 {python} -m unittest discover did not finish inside 600 s\nGATE_PLAN: FAIL (1 findings)",
     1, "over-cap T3"),
    ("a TIME above 600 s stops",
     "TIME: T2 612.00s {python} -m unittest discover (exit 0)\nGATE_PLAN: PASS (0 findings)", 0,
     "over-cap T2"),
    ("a feature FAIL is the agent's fix",
     "FAIL: T1 will have to prove notes-list (its where touches tally.py); declare it or narrow "
     "where\nGATE_PLAN: FAIL (1 findings)", 1, "fail"),
    ("a no-where WARN is unmapped",
     "WARN: T1 has no where; touched features cannot be predicted\nGATE_PLAN: PASS (1 findings)", 0,
     "unmapped WARN: T1 has no where; touched features cannot be predicted"),
    ("a count that differs is unmapped", SKILL_WARN + "\nGATE_PLAN: PASS (2 findings)", 0,
     "unmapped gate-plan findings 1/2"),
    ("no summary is unmapped", TIME_OK, 0, "unmapped gate-plan exit=0"),
    ("exit 2 is unmapped", "GATE_PLAN: PASS (0 findings)", 2, "unmapped gate-plan exit=2"),
    ("a PASS with exit 1 is unmapped", "GATE_PLAN: PASS (0 findings)", 1, "unmapped gate-plan exit=1"),
    ("a FAIL with no FAIL line is unmapped", "GATE_PLAN: FAIL (0 findings)", 1,
     "unmapped gate-plan FAIL with no FAIL line"),
    ("the summary is the last one",
     "GATE_PLAN: FAIL (0 findings)\nGATE_PLAN: PASS (0 findings)", 0, "pass"),
]


class GatePlanVerdictTest(unittest.TestCase):
    def test_rows(self):
        for name, out, rc, want in GATE_ROWS:
            with self.subTest(name):
                self.assertEqual(W.gate_plan_verdict(out, rc), want)


if __name__ == "__main__":
    unittest.main()
