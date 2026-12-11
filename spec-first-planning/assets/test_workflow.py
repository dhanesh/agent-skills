"""Tests for workflow.py, slice 1: init, the feature-unattended template, amend skip,
and the frame of `next` (one line, wrong-branch, no-progress, fail-closed steps).

Spec: docs/factory/2026-12-10-workflow-file-spec.md, R1, R2, R3 (step list), R5.
Stdlib only, offline: each test builds a throwaway git repo."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "workflow.py")

STEPS = ["work-branch", "spec", "lint", "verify-loop", "safety-net", "security-baseline",
         "plan", "verify-skill", "gate-plan", "grant", "push", "conductor", "finish",
         "retarget", "merge"]


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


ENV = dict(os.environ, SPEC_LINT_SKILL_ROOTS="")  # no installed-copy staleness in tests


def run(root, *args):
    p = subprocess.run([sys.executable, TOOL, *args, "--root", root], capture_output=True,
                       text=True, env=ENV)
    return p.returncode, p.stdout, p.stderr


class Repo(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.email", "t@example.invalid")
        git(self.root, "config", "user.name", "t")
        os.makedirs(os.path.join(self.root, "docs"))
        with open(os.path.join(self.root, "docs", "x.md"), "w") as f:
            f.write("# Spec: x\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-qm", "base")

    def wf_path(self, slug="x"):
        return os.path.join(self.root, ".skill-contract", "workflow", slug, "workflow.json")

    def init(self, spec="docs/x.md", mode="unattended"):
        return run(self.root, "init", "--mode", mode, "--template", "feature-unattended",
                   "--spec", spec)

    def next(self, slug="x"):
        code, out, err = run(self.root, "next", "--feature", slug)
        lines = out.splitlines()
        self.assertEqual(len(lines), 1, "next must print exactly one line: %r %r" % (out, err))
        return code, lines[0]


class InitTest(Repo):
    def test_init_writes_file_from_template(self):
        code, out, err = self.init()
        self.assertEqual(code, 0, err)
        with open(self.wf_path()) as f:
            wf = json.load(f)
        self.assertEqual(wf["template"]["name"], "feature-unattended")
        self.assertIsInstance(wf["template"]["version"], int)
        self.assertEqual(wf["spec"], "docs/x.md")
        self.assertEqual(wf["mode"], "unattended")
        self.assertEqual([s["id"] for s in wf["steps"]], STEPS)
        self.assertNotIn("done", json.dumps(wf), "no done flag is stored (R2)")

    def test_init_excludes_state_folder(self):
        code, out, _ = self.init()
        self.assertEqual(code, 0)
        self.assertIn("NOTE: excluded .skill-contract/", out)
        with open(os.path.join(self.root, ".git", "info", "exclude")) as f:
            self.assertIn(".skill-contract/", f.read().split("\n"))
        # a second feature does not add the line again
        with open(os.path.join(self.root, "docs", "y.md"), "w") as f:
            f.write("# y\n")
        code, out, _ = self.init(spec="docs/y.md")
        self.assertEqual(code, 0)
        self.assertNotIn("NOTE: excluded", out)

    def test_init_respects_existing_ignore_rule(self):
        with open(os.path.join(self.root, ".gitignore"), "w") as f:
            f.write(".skill-contract/\n")
        code, out, _ = self.init()
        self.assertEqual(code, 0)
        self.assertNotIn("NOTE: excluded", out)

    def test_second_spec_with_same_slug_is_refused(self):
        self.assertEqual(self.init()[0], 0)
        with open(self.wf_path(), "rb") as f:
            before = f.read()
        os.makedirs(os.path.join(self.root, "other"))
        with open(os.path.join(self.root, "other", "x.md"), "w") as f:
            f.write("# x again\n")
        code, _, err = self.init(spec="other/x.md")
        self.assertEqual(code, 2)
        self.assertIn("slug", err)
        with open(self.wf_path(), "rb") as f:
            self.assertEqual(f.read(), before)

    def test_attended_mode_is_refused_in_stage_1(self):
        code, _, err = self.init(mode="attended")
        self.assertEqual(code, 2)
        self.assertIn("attended mode arrives with the feature-attended template (R29)", err)
        self.assertFalse(os.path.exists(self.wf_path()))

    def test_unknown_template_is_refused(self):
        code, _, err = run(self.root, "init", "--mode", "unattended", "--template", "nope",
                           "--spec", "docs/x.md")
        self.assertEqual(code, 2)


class AmendSkipTest(Repo):
    def test_skip_of_every_gate_step_is_refused(self):
        self.assertEqual(self.init()[0], 0)
        with open(self.wf_path(), "rb") as f:
            before = f.read()
        for step in STEPS:
            code, _, err = run(self.root, "amend", "skip", step, "--reason", "r",
                               "--feature", "x")
            self.assertEqual(code, 2, step)
            self.assertIn("is a gate step", err, step)
            with open(self.wf_path(), "rb") as f:
                self.assertEqual(f.read(), before, step)


class NextFrameTest(Repo):
    def test_default_branch_gives_work_branch(self):
        self.init()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: work-branch spec-first-planning "), line)

    def test_detached_head_gives_work_branch(self):
        self.init()
        git(self.root, "checkout", "-q", "--detach")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: work-branch "), line)

    def test_missing_spec_gives_spec_step(self):
        self.init()
        git(self.root, "switch", "-qc", "feat")
        os.remove(os.path.join(self.root, "docs", "x.md"))
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: spec spec-first-planning "), line)

    def test_unbuilt_step_fails_closed(self):
        self.init()
        git(self.root, "switch", "-qc", "feat")
        code, line = self.next()
        # every later step is a gate; one not built yet must never pass silently
        self.assertTrue(line.startswith("STOP: human lint unmapped") or
                        line.startswith("NEXT: lint "), line)
        self.assertNotEqual(line, "DONE")

    def test_wrong_branch_after_work_branch_is_recorded(self):
        self.init()
        git(self.root, "switch", "-qc", "feat")
        self.next()
        git(self.root, "switch", "-qc", "other")
        code, line = self.next()
        self.assertEqual(line, "STOP: wrong-branch other")
        self.assertEqual(code, 3)

    def test_same_line_three_times_is_no_progress(self):
        self.init()
        lines = [self.next()[1] for _ in range(3)]
        self.assertTrue(lines[0].startswith("NEXT: work-branch"))
        self.assertEqual(lines[0], lines[1])
        self.assertEqual(lines[2], "STOP: human work-branch no-progress")

    def test_spec_step_is_exempt_from_no_progress(self):
        self.init()
        git(self.root, "switch", "-qc", "feat")
        os.remove(os.path.join(self.root, "docs", "x.md"))
        lines = [self.next()[1] for _ in range(4)]
        self.assertTrue(all(l.startswith("NEXT: spec ") for l in lines), lines)

    def test_progress_resets_the_count(self):
        self.init()
        self.next()
        self.next()
        git(self.root, "commit", "-q", "--allow-empty", "-m", "moved")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: work-branch"), line)

    def test_unknown_feature(self):
        code, out, err = run(self.root, "next", "--feature", "nope")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")


READY_SPEC = """# Spec: x

