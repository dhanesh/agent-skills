#!/usr/bin/env python3
"""`init --agents <plugin>` and the agent_type field of every dispatch event.

Phase 2 spec (docs/factory/2026-12-16-software-factory-phase2-spec.md), R1 and R2: a run
started with --agents logs, on each dispatch, the plugin agent type of its role; a run
without it logs agent_type null and writes no `agents` key to state.json. Stdlib only,
offline: each test builds a throwaway git repo with conductor_testkit.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402
from conductor_testkit import payload, repo, write_grant, write_plan_envelope  # noqa: E402


def one_task():
    return {"T1": ([], [{"text": "ok", "command": ["true"]}])}


class AgentsFlag(unittest.TestCase):
    def setUp(self):
        self.root = repo()

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = C.main(list(argv) + ["--root", self.root])
        return rc, out.getvalue(), err.getvalue()

    def init(self, *extra):
        plan = write_plan_envelope(self.root, plan=payload(one_task()))
        write_grant(self.root, plan)
        return self.cli("init", "--plan", plan, *extra)

    def run_dir(self):
        d = os.path.join(self.root, C.RUNS_DIR)
        return os.path.join(d, sorted(os.listdir(d))[-1])

    def events(self, name):
        with open(os.path.join(self.run_dir(), C.LOG_FILE), encoding="utf-8") as f:
            return [e for e in map(json.loads, f) if e.get("event") == name]

    def state(self):
        with open(os.path.join(self.run_dir(), C.STATE_FILE), encoding="utf-8") as f:
            return json.load(f)

    def test_agents_flag_logs_the_executor_type(self):
        rc, out, err = self.init("--agents", "software-factory")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state()["agents"], {"prefix": "software-factory"})
        self.assertEqual(self.events("init")[0]["agents"], "software-factory")
        rc, out, err = self.cli("start", "T1")
        self.assertEqual(rc, 0, out + err)
        d = self.events("dispatch")
        self.assertEqual([(e["kind"], e["agent_type"]) for e in d],
                         [("executor", "software-factory:factory-executor")])

    def test_no_flag_logs_null_and_keeps_the_state_shape(self):
        rc, out, err = self.init()
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("agents", self.state())
        rc, out, err = self.cli("start", "T1")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([e["agent_type"] for e in self.events("dispatch")], [None])

    def test_bad_prefix_is_refused_before_any_branch(self):
        before = subprocess.run(["git", "-C", self.root, "branch", "--format=%(refname:short)"],
                                capture_output=True, text=True, check=True).stdout
        rc, out, err = self.init("--agents", "Bad Prefix:x")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("invalid --agents", err)
        after = subprocess.run(["git", "-C", self.root, "branch", "--format=%(refname:short)"],
                               capture_output=True, text=True, check=True).stdout
        self.assertEqual(before, after)
        self.assertFalse(os.path.isdir(os.path.join(self.root, C.RUNS_DIR))
                         and os.listdir(os.path.join(self.root, C.RUNS_DIR)))


class RoleMap(unittest.TestCase):
    """Every dispatch kind maps to the agent whose tool limits fit its brief."""

    class St:
        def __init__(self, agents):
            self.agents = agents

    def test_each_kind(self):
        st = self.St({"prefix": "software-factory"})
        self.assertEqual({k: C.agent_type(st, k) for k in ("executor", "repair", "reviewer",
                                                           "verifier", "other")},
                         {"executor": "software-factory:factory-executor",
                          "repair": "software-factory:factory-executor",
                          "reviewer": "software-factory:factory-reviewer",
                          "verifier": "software-factory:factory-verifier",
                          "other": None})

    def test_no_agents(self):
        self.assertIsNone(C.agent_type(self.St(None), "reviewer"))

    def test_load_refuses_a_bad_agents_value(self):
        for bad in ({"prefix": "Bad Prefix"}, {"prefix": 3}, ["software-factory"]):
            with self.subTest(bad=bad):
                data = {"agents": bad}
                with self.assertRaises(C.StateError):
                    # Only the agents check fails: give load everything else it needs.
                    C.State.load(self._state_file(data))

    def _state_file(self, extra):
        import tempfile
        d = tempfile.mkdtemp(prefix="agents-state-")
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        data = {k: None for k in C.REQUIRED_KEYS}
        data.update({"run_id": "run-20260101T000000Z-abcdef", "tasks": {}, "order": []})
        data.update(extra)
        p = os.path.join(d, C.STATE_FILE)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return p


if __name__ == "__main__":
    unittest.main(verbosity=1)
