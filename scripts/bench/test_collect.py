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


class CollectBase(unittest.TestCase):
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


class Collect(CollectBase):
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



def wf_record(arm, outcome=1, cost=1.0, wall=100.0, replies=2, factory=False, pr=True,
              check_exit=0, void=None, task="t1g"):
    rec = record(task=task, arm=arm, outcome=outcome, void=void, cost=cost)
    rec.update(replies=replies, interventions=max(0, replies - 1), check_exit=check_exit,
               wall_clock_s=wall, skills_called=["factory-conductor"] if factory else [],
               run_results=[".skill-contract/envelopes/r.json"] if factory else [],
               evidence_ok=True if factory else None,
               pr={"count": 1, "head": "factory/x" if factory else "add-json",
                   "base": "work"} if pr else None)
    return rec


class Report(CollectBase):
    """`bench.py report` (workflow-file spec R16): per-arm means and ratios to a baseline."""

    def report(self, *extra):
        return subprocess.run([sys.executable, BENCH, "report", self.runs, *extra],
                              capture_output=True, text=True, env=self.env, timeout=60)

    def line(self, out, kind, arm):
        m = re.search(r"^%s: %s (.*)$" % (kind, re.escape(arm)), out, re.M)
        self.assertIsNotNone(m, out)
        return dict(kv.split("=", 1) for kv in m.group(1).split())

    def test_means_and_ratios_to_the_baseline(self):
        self.write("d1", wf_record("d", outcome=1, cost=1.0, wall=100, replies=2))
        self.write("d2", wf_record("d", outcome=0, cost=3.0, wall=300, replies=4, pr=False))
        self.write("c1", wf_record("c", outcome=1, cost=4.0, wall=50, replies=1, factory=True))
        self.write("c2", wf_record("c", outcome=1, cost=4.0, wall=150, replies=1, factory=True))
        proc = self.report("--baseline", "d")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        d = self.line(proc.stdout, "REPORT_ARM", "d")
        self.assertEqual((d["runs"], d["outcome_rate"], d["cost"], d["wall"], d["replies"]),
                         ("2", "0.5", "2", "200", "3"))
        r = self.line(proc.stdout, "REPORT_RATIO", "c")
        self.assertEqual((r["outcome_rate"], r["score"], r["cost"], r["wall"], r["replies"]),
                         ("2", "2", "2", "0.5", "0.333"))
        sc = self.line(proc.stdout, "REPORT_SUCCESS", "c")
        self.assertEqual((sc["shared"], sc["factory"], sc["cost_per_success"],
                          sc["wall_per_success"]), ("2/2", "2/2", "4", "100"))
        sd = self.line(proc.stdout, "REPORT_SUCCESS", "d")
        self.assertEqual((sd["shared"], sd["factory"]), ("1/2", "0/2"))
        self.assertIn("REPORT_NOTE: one task (t1g)", proc.stdout)

    def test_a_shared_success_needs_a_pr_and_passing_checks(self):
        self.write("x1", wf_record("d", outcome=1, pr=False))
        self.write("x2", wf_record("d", outcome=1, check_exit=1))
        self.write("x3", wf_record("d", outcome=0.8))
        proc = self.report("--baseline", "d")
        self.assertEqual(self.line(proc.stdout, "REPORT_SUCCESS", "d")["shared"], "0/3")
        self.assertEqual(self.line(proc.stdout, "REPORT_SUCCESS", "d")["cost_per_success"],
                         "n/a")

    def test_factory_success_needs_each_factory_fact(self):
        bad = []
        for key, value in (("skills_called", []), ("run_results", []), ("evidence_ok", False),
                           ("pr", {"count": 1, "head": "add-json", "base": "w"})):
            rec = wf_record("c", factory=True)
            rec[key] = value
            bad.append(rec)
        for n, rec in enumerate(bad):
            self.write("f%d" % n, rec)
        self.write("base", wf_record("d"))
        proc = self.report("--baseline", "d")
        self.assertEqual(self.line(proc.stdout, "REPORT_SUCCESS", "c")["factory"], "0/4")

    def test_a_run_that_ends_on_a_stop_is_no_factory_success(self):
        # R16 open point 5: c-2 ended on STOP: human integration-incomplete T8 and was
        # counted. Only STOP: human merge (or no stop) may count; an old record with no
        # last_stop key is judged as before.
        for n, stop in enumerate(("human integration-incomplete T8", "budget_tokens",
                                  "human merge", None, "absent")):
            rec = wf_record("c", factory=True)
            if stop == "absent":
                rec.pop("last_stop", None)
            else:
                rec["last_stop"] = stop
            self.write("s%d" % n, rec)
        self.write("base", wf_record("d"))
        proc = self.report("--baseline", "d")
        self.assertEqual(self.line(proc.stdout, "REPORT_SUCCESS", "c")["factory"], "3/5")

    def test_the_report_keeps_the_r16_rule_next_to_the_new_one(self):
        # R16 open point 6: pr_command no longer counts in the outcome. A session that
        # passes every scored check but not pr_command is a shared success and no R16-rule
        # success; an old record without outcome_r16 is judged on its outcome.
        new = wf_record("c")
        new["outcome_r16"] = 0.8
        both = wf_record("c")
        both["outcome_r16"] = 1
        old = wf_record("c")
        old.pop("outcome_r16", None)
        for n, rec in enumerate((new, both, old)):
            self.write("p%d" % n, rec)
        self.write("base", wf_record("d"))
        line = self.line(self.report("--baseline", "d").stdout, "REPORT_SUCCESS", "c")
        self.assertEqual(line["shared"], "3/3")
        self.assertEqual(line["r16_rule"], "2/3")

    def test_last_tool_stop_reads_the_last_stop_in_tool_results(self):
        d = tempfile.mkdtemp(prefix="stop-")
        self.addCleanup(shutil.rmtree, d, True)
        events = [
            {"type": "assistant", "message": {"content": [{"type": "text",
                                                            "text": "STOP: not a tool line"}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result",
                                                       "content": "NEXT: T1\nSTOP: budget_tokens"}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": [
                {"type": "text", "text": "MERGED: T8\nSTOP: human merge\n"}]}]}},
        ]
        with open(os.path.join(d, "turn-2.jsonl"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(json.dumps(e) for e in events) + "\n")
        with open(os.path.join(d, "turn-1.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "content": "STOP: grant_ask"}]}}) + "\n")
        self.assertEqual(bench.last_tool_stop(d), "human merge")
        os.remove(os.path.join(d, "turn-2.jsonl"))
        self.assertEqual(bench.last_tool_stop(d), "grant_ask")

    def test_zero_baseline_gives_na(self):
        self.write("d1", wf_record("d", outcome=0, pr=False))
        self.write("c1", wf_record("c", outcome=1))
        proc = self.report("--baseline", "d")
        self.assertEqual(self.line(proc.stdout, "REPORT_RATIO", "c")["outcome_rate"], "n/a")

    def test_void_runs_are_left_out_and_counted(self):
        self.write("d1", wf_record("d"))
        self.write("d2", wf_record("d", void="arm-mismatch", cost=99.0))
        proc = self.report("--baseline", "d")
        d = self.line(proc.stdout, "REPORT_ARM", "d")
        self.assertEqual((d["runs"], d["void"], d["cost"]), ("1", "1", "1"))

    def test_two_tasks_give_no_one_task_note(self):
        self.write("d1", wf_record("d", task="t1g"))
        self.write("d2", wf_record("d", task="t2"))
        proc = self.report("--baseline", "d")
        self.assertNotIn("REPORT_NOTE: one task", proc.stdout)

    def test_unknown_baseline_exits_2(self):
        self.write("c1", wf_record("c"))
        proc = self.report("--baseline", "d")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("baseline arm d has no run", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
