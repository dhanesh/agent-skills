#!/usr/bin/env python3
"""The A/B rows for the launcher run (R8 of docs/factory/2026-12-05-bench-launcher-spec.md).

Checks that scripts/ab-validate.py carries SINCE_LAUNCHER and the three `scripts (bench)`
rows of check_launcher, and that each row's probe gives the head value on this tree:

- bench.py run drives t1 end to end with the fake claude: exit 0, outcome 1, void no;
- bench.py collect reads three hand-written run records, one void: exit 3, one VOID line;
- scripts/gates/test_gates.sh runs ten bench suites.

Then it runs the three rows against the tree before the change (`SINCE_LAUNCHER^1`,
extracted with `git archive` into a temp dir) and expects three IMPROVED marks, and runs
them with this tree in both arms and expects three HELD* marks, so each row uses one
formatter for both arms. No test runs an A/B, and nothing starts the real `claude`: the
run probe passes `--claude` with scripts/bench/fake_claude.py. The probes build every
folder in a temp dir and point HOME and BENCH_REAL_HOME at it, so the run reads no real
~/.claude or ~/.agents and writes nothing to the repo. stdlib only, offline.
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
LABEL = "scripts (bench)"
PATHS = ["scripts"]


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_launcher", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LauncherRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()
        cls._home = tempfile.mkdtemp(prefix="ab-la-test-home-")
        cls._env = {k: os.environ.get(k) for k in ("HOME", "BENCH_REAL_HOME")}
        os.environ["HOME"] = cls._home
        os.environ["BENCH_REAL_HOME"] = cls._home

    @classmethod
    def tearDownClass(cls):
        for k, v in cls._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(cls._home, ignore_errors=True)

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_LAUNCHER = "afd8a4f"  # ')
        self.assertEqual(self.ab.SINCE_LAUNCHER, "afd8a4f")

    def test_three_rows_mapped_and_wired(self):
        body = self.text.split("def check_launcher(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row("), 3)
        self.assertEqual(body.count('row("%s", ' % LABEL), 3)
        self.assertEqual(body.count("since=SINCE_LAUNCHER"), 3)
        self.assertEqual(self.ab.CHECK_LABELS["check_launcher"], (LABEL,))
        # A later run's check may follow check_launcher; it comes after check_pins_monitor.
        order = list(self.ab.CHECK_LABELS)
        self.assertGreater(order.index("check_launcher"), order.index("check_pins_monitor"))
        self.assertIn("        check_pins_monitor(old, REPO)\n"
                      "        check_launcher(old, REPO)\n", self.text)

    def _probe(self, fn):
        m = fn(REPO)
        self.assertNotIn("_error", m, m)
        return m

    def test_run_with_the_fake_claude(self):
        m = self._probe(self.ab.launcher_run)
        self.assertEqual((m["present"], m["rc"], m["runs"]), (1, 0, 1), m)
        self.assertEqual((m["outcome"], m["end"], m["replies"], m["void"]),
                         ("1", "done", 1, "no"), m)
        self.assertEqual(self.ab._la_run_shown(m), "exit 0, outcome 1, void no")
        self.assertEqual(self.ab._la_run_shown({"present": 0}), "absent")

    def test_collect_reports_the_void_run(self):
        m = self._probe(self.ab.launcher_collect)
        self.assertEqual((m["present"], m["rc"], m["kept"]), (1, 3, 2), m)
        self.assertEqual(m["voids"], ["t1 cand arm-mismatch"])
        self.assertEqual(len(m["collect"]), 1)
        self.assertTrue(m["collect"][0].startswith("COLLECT: 3 runs, 1 void"), m)
        self.assertEqual(self.ab._la_collect_shown(m), "exit 3, 1 VOID line(s)")
        self.assertEqual(self.ab._la_collect_shown({"present": 0}), "absent")

    def test_gate_runs_ten_bench_suites(self):
        suites = self.ab.launcher_gate_suites(REPO)["suites"]
        self.assertEqual(len(suites), 10, suites)
        self.assertIn("test_bench.py", suites)
        self.assertTrue(all(os.path.isfile(os.path.join(REPO, "scripts", "bench", s))
                            for s in suites), suites)
        empty = tempfile.mkdtemp(prefix="ab-la-empty-")
        try:
            self.assertEqual(self.ab.launcher_gate_suites(empty), {"suites": []})
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def _rows(self, old):
        self.ab.ROWS.clear()
        del self.ab.PROBE_ERRORS[:]
        self.ab.check_launcher(old, REPO)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["since"] == self.ab.SINCE_LAUNCHER]
        self.assertEqual([r["skill"] for r in rows], [LABEL] * 3)
        return rows

    def test_rows_improved_against_the_tree_before_the_change(self):
        parent = self.ab.SINCE_LAUNCHER + "^1"
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet",
                            parent + "^{commit}"], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("%s is not in this clone (shallow?)" % parent)
        tree = tempfile.mkdtemp(prefix="ab-la-base-")
        try:
            arc = subprocess.run(["git", "-C", REPO, "archive", parent, *PATHS],
                                 capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", tree], input=arc.stdout, check=True)
            rows = self._rows(tree)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        self.assertEqual([r["old"] for r in rows], ["absent", "absent", 1])
        # A base without SINCE_LAUNCHER in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 3, [(r["old"], r["new"]) for r in rows])

    def test_rows_held_when_both_arms_are_this_tree(self):
        head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        if not self.ab._is_ancestor(self.ab.SINCE_LAUNCHER, head):
            self.skipTest("SINCE_LAUNCHER is not an ancestor of HEAD")
        rows = self._rows(REPO)
        # Once the change lands, both arms measure the same: one formatter, HELD*.
        marks = [self.ab.classify_row(r, head)[0] for r in rows]
        self.assertEqual(marks, ["HELD*"] * 3, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
