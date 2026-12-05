#!/usr/bin/env python3
"""Tests for `scripts/bench/bench.py collect` (stdlib only, offline; spec R6, AC7).

No test runs `claude`: the run records are written by hand, with the keys that
`bench.py run` writes. Every scratch folder is made with tempfile outside the repository
and removed after the test. HOME points at a scratch folder, so no test reads or writes the
real ~/.claude or ~/.agents.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.join(HERE, "bench.py")
STATS = os.path.join(HERE, "stats.py")
sys.path.insert(0, HERE)
import bench  # noqa: E402

ROOT = os.path.realpath(subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE,
                                       capture_output=True, text=True, check=True).stdout.strip())
COLLECT_RE = re.compile(r"^COLLECT: (\d+) runs, (\d+) void, cost=(\S+) over (\d+) records "
                        r"with cost$", re.M)
VOID_RE = re.compile(r"^VOID: (\S+) (\S+) (\S+) (\S+)$", re.M)


def record(task="t1", arm="cand", outcome=1, void=None, cost=0.5):
    """A run record with the keys of `bench.py run` (spec R5)."""
    return {
        "task": task, "arm": arm, "arm_kind": "none" if arm == "none" else "skills",
        "skills": None, "staged": [], "model": "opus", "outcome": outcome,
        "checks": [], "check_exit": 0, "end": "done", "detail": None, "replies": 1,
        "reply_texts": [], "interventions": 0, "gate_floor": 1, "calls": 2,
        "cost_usd": cost, "tokens": {}, "budget_usd": 2.0, "session_id": "s-1",
        "init_skills": [], "tree_source": "pr-head", "working_branch": "main", "pr": None,
        "void": void,
    }


class Collect(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-collect-"))
        self.assertFalse(bench.is_inside(self.tmp, ROOT), "tempdir is inside the repository")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.runs = os.path.join(self.tmp, "runs")
        os.makedirs(self.runs)
        self.results = os.path.join(self.tmp, "out", "results.json")
        self.env = dict(os.environ, HOME=self.home, BENCH_REAL_HOME=self.home,
                        PYTHONDONTWRITEBYTECODE="1")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, data, raw=None):
        folder = os.path.join(self.runs, name)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "run.json"), "w", encoding="utf-8") as fh:
            fh.write(raw if raw is not None else json.dumps(data, indent=2))
        return folder

    def collect(self, runs=None):
        return subprocess.run([sys.executable, BENCH, "collect", runs or self.runs,
                               self.results], capture_output=True, text=True,
                              env=self.env, timeout=60)

    def three(self):
        self.write("a-good", record(arm="cand", outcome=1, cost=0.5))
        self.write("b-none", record(arm="base", outcome=0, cost=0.25))
        return self.write("c-mismatch", record(arm="cand", outcome=0, void="arm-mismatch",
                                               cost=1.0))

    def test_three_records_one_void(self):
        void_folder = self.three()
        proc = self.collect()
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        voids = VOID_RE.findall(proc.stdout)
        self.assertEqual(voids, [(void_folder, "t1", "cand", "arm-mismatch")])
        self.assertIn("COLLECT_VOID: %s t1 cand arm-mismatch is left out of %s"
                      % (void_folder, self.results), proc.stderr)
        self.assertIn("run the session again in a new run folder", proc.stderr)
        self.assertIn("VOID_BY_ARM: base=0, cand=1", proc.stdout)
        m = COLLECT_RE.search(proc.stdout)
        self.assertIsNotNone(m, proc.stdout)
        self.assertEqual(m.group(1, 2, 4), ("3", "1", "3"))
        self.assertAlmostEqual(float(m.group(3)), 1.75)
        lines = proc.stdout.splitlines()
        self.assertTrue(lines[-1].startswith("COLLECT: "), proc.stdout)
        self.assertIn("1 void run(s) are not in %s" % self.results, proc.stderr)
        with open(self.results, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data, [{"task": "t1", "arm": "cand", "outcome": 1},
                                {"task": "t1", "arm": "base", "outcome": 0}])
        stats = subprocess.run([sys.executable, STATS, self.results, "--candidate", "cand",
                                "--baseline", "base"], capture_output=True, text=True,
                               env=self.env, timeout=60)
        self.assertEqual(stats.returncode, 0, stats.stdout + stats.stderr)
        self.assertIn("STATS: cand vs base", stats.stdout)
        self.assertIn("runs=1/1", stats.stdout)

    def test_two_non_void_records_exit_0(self):
        self.write("a-good", record(arm="cand", outcome=1, cost=0.5))
        self.write("b-none", record(arm="base", outcome=0.5, cost=None))
        proc = self.collect()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(VOID_RE.findall(proc.stdout), [])
        self.assertNotIn("VOID: ", proc.stdout)
        self.assertIn("VOID_BY_ARM: base=0, cand=0", proc.stdout)
        self.assertIn("COLLECT: 2 runs, 0 void, cost=0.5 over 1 records with cost",
                      proc.stdout)
        self.assertEqual(proc.stderr, "")
        with open(self.results, encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)), 2)

    def test_void_with_null_outcome_and_null_cost(self):
        self.write("a-good", record(arm="cand", outcome=1, cost=0.5))
        self.write("b-err", record(arm="base", outcome=None, void="check-error", cost=None))
        self.write("c-err", record(arm="base", outcome=None, void="no-cost", cost=None))
        proc = self.collect()
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertEqual([v[3] for v in VOID_RE.findall(proc.stdout)],
                         ["check-error", "no-cost"])
        self.assertIn("VOID_BY_ARM: base=2, cand=0", proc.stdout)
        self.assertIn("COLLECT: 3 runs, 2 void, cost=0.5 over 1 records with cost",
                      proc.stdout)
        with open(self.results, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), [{"task": "t1", "arm": "cand", "outcome": 1}])

    def test_minimal_hand_written_records(self):
        # A record without a void key counts as not void (bench.py run always writes it).
        self.write("a", {"task": "t1", "arm": "cand", "outcome": 1})
        self.write("b", {"task": "t1", "arm": "base", "outcome": 0, "void": "no-result"})
        proc = self.collect()
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("COLLECT: 2 runs, 1 void, cost=0 over 0 records with cost", proc.stdout)
        with open(self.results, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), [{"task": "t1", "arm": "cand", "outcome": 1}])

    def test_only_void_runs_writes_empty_list(self):
        self.write("a", record(void="session-error", outcome=None, cost=0.1))
        proc = self.collect()
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("COLLECT: 1 runs, 1 void, cost=0.1 over 1 records with cost", proc.stdout)
        with open(self.results, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), [])

    def test_nested_void_run_is_counted(self):
        # `bench.py run --out runs/r1/r2` is accepted after r1 has finished, so a run
        # folder can hold another one: its void run must not be dropped (B3).
        self.write("r1", record(arm="cand", outcome=1, cost=0.5))
        inner = self.write(os.path.join("r1", "r2"),
                           record(arm="base", outcome=None, void="session-error", cost=0.2))
        self.write("r3", record(arm="base", outcome=0, cost=0.1))
        proc = self.collect()
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertEqual(VOID_RE.findall(proc.stdout), [(inner, "t1", "base", "session-error")])
        self.assertIn("VOID_BY_ARM: base=1, cand=0", proc.stdout)
        self.assertIn("COLLECT: 3 runs, 1 void, cost=0.8 over 3 records with cost",
                      proc.stdout)
        with open(self.results, encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)), 2)

    def test_run_own_folders_and_unrecorded_folders(self):
        # A folder with no run.json (a dry run, a refused run) is not a record. A run.json
        # inside the folders that `bench.py run` makes in a run folder (an agent can write
        # one in its workdir) is not read; a run folder deeper in a batch folder is.
        os.makedirs(os.path.join(self.runs, "dry", "session"))
        folder = self.write("good", record(arm="cand"))
        for name in bench.RUN_OWN_FOLDERS:
            os.makedirs(os.path.join(folder, name, "deep"))
            for sub in ("", "deep"):
                with open(os.path.join(folder, name, sub, "run.json"), "w",
                          encoding="utf-8") as fh:
                    json.dump(record(arm="stray", void="session-error"), fh)
        os.makedirs(os.path.join(folder, ".git"))
        with open(os.path.join(folder, ".git", "run.json"), "w", encoding="utf-8") as fh:
            fh.write("not json")
        self.write(os.path.join("batch", "r1"), record(arm="base", outcome=0))
        proc = self.collect()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("COLLECT: 2 runs, 0 void", proc.stdout)
        self.assertNotIn("stray", proc.stdout)

    def test_bad_cost_exit_2(self):
        for name, raw in (("nan", "NaN"), ("inf", "Infinity"), ("neg", "-0.5"),
                          ("str", '"0.5"'), ("bool", "true")):
            with self.subTest(cost=name):
                shutil.rmtree(self.runs)
                data = json.dumps(record(), indent=2).replace('"cost_usd": 0.5',
                                                              '"cost_usd": %s' % raw)
                self.assertIn(raw, data)
                path = os.path.join(self.write(name, None, raw=data), "run.json")
                proc = self.collect()
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn(path, proc.stderr)
                self.assertIn("cost_usd", proc.stderr)
                self.assertNotIn("COLLECT:", proc.stdout)
                self.assertFalse(os.path.exists(self.results))

    def test_unreadable_record_exit_2_names_file(self):
        self.write("a-good", record())
        bad = os.path.join(self.write("b-bad", None, raw="{not json"), "run.json")
        proc = self.collect()
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn(bad, proc.stderr)
        self.assertIn("run collect again", proc.stderr)
        self.assertNotIn("COLLECT:", proc.stdout)
        self.assertFalse(os.path.exists(self.results))

    def test_bad_records_exit_2(self):
        cases = {
            "list": [record()],
            "no-task": {k: v for k, v in record().items() if k != "task"},
            "null-outcome": record(outcome=None),
            "bool-outcome": record(outcome=True),
            "big-outcome": record(outcome=2),
            "bad-void": record(void=3),
        }
        for name, data in cases.items():
            with self.subTest(name=name):
                shutil.rmtree(self.runs)
                path = os.path.join(self.write(name, data), "run.json")
                proc = self.collect()
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn(path, proc.stderr)
                self.assertFalse(os.path.exists(self.results))

    def test_missing_or_empty_runs_folder_exit_2(self):
        missing = os.path.join(self.tmp, "nope")
        proc = self.collect(missing)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(missing, proc.stderr)
        proc = self.collect()
        self.assertEqual(proc.returncode, 2)
        self.assertIn("no run.json under %s" % self.runs, proc.stderr)
        self.assertFalse(os.path.exists(self.results))

    def test_usage(self):
        proc = subprocess.run([sys.executable, BENCH, "collect", self.runs],
                              capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("collect <runs folder> <results file>", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
