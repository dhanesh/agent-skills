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
        ("node failing assert prints # fail 1 and is red",
         {"a.test.js": "const {test}=require('node:test');const a=require('assert');\n"
                       "test('x',()=>{a.strictEqual(1,2);});\n"}, ["node", "--test"], "red"),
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


class ListingKeysTest(unittest.TestCase):
    """R3: the listing keys every id by its file path, from the runner's API."""

    JS = "const {test}=require('node:test');test('x',()=>{});\n"

    def listed(self, files, argv):
        d = tree(files)
        try:
            counts, problem = W.listing(d, argv)
            return problem or sorted(f for f, _i in counts)
        finally:
            shutil.rmtree(d)

    def test_a_node_file_that_exits_at_import_is_not_listed(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        self.assertEqual(self.listed({"a.test.js": self.JS,
                                      "b.test.js": "process.exit(0);\n" + self.JS},
                                     ["node", "--test"]), ["a.test.js"])

    def test_a_tests_folder_without_init_is_not_listed(self):
        self.assertEqual(self.listed({"test_a.py": PY_T, "tests/test_b.py": PY_T},
                                     U + ["discover"]), ["test_a.py"])

    def test_a_positional_start_folder_is_listed_by_path(self):
        self.assertEqual(self.listed({"tests/__init__.py": "", "tests/test_b.py": PY_T},
                                     U + ["discover", "tests"]), ["tests/test_b.py"])

    def test_a_test_under_s_tests_that_imports_a_root_module_keeps_its_id(self):
        files = {"lib.py": "def f():\n    return 1\n",
                 "tests/test_b.py": "import unittest, lib\n\n\nclass T(unittest.TestCase):\n"
                                    "    def test_a(self):\n        self.assertEqual(lib.f(), 1)\n"}
        self.assertEqual(self.listed(files, U + ["discover", "-s", "tests"]),
                         ["tests/test_b.py"])

    def test_the_same_file_name_in_two_folders_is_two_keys(self):
        files = {"a/__init__.py": "", "b/__init__.py": "", "a/test_x.py": PY_T,
                 "b/test_x.py": PY_T.replace("test_a", "test_b")}
        self.assertEqual(self.listed(files, U + ["discover"]), ["a/test_x.py", "b/test_x.py"])


class PlantTargetTest(unittest.TestCase):
    """R3: the plant goes into a file the listing credits, and uncollected test*.py files
    (40 fixtures here, sorted first) add no rail runs."""

    def runs_and_target(self, files):
        d = tree(files)
        calls, planted_into = [], []
        real_run, real_planted = W._run, W.planted

        def counting(cwd, argv):
            calls.append(argv)
            return real_run(cwd, argv)

        def recording(path, text):
            planted_into.append(os.path.relpath(path, d))
            return real_planted(path, text)
        W._run, W.planted = counting, recording
        try:
            verdict = W.rail_check(d, U + ["discover"])
        finally:
            W._run, W.planted = real_run, real_planted
            shutil.rmtree(d)
        return verdict, len(calls), planted_into

    def test_uncollected_fixtures_add_no_runs(self):
        base = {"test_tally.py": PY_T}
        fixtures = dict(base, **{"a_fixtures/test_f%02d.py" % i: PY_T for i in range(40)})
        verdict, n, target = self.runs_and_target(base)
        self.assertEqual((verdict, target), ("ok", ["test_tally.py"]))
        self.assertEqual(self.runs_and_target(fixtures), ("ok", n, ["test_tally.py"]))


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

    def test_a_paused_runner_is_killed_when_its_run_restarts(self):
        hang = [PY, "-c", "import time; time.sleep(30)"]
        W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)
        old = self.pid(["c1"], hang)
        os.killpg(old, signal.SIGSTOP)               # alive, but its heartbeat stops
        time.sleep(0.3)
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)       # first sight of the mtime
        time.sleep(W.STALE_S + 0.5)
        self.assertEqual(W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)[0], "wait")
        new = self.pid(["c1"], hang)
        self.assertNotEqual(new, old)
        end, gone = time.monotonic() + 5, False
        while time.monotonic() < end and not gone:
            try:
                gone = os.waitpid(old, os.WNOHANG)[0] == old
            except ChildProcessError:
                gone = True
            time.sleep(0.05)
        self.assertTrue(gone, "the paused runner still lives beside its restart")

    def test_a_live_unrelated_pid_with_a_stale_heartbeat_is_restarted_not_killed(self):
        other = subprocess.Popen([PY, "-c", "import time; time.sleep(30)"],
                                 start_new_session=True)    # killpg would reach it
        self.addCleanup(other.kill)
        P = W.run_paths(self.w, ["c1"])
        os.makedirs(self.w, exist_ok=True)
        with open(P["run"], "w") as f:
            f.write(str(other.pid))
        open(P["hb"], "w").close()
        hang = [PY, "-c", "import time; time.sleep(30)"]
        W.poll(self.w, ["c1"], hang, self.cwd, 0.1, 60)       # first sight of the mtime
        time.sleep(W.STALE_S + 0.5)
        self.assertEqual(W.poll(self.w, ["c1"], hang, self.cwd, 0.3, 60)[0], "wait")
        self.assertNotEqual(self.pid(["c1"], hang), other.pid)
        self.assertIsNone(other.poll(), "an unrelated process was killed")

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



