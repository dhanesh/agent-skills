#!/usr/bin/env python3
"""The A/B rows for the bench-and-briefs run (R11 of
docs/factory/2026-12-04-bench-and-briefs-spec.md).

Checks that scripts/ab-validate.py carries SINCE_BENCH_BRIEFS and the four rows of
check_bench_briefs, and that each row's probe gives the head value on this tree:

- factory-conductor: `conductor brief verifier` lists a declared and a derived feature;
- spec-first-planning: spec_lint --unattended prints one planned-code NOTE and passes;
- scripts (ab-monitor): ab_monitor.py check names a row whose mark changed (was UNPROVEN);
- scripts (bench): scripts/bench/test_bench.py passes.

Then it runs the four rows against the tree before the change (`SINCE_BENCH_BRIEFS^1`,
extracted with `git archive` into a temp dir) and expects four IMPROVED marks, and runs
them with this tree in both arms and expects four HELD* marks, so each row uses one
formatter for both arms. No test runs an A/B. The probes build their fixtures in temp
dirs and point HOME and SPEC_LINT_SKILL_ROOTS at temp dirs, so the run reads no installed
skill and writes nothing to the repo. stdlib only, offline.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
AB = os.path.join(HERE, "ab-validate.py")
LABELS = ["factory-conductor", "spec-first-planning", "scripts (ab-monitor)",
          "scripts (bench)"]
PATHS = ["factory-conductor", "spec-first-planning", "scripts"]


def load():
    spec = importlib.util.spec_from_file_location("ab_validate_bench_briefs", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class BenchBriefsRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(AB, encoding="utf-8") as f:
            cls.text = f.read()
        cls.ab = load()
        cls._home = tempfile.mkdtemp(prefix="ab-bb-test-home-")
        cls._env = {k: os.environ.get(k) for k in ("HOME", "SPEC_LINT_SKILL_ROOTS")}
        os.environ["HOME"] = cls._home
        os.environ["SPEC_LINT_SKILL_ROOTS"] = ""

    @classmethod
    def tearDownClass(cls):
        for k, v in cls._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(cls._home, ignore_errors=True)

    def test_constant(self):
        self.assertRegex(self.text, r'(?m)^SINCE_BENCH_BRIEFS = "[0-9a-f]{7,40}"  # ')
        self.assertTrue(re.fullmatch(r"[0-9a-f]{7,40}", self.ab.SINCE_BENCH_BRIEFS))

    def test_four_rows_mapped_and_wired(self):
        body = self.text.split("def check_bench_briefs(old, new):", 1)[1].split("\ndef ")[0]
        self.assertEqual(body.count("row("), 4)
        self.assertEqual(body.count("since=SINCE_BENCH_BRIEFS"), 4)
        for label in LABELS:
            self.assertIn('row("%s", ' % label, body)
        self.assertEqual(set(self.ab.CHECK_LABELS["check_bench_briefs"]), set(LABELS))
        self.assertIn("        check_bench_briefs(old, REPO)\n", self.text)

    def _probe(self, fn, *args):
        m = fn(REPO, *args)
        self.assertNotIn("_error", m, m)
        return m

    def test_brief_lists_the_declared_then_the_derived_feature(self):
        m = self._probe(self.ab.bench_briefs_brief)
        self.assertEqual((m["rc"], m["features"]), (0, ["a", "b"]), m)

    def test_planned_code_note(self):
        fx = self._probe(self.ab.bench_briefs_note_fixture)
        self.assertIn("`ab-monitor`", fx["spec"])
        m = self._probe(self.ab.bench_briefs_note, fx)
        self.assertEqual((m["rc"], m["result"], m["fails"]), (0, "PASS", []), m)
        self.assertEqual(self.ab._bb_cites(m), [self.ab._BB_NOTE_LINE])

    def test_monitor_mark_change(self):
        m = self._probe(self.ab.bench_briefs_monitor)
        self.assertEqual((m["present"], m["record_rc"], m["check_rc"]), (1, 0, 3), m)
        self.assertEqual(m["monitor"],
                         ["MONITOR: new WORSE demo :: a moving row (was UNPROVEN)"])

    def test_bench_self_test(self):
        m = self._probe(self.ab.bench_briefs_bench)
        self.assertEqual((m["present"], m["rc"], m["fails"]), (1, 0, 0), m)
        self.assertEqual(len(m["result"]), 1)
        self.assertTrue(m["result"][0].startswith("BENCH_SELFTEST_RESULT: PASS"), m)
        self.assertEqual(self.ab._bb_bench_shown(m), "exit 0, 1 passes")
        self.assertEqual(self.ab._bb_bench_shown({"present": 0}), "absent, 0 passes")

    def _rows(self, old):
        self.ab.ROWS.clear()
        del self.ab.PROBE_ERRORS[:]
        self.ab.check_bench_briefs(old, REPO)
        self.assertEqual(self.ab.PROBE_ERRORS, [])
        rows = [r for r in self.ab.ROWS if r["since"] == self.ab.SINCE_BENCH_BRIEFS]
        self.assertEqual([r["skill"] for r in rows], LABELS)
        return rows

    def test_rows_improved_against_the_tree_before_the_change(self):
        parent = self.ab.SINCE_BENCH_BRIEFS + "^1"
        r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet",
                            parent + "^{commit}"], capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("%s is not in this clone (shallow?)" % parent)
        tree = tempfile.mkdtemp(prefix="ab-bb-base-")
        try:
            arc = subprocess.run(["git", "-C", REPO, "archive", parent, *PATHS],
                                 capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", tree], input=arc.stdout, check=True)
            rows = self._rows(tree)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        # A base without SINCE_BENCH_BRIEFS in it: every row is a live claim.
        marks = [self.ab.classify_row(r, "")[0] for r in rows]
        self.assertEqual(marks, ["IMPROVED"] * 4, [(r["old"], r["new"]) for r in rows])

    def test_rows_held_when_both_arms_are_this_tree(self):
        head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        if not self.ab._is_ancestor(self.ab.SINCE_BENCH_BRIEFS, head):
            self.skipTest("SINCE_BENCH_BRIEFS is not an ancestor of HEAD")
        rows = self._rows(REPO)
        # Once the change lands, both arms measure the same: one formatter, HELD*.
        marks = [self.ab.classify_row(r, head)[0] for r in rows]
        self.assertEqual(marks, ["HELD*"] * 4, [(r["old"], r["new"]) for r in rows])


if __name__ == "__main__":
    unittest.main()
