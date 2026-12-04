#!/usr/bin/env python3
"""A/B rows whose two arms once used two formatters (R1 of
docs/factory/2026-12-04-pins-and-monitor-spec.md, and the repair of T1).

Each row below now prints its base value and its head value through one formatter:

- "gate-plan --time --cmd times commands with no plan" (`_ff_gp_shown`);
- "spec_lint --survey lists each spec's FAIL lines with totals" (`_rp_survey_shown`);
- "spec_to_tasks --envelope writes the plan's critical list" (`_rp_critical_shown`).

So each row reads HELD* when the base and the head behave the same, and still reads
WORSE when a planted head copy regresses: gate_plan.py drops the TIME line of the
command that exits inside the 1 s cap, spec_lint.py drops its SURVEY lines, and
spec_to_tasks.py writes only the first critical field.

The test never runs a full ab-validate. It runs check_feedback_fixes with its spec-lint
fixture stubbed (so only the gate-plan row runs) and check_replay_pins on small copies of
the skills in temp dirs. The probes build their scratch repositories in temp dirs and
point HOME and SPEC_LINT_SKILL_ROOTS at temp dirs. stdlib only, offline.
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
SKILL = "verification-skill-forge"
DIMENSION = "gate-plan --time --cmd times commands with no plan"
# The TIME line that gate_plan.py writes for a command that finished inside the cap.
FAST_TIME_WRITE = 'out.write("TIME: %s %.2fs %s (%s)%s\\n" % (tid, elapsed, show(cmd), status,'


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_gate_plan_row", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GatePlanRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ab = load()
        # Skip the three spec_lint rows: an errored fixture makes check_feedback_fixes
        # run only the gate-plan row.
        cls.ab.feedback_fixes_fixture = lambda tree: {"_error": "skipped by this test"}
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        cls.base = r.stdout.strip()
        if r.returncode != 0 or not cls.base:
            raise unittest.SkipTest("not a git checkout")
        if not cls.ab._is_ancestor(cls.ab.SINCE_FEEDBACK_FIXES, cls.base):
            raise unittest.SkipTest("SINCE_FEEDBACK_FIXES is not in this clone (shallow?)")

    def _row(self, old, new):
        self.ab.ROWS.clear()
        del self.ab.PROBE_ERRORS[:]
        self.ab.check_feedback_fixes(old, new)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["dimension"] == DIMENSION]
        self.assertEqual(len(rows), 1, self.ab.ROWS)
        r = rows[0]
        self.assertEqual(r["skill"], SKILL)
        self.assertEqual(r["since"], self.ab.SINCE_FEEDBACK_FIXES)
        return r, self.ab.classify_row(r, self.base)[0]

    def test_one_formatter(self):
        f = self.ab._ff_gp_shown
        self.assertEqual(f({"usage": 1, "rc": 2, "result": "none", "times": []}),
                         "exit 2, usage error")
        self.assertEqual(f({"usage": 0, "rc": 1, "result": "FAIL", "times": ["a", "b"]}),
                         "exit 1, FAIL, 2 TIME")

    def test_same_tree_reads_held_star(self):
        for _ in range(2):
            r, mark = self._row(REPO, REPO)
            self.assertEqual(r["old"], "exit 1, FAIL, 2 TIME", r)
            self.assertEqual(r["old"], r["new"], r)
            self.assertEqual(mark, "HELD*", r)

    def test_dropped_fast_time_line_reads_worse(self):
        tmp = tempfile.mkdtemp(prefix="ab-gp-row-")
        try:
            dst = os.path.join(tmp, SKILL)
            shutil.copytree(os.path.join(REPO, SKILL), dst,
                            ignore=shutil.ignore_patterns("__pycache__"))
            path = os.path.join(dst, "assets", "gate_plan.py")
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertEqual(src.count(FAST_TIME_WRITE), 1,
                             "gate_plan.py changed: update FAST_TIME_WRITE in this test")
            src = src.replace(FAST_TIME_WRITE, "(None if 1 else (tid, elapsed, show(cmd), "
                              "status,", 1)
            with open(path, "w", encoding="utf-8") as f:
                f.write(src)
            r, mark = self._row(REPO, tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(r["old"], "exit 1, FAIL, 2 TIME", r)
        self.assertEqual(r["new"], "exit 1, FAIL, 1 TIME", r)
        self.assertEqual(mark, "WORSE", r)


# Planted regressions for the head copy: (file, text, replacement).
SURVEY = "spec_lint --survey lists each spec's FAIL lines with totals"
CRITICAL = "spec_to_tasks --envelope writes the plan's critical list"
RP_PLANTS = [
    ("spec-first-planning/assets/spec_lint.py",
     'print("SURVEY: %s: %s" % (rel, ln))', "pass"),
    ("spec-first-planning/assets/spec_to_tasks.py",
     'payload["critical"] = critical\n', 'payload["critical"] = critical[:1]\n'),
]
# check_replay_pins reads only these skills from each tree.
RP_SKILLS = ["spec-first-planning", "factory-conductor"]


def copy_skills(dst):
    for name in RP_SKILLS:
        shutil.copytree(os.path.join(REPO, name), os.path.join(dst, name),
                        ignore=shutil.ignore_patterns("__pycache__"))


class ReplayPinsRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ab = load()
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        cls.base = r.stdout.strip()
        if r.returncode != 0 or not cls.base:
            raise unittest.SkipTest("not a git checkout")
        if not cls.ab._is_ancestor(cls.ab.SINCE_REPLAY_PINS, cls.base):
            raise unittest.SkipTest("SINCE_REPLAY_PINS is not in this clone (shallow?)")

    def _rows(self, old, new):
        self.ab.ROWS.clear()
        del self.ab.PROBE_ERRORS[:]
        self.ab.check_replay_pins(old, new)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        out = {}
        for dim in (SURVEY, CRITICAL):
            rows = [r for r in self.ab.ROWS if r["dimension"] == dim]
            self.assertEqual(len(rows), 1, self.ab.ROWS)
            r = rows[0]
            self.assertEqual(r["skill"], "spec-first-planning")
            self.assertEqual(r["since"], self.ab.SINCE_REPLAY_PINS)
            out[dim] = (r, self.ab.classify_row(r, self.base)[0])
        return out

    def test_formatters(self):
        s, c = self.ab._rp_survey_shown, self.ab._rp_critical_shown
        self.assertEqual(s({"usage": 1, "rc": 2, "survey": []}), "exit 2, usage error")
        self.assertEqual(s({"usage": 0, "rc": 0, "survey": ["x"]}), "exit 0, 1 SURVEY")
        self.assertEqual(c({"has_key": 0, "critical": None}), "absent")
        self.assertEqual(c({"has_key": 1, "critical": ["a", "b"]}), "a,b")

    def test_same_tree_reads_held_star(self):
        rows = self._rows(REPO, REPO)
        self.assertEqual(rows[SURVEY][0]["old"], "exit 0, 1 SURVEY", rows[SURVEY][0])
        self.assertEqual(rows[CRITICAL][0]["old"], "tasks[].cells,verification",
                         rows[CRITICAL][0])
        for dim, (r, mark) in rows.items():
            self.assertEqual(r["old"], r["new"], r)
            self.assertEqual(mark, "HELD*", r)

    def test_planted_regressions_read_worse(self):
        tmp = tempfile.mkdtemp(prefix="ab-rp-rows-")
        try:
            copy_skills(tmp)
            for rel, old, new in RP_PLANTS:
                path = os.path.join(tmp, rel)
                with open(path, encoding="utf-8") as f:
                    src = f.read()
                self.assertEqual(src.count(old), 1,
                                 "%s changed: update RP_PLANTS in this test" % rel)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(src.replace(old, new, 1))
            rows = self._rows(REPO, tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(rows[SURVEY][0]["new"], "exit 0, 0 SURVEY", rows[SURVEY][0])
        self.assertEqual(rows[CRITICAL][0]["new"], "tasks[].cells", rows[CRITICAL][0])
        for dim, (r, mark) in rows.items():
            self.assertEqual(mark, "WORSE", r)


if __name__ == "__main__":
    unittest.main()
