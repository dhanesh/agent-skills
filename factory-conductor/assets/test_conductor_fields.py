#!/usr/bin/env python3
"""test_conductor_fields.py — unknown plan fields at init (the replay-pins spec, R6).

`conductor init` WARNs once per top-level or task field path it does not know, with the
field registry link and a reinstall hint, and goes on. When the plan's `critical` list
names an unknown path, init refuses: exit 2, one FAIL line with the same link and hint,
no run directory and no branch. A `critical` that is not a list of strings is refused
the same way. A plan with no `critical` key and only known fields gets the same init
result as before. The version in each line comes from conductor.CONDUCTOR_VERSION; no
test pins it.
"""
import contextlib
import io
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402
from conductor_testkit import payload, repo, write_grant, write_plan_envelope  # noqa: E402

V = C.CONDUCTOR_VERSION
URL = ("https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/"
       "task-plan-fields.md")
HINT = "see %s and reinstall factory-conductor from https://github.com/dhanesh/agent-skills" % URL
VERIFY = [{"text": "ok", "command": ["true"]}]


def plan(extra_top=None, extra_task=None, n_tasks=1):
    p = payload({"T%d" % i: ([], VERIFY) for i in range(1, n_tasks + 1)})
    p.update(extra_top or {})
    for t in p["tasks"]:
        t.update(extra_task or {})
    return p


def warn(path):
    return "WARN: plan field %s is unknown to factory-conductor %s; %s" % (path, V, HINT)


def fail(path):
    return ("FAIL: plan field %s is critical and unknown to factory-conductor %s; %s"
            % (path, V, HINT))


