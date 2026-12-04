#!/usr/bin/env python3
"""Unit tests for scripts/ab_monitor.py (stdlib only, offline; saved outputs, no ab-validate run)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MONITOR = os.path.join(HERE, "ab_monitor.py")

SUMMARY_111 = ("0 improved · 111 guards held · 40 landed (HELD*, proven before this "
               "baseline) · %d unproven · %d worse")


def ab_output(extra_rows=(), unproven=0, worse=0, subset=None, summary=True):
    """A saved ab-validate output in the format main() prints."""
    lines = ["baseline: abc1234 (merge base)  Merge", "candidate: working tree", "",
             "=== spec-first-planning ===",
             "  survey prints a STALE line once   old=2                    new=1                    HELD*",
             "      ^ note text says HELD and WORSE and UNPROVEN on purpose",
             "  an old regression                 old=0                    new=1                    WORSE",
             "",
             "=== scripts (ab-monitor) ===",
             "  monitor exists                    old=absent               new=present              HELD",
             "      ^ HELD HELD HELD",
             ""]
    for label, dim, mark in extra_rows:
        lines += ["=== %s ===" % label,
                  "  %-32s  old=%-20s new=%-20s %s" % (dim, "a", "b", mark), ""]
    if summary:
        lines.append(SUMMARY_111 % (unproven, worse))
    if subset:
        lines.append("AB_SUBSET: %s (not the full gate)" % subset)
    lines.append("AB_RESULT: %s" % ("FAIL" if worse or unproven else "PASS"))
    return "\n".join(lines) + "\n"


def survey_output(lines=("docs/a-spec.md: FAIL: R1 has no proof",)):
    out = ["SURVEY: %s" % ln for ln in lines]
    out.append("SURVEY_RESULT: 3 spec(s), %d with findings, %d line(s)"
               % (len(lines), len(lines)))
    return "\n".join(out) + "\n"


class Monitor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, HOME=self.tmp, SPEC_LINT_SKILL_ROOTS=self.tmp)
        self.state = os.path.join(self.tmp, "state.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def run_monitor(self, *args):
        proc = subprocess.run([sys.executable, MONITOR] + list(args), env=self.env,
                              capture_output=True, text=True, timeout=60)
        return proc.returncode, proc.stdout, proc.stderr

    def record(self, ab=None, survey=None):
        a = self.write("ab0.txt", ab or ab_output(worse=1))
        s = self.write("sv0.txt", survey or survey_output())
        rc, out, err = self.run_monitor("record", self.state, "--ab-output", a,
                                        "--survey-output", s)
        self.assertEqual(rc, 0, out + err)
        return a, s

    def test_record_saves_bad_rows_counts_and_survey_lines(self):
        self.record()
        with open(self.state, encoding="utf-8") as fh:
            state = json.load(fh)
        self.assertEqual(state["rows"],
                         [["spec-first-planning", "an old regression", "WORSE"]])
        self.assertEqual(state["counts"], {"improved": 0, "held": 111, "landed": 40,
                                           "unproven": 0, "worse": 1})
        self.assertEqual(state["survey"], ["docs/a-spec.md: FAIL: R1 has no proof"])

    def test_the_proof_scenario(self):
        a0, s0 = self.record()
        a1 = self.write("ab1.txt", ab_output(
            extra_rows=[("growth-review", "a new regression", "WORSE")], worse=2))
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a1,
                                      "--survey-output", s0)
        self.assertEqual(rc, 3, out)
        monitor = [ln for ln in out.splitlines() if ln.startswith("MONITOR: ")]
        self.assertEqual(monitor, ["MONITOR: new WORSE growth-review :: a new regression"])
        self.assertIn("MONITOR_RESULT: 1 new (", out)
        self.assertIn("111 guards held", out)
        self.assertIn("MONITOR_NEXT: ", out)
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a0,
                                      "--survey-output", s0)
        self.assertEqual(rc, 0, out)
        self.assertIn("MONITOR_RESULT: 0 new (0 improved · 111 guards held", out)
        self.assertNotIn("MONITOR: ", out)

    def test_counts_come_from_the_summary_line_not_from_words(self):
        self.record()
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output",
                                      os.path.join(self.tmp, "ab0.txt"),
                                      "--survey-output", os.path.join(self.tmp, "sv0.txt"))
        self.assertEqual(rc, 0)
        self.assertIn("· 111 guards held ·", out)
        self.assertNotIn("112", out)

    def test_rows_are_keyed_by_section_label_and_row_name(self):
        self.record()
        a1 = self.write("ab1.txt", ab_output(
            extra_rows=[("growth-review", "an old regression", "WORSE")], worse=2))
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a1,
                                      "--survey-output", os.path.join(self.tmp, "sv0.txt"))
        self.assertEqual(rc, 3)
        self.assertIn("MONITOR: new WORSE growth-review :: an old regression", out)
        self.assertNotIn("spec-first-planning ::", out)

    def test_new_unproven_row_and_new_survey_line(self):
        self.record()
        a1 = self.write("ab1.txt", ab_output(
            extra_rows=[("scripts (ab-validate --only)", "subset runs", "UNPROVEN")],
            unproven=1, worse=1))
        s1 = self.write("sv1.txt", survey_output((
            "docs/a-spec.md: FAIL: R1 has no proof",
            "docs/b-spec.md: STALE: x installed 1.0.0")))
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a1,
                                      "--survey-output", s1)
        self.assertEqual(rc, 3)
        self.assertIn("MONITOR: new UNPROVEN scripts (ab-validate --only) :: subset runs", out)
        self.assertIn("MONITOR: new survey docs/b-spec.md: STALE: x installed 1.0.0", out)
        self.assertIn("MONITOR_RESULT: 2 new (", out)

    def test_held_and_improved_rows_are_never_reported(self):
        self.record()
        a1 = self.write("ab1.txt", ab_output(
            extra_rows=[("x", "fine", "IMPROVED"), ("y", "kept", "HELD*")], worse=1))
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a1,
                                      "--survey-output", os.path.join(self.tmp, "sv0.txt"))
        self.assertEqual(rc, 0, out)

    def test_refusals_exit_2(self):
        self.record()
        sv = os.path.join(self.tmp, "sv0.txt")
        cases = {
            "no summary": ab_output(summary=False),
            "--only run": ab_output(subset="spec-first-planning"),
        }
        for name, text in cases.items():
            path = self.write("bad.txt", text)
            for cmd in ("record", "check"):
                rc, out, err = self.run_monitor(cmd, self.state, "--ab-output", path,
                                                "--survey-output", sv)
                self.assertEqual(rc, 2, "%s %s: %s" % (cmd, name, out + err))
                self.assertIn("MONITOR_ERROR: ", err)
        bad_sv = self.write("badsv.txt", "SURVEY: x: y\n")
        rc, _, err = self.run_monitor("check", self.state, "--ab-output",
                                      os.path.join(self.tmp, "ab0.txt"),
                                      "--survey-output", bad_sv)
        self.assertEqual(rc, 2, err)

    def test_a_row_whose_mark_changed_is_new_with_its_old_mark(self):
        row = ("growth-review", "a flaky claim")
        a0, s0 = self.record(ab=ab_output(extra_rows=[row + ("UNPROVEN",)],
                                          unproven=1, worse=1))
        a1 = self.write("ab1.txt", ab_output(extra_rows=[row + ("WORSE",)], worse=2))
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a1,
                                      "--survey-output", s0)
        self.assertEqual(rc, 3, out)
        monitor = [ln for ln in out.splitlines() if ln.startswith("MONITOR: ")]
        self.assertEqual(monitor, [
            "MONITOR: new WORSE growth-review :: a flaky claim (was UNPROVEN)"])
        self.assertIn("MONITOR_RESULT: 1 new (", out)
        self.assertIn("MONITOR_NEXT: ", out)

    def test_same_row_same_mark_is_not_new(self):
        row = ("growth-review", "a flaky claim", "UNPROVEN")
        a0, s0 = self.record(ab=ab_output(extra_rows=[row], unproven=1, worse=1))
        rc, out, _ = self.run_monitor("check", self.state, "--ab-output", a0,
                                      "--survey-output", s0)
        self.assertEqual(rc, 0, out)
        self.assertIn("MONITOR_RESULT: 0 new (", out)
        self.assertNotIn("MONITOR: ", out)

    def test_a_state_file_from_before_marks_still_reads(self):
        # Rows of two items: the shape of a state written before the mark was kept.
        a0 = self.write("ab0.txt", ab_output(
            extra_rows=[("growth-review", "a flaky claim", "UNPROVEN")],
            unproven=1, worse=1))
        s0 = self.write("sv0.txt", survey_output())
        with open(self.state, "w", encoding="utf-8") as fh:
            json.dump({"rows": [["spec-first-planning", "an old regression"],
                                ["growth-review", "a flaky claim"]],
                       "counts": {}, "summary": "",
                       "survey": ["docs/a-spec.md: FAIL: R1 has no proof"]}, fh)
        rc, out, err = self.run_monitor("check", self.state, "--ab-output", a0,
                                        "--survey-output", s0)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("MONITOR_RESULT: 0 new (", out)
        self.assertNotIn("MONITOR: ", out)
        self.assertNotIn("(was ", out)

    def test_usage_errors_exit_2(self):
        a = self.write("ab.txt", ab_output())
        for args in ([], ["record"], ["watch", self.state], ["check", "--ab-output", a],
                     ["record", self.state, "--ab-output"],
                     ["record", self.state, "--bogus", a]):
            rc, _, err = self.run_monitor(*args)
            self.assertEqual(rc, 2, "%r: %s" % (args, err))
            self.assertIn("usage:", err)
        rc, _, err = self.run_monitor("check", os.path.join(self.tmp, "none.json"),
                                      "--ab-output", a, "--survey-output",
                                      self.write("sv.txt", survey_output()))
        self.assertEqual(rc, 2, err)
        rc, _, err = self.run_monitor("record", self.state, "--ab-output",
                                      os.path.join(self.tmp, "missing.txt"),
                                      "--survey-output", os.path.join(self.tmp, "sv.txt"))
        self.assertEqual(rc, 2, err)


if __name__ == "__main__":
    unittest.main()