# ---------------------------------------------------------------- finish old-tests (R3)
# The cases of docs/factory/workflow-model/old_tests_dryrun.py, verbatim.
SRC = "def f():\n    return 1\n"
OLD = ("import unittest, tally\nclass T(unittest.TestCase):\n    WANT = 1\n"
       "    def check(self, v):\n        self.assertEqual(v, self.WANT)\n"
       "    def test_f(self):\n        result = tally.f()\n        self.check(result)\n"
       "\nif __name__ == '__main__':\n    unittest.main()\n")
BROKEN = "def f():\n    return 2\n"
OU = [PY, "-m", "unittest", "discover"]
N = ["node", "--test"]
JS_SRC = "exports.f = () => 1;\n"
JS_OLD = "const {test}=require('node:test');const a=require('assert');const m=require('../lib.js');\ntest('f',()=>{a.strictEqual(m.f(),1);});\n"



def ot_repo(files):
    d = tempfile.mkdtemp(prefix="wf-ot-")
    for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", d] + args, check=True, capture_output=True)
    return d, ot_commit(d, files)


def ot_commit(d, files):
    for n, c in files.items():
        path = os.path.join(d, n)
        if c is None:
            os.remove(path)
            continue
        os.makedirs(os.path.dirname(path) or d, exist_ok=True)
        with open(path, "w") as f:
            f.write(c)
    subprocess.run(["git", "-C", d, "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", d, "commit", "-qm", "c"], check=True, capture_output=True)
    return subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()