class InitFields(unittest.TestCase):
    def setUp(self):
        self.root = repo()

    def run_init(self, p):
        env = write_plan_envelope(self.root, plan=p)
        write_grant(self.root, env)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = C.main(["init", "--plan", env, "--root", self.root])
        return rc, out.getvalue(), err.getvalue()

    def branches(self):
        return subprocess.run(["git", "-C", self.root, "branch", "--format=%(refname:short)"],
                              capture_output=True, text=True, check=True).stdout.split()

    def runs(self):
        d = os.path.join(self.root, C.RUNS_DIR)
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def assert_refused(self, p):
        before = self.branches()
        rc, out, err = self.run_init(p)
        self.assertEqual(rc, 2, out + err)
        self.assertEqual(self.runs(), [], "a refused init left a run directory")
        self.assertEqual(self.branches(), before, "a refused init cut a branch")
        self.assertNotIn("RUN:", out)
        return [ln for ln in err.splitlines() if ln.startswith("FAIL: ")], err

    # ── PlanField.known x init ───────────────────────────────────────────────
    def test_known_fields_start_as_before(self):
        p = plan()
        self.assertEqual(C.plan_field_problems(p), ([], []))
        rc, out, err = self.run_init(p)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("RUN:", out)
        self.assertNotIn("WARN:", err)
        # The same plan in a fresh repo, with the field check taken out: same output (B4).
        self.root = repo()
        with mock.patch.object(C, "plan_field_problems", lambda plan: ([], [])):
            rc2, out2, err2 = self.run_init(p)

        def norm(s):
            return re.sub(r"run-\d{8}T\d{6}Z-[0-9a-f]{6}|\d{4}-\d\d-\d\dT[\d:.]+Z|"
                          r"[0-9a-f]{40}|[0-9a-f]{64}|/\S+", "X", s)
        self.assertEqual((rc2, norm(out2), norm(err2)), (rc, norm(out), norm(err)))

    def test_every_schema_field_is_known(self):
        top = ["constraints", "coverage", "decisions", "ideas", "intake_items",
               "required_truths", "spec", "tasks", "title", "uncovered", "verification",
               "critical"]
        task = ["cells", "clauses", "depends_on", "features", "id", "independence",
                "min_tier", "predicate", "requirement_ids", "title", "verify", "where"]
        for f in top:
            self.assertIn(f, C.KNOWN_PLAN_FIELDS)
        for f in task:
            self.assertIn("tasks[].%s" % f, C.KNOWN_PLAN_FIELDS)

    def test_a_critical_list_of_known_fields_starts(self):
        rc, out, err = self.run_init(plan({"critical": ["tasks[].title"]}))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("WARN:", err)

    # ── PlanField.unknown x init ─────────────────────────────────────────────
    def test_an_unknown_task_field_warns_once_and_starts(self):
        rc, out, err = self.run_init(plan(extra_task={"future_hint": 1}, n_tasks=2))
        self.assertEqual(rc, 0, out + err)
        self.assertIn("RUN:", out)
        warns = [ln for ln in err.splitlines() if ln.startswith("WARN: ")]
        self.assertEqual(warns, [warn("tasks[].future_hint")], err)
        self.assertIn(URL, warns[0])
        self.assertIn(" %s;" % V, warns[0])

    def test_an_unknown_top_field_warns_and_starts(self):
        rc, out, err = self.run_init(plan({"future_top": {"a": 1}}))
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([ln for ln in err.splitlines() if ln.startswith("WARN: ")],
                         [warn("future_top")])

    def test_several_unknown_fields_warn_in_order(self):
        rc, out, err = self.run_init(plan({"zz": 1, "aa": 2}, {"mid": 3}))
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([ln for ln in err.splitlines() if ln.startswith("WARN: ")],
                         [warn("aa"), warn("tasks[].mid"), warn("zz")])

    def test_an_unknown_field_not_named_critical_only_warns(self):
        rc, out, err = self.run_init(plan({"critical": ["tasks[].title"]},
                                          {"future_hint": 1}))
        self.assertEqual(rc, 0, out + err)
        self.assertIn(warn("tasks[].future_hint"), err)

    # ── PlanField.critical x init ────────────────────────────────────────────
    def test_an_unknown_critical_task_field_refuses(self):
        fails, err = self.assert_refused(plan({"critical": ["tasks[].future_hint"]},
                                              {"future_hint": 1}))
        self.assertEqual(fails, [fail("tasks[].future_hint")], err)
        self.assertNotIn("WARN: plan field tasks[].future_hint", err)

    def test_an_unknown_critical_top_field_refuses(self):
        fails, err = self.assert_refused(plan({"critical": ["future_top"],
                                               "future_top": True}))
        self.assertEqual(fails, [fail("future_top")], err)

    def test_a_critical_and_a_plain_unknown_field(self):
        fails, err = self.assert_refused(plan({"critical": ["tasks[].gate"], "extra": 1},
                                              {"gate": "x"}))
        self.assertEqual(fails, [fail("tasks[].gate")], err)
        self.assertIn(warn("extra"), err)

    def test_a_critical_refusal_comes_before_the_tier_check(self):
        # A malformed tier pair would fail the tier check; the field check speaks first.
        fails, err = self.assert_refused(plan({"critical": ["tasks[].future_hint"]},
                                              {"future_hint": 1, "min_tier": "nope"}))
        self.assertEqual(fails, [fail("tasks[].future_hint")], err)

    def test_an_unknown_critical_path_with_no_field_refuses(self):
        # No field sits at the path (or it is nested): a gate init cannot enforce.
        for path in ("tasks[].future_hint", "verification.mode"):
            with self.subTest(path=path):
                self.root = repo()
                fails, err = self.assert_refused(plan({"critical": [path, path]}))
                self.assertEqual(fails, [fail(path)], err)

    def test_a_malformed_critical_refuses(self):
        for bad in ("verification", None, {"a": 1}, ["verification", 5], [["x"]]):
            with self.subTest(critical=bad):
                self.root = repo()
                fails, err = self.assert_refused(plan({"critical": bad}))
                self.assertEqual(len(fails), 1, err)
                self.assertTrue(fails[0].startswith(
                    "FAIL: plan field critical must be a list of field paths (strings)"),
                    err)


if __name__ == "__main__":
    unittest.main()