## Problem
Users cannot export rows.

## Users
- analysts

## Goals
- export works

## Non-goals
- PDF

## Constraints
- B1 [invariant]: No row is lost.
- T1 [boundary]: Export finishes within 10 s for 10000 rows.

## Required truths
- RT1 [SPECIFICATION_READY]: Every row reaches the file. (parent: OUTCOME; maps_to: B1; reqs: R1; confidence: 0.8; check: python3 -m unittest)
- RT2 [SPECIFICATION_READY]: The writer streams. (parent: RT1; maps_to: T1; reqs: R1; confidence: 0.6; check: python3 -m unittest)

## Requirements
- R1: The export must include every row. [feature: export-download] [proof: the downloaded CSV lists every seeded row] [parallel-safe] WHERE

## Acceptance criteria
- R1: run the unit tests, expect exit 0. [cmd: {python} -m unittest]

## Open questions

## Verification
Verify skill: `.claude/skills/verify-export`

## Tensions
- TN1 [trade_off]: Streaming vs. atomic write. (between: B1, T1; status: resolved; strategy: Partition)

## Solution options
- OPT-A: Stream rows to a temp file, rename at end. (complexity: Low; reversibility: TWO_WAY; satisfies: RT1, RT2)
- OPT-B: Build in memory, then write. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1)
Recommended: OPT-A — satisfies every RT at the lowest complexity.

## Iterations
- I1: constrained, tensioned, anchored; chose OPT-A.

## Decisions
- D1: May the export add a dependency? -> no (source: sweep)
"""


class LintStepTest(Repo):
    def write_spec(self, text):
        with open(os.path.join(self.root, "docs", "x.md"), "w") as f:
            f.write(text)

    def setUp(self):
        super().setUp()
        self.init()
        git(self.root, "switch", "-qc", "feat")

    def test_failing_lint_gives_lint_step(self):
        self.write_spec("# Spec: x\n\n## Problem\nnone\n")
        code, line = self.next()
        self.assertEqual(code, 0)
        self.assertTrue(line.startswith("NEXT: lint spec-first-planning "), line)
        self.assertIn("--unattended", line)

    def test_missing_where_names_the_requirement(self):
        self.write_spec(READY_SPEC.replace(" WHERE", ""))
        code, line = self.next()
        self.assertEqual(line, "NEXT: lint spec-first-planning add [where: ...] to R1")

    def test_clean_lint_moves_on(self):
        self.write_spec(READY_SPEC.replace("WHERE", "[where: export.py]"))
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-loop ") or
                        line.startswith("STOP: human verify-loop "), line)

    def test_repeated_lint_line_is_no_progress(self):
        self.write_spec(READY_SPEC.replace(" WHERE", ""))
        lines = [self.next()[1] for _ in range(3)]
        self.assertEqual(lines[2], "STOP: human lint no-progress")

    def test_editing_the_spec_is_progress(self):
        self.write_spec(READY_SPEC.replace(" WHERE", ""))
        self.next()
        self.next()
        self.write_spec(READY_SPEC.replace(" WHERE", "") + "\n")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: lint"), line)


if __name__ == "__main__":
    unittest.main()
