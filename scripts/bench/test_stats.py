#!/usr/bin/env python3
"""Unit tests for scripts/bench/stats.py (stdlib only, offline, deterministic)."""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
STATS = os.path.join(HERE, "stats.py")
sys.path.insert(0, HERE)
import stats  # noqa: E402


def runs(arm, task, shares):
    return [{"task": task, "arm": arm, "outcome": s} for s in shares]


GAIN = (runs("candidate", "t1", [1] * 5) + runs("baseline", "t1", [0] * 5)
        + runs("candidate", "t2", [1] * 5) + runs("baseline", "t2", [0] * 5))
EQUAL = (runs("candidate", "t1", [0.5, 1, 0, 0.5, 1]) + runs("baseline", "t1", [0.5, 1, 0, 0.5, 1])
         + runs("candidate", "t2", [1, 1, 0.25, 0.75, 0]) + runs("baseline", "t2", [1, 1, 0.25, 0.75, 0]))


class StatsCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bench-stats-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        return path

    def run_cli(self, *args):
        p = subprocess.run([sys.executable, STATS, *args], capture_output=True, text=True,
                           timeout=60)
        return p.returncode, p.stdout, p.stderr

    def test_clear_gain_crosses(self):
        code, out, _ = self.run_cli(self.write("gain.json", GAIN))
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(len(lines), 3)
        self.assertRegex(lines[0], r"^STATS: candidate vs baseline diff=1\.0000 p=0\.\d{4} "
                                   r"runs=10/10 tasks=2$")
        self.assertEqual(lines[1], "STATS_RESULT: cross")
        self.assertEqual(lines[2], "PLATEAU: no")

    def test_equal_arms_open_and_plateau(self):
        code, out, _ = self.run_cli(self.write("equal.json", EQUAL))
        self.assertEqual(code, 0)
        self.assertRegex(out, r"diff=0\.0000 p=(0\.\d{4}|1\.0000) runs=10/10 tasks=2\n")
        p = float(out.split(" p=")[1].split()[0])
        self.assertGreater(p, 0.05)
        self.assertIn("STATS_RESULT: open\n", out)
        self.assertIn("PLATEAU: yes\n", out)

    def test_worse_candidate_is_futility(self):
        worse = [dict(r, arm={"candidate": "baseline", "baseline": "candidate"}[r["arm"]])
                 for r in GAIN]
        code, out, _ = self.run_cli(self.write("worse.json", worse))
        self.assertEqual(code, 0)
        self.assertIn("diff=-1.0000 p=1.0000", out)
        self.assertIn("STATS_RESULT: futility\n", out)
        self.assertIn("PLATEAU: yes\n", out)

    def test_same_seed_same_p(self):
        rng = random.Random(7)
        data = []
        for task in ("t1", "t2", "t3"):
            data += runs("candidate", task, [rng.random() for _ in range(6)])
            data += runs("baseline", task, [rng.random() * 0.9 for _ in range(4)])
        path = self.write("mixed.json", data)
        first = self.run_cli(path, "--seed", "42", "--shuffles", "500")
        second = self.run_cli(path, "--seed", "42", "--shuffles", "500")
        self.assertEqual(first[0], 0)
        self.assertEqual(first[1], second[1])

    def test_one_arm_task_exits_2_naming_task(self):
        data = [r for r in GAIN if not (r["task"] == "t2" and r["arm"] == "baseline")]
        code, out, err = self.run_cli(self.write("onearm.json", data))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("task t2", err)
        self.assertIn("baseline", err)

    def test_named_arms_and_other_arms_ignored(self):
        data = ([dict(r, arm="prev" if r["arm"] == "baseline" else "cand") for r in GAIN]
                + runs("none", "t1", [0, 0]))
        code, out, _ = self.run_cli(self.write("named.json", data), "--candidate", "cand",
                                    "--baseline", "prev")
        self.assertEqual(code, 0)
        self.assertIn("STATS: cand vs prev diff=1.0000", out)
        self.assertIn("runs=10/10 tasks=2", out)

    def test_bad_inputs_exit_2(self):
        cases = {
            "missing": os.path.join(self.tmp, "absent.json"),
            "not json": self.write("bad.json", "{not json"),
            "not a list": self.write("obj.json", {"task": "t1"}),
            "share out of range": self.write("range.json", runs("candidate", "t1", [1.5])
                                             + runs("baseline", "t1", [0])),
            "no task": self.write("notask.json", [{"arm": "candidate", "outcome": 1}]),
            "no arms": self.write("noarms.json", runs("x", "t1", [1])),
        }
        for name, path in cases.items():
            with self.subTest(name):
                code, out, err = self.run_cli(path)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("STATS_ERROR: "), err)


class StatsUnits(unittest.TestCase):
    def test_weights_follow_run_share(self):
        # t1 has 8 of 10 runs, t2 has 2: diff = 0.8 * 1 + 0.2 * (-1) = 0.6
        strata = [([0] * 4, [1] * 4), ([1], [0])]
        diff, _ = stats.permutation_test(strata, seed=1, shuffles=10)
        self.assertAlmostEqual(diff, 0.6)

    def test_p_formula_bounds(self):
        _, p = stats.permutation_test([([0.3] * 3, [0.3] * 3)], seed=3, shuffles=99)
        self.assertEqual(p, 1.0)  # every shuffle ties: (99 + 1) / (99 + 1)
        _, p = stats.permutation_test([([0] * 8, [1] * 8)], seed=3, shuffles=99)
        self.assertGreaterEqual(p, 1 / 100)
        self.assertLess(p, 0.05)

    def test_shuffles_stay_within_task(self):
        # Task t1 is all 1s and t2 all 0s, both arms equal per task: any cross-task shuffle
        # would move the statistic, a within-task one never does.
        strata = [([1] * 3, [1] * 3), ([0] * 3, [0] * 3)]
        diff, p = stats.permutation_test(strata, seed=5, shuffles=200)
        self.assertEqual((diff, p), (0.0, 1.0))

    def test_verdict(self):
        self.assertEqual(stats.verdict(0.3, 0.01), ("cross", False))
        self.assertEqual(stats.verdict(0.01, 0.05), ("cross", False))
        self.assertEqual(stats.verdict(-0.1, 0.5), ("futility", True))
        self.assertEqual(stats.verdict(0.02, 0.4), ("open", True))
        self.assertEqual(stats.verdict(0.1, 0.2), ("open", False))
        self.assertEqual(stats.verdict(0.1, 0.08, alpha=0.1), ("cross", False))


if __name__ == "__main__":
    unittest.main(verbosity=1)