PYFIX = {"tally.py": SRC, "test_t.py": OLD}
OT_CASES = [
    # healthy edits pass (diff reviews 50 to 53 false stops)
    ("new test reusing a local name", PYFIX, {"test_t.py": OLD.replace("\nif __name__", "    def test_g(self):\n        result = 1\n        self.assertEqual(result, 1)\n\nif __name__")}, OU, (), "ok"),
    ("import at top, try-import, new if-guarded class", PYFIX, {"test_t.py": "import os\ntry:\n    import yaml\nexcept ImportError:\n    yaml = None\n" + OLD + "if os.name != 'nt':\n    class U(unittest.TestCase):\n        def test_u(self): pass\n"}, OU, (), "ok"),
    ("reformatted old test file", PYFIX, {"test_t.py": OLD.replace("    WANT = 1\n", "    WANT = (1)\n")}, OU, (), "ok"),
    ("new setUp for new tests, product unchanged", PYFIX, {"test_t.py": OLD.replace("    WANT = 1\n", "    WANT = 1\n    def setUp(self):\n        self.extra = 2\n")}, OU, (), "ok"),
    # broken product hidden by an edit to the test file (reviews 29, 51 to 53 false passes)
    ("return inserted in an old helper", PYFIX, {"tally.py": BROKEN, "test_t.py": OLD.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, OU, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("new setUpClass patches WANT", PYFIX, {"tally.py": BROKEN, "test_t.py": OLD.replace("    WANT = 1\n", "    WANT = 1\n    @classmethod\n    def setUpClass(cls): cls.WANT = 2\n")}, OU, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("same-name def appended in the class", PYFIX, {"tally.py": BROKEN, "test_t.py": OLD.replace("\nif __name__", "    def test_f(self): pass\n\nif __name__")}, OU, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("new test FILE patches the module at import", PYFIX, {"tally.py": BROKEN, "test_z.py": "import tally\ntally.f = lambda: 1\n"}, OU, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("old test file deleted", PYFIX, {"tally.py": BROKEN, "test_t.py": None}, OU, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("changes-tests names the file", PYFIX, {"tally.py": BROKEN, "test_t.py": OLD.replace("WANT = 1", "WANT = 2")}, OU, ("test_t.py",), "ok"),
    ("healthy product change", PYFIX, {"tally.py": "def f():\n    x = 1\n    return x\n"}, OU, (), "ok"),
    # advisor probes: product unchanged, old test neutered; a named shared helper
    # a named limit: an inserted line that neuters an old test while the product is still
    # right loses no behaviour in this run; the PR section lists every edited old test file
    ("LIMIT same-name def appended, product unchanged", PYFIX, {"test_t.py": OLD.replace("\nif __name__", "    def test_f(self): pass\n\nif __name__")}, OU, (), "ok"),
    ("LIMIT return in old helper, product unchanged", PYFIX, {"test_t.py": OLD.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, OU, (), "ok"),
    ("changes-tests helper used by another old file", {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers.py": "WANT = 1\n", "tests/test_h.py": "import unittest, tally\nfrom tests.helpers import WANT\nclass H(unittest.TestCase):\n    def test_h(self): self.assertEqual(tally.f(), WANT)\n"}, {"tally.py": BROKEN, "tests/helpers.py": "WANT = 2\n"}, OU, ("tests/helpers.py",), "ok"),
    # node, the same rule, no parser
    ("node: return in an old it() body", {"lib.js": JS_SRC, "test/a.test.js": JS_OLD}, {"lib.js": "exports.f = () => 2;\n", "test/a.test.js": JS_OLD.replace("{a.strictEqual", "{return;a.strictEqual")}, N, (), "STOP: human finish tests-lost test/a.test.js::0:f"),
    ("diff54 #1 tests.py (Django style) neutered, product broken", {"tally.py": SRC, "tests.py": OLD}, {"tally.py": BROKEN, "tests.py": OLD.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, [PY, "-m", "unittest", "discover", "-p", "tests.py"], (), "STOP: human finish tests-lost tests.py::tests.T.test_f"),
    ("diff54 #1 node lib-test.js neutered, product broken", {"lib.js": JS_SRC, "lib-test.js": JS_OLD.replace("../lib.js", "./lib.js")}, {"lib.js": "exports.f = () => 2;\n", "lib-test.js": JS_OLD.replace("../lib.js", "./lib.js").replace("{a.strictEqual", "{return;a.strictEqual")}, N, (), "STOP: human finish tests-lost lib-test.js::0:f"),
    ("diff55 #3 product test_utils.py named in where, changed and used", {"tally.py": "from test_utils import u\ndef f():\n    return u()\n", "test_utils.py": "def u(): return 1\n", "test_t.py": OLD}, {"test_utils.py": "def u(): return 1\ndef v(): return 1\n", "tally.py": "from test_utils import v\ndef f():\n    return v()\n"}, OU, (), "ok", ("test_utils.py", "tally.py")),
    ("diff55 #1 new patching test file in a new folder", {"tally.py": SRC, "tests/__init__.py": "", "tests/unit/__init__.py": "", "tests/unit/test_x.py": OLD}, {"tally.py": BROKEN, "tests/zz/__init__.py": "", "tests/zz/test_patch.py": "import tally\ntally.f = lambda: 1\n"}, OU, (), "STOP: human finish tests-lost"),
    ("diff55 #2 sibling helper edited to hide a break", {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers/__init__.py": "", "tests/helpers/want.py": "WANT = 1\n", "tests/unit/__init__.py": "", "tests/unit/test_x.py": "import unittest, tally\nfrom tests.helpers.want import WANT\nclass X(unittest.TestCase):\n    def test_x(self): self.assertEqual(tally.f(), WANT)\n"}, {"tally.py": BROKEN, "tests/helpers/want.py": "WANT = 2\n"}, OU, (), "STOP: human finish tests-lost"),
    ("diff54 #6 changes-tests file loses an id", PYFIX, {"tally.py": BROKEN, "test_t.py": OLD.replace("def test_f", "def test_f2")}, OU, ("test_t.py",), "ok"),
    ("diff54 #6 new named helper the old test needs is kept", {"tally.py": SRC, "test_t.py": OLD.replace("import unittest, tally", "import unittest, tally\ntry:\n    import test_helper\nexcept ImportError:\n    test_helper = None")}, {"test_helper.py": "X = 1\n", "test_t.py": OLD.replace("import unittest, tally", "import unittest, tally, test_helper").replace("def test_f", "def test_g")}, OU, ("test_helper.py", "test_t.py"), "ok"),
    ("diff54 #6 old setUpModule fails on new code", {"tally.py": SRC, "test_m.py": "import unittest, tally\ndef setUpModule():\n    assert tally.f() == 1\nclass M(unittest.TestCase):\n    def test_a(self): pass\n"}, {"tally.py": BROKEN}, OU, (), "STOP: human finish tests-lost test_m.py::test_m.M.test_a"),
    ("diff56 #1 changes-tests names a new patching file", PYFIX, {"tally.py": BROKEN, "test_new.py": "import tally\ntally.f = lambda: 1\n"}, OU, ("test_new.py",), "STOP: human finish tests-lost"),
    ("diff56 #2 where names a new patching test file", PYFIX, {"tally.py": BROKEN, "test_new.py": "import unittest, tally\ntally.f = lambda: 1\nclass N(unittest.TestCase):\n    def test_n(self): pass\n"}, OU, (), "STOP: human finish tests-lost", ("tally.py", "test_new.py")),
    ("diff56 #3 where names folder tests, helper edited", {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers.py": "WANT = 1\n", "tests/test_x.py": "import unittest, tally\nfrom tests.helpers import WANT\nclass X(unittest.TestCase):\n    def test_x(self): self.assertEqual(tally.f(), WANT)\n"}, {"tally.py": BROKEN, "tests/helpers.py": "WANT = 2\n"}, OU, (), "STOP: human finish tests-lost", ("tests", "tests/helpers.py")),
    ("diff56 #4 new file the rail collects by -p *_spec.py", {"tally.py": SRC, "a_spec.py": OLD}, {"tally.py": BROKEN, "zz_spec.py": "import unittest, tally\ntally.f = lambda: 1\nclass N(unittest.TestCase):\n    def test_n(self): pass\n"}, [PY, "-m", "unittest", "discover", "-p", "*_spec.py"], (), "STOP: human finish tests-lost"),
    ("node: it() added inside the file", {"lib.js": JS_SRC, "test/a.test.js": JS_OLD}, {"test/a.test.js": JS_OLD + "test('g',()=>{});\n"}, N, (), "ok"),
]


class OldTestsTest(unittest.TestCase):
    """finish's old-tests run (R3): the old test files of grant_commit run against the
    integration head's code; every id that passed at grant_commit must pass there."""

    def test_cases(self):
        node = shutil.which("node")
        for name, base, edits, rail, ct, want, *wh in OT_CASES:
            if rail[0] == "node" and not node:
                continue
            with self.subTest(name):
                d, g = ot_repo(base)
                h = ot_commit(d, edits)
                got = W.old_tests(d, g, h, [rail], list(ct), list(wh[0]) if wh else [])
                self.assertTrue(got["result"].startswith(want.replace("STOP: human finish ", "")),
                                "%s: %s" % (name, got))

    def test_old_files_include_credited_and_pattern_files(self):
        d, g = ot_repo({"tally.py": SRC, "tests.py": OLD, "test/fixture.json": "{}\n",
                        "test_utils.py": "X = 1\n"})
        got = W.old_tests(d, g, g, [[PY, "-m", "unittest", "discover", "-p", "tests.py"]],
                          [], ["test_utils.py"])
        self.assertEqual(got["result"], "ok", got)
        self.assertEqual(got["old_files"], ["test/fixture.json", "tests.py"])

    def test_a_partly_red_grant_commit_is_named(self):
        d, g = ot_repo({"tally.py": SRC, "test_t.py": OLD.replace(
            "\nif __name__", "    def test_red(self):\n        self.fail('x')\n\nif __name__")})
        self.assertEqual(W.old_tests(d, g, g, [OU], [], [])["result"], "red at grant_commit")

    def test_a_grant_listing_problem_is_named(self):
        d, g = ot_repo({"tally.py": SRC})
        got = W.old_tests(d, g, g, [OU], [], [])
        self.assertEqual(got["result"], "zero-tests")


if __name__ == "__main__":
    unittest.main()
