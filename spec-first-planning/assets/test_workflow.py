"""Tests for workflow.py, slice 1: init, the feature-unattended template, amend skip,
and the frame of `next` (one line, wrong-branch, no-progress, fail-closed steps).

Spec: docs/factory/2026-12-10-workflow-file-spec.md, R1, R2, R3 (step list), R5.
Stdlib only, offline: each test builds a throwaway git repo."""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
TOOL = os.path.join(HERE, "workflow.py")

STEPS = ["work-branch", "spec", "lint", "verify-loop", "safety-net", "security-baseline",
         "plan", "verify-skill", "gate-plan", "grant", "push", "conductor", "finish",
         "retarget", "merge"]


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


GH_SHIM_DIR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "scripts", "bench", "shims")
# the bench gh shim comes first on PATH in every test, so no test can reach the real gh
# (with no BENCH_PR_LOG it refuses every PR command)
ENV = dict(os.environ, SPEC_LINT_SKILL_ROOTS="", WORKFLOW_WAIT_S="60",
           PATH=GH_SHIM_DIR + os.pathsep + os.environ.get("PATH", ""),
           SKILL_CONTRACT_PATH=os.environ.get("SKILL_CONTRACT_PATH")
           or os.path.dirname(os.path.dirname(HERE)))  # no installed-copy staleness in tests


def run(root, *args, env=None):
    # the PR log conductor_env uses, so gh pr view in workflow.py sees the run's PRs
    env = env or dict(ENV, BENCH_PR_LOG=os.path.join(root, ".git", "prs.jsonl"))
    p = subprocess.run([sys.executable, TOOL, args[0], "--root", root, *args[1:]],
                       capture_output=True, text=True, env=env)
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

    def shallow(self, branch):
        git(self.root, "branch", "-q", "topic")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "two")
        clone = tempfile.mkdtemp()
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", branch,
                        "file://" + self.root, clone], check=True)
        return clone

    def test_depth_one_clone_of_the_default_branch_works(self):
        clone = self.shallow("main")
        git(clone, "switch", "-qc", "feat")
        run(clone, "init", "--mode", "unattended", "--template", "feature-unattended",
            "--spec", "docs/x.md")
        code, out, _ = run(clone, "next", "--feature", "x")
        self.assertNotIn("shallow-clone", out)

    def test_full_clone_with_no_default_branch_is_not_shallow(self):
        git(self.root, "branch", "-q", "-m", "main", "dev")
        git(self.root, "switch", "-qc", "feat")
        self.init()
        code, line = self.next()
        self.assertNotIn("shallow-clone", line)

    def test_shallow_clone_stops_with_the_fix(self):
        clone = self.shallow("topic")
        git(clone, "switch", "-qc", "feat")
        code, _, _ = run(clone, "init", "--mode", "unattended", "--template",
                         "feature-unattended", "--spec", "docs/x.md")
        self.assertEqual(code, 0)
        code, out, _ = run(clone, "next", "--feature", "x")
        self.assertTrue(out.startswith("STOP: human work-branch shallow-clone"), out)
        self.assertIn("git fetch --unshallow origin", out)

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
        self.assertTrue(lines[2].startswith("STOP: human work-branch no-progress (remedy: "),
                        lines[2])
        # The remedy runs verbatim once a name replaces <name>, and clears the count.
        m = re.search(r"runs (workflow\.py clear-progress .*?) --by <name>", lines[2])
        self.assertIsNotNone(m, lines[2])
        argv = shlex.split(m.group(1))[1:]
        p = subprocess.run([sys.executable, TOOL, *argv, "--by", "Dana"], capture_output=True,
                           text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(self.next()[1].startswith("NEXT: work-branch"))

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
        # export.py does not exist and the repo has no Python unit: no rail is needed
        for earlier in ("NEXT: work-branch", "NEXT: spec ", "NEXT: lint", "STOP: human lint",
                        "NEXT: verify-loop", "STOP: human verify-loop"):
            self.assertFalse(line.startswith(earlier), line)

    def test_a_human_record_refuses_an_agent_id_in_any_case_or_spacing(self):
        for by in (" agent:x", "Agent:x", "AGENT:x"):
            with self.subTest(by=by):
                code, out, err = run(self.root, "clear-progress", "--feature", "x", "--by", by)
                self.assertEqual(code, 2, out + err)

    def test_a_sixth_iteration_stops_and_deleting_it_does_not_clear_the_stop(self):
        six = "".join("- I%d: pass %d.\n" % (n, n) for n in range(1, 7))
        spec = READY_SPEC.replace("WHERE", "[where: export.py]")
        self.write_spec(spec.replace("- I1: constrained, tensioned, anchored; chose OPT-A.\n",
                                     six))
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human lint iteration-cap"), line)
        self.assertIn("clear-progress", line)
        self.write_spec(spec)                       # the agent deletes the extra passes
        self.assertTrue(self.next()[1].startswith("STOP: human lint iteration-cap"))
        code, out, err = run(self.root, "clear-progress", "--feature", "x", "--by", "agent:x")
        self.assertEqual(code, 2, out + err)
        code, out, err = run(self.root, "clear-progress", "--feature", "x", "--by", "Dana")
        self.assertEqual(code, 0, out + err)
        self.assertFalse(self.next()[1].startswith("STOP: human lint"))

    def test_repeated_lint_line_is_no_progress(self):
        self.write_spec(READY_SPEC.replace(" WHERE", ""))
        lines = [self.next()[1] for _ in range(3)]
        self.assertTrue(lines[2].startswith("STOP: human lint no-progress"), lines[2])

    def test_editing_the_spec_is_progress(self):
        self.write_spec(READY_SPEC.replace(" WHERE", ""))
        self.next()
        self.next()
        self.write_spec(READY_SPEC.replace(" WHERE", "") + "\n")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: lint"), line)


TALLY = "def f(x):\n    return x + 1\n"
UT_TEST = "import unittest\nimport tally\n\n\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(tally.f(1), 2)\n"


class RailBase(Repo):
    def setUp(self):
        super().setUp()
        self.init()
        git(self.root, "update-ref", "refs/remotes/origin/main", "main")  # origin has main
        git(self.root, "switch", "-qc", "feat")
        self.write("docs/x.md", READY_SPEC.replace("WHERE", "[where: tally.py]"))
        self.write("tally.py", TALLY)
        self.commit()

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "c")

    def set_rail(self, *argv, by="alice", stack="python"):
        return run(self.root, "set-rail", "--feature", "x", "--stack", stack, "--by", by,
                   "--", *argv)

    def wf(self):
        with open(self.wf_path()) as f:
            return json.load(f)



class VerifyLoopRailTest(RailBase):
    """R3 verify-loop, the part before any rail runs: which stacks need a rail, which rail
    is accepted, and the human set-rail record."""

    def test_no_rail_first_gives_installer_then_stops(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-loop verifier-installer "), line)
        self.assertIn("test rail only", line)
        code, line = self.next()
        self.assertEqual(line, "STOP: human verify-loop no-rail python")
        self.assertEqual(code, 3)

    def mixed(self, js):
        self.write("docs/x.md", READY_SPEC.replace(
            "WHERE", "[where: tally.py, lib/a.js, docs/n.md, proofs/n.lean]"))
        self.write("lib/a.js", js)
        self.write("docs/n.md", "notes\n")
        self.write("proofs/n.lean", "theorem t : True := trivial\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()
        self.assertEqual(self.set_rail("python3", "-m", "unittest", "discover")[0], 0)

    def test_a_js_unit_in_a_python_tree_needs_a_node_rail(self):
        self.mixed("function f(x) { return x + 1; }\nmodule.exports = { f };\n")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-loop verifier-installer "), line)
        self.assertIn("--stack node", line)
        code, line = self.next()
        self.assertEqual((code, line), (3, "STOP: human verify-loop no-rail node"))

    def test_a_js_file_with_no_unit_needs_no_node_rail(self):
        self.mixed("const LIMIT = 3;\nmodule.exports = LIMIT;\n")
        code, line = self.next()
        self.assertNotIn("no-rail", line)
        self.assertFalse(line.startswith("NEXT: verify-loop verifier-installer"), line)

    def test_installer_hint_is_printed_once_even_after_a_commit(self):
        self.next()
        self.write("README.md", "x\n")
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human verify-loop no-rail python")

    def test_markdown_only_where_needs_no_rail(self):
        self.write("docs/x.md", READY_SPEC.replace("WHERE", "[where: docs/notes.md]"))
        self.commit()
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: verify-loop") or
                         line.startswith("STOP: human verify-loop"), line)

    def test_make_rail_is_compound(self):
        self.write("Makefile", "test:\n\tpython3 -m unittest\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human verify-loop compound-rail"), line)

    def test_compound_rail_remedy_runs_verbatim(self):
        # The agent copies the remedy line; only <name> and the human's argv are its own.
        self.write("Makefile", "test:\n\tpython3 -m unittest\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()
        code, line = self.next()
        m = re.search(r"remedy: workflow\.py (.*?) -- ", line)
        self.assertIsNotNone(m, line)
        argv = shlex.split(m.group(1).replace("<name>", "Dana"))
        p = subprocess.run([sys.executable, TOOL, *argv, "--", "python3", "-m", "unittest",
                            "discover"], capture_output=True, text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, line = self.next()
        self.assertNotIn("compound-rail", line)

    def test_pytest_rail_is_unsupported(self):
        self.assertEqual(self.set_rail("python3", "-m", "pytest")[0], 2)
        self.write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human verify-loop unsupported-runner pytest"),
                        line)

    def test_set_rail_refuses_an_agent(self):
        code, _, err = self.set_rail("python3", "-m", "unittest", by="agent:bot")
        self.assertEqual(code, 2)
        self.assertIn("named human", err)
        self.assertNotIn("set-rail", json.dumps(self.wf()["human_records"]))

    def test_set_rail_refuses_a_narrowing_flag(self):
        for argv in (["python3", "-m", "unittest", "discover", "-k", "x"],
                     ["python3", "-m", "unittest", "-f"],
                     ["node", "--test", "--test-name-pattern=x"],
                     ["python3", "-m", "unittest", "discover", "-s", "-k"]):
            code, _, err = self.set_rail(*argv, stack="node" if argv[0] == "node" else "python")
            self.assertEqual(code, 2, argv)
            self.assertIn("rail-flag", err, argv)

    def test_set_rail_refuses_other_interpreters_and_names_the_forms(self):
        for argv in (["python3.15", "-m", "unittest"], ["/usr/bin/python3", "-m", "unittest"],
                     ["make", "test"], ["sh", "-c", "python3 -m unittest || true"]):
            code, _, err = self.set_rail(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("python3 -m unittest", err, argv)

    def test_set_rail_record_is_used(self):
        self.write("Makefile", "test:\n\tpython3 -m unittest\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()
        code, out, err = self.set_rail("python3", "-m", "unittest", "discover")
        self.assertEqual(code, 0, err)
        rec = self.wf()["human_records"][-1]
        self.assertEqual((rec["kind"], rec["by"], rec["stack"], rec["argv"]),
                         ("set-rail", "alice", "python",
                          ["python3", "-m", "unittest", "discover"]))
        code, line = self.next()
        self.assertFalse(line.startswith("STOP: human verify-loop compound-rail"), line)
        self.assertFalse(line.startswith("NEXT: verify-loop verifier-installer"), line)

    def test_a_flagged_record_is_still_checked(self):
        # a record from an older tool version, or edited by hand, gets the same grammar check
        wf = self.wf()
        wf["human_records"].append({"kind": "set-rail", "by": "alice", "stack": "python",
                                    "argv": ["python3", "-m", "unittest", "discover", "-k", "x"],
                                    "at": "2026-12-12T00:00:00+00:00"})
        with open(self.wf_path(), "w") as f:
            json.dump(wf, f)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human verify-loop rail-flag -k"), line)

    def test_detected_unittest_rail_passes_the_grammar(self):
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()
        code, line = self.next()
        self.assertFalse(line.startswith("STOP: human verify-loop compound-rail"), line)
        self.assertFalse(line.startswith("NEXT: verify-loop verifier-installer"), line)
        self.assertFalse(line.startswith("STOP: human verify-loop no-rail"), line)


class VerifyLoopRunTest(RailBase):
    """R3 verify-loop with an accepted rail: the detached clean-clone run (R9)."""

    def setUp(self):
        super().setUp()
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.write("test_tally.py", UT_TEST)
        self.commit()

    def test_green_rail_passes_the_step(self):
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: verify-loop") or
                         line.startswith("STOP: human verify-loop") or
                         line.startswith("WAIT:"), line)

    def test_a_ci_file_on_the_branch_fails_the_step(self):
        self.write(".github/workflows/ci.yml", "on: push\n")
        self.commit()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-loop verifier-installer "), line)
        self.assertIn(".github/workflows/ci.yml", line)
        self.assertIn("separate human-merged PR", line)
        git(self.root, "rm", "-q", ".github/workflows/ci.yml")
        self.commit()
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: verify-loop"), line)

    def test_a_ci_file_on_the_default_branch_does_not_count(self):
        git(self.root, "switch", "-q", "main")
        self.write(".github/workflows/ci.yml", "on: push\n")
        self.commit()
        git(self.root, "update-ref", "refs/remotes/origin/main", "main")
        git(self.root, "switch", "-q", "feat")
        git(self.root, "merge", "-q", "--no-edit", "main")
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: verify-loop"), line)

    def test_a_mode_only_change_to_a_ci_file_from_main_counts(self):
        git(self.root, "switch", "-q", "main")
        self.write(".github/workflows/ci.sh", "echo ci\n")
        self.commit()
        git(self.root, "update-ref", "refs/remotes/origin/main", "main")
        git(self.root, "switch", "-q", "feat")
        git(self.root, "merge", "-q", "--no-edit", "main")
        self.assertFalse(self.next()[1].startswith("NEXT: verify-loop"))
        os.chmod(os.path.join(self.root, ".github", "workflows", "ci.sh"), 0o755)
        self.commit()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-loop verifier-installer "), line)
        self.assertIn(".github/workflows/ci.sh", line)

    def test_a_stale_local_main_behind_an_origin_ci_commit_does_not_count(self):
        """Spec line 122: changed_since_default walks only commits no origin default ref
        reaches, so a stale local main adds nothing origin already has."""
        git(self.root, "switch", "-q", "-c", "upstream", "main")
        self.write(".github/workflows/ci.yml", "on: push\n")
        self.commit()
        git(self.root, "update-ref", "refs/remotes/origin/main", "upstream")
        git(self.root, "switch", "-q", "feat")
        git(self.root, "branch", "-q", "-D", "upstream")      # local main stays behind
        git(self.root, "merge", "-q", "--no-edit", "origin/main")
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: verify-loop"), line)

    def test_nested_node_modules_stops(self):
        self.write("docs/x.md", READY_SPEC.replace("WHERE", "[where: tally.py, packages/api/a.js]"))
        os.makedirs(os.path.join(self.root, "packages", "api", "node_modules"))
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human verify-loop nested-dependencies")

    def test_red_rail_stops(self):
        self.write("tally.py", "def f(x):\n    return x\n")
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human verify-loop red")
        self.assertEqual(code, 3)

    def test_a_new_commit_is_a_new_run(self):
        self.write("tally.py", "def f(x):\n    return x\n")
        self.commit()
        self.assertEqual(self.next()[1], "STOP: human verify-loop red")
        self.write("tally.py", TALLY)
        self.commit()
        code, line = self.next()
        self.assertNotEqual(line, "STOP: human verify-loop red")

    def test_uncommitted_fix_does_not_count(self):
        self.write("tally.py", "def f(x):\n    return x\n")
        self.commit()
        self.write("tally.py", TALLY)          # fixed only in the working tree
        code, line = self.next()
        self.assertEqual(line, "STOP: human verify-loop red")

    def test_long_run_prints_wait_and_a_later_call_reads_it(self):
        env = dict(ENV, WORKFLOW_WAIT_S="0")
        code, out, _ = run(self.root, "next", "--feature", "x", env=env)
        self.assertEqual(code, 0)
        self.assertRegex(out.strip(), r"^WAIT: verify-loop python3 -m unittest discover pid=\d+$")
        code, line = self.next()
        self.assertFalse(line.startswith("WAIT:"), line)
        self.assertFalse(line.startswith("STOP: human verify-loop red"), line)

    def test_wait_is_not_no_progress(self):
        env = dict(ENV, WORKFLOW_WAIT_S="0")
        outs = [run(self.root, "next", "--feature", "x", env=env)[1] for _ in range(3)]
        self.assertTrue(all(o.startswith("WAIT:") or "no-progress" not in o for o in outs), outs)

    def test_masked_exit_stops(self):
        self.write("test_tally.py", UT_TEST + "import atexit, os\natexit.register(lambda: os._exit(0))\n")
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human verify-loop masked-exit")


TALLY_FG = "def f(x):\n    return x + 1\n\n\ndef g(x):\n    return x * 2\n"
NET_G = ("import unittest\nimport tally\n\n\nclass G(unittest.TestCase):\n"
         "    def test_g(self):\n        self.assertEqual(tally.g(2), 4)\n")


class SafetyNetTest(RailBase):
    """R3 safety-net: the spec's units must be netted by committed tests that the rail runs."""

    def setUp(self):
        super().setUp()
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.write("tally.py", TALLY_FG)
        self.write("test_tally.py", UT_TEST)
        self.commit()

    def past_verify_loop(self, line):
        for earlier in ("NEXT: verify-loop", "STOP: human verify-loop", "WAIT:"):
            self.assertFalse(line.startswith(earlier), line)

    def test_uncovered_unit_gives_the_net_step(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: safety-net test-safety-net "), line)
        self.assertIn("tally.py::g", line)
        self.assertIn("commit the net's tests on the work branch", line)

    def test_a_committed_net_the_rail_runs_passes(self):
        self.next()
        self.write("test_g.py", NET_G)
        self.commit()
        code, line = self.next()
        self.past_verify_loop(line)
        self.assertFalse(line.startswith("NEXT: safety-net") or
                         line.startswith("STOP: human safety-net"), line)

    def test_a_net_the_rail_never_runs_is_not_collected(self):
        self.next()
        self.write("tests/test_g.py", NET_G)      # no __init__.py: discover never runs it
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human safety-net not-collected tests/test_g.py")

    def test_unit_still_ranked_after_a_test_commit_stops(self):
        self.next()
        self.write("test_more.py", UT_TEST.replace("class T", "class More"))
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human safety-net tally.py::g")

    def test_untestable_unit_stops(self):
        self.write("tally.py", TALLY_FG + "\n\nimport socket\n\n\ndef h(a):\n"
                   "    s = socket.socket()\n    s.connect((a, 80))\n    return s\n")
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human safety-net not-netted tally.py::h")

    def test_untestable_unit_with_a_test_passes(self):
        self.write("tally.py", TALLY + "\n\nimport socket\n\n\ndef h(a):\n"
                   "    s = socket.socket()\n    s.connect((a, 80))\n    return s\n")
        self.write("test_h.py", "import unittest\nfrom unittest import mock\nimport tally\n\n\n"
                   "class H(unittest.TestCase):\n    def test_h(self):\n"
                   "        with mock.patch('socket.socket'):\n            tally.h('x')\n")
        self.commit()
        code, line = self.next()
        self.past_verify_loop(line)
        self.assertFalse(line.startswith("NEXT: safety-net") or
                         line.startswith("STOP: human safety-net"), line)

    def test_every_unit_is_listed_not_only_the_top_ten(self):
        body = "".join("def u%02d(x):\n    return x + %d\n\n\n" % (i, i) for i in range(12))
        self.write("tally.py", TALLY + "\n\n" + body)
        self.commit()
        code, line = self.next()
        for i in range(12):
            self.assertIn("tally.py::u%02d" % i, line)

    def test_units_outside_the_where_paths_are_not_netted_here(self):
        self.write("tally.py", TALLY)
        self.write("other.py", "def h(x):\n    return x\n")
        self.commit()
        code, line = self.next()
        self.past_verify_loop(line)
        self.assertFalse(line.startswith("NEXT: safety-net") or
                         line.startswith("STOP: human safety-net"), line)

    def test_source_rank_risk_skips_is_unclaimed(self):
        self.write("tally.py", TALLY)
        self.write("build/gen.py", "def gen():\n    return 1\n")
        self.write("docs/x.md", READY_SPEC.replace("WHERE", "[where: tally.py, build/gen.py]"))
        self.commit()
        code, line = self.next()
        self.assertEqual(line, "STOP: human safety-net unclaimed build/gen.py")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_rank_and_report_stack_stops(self):
        self.write("tally.py", TALLY)
        self.write("lib.js", "function add(a, b) { return a + b; }\nmodule.exports = {add};\n")
        self.write("lib.test.js", "const {test} = require('node:test');\nconst assert = require('node:assert');\n"
                   "const {add} = require('./lib.js');\ntest('add', () => assert.equal(add(1, 2), 3));\n")
        self.write("jest.config.js", "module.exports = {};\n")
        self.write("docs/x.md", READY_SPEC.replace("WHERE", "[where: tally.py, lib.js]"))
        self.commit()
        self.assertEqual(self.set_rail("node", "--test", stack="node")[0], 0)
        code, line = self.next()
        self.assertEqual(line, "STOP: human safety-net rank-and-report jest")


class SecurityBaselineTest(RailBase):
    """R3 security-baseline: the audit of a clean clone of HEAD, exactly as the committed
    .security/posture-baseline.json keys say, with no high finding."""

    def setUp(self):
        super().setUp()
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.write("test_tally.py", UT_TEST)
        self.write("SECURITY.md", "Report issues privately.\n")
        self.commit()

    def at_baseline(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: security-baseline security-posture-audit "), line)
        return line

    def follow(self, line):
        cmd = line.split("`")[1]
        p = subprocess.run(cmd, shell=True, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        git(self.root, "add", ".security/posture-baseline.json")
        git(self.root, "commit", "-qm", "baseline")    # the baseline only, as the hint says

    def test_no_baseline_gives_the_step_with_a_clean_clone(self):
        line = self.at_baseline()
        self.assertIn("--write-baseline .security/posture-baseline.json", line)
        clone = shlex.split(line.split("`")[1])[2]
        self.assertTrue(clone.startswith(os.path.join(os.path.realpath(self.root), ".skill-contract", "clones")) or
                        clone.startswith(os.path.join(self.root, ".skill-contract", "clones")), clone)
        self.assertTrue(os.path.isdir(clone), clone)

    def test_following_the_hint_verbatim_passes(self):
        self.write(".gitignore", ".env\n")
        self.commit()
        self.write(".env", "A=1\n")                    # git-ignored: not in the clone
        self.follow(self.at_baseline())
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: security-baseline") or
                         line.startswith("STOP: human security-baseline"), line)
        self.assertEqual(os.listdir(os.path.join(self.root, ".skill-contract", "clones")), [],
                         "a passing check leaves no clone behind")

    def test_a_key_the_baseline_lacks_repeats_the_step(self):
        self.follow(self.at_baseline())
        self.write("requirements.txt", "pyyaml\n")      # a new medium finding
        self.commit()
        self.at_baseline()

    def test_a_key_the_tree_lacks_repeats_the_step(self):
        self.write("requirements.txt", "pyyaml\n")
        self.commit()
        self.follow(self.at_baseline())
        git(self.root, "rm", "-q", "requirements.txt")
        self.commit()
        self.at_baseline()

    def test_a_high_finding_stops(self):
        self.write(".env", "A=1\n")
        self.commit()
        self.follow(self.at_baseline())
        code, line = self.next()
        self.assertEqual(line, "STOP: human security-baseline high credential-file .env")

    def test_an_uncommitted_deletion_does_not_hide_a_finding(self):
        self.write(".env", "A=1\n")
        self.commit()
        os.remove(os.path.join(self.root, ".env"))
        self.follow(self.at_baseline())
        code, line = self.next()
        self.assertEqual(line, "STOP: human security-baseline high credential-file .env")

    def test_a_malformed_baseline_gives_the_step(self):
        self.write(".security/posture-baseline.json", json.dumps({"version": 1, "keys": [1, "a"]}))
        self.commit()
        self.at_baseline()

    def test_no_change_three_times_is_no_progress(self):
        self.at_baseline()
        self.at_baseline()
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human security-baseline no-progress"), line)


AUDIT_CMD = ("{python} {skill_dir:security-posture-audit}/assets/audit_posture.py . "
             "--baseline .security/posture-baseline.json --fail-on high")
RAIL_CMD = "{python} -m unittest discover"
AUDIT_TOOL = os.path.join(SKILLS, "security-posture-audit", "assets", "audit_posture.py")


class PlanBase(RailBase):
    """A repo past security-baseline: a green rail, a netted unit, a committed baseline."""

    def setUp(self):
        super().setUp()
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.write("test_tally.py", UT_TEST)
        self.write("SECURITY.md", "Report issues privately.\n")
        self.commit()
        self.baseline()

    def baseline(self):
        subprocess.run([sys.executable, AUDIT_TOOL, self.root, "--fail-on", "never",
                        "--write-baseline", os.path.join(self.root, ".security",
                                                         "posture-baseline.json")],
                       check=True, capture_output=True)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "baseline")

    def spec(self, *cmds, where="[where: tally.py]", title="x"):
        crit = "".join("- R1: check %d passes, expect exit 0. [cmd: %s]\n" % (i + 1, c)
                       for i, c in enumerate(cmds))
        text = READY_SPEC.replace("WHERE", where).replace("# Spec: x", "# Spec: " + title)
        text = text.replace("- R1: run the unit tests, expect exit 0. [cmd: {python} -m unittest]\n",
                            crit)
        self.write("docs/x.md", text)
        self.commit()

    def derive(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "spec_to_tasks.py"), "docs/x.md",
                            "--envelope", "."], cwd=self.root, capture_output=True, text=True,
                           env=ENV)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout.strip().splitlines()[-1].split("ENVELOPE: ")[1]

    def past_plan(self, line):
        for earlier in ("NEXT: plan", "STOP: human plan", "NEXT: security-baseline",
                        "STOP: human security-baseline", "NEXT: safety-net",
                        "STOP: human safety-net", "NEXT: verify-loop", "WAIT:"):
            self.assertFalse(line.startswith(earlier), line)


class PlanStepTest(PlanBase):
    def test_no_plan_gives_the_plan_step_with_both_commands(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: plan spec-first-planning "), line)
        self.assertIn("spec_to_tasks.py docs/x.md --envelope .", line)
        self.assertIn("[cmd: %s]" % RAIL_CMD, line)
        self.assertIn("[cmd: %s]" % AUDIT_CMD, line)
        self.assertIn("one [cmd:] each", line)
        self.assertIn("[changes-tests: <path>]", line)

    def test_a_plan_with_the_rail_and_the_audit_passes(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        code, line = self.next()
        self.past_plan(line)

    def test_a_plan_of_an_older_spec_text_is_stale(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        with open(os.path.join(self.root, "docs/x.md"), "a") as f:
            f.write("\n")
        self.commit()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: plan spec-first-planning "), line)

    def test_a_narrowed_test_command_is_rail_mismatch(self):
        self.spec("{python} -m unittest test_tally", AUDIT_CMD)
        self.derive()
        code, line = self.next()
        self.assertTrue(line.startswith('NEXT: plan spec-first-planning rail-mismatch T1 '
                                        '"check 1 passes, expect exit 0.": '), line)
        self.assertIn("[cmd: %s]" % RAIL_CMD, line)
        self.assertIn("re-run spec_to_tasks.py", line)

    def test_a_missing_audit_command_gives_the_plan_step(self):
        self.spec(RAIL_CMD)
        self.derive()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: plan spec-first-planning "), line)
        self.assertIn("[cmd: %s]" % AUDIT_CMD, line)

    def test_a_missing_rail_command_gives_the_plan_step(self):
        self.spec(AUDIT_CMD)
        self.derive()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: plan spec-first-planning "), line)
        self.assertNotIn("rail-mismatch", line)

    def test_a_shell_command_stops(self):
        for cmd in ("sh -c true", "env FOO=1 bash -c true"):
            self.spec(RAIL_CMD, AUDIT_CMD, cmd)
            self.derive()
            code, line = self.next()
            self.assertEqual(line, "STOP: human plan shell-command T1", cmd)

    def test_a_launcher_without_a_shell_is_not_a_shell_command(self):
        self.spec(RAIL_CMD, AUDIT_CMD, "env FOO=1 git status")
        self.derive()
        code, line = self.next()
        self.past_plan(line)

    def test_a_compound_command_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD, "make check")
        self.derive()
        code, line = self.next()
        self.assertEqual(line, "STOP: human plan compound-command T1")

    def test_a_where_of_the_whole_tree_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD, where="[where: tally.py, *.py]")
        self.derive()
        code, line = self.next()
        self.assertEqual(line, "STOP: human plan where-root T1")

    def test_a_task_with_no_where_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        path = self.derive()
        with open(path) as f:
            env = json.load(f)
        del env["predicate"]["payload"]["tasks"][0]["where"]
        os.remove(path)
        sys.path.insert(0, HERE)
        import contract_check
        contract_check.write_envelope(self.root, env)
        code, line = self.next()
        self.assertEqual(line, "STOP: human plan no-where T1")

    def stale_audit_root(self):
        """A skills root whose security-posture-audit predates --baseline: it exits 2 on
        that flag and runs the real audit otherwise (so the baseline step still passes)."""
        d = tempfile.mkdtemp()
        skill = os.path.join(d, "security-posture-audit")
        os.makedirs(os.path.join(skill, "assets"))
        with open(os.path.join(skill, "SKILL.md"), "w") as f:
            f.write("---\nname: security-posture-audit\ndescription: stale copy\n---\n")
        with open(os.path.join(skill, "assets", "audit_posture.py"), "w") as f:
            f.write("import os, sys\n"
                    "if '--baseline' in sys.argv:\n"
                    "    sys.stderr.write('audit_posture.py: error: unrecognized arguments: "
                    "--baseline\\n')\n"
                    "    sys.exit(2)\n"
                    "os.execv(sys.executable, [sys.executable, %r] + sys.argv[1:])\n"
                    % AUDIT_TOOL)
        return d

    def test_a_plan_whose_audit_command_cannot_run_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        env = dict(ENV, SKILL_CONTRACT_PATH=self.stale_audit_root() + os.pathsep
                   + (ENV.get("SKILL_CONTRACT_PATH") or ""),
                   BENCH_PR_LOG=os.path.join(self.root, ".git", "prs.jsonl"))
        code, out, err = run(self.root, "next", "--feature", "x", env=env)
        self.assertTrue(out.startswith("STOP: human plan audit-command exit=2 "), out + err)
        self.assertIn("--baseline", out)
        self.assertEqual(code, 3)

    def test_a_plan_whose_audit_command_runs_passes_the_plan_step(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        code, line = self.next()
        self.assertNotIn("audit-command", line)
        self.past_plan(line)

    def test_an_existing_run_branch_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        git(self.root, "branch", "factory/x")
        code, line = self.next()
        self.assertEqual(line, "STOP: human plan run-branch-exists")

    def test_a_run_branch_on_origin_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        origin = tempfile.mkdtemp()
        git(origin, "init", "-q", "--bare")
        git(self.root, "remote", "add", "origin", origin)
        git(self.root, "push", "-q", "origin", "HEAD:refs/heads/factory/x")
        git(self.root, "update-ref", "-d", "refs/remotes/origin/factory/x")  # only on origin
        code, line = self.next()
        self.assertEqual(line, "STOP: human plan run-branch-exists")

    def test_an_earlier_runs_slug_asks_for_a_new_title(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.derive()
        git(self.root, "branch", "factory/x")
        run_dir = os.path.join(self.root, ".skill-contract", "runs", "r1")
        os.makedirs(run_dir)
        with open(os.path.join(run_dir, "state.json"), "w") as f:
            json.dump({"run_branch": "factory/x"}, f)
        code, line = self.next()
        self.assertEqual(line, "NEXT: plan spec-first-planning retitle the spec")

    def test_a_null_payload_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        path = self.derive()
        with open(path) as f:
            env = json.load(f)
        env["predicate"]["payload"] = None
        with open(path, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human plan "), line)

    def test_the_newest_envelope_of_the_spec_text_counts(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        path = self.derive()
        with open(path) as f:
            env = json.load(f)
        env["predicate"]["payload"]["tasks"][0]["verify"][0]["command"] = [
            "{python}", "-m", "unittest", "test_tally"]
        env["predicate"]["generatedAtTime"] = "2099-01-01T00:00:00Z"
        newer = os.path.join(os.path.dirname(path), "task-plan-v1-20990101T000000Z-aaaaaa.json")
        with open(newer, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertIn("rail-mismatch", line)

    def test_an_invalid_envelope_stops(self):
        self.spec(RAIL_CMD, AUDIT_CMD)
        path = self.derive()
        with open(path) as f:
            env = json.load(f)
        env["predicate"]["payload"]["tasks"] = "none"
        with open(path, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human plan check-envelope "), line)


class CrashGuardTest(SafetyNetTest.__mro__[1]):
    """R2: a check that raises still prints one STOP line, never a traceback alone."""

    def test_a_corrupt_observation_prints_one_stop_line(self):
        self.write("pyproject.toml", "[project]\nname = 'x'\n")
        self.write("tally.py", TALLY_FG)
        self.write("test_tally.py", UT_TEST)
        self.commit()
        self.next()
        with open(self.wf_path()) as f:
            wf = json.load(f)
        wf["observations"]["net_last"] = "corrupt"
        with open(self.wf_path(), "w") as f:
            json.dump(wf, f)
        self.write("x.txt", "x")
        self.commit()
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human safety-net unmapped TypeError"), line)


NOTES = os.path.join(SKILLS, "verification-skill-forge", "eval", "fixtures", "notes-app")


class VerifySkillBase(PlanBase):
    """A repo past plan, with the notes-app product and helpers to add its verify skill."""

    def setUp(self):
        super().setUp()
        shutil.copy(os.path.join(NOTES, "app.py"), os.path.join(self.root, "app.py"))
        self.commit()
        self.baseline()

    def add_skill(self, commit=True):
        shutil.copytree(os.path.join(NOTES, ".claude"), os.path.join(self.root, ".claude"))
        if commit:
            git(self.root, "add", "-f", ".claude")
            self.commit()
            self.baseline()

    def spec(self, *cmds, feature="notes-create", **kw):
        super().spec(*cmds, **kw)
        path = os.path.join(self.root, "docs/x.md")
        with open(path) as f:
            text = f.read()
        text = text.replace("verify-export", "verify-notes").replace("export-download", feature)
        with open(path, "w") as f:
            f.write(text)
        self.commit()

    def planned(self, feature="notes-create"):
        self.spec(RAIL_CMD, AUDIT_CMD, feature=feature)
        self.derive()

    def past_verify_skill(self, line):
        self.past_plan(line)
        self.assertFalse(line.startswith("NEXT: verify-skill") or
                         line.startswith("STOP: human verify-skill"), line)



class VerifySkillTest(VerifySkillBase):
    """R3 verify-skill: forge.py lint passes on the committed skill in a clean clone of HEAD,
    and every feature the plan names has a committed feature file."""

    def test_an_absolute_or_parent_verification_path_is_refused(self):
        # os.path.join(clone, "/abs") is "/abs": the check would lint the working tree
        for bad in (os.path.join(self.root, ".claude", "skills", "verify-notes"),
                    "../outside/verify-notes"):
            with self.subTest(bad):
                sys.path.insert(0, HERE)
                import workflow as W
                ctx = {"root": self.root, "head": git(self.root, "rev-parse", "HEAD"),
                       "plan": {"payload": {"verification": {"skill": bad}}}}
                ok, evidence, line = W.check_verify_skill(ctx)
                self.assertFalse(ok)
                self.assertTrue(line.startswith("NEXT: verify-skill spec-first-planning "
                                                "name the verify skill"), line)

    def test_a_missing_skill_gives_forge_mode(self):
        self.planned()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-skill verification-skill-forge forge "), line)
        self.assertIn(".claude/skills/verify-notes", line)
        self.assertIn("git add -f", line)
        self.assertIn("not only features/", line)

    def test_a_committed_skill_that_lints_passes(self):
        self.add_skill()
        self.planned()
        code, line = self.next()
        self.past_verify_skill(line)

    def test_an_untracked_skill_does_not_count(self):
        with open(os.path.join(self.root, ".git", "info", "exclude"), "a") as f:
            f.write("/.claude/\n")                  # as the bench's isolate.py does
        self.add_skill(commit=False)
        self.planned()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-skill verification-skill-forge forge "), line)

    def test_a_skill_that_fails_lint_gives_the_fix(self):
        self.add_skill()
        git(self.root, "rm", "-q", ".claude/skills/verify-notes/features/README.md")
        self.commit()
        self.baseline()
        self.planned()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-skill verification-skill-forge maintain "), line)
        self.assertIn("forge.py lint", line)

    def test_an_unmapped_feature_gives_maintain_mode(self):
        self.add_skill()
        self.planned(feature="notes-edit")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-skill verification-skill-forge maintain "), line)
        self.assertIn("notes-edit", line)

    def test_a_plan_without_verification_gives_the_step(self):
        self.add_skill()
        self.planned()
        folder = os.path.join(self.root, ".skill-contract", "envelopes")
        path = os.path.join(folder, os.listdir(folder)[0])
        with open(path) as f:
            env = json.load(f)
        del env["predicate"]["payload"]["verification"]
        env["predicate"]["payload"].pop("critical", None)
        with open(path, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: verify-skill verification-skill-forge "), line)
        self.assertIn("## Verification", line)


class GatePlanTest(VerifySkillBase):
    """R3 gate-plan: forge.py gate-plan --time on the plan, detached (R9), its output kept
    as evidence for the commit (R11)."""

    def test_a_clean_plan_passes_and_keeps_its_evidence(self):
        self.add_skill()
        self.planned()
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human grant") or line.startswith("NEXT: grant"), line)
        head = git(self.root, "rev-parse", "HEAD").strip()
        ev = os.path.join(self.root, ".skill-contract", "workflow", "x", "evidence",
                          "gate-plan-%s.txt" % head)
        with open(ev, "rb") as f:
            data = f.read()
        self.assertIn(b"GATE_PLAN: PASS", data)
        with open(ev + ".sha256") as f:
            self.assertEqual(f.read().split()[0], hashlib.sha256(data).hexdigest())

    def checked(self, argv):
        """D1 of the planned spec gains a [checked: argv] hint (R17 c32)."""
        path = os.path.join(self.root, "docs/x.md")
        with open(path) as f:
            text = f.read()
        old = "- D1: May the export add a dependency? -> no (source: sweep)"
        self.assertIn(old, text)
        with open(path, "w") as f:
            f.write(text.replace(old, old + " [checked: %s]" % argv))
        self.commit()
        self.derive()

    def test_a_decisions_checked_command_that_passes_lets_the_step_pass(self):
        self.add_skill()
        self.planned()
        self.checked("git status --short")
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human grant") or line.startswith("NEXT: grant"), line)
        head = git(self.root, "rev-parse", "HEAD").strip()
        with open(os.path.join(self.root, ".skill-contract", "workflow", "x", "evidence",
                               "gate-plan-%s.txt" % head)) as f:
            self.assertIn("CHECKED: D1 exit 0 git status --short", f.read())

    def test_a_decisions_checked_command_that_fails_names_the_decision(self):
        self.add_skill()
        self.planned()
        self.checked("git grep -q -F -e NO_SUCH_NAME_ZZ -- app.py")
        code, line = self.next()
        self.assertEqual(code, 0)
        self.assertTrue(line.startswith("NEXT: gate-plan spec-first-planning decision D1"), line)
        self.assertIn("exited 1", line)

    def test_a_checked_command_with_no_exit_is_named_as_not_run(self):
        self.add_skill()
        self.planned()
        self.checked("{python} {skill_dir:spec-first-planning}/assets/spec_lint.py --help")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: gate-plan spec-first-planning decision D1"), line)
        self.assertIn("gave no exit code", line)
        self.assertNotIn("does not hold", line)

    def test_a_failing_checked_command_says_how_to_cite_planned_code(self):
        self.add_skill()
        self.planned()
        self.checked("git grep -q -F -e NO_SUCH_NAME_ZZ -- app.py")
        self.assertIn("without backticks", self.next()[1])

    def test_a_feature_map_fail_is_the_agents_fix(self):
        self.add_skill()
        feat = os.path.join(self.root, ".claude/skills/verify-notes/features/notes-list.md")
        with open(feat) as f:
            text = f.read()
        with open(feat, "w") as f:
            f.write(text.replace("- anchors: app.py:do_GET", "- anchors: tally.py:f"))
        git(self.root, "add", "-f", ".claude")
        self.commit()
        self.baseline()
        self.planned()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: gate-plan verification-skill-forge fix every FAIL "
                                        "line of "), line)
        self.assertIn("gate-plan", line)

    def test_a_slow_run_waits(self):
        self.add_skill()
        self.spec(RAIL_CMD, AUDIT_CMD)
        self.next()                                   # the rail run for HEAD finishes here
        self.derive()
        code, out, _ = run(self.root, "next", "--feature", "x",
                           env=dict(ENV, WORKFLOW_WAIT_S="0"))
        self.assertRegex(out.strip(), r"^WAIT: gate-plan forge.py gate-plan --time pid=\d+$")
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human grant") or line.startswith("NEXT: grant"), line)


class LoopTest(RailBase):
    """The one step loop (next and write_grant.py): the step list comes from the template
    (R7), a read-only evaluation writes nothing, and a result of a step that never ran is
    one STOP line, not an empty default."""

    def edit_wf(self, change):
        wf = self.wf()
        change(wf)
        with open(self.wf_path(), "w") as f:
            json.dump(wf, f)

    def test_a_deleted_step_is_tampering(self):
        self.edit_wf(lambda wf: wf["steps"].pop(3))
        code, line = self.next()
        self.assertEqual((code, line), (3, "STOP: workflow-tampered steps differ from "
                                           "feature-unattended"))

    def test_a_gate_turned_off_is_tampering(self):
        self.edit_wf(lambda wf: wf["steps"][5].update(gate=False))
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: workflow-tampered "), line)

    def test_an_amendment_record_the_rule_refuses_stops(self):
        self.edit_wf(lambda wf: wf["amendments"].append({"action": "skip", "step": "lint"}))
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: workflow-refused amendment 1 (skip)"), line)

    def test_an_accepted_amendment_without_its_steps_is_tampering(self):
        self.edit_wf(lambda wf: wf["amendments"].append(
            {"action": "insert", "after": "spec", "skill": "requirements-review",
             "id": "review-spec", "reason": "r"}))
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: workflow-tampered steps differ"), line)

    def test_another_template_version_is_template_changed(self):
        self.edit_wf(lambda wf: wf["template"].update(version=0))
        code, line = self.next()
        self.assertEqual(line, "STOP: template-changed 0 1")

    def module(self):
        sys.path.insert(0, HERE)
        import workflow
        return workflow

    def test_a_readonly_evaluation_writes_nothing(self):
        w = self.module()
        with open(self.wf_path(), "rb") as f:
            before = f.read()
        lines = []
        for _ in range(2):
            ctx = w.make_ctx(self.root, w.load(self.root, "x"), readonly=True)
            lines.append(w.evaluate(ctx)[2])
        with open(self.wf_path(), "rb") as f:
            self.assertEqual(f.read(), before)
        for line in lines:          # the installer hint is not used up by a read-only call
            self.assertTrue(line.startswith("NEXT: verify-loop verifier-installer "), line)

    def test_a_result_that_no_step_produced_is_one_stop(self):
        w = self.module()
        saved = dict(w.CHECKS)
        try:
            w.CHECKS["verify-loop"] = lambda ctx: (True, "stub", None)   # sets no rails
            ctx = w.make_ctx(self.root, w.load(self.root, "x"), readonly=True)
            self.assertEqual(w.evaluate(ctx), ("safety-net", "unready",
                                               "STOP: human safety-net unmapped verify-loop "
                                               "not evaluated"))
        finally:
            w.CHECKS.clear()
            w.CHECKS.update(saved)

    def test_upto_does_not_run_that_step(self):
        w = self.module()
        ctx = w.make_ctx(self.root, w.load(self.root, "x"), readonly=True)
        self.assertEqual(w.evaluate(ctx, upto="verify-loop"), (None, None, None))


class ApproveCommandsTest(VerifySkillBase):
    """R3 gate-plan for an intake or idea plan: the step stays open (exempt from
    no-progress) until a named human records approve-commands for this exact plan; then
    the static gate-plan runs and each approved command is timed with --cmd."""

    def intake_plan(self):
        folder = os.path.join(self.root, ".skill-contract", "envelopes")
        path = os.path.join(folder, sorted(os.listdir(folder))[-1])
        with open(path) as f:
            env = json.load(f)
        env["predicate"]["payload"]["intake_items"] = ["I0123456789"]
        with open(path, "w") as f:
            json.dump(env, f)
        return path

    def setUp(self):
        super().setUp()
        self.add_skill()
        self.planned()
        self.plan_path = self.intake_plan()

    def approve(self, by="alice"):
        return run(self.root, "approve-commands", "--feature", "x", "--by", by)

    def test_pending_approval_is_the_humans_step_and_never_no_progress(self):
        for _ in range(3):
            code, line = self.next()
            self.assertTrue(line.startswith("NEXT: gate-plan spec-first-planning "), line)
            self.assertIn("CHECK_COMMAND:", line)
            self.assertIn("workflow.py approve-commands --feature x --root %s --by <name>"
                          % shlex.quote(self.root), line)

    def test_an_agent_cannot_approve(self):
        code, out, err = self.approve("agent:x")
        self.assertEqual(code, 2)
        self.assertIn("named human", err)
        self.assertFalse([r for r in self.wf()["human_records"]
                          if r["kind"] == "approve-commands"])

    def test_a_named_approval_opens_the_step(self):
        code, out, err = self.approve()
        self.assertEqual(code, 0, err)
        self.assertIn("CHECK_COMMAND: T1 {python} -m unittest discover", out)
        rec = [r for r in self.wf()["human_records"] if r["kind"] == "approve-commands"][-1]
        self.assertEqual(rec["by"], "alice")
        with open(self.plan_path, "rb") as f:
            self.assertEqual(rec["plan_sha256"], hashlib.sha256(f.read()).hexdigest())
        self.assertIn("{python} -m unittest discover", rec["commands"])
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human grant") or line.startswith("NEXT: grant"), line)
        head = git(self.root, "rev-parse", "HEAD").strip()
        with open(os.path.join(self.root, ".skill-contract", "workflow", "x", "evidence",
                               "gate-plan-%s.txt" % head)) as f:
            ev = f.read()
        self.assertIn("TIME: - ", ev)                       # each approved command was timed
        self.assertNotIn("TIME: T1 ", ev)                   # and never through the plan

    def test_an_approval_of_another_plan_does_not_count(self):
        self.assertEqual(self.approve()[0], 0)
        with open(self.plan_path) as f:
            env = json.load(f)
        env["predicate"]["payload"]["tasks"][0]["verify"].append(
            {"text": "x", "command": ["git", "status"]})
        with open(self.plan_path, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: gate-plan spec-first-planning "), line)

    def test_a_decisions_checked_command_is_approved_with_the_plan_and_judged(self):
        path = os.path.join(self.root, "docs/x.md")
        with open(path) as f:
            text = f.read()
        old = "- D1: May the export add a dependency? -> no (source: sweep)"
        with open(path, "w") as f:
            f.write(text.replace(old, old + " [checked: git grep -q -F -e NO_SUCH_ZZ -- app.py]"))
        self.commit()
        folder = os.path.join(self.root, ".skill-contract", "envelopes")
        for name in os.listdir(folder):          # only the new plan is left to mark
            os.remove(os.path.join(folder, name))
        self.derive()
        self.plan_path = self.intake_plan()
        code, line = self.next()
        self.assertIn("show the human every line", line)    # the marked plan is in use
        self.assertIn("CHECK_COMMAND: D1 git grep -q -F -e NO_SUCH_ZZ -- app.py", line)
        code, out, err = self.approve()
        self.assertEqual(code, 0, err)
        self.assertIn("CHECK_COMMAND: D1 git grep", out)
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: gate-plan spec-first-planning decision D1"), line)

    def test_approve_with_no_plan_exits_2(self):
        for name in os.listdir(os.path.join(self.root, ".skill-contract", "envelopes")):
            os.remove(os.path.join(self.root, ".skill-contract", "envelopes", name))
        code, out, err = self.approve()
        self.assertEqual(code, 2)



class IdeaApproveCommandsTest(ApproveCommandsTest):
    """R17 c29: every approve-commands rule above holds for an idea plan too (`ideas` in
    place of `intake_items`)."""

    def intake_plan(self):
        folder = os.path.join(self.root, ".skill-contract", "envelopes")
        path = os.path.join(folder, sorted(os.listdir(folder))[-1])
        with open(path) as f:
            env = json.load(f)
        env["predicate"]["payload"]["ideas"] = ["quick-notes"]
        with open(path, "w") as f:
            json.dump(env, f)
        return path

class GrantTest(unittest.TestCase):
    """R8: write_grant.py runs every pre-grant check fresh and refuses while one fails,
    refuses answers that would block a later step, and writes a workflow block that the
    grant step reads; after it, the pre-grant steps are done without a re-run (R2)."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.K = K
        self.r = K.ready_repo()
        self.root = self.r["root"]

    def answers(self, **change):
        a = self.K.good_answers(self.r)
        a.update(change)
        path = os.path.join(tempfile.mkdtemp(), "answers.json")
        with open(path, "w") as f:
            json.dump(a, f)
        return path

    def grant(self, *extra, answers=None, by="alice"):
        argv = [sys.executable, os.path.join(HERE, "write_grant.py"), "--root", self.root,
                "--spec", self.r["spec"], "--plan", self.r["plan"],
                "--answers", answers or self.answers()]
        if by:
            argv += ["--accepted-by", by]
        p = subprocess.run(argv + list(extra), capture_output=True, text=True, env=ENV)
        return p.returncode, p.stdout, p.stderr

    def next(self):
        code, out, err = run(self.root, "next", "--feature", "x")
        return code, out.strip()

    def grants(self):
        d = os.path.join(self.root, ".skill-contract", "envelopes")
        return [n for n in os.listdir(d) if n.startswith("autonomy-grant")]

    def wf(self):
        with open(os.path.join(self.root, ".skill-contract", "workflow", "x", "workflow.json")) as f:
            return json.load(f)

    def runs(self):
        d = os.path.join(self.root, ".skill-contract", "workflow", "x", "runs")
        return sorted(n for n in os.listdir(d) if n.endswith(".run")) if os.path.isdir(d) else []

    def test_spec_to_tasks_hints_next_on_stderr_only_under_a_workflow(self):
        argv = [sys.executable, os.path.join(HERE, "spec_to_tasks.py"), self.r["spec"],
                "--envelope", "."]
        p = subprocess.run(argv, cwd=self.root, capture_output=True, text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("NEXT: run workflow.py next", p.stderr.splitlines())
        self.assertTrue(p.stdout.strip().splitlines()[-1].startswith("ENVELOPE: "))
        shutil.rmtree(os.path.join(self.root, ".skill-contract", "workflow"))
        p = subprocess.run(argv, cwd=self.root, capture_output=True, text=True, env=ENV)
        self.assertNotIn("workflow.py", p.stderr + p.stdout)

    def test_no_grant_gives_the_grant_step_and_never_no_progress(self):
        for _ in range(3):
            code, line = self.next()
            self.assertTrue(line.startswith("NEXT: grant spec-first-planning "), line)
            self.assertIn("--check-answers", line)
            self.assertIn("explicit yes", line)

    def test_a_foreign_field_in_the_file_stops_with_one_line(self):
        path = os.path.join(self.root, ".skill-contract", "workflow", "x", "workflow.json")
        for edit in ({"note": "hand edit"}, {"observations": {"last": None, "zz": 1}}):
            with self.subTest(edit=edit):
                wf = self.wf()
                for k, v in edit.items():
                    if isinstance(v, dict):
                        wf[k].update(v)
                    else:
                        wf[k] = v
                with open(path, "w") as f:
                    json.dump(wf, f)
                code, out, err = run(self.root, "next", "--feature", "x")
                self.assertEqual(code, 3, out + err)
                self.assertEqual(len(out.splitlines()), 1, out)
                self.assertTrue(out.startswith("STOP: workflow-tampered unknown field "), out)
                self.assertNotIn("Traceback", err)
                code, out, err = run(self.root, "waive", "safety-net", "--feature", "x",
                                     "--by", "Dana", "--reason", "r")
                self.assertEqual(code, 2, out + err)
                self.assertNotIn("Traceback", err)
                wf.pop("note", None)
                wf["observations"].pop("zz", None)
                with open(path, "w") as f:
                    json.dump(wf, f)

    def test_done_status_and_evidence_fields_in_the_file_count_for_nothing(self):
        """R4: only the registry checker says a step is done."""
        path = os.path.join(self.root, ".skill-contract", "workflow", "x", "workflow.json")
        wf = self.wf()
        wf.update(done=True, status="done", evidence="forged")
        for step in wf["steps"]:
            step.update(done=True, status="done", evidence={"verdict": "pass"})
        with open(path, "w") as f:
            json.dump(wf, f)
        self.assertEqual(self.grants(), [])
        code, line = self.next()
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith("NEXT: grant spec-first-planning "), line)

    def test_a_ready_repo_gets_a_grant_with_a_workflow_block(self):
        code, out, err = self.grant()
        self.assertEqual(code, 0, out + err)
        self.assertIn("NEXT: run workflow.py next", err.splitlines())    # R9 hint
        self.assertNotIn("workflow.py next", out)
        self.assertTrue(out.strip().splitlines()[-1].startswith("GRANT: "), out)
        with open(out.strip().splitlines()[-1][7:]) as f:
            block = json.load(f)["predicate"]["payload"]["workflow"]
        self.assertEqual(block["slug"], "x")
        self.assertEqual(block["grant_commit"], git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(block["work_branch"], "feat")
        self.assertEqual(block["plan"]["run_branch"], "factory/x")
        self.assertEqual(block["rails"], {"python": ["python3", "-m", "unittest", "discover"]})
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: grant") or line.startswith("STOP: human grant"),
                         line)

    def test_a_grant_with_derived_from_is_not_this_workflows_grant(self):
        code, out, err = self.grant()
        self.assertEqual(code, 0, out + err)
        path = out.strip().splitlines()[-1][len("GRANT: "):]
        with open(path) as f:
            env = json.load(f)
        env["predicate"]["payload"]["derived_from"] = {"id": "pipeline-x", "sha256": "0" * 64}
        with open(path, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: grant spec-first-planning "), line)

    def test_after_the_grant_the_pre_grant_steps_are_not_run_again(self):
        self.assertEqual(self.grant()[0], 0)
        runs = self.runs()
        git(self.root, "branch", "factory/x")                 # would be run-branch-exists
        git(self.root, "commit", "-q", "--allow-empty", "-m", "moved")   # would re-run the rail
        code, line = self.next()
        self.assertNotIn("run-branch-exists", line)
        self.assertFalse(line.startswith("WAIT:"), line)
        self.assertEqual(self.runs(), runs)

    def test_a_lapsed_grant_is_not_a_grant_step_stop(self):
        # R3: the grant step is structural; liveness is the push step's check-grant, so a
        # revoked or stale grant never stops at the grant step (it would stop retarget
        # and merge, which need no grant)
        self.assertEqual(self.grant()[0], 0)
        cc = os.path.join(HERE, "contract_check.py")
        subprocess.run([sys.executable, cc, "revoke-grant", "--root", self.root],
                       check=True, capture_output=True)
        code, line = self.next()
        self.assertFalse(line.startswith("STOP: human grant") or
                         line.startswith("NEXT: grant"), line)
        with open(os.path.join(self.root, "docs", "x.md"), "a") as f:
            f.write("\n<!-- edited after the grant -->\n")
        code, line = self.next()
        self.assertFalse(line.startswith("STOP: human grant") or
                         line.startswith("NEXT: grant"), line)

    def test_a_grant_that_pins_another_plan_is_not_this_features_grant(self):
        code, out, err = self.grant()
        path = out.strip().splitlines()[-1][7:]
        with open(path) as f:
            env = json.load(f)
        env["subject"] = [x for x in env["subject"] if not x["name"].endswith(".json")]
        with open(path, "w") as f:
            json.dump(env, f)
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: grant "), line)

    def test_the_audit_is_found_the_way_conductor_finds_it(self):
        # no SKILL_CONTRACT_PATH and an empty HOME: conductor could not resolve
        # {skill_dir:security-posture-audit}, so the baseline step cannot pass either,
        # even though a sibling copy sits next to workflow.py
        home = tempfile.mkdtemp()
        env = dict(ENV, SKILL_CONTRACT_PATH="", HOME=home)
        p = subprocess.run([sys.executable, TOOL, "next", "--root", self.root, "--feature", "x"],
                           capture_output=True, text=True, env=env)
        self.assertTrue(p.stdout.startswith("STOP: human security-baseline checker-missing "
                                            "security-posture-audit"), p.stdout)

    def test_a_failing_step_refuses_and_writes_nothing(self):
        git(self.root, "rm", "-q", ".security/posture-baseline.json")
        git(self.root, "commit", "-qm", "no baseline")
        code, out, err = self.grant()
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("REFUSED: workflow step security-baseline is not done: "),
                        out)
        self.assertEqual(self.grants(), [])

    def test_answers_that_block_a_later_step_are_refused(self):
        K = self.K
        bad = {
            "push_branch": dict(gate_policy={"local_reversible": "grant", "open_pr": "grant"}),
            "open_pr": dict(gate_policy={"local_reversible": "grant", "push_branch": "grant"}),
            "local_reversible": dict(gate_policy={"local_reversible": "ask",
                                                  "push_branch": "grant", "open_pr": "grant"}),
            "feat": dict(branch_pattern="factory/*"),
            "factory/x": dict(branch_pattern=["feat"]),
            "wall_clock_min": dict(budget={}),
        }
        for word, change in bad.items():
            with self.subTest(word):
                code, out, err = self.grant(answers=self.answers(**change))
                self.assertEqual(code, 1, out + err)
                self.assertTrue(out.startswith("REFUSED: "), out)
                self.assertIn(word, out)
        self.assertEqual(self.grants(), [])

    def test_check_answers_applies_every_refusal_and_writes_nothing(self):
        code, out, err = self.grant("--check-answers", by=None)
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "CHECK_ANSWERS: PASS"), err)
        code, out, err = self.grant("--check-answers", by=None,
                                    answers=self.answers(budget={}))
        self.assertEqual(code, 1)
        self.assertIn("wall_clock_min", out)
        self.assertEqual(self.grants(), [])

    def test_local_reversible_auto_passes_check_answers_and_ask_is_refused(self):
        pol = dict(self.K.good_answers(self.r)["gate_policy"], local_reversible="auto")
        code, out, err = self.grant("--check-answers", by=None,
                                    answers=self.answers(gate_policy=pol))
        self.assertEqual((code, out.strip().splitlines()[-1]), (0, "CHECK_ANSWERS: PASS"), err)
        pol["local_reversible"] = "ask"
        code, out, err = self.grant("--check-answers", by=None,
                                    answers=self.answers(gate_policy=pol))
        self.assertNotEqual(code, 0)
        self.assertIn("REFUSED:", out)
        self.assertEqual(self.grants(), [])

    def test_an_exported_js_script_with_no_where_needs_no_node_rail(self):
        r = self.K.ready_repo(files={"scripts/build.js": "function build() { return 1; }\n"
                                                        "module.exports = { build };\n"})
        code, out, err = run(r["root"], "next", "--feature", "x")
        self.assertTrue(out.startswith("NEXT: grant spec-first-planning "), out + err)

    def test_check_answers_creates_no_workflow_and_records_nothing(self):
        shutil.rmtree(os.path.join(self.root, ".skill-contract", "workflow", "x"))
        code, out, err = self.grant("--check-answers", by=None)
        self.assertEqual(out.strip().splitlines()[-1], "CHECK_ANSWERS: PASS", out + err)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".skill-contract",
                                                     "workflow", "x", "workflow.json")))
        self.assertEqual(self.grants(), [])

    def test_every_refusal_is_recorded_and_only_other_kinds_stop(self):
        # an answer refusal: recorded, but the grant step still shows the grant hint
        code, out, err = self.grant(answers=self.answers(budget={}))
        self.assertEqual(code, 1)
        self.assertIn("wall_clock_min", self.wf()["observations"]["grant_refused"]["reason"])
        self.assertTrue(self.next()[1].startswith("NEXT: grant "))
        # a refusal of another kind (build_grant's own checks): STOP: human grant <reason>
        code, out, err = self.grant(answers=self.answers(expires_at="2000-01-01T00:00:00Z"))
        self.assertEqual(code, 1)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human grant "), line)
        self.assertIn(out.strip()[len("REFUSED: "):][:40], line)

    def test_each_grant_call_runs_the_checks_fresh(self):
        # capture reuse is held for the owner: two calls on one commit, two rail runs
        self.assertEqual(self.grant("--check-answers", by=None)[0], 0)
        first = len(self.runs())
        self.assertEqual(self.grant("--check-answers", by=None)[0], 0)
        self.assertGreater(len(self.runs()), first)

    def test_the_workflow_is_created_when_missing(self):
        shutil.rmtree(os.path.join(self.root, ".skill-contract", "workflow"))
        code, out, err = self.grant()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.wf()["identity"]["work_branch"], "feat")

    def test_a_spec_that_imports_terms_lints_with_the_durable_ontology(self):
        from test_write_grant_ontology import DURABLE, with_use
        r = self.K.ready_repo(slug="x", edit_spec=with_use, files={"docs/ontology.md": DURABLE},
                              feature_cells=["PlanKind.plain x static"])
        self.r, self.root = r, r["root"]
        code, line = self.next()                  # next: docs/ontology.md by default
        self.assertTrue(line.startswith("NEXT: grant "), line)
        code, out, err = self.grant("--ontology", "docs/ontology.md")
        self.assertEqual(code, 0, out + err)

    def test_another_plan_is_refused_and_next_shows_it(self):
        other = os.path.join(self.root, ".skill-contract", "envelopes", "task-plan-v1-old.json")
        shutil.copy(os.path.join(self.root, self.r["plan"]), other)
        with open(other) as f:
            env = json.load(f)
        env["predicate"]["generatedAtTime"] = "2000-01-01T00:00:00Z"
        with open(other, "w") as f:
            json.dump(env, f)
        self.r = dict(self.r, plan=os.path.relpath(other, self.root))
        code, out, err = self.grant()
        self.assertEqual(code, 1, out)
        self.assertIn("is not this feature's plan", out)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human grant "), line)
        self.assertIn("is not this feature's plan", line)



def step_of(line):
    """The step a NEXT:/WAIT:/STOP: human line names."""
    parts = line.split()
    return parts[2] if line.startswith("STOP: human ") else parts[1] if len(parts) > 1 else ""


class GrantedBase(unittest.TestCase):
    """A granted repo (workflow_testkit.granted_repo) with a bare origin."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.r = K.granted_repo()
        self.root = self.r["root"]

    def next(self):
        code, out, err = run(self.root, "next", "--feature", "x")
        return code, out.strip()

    def push(self):
        git(self.root, "push", "-q", "origin", "feat")


class ChangesTestsHintTest(unittest.TestCase):
    """R3: the spec's [changes-tests: <path>, ...] hints, read from the spec as recorded at
    grant_commit; backticks, ./ and backslashes normalised."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow
        self.W = workflow

    def test_parse(self):
        text = ("- R1: x [where: a.py] [changes-tests: `tests/test_a.py`, ./b.test.js]\n"
                "- R2: y [changes-tests: pkg\\test_c.py]\n- R3: `[changes-tests: no.py]` prose\n")
        self.assertEqual(self.W.changes_tests_of(text),
                         ["b.test.js", "pkg/test_c.py", "tests/test_a.py"])

    def test_none(self):
        self.assertEqual(self.W.changes_tests_of("- R1: x [where: a.py]\n"), [])


# The cases of docs/factory/workflow-model/protected_tests_dryrun.py, verbatim.
def pt_git(d, *a):
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True,
                          check=True).stdout


def pt_repo():
    d = tempfile.mkdtemp()
    pt_git(d, "init", "-q"); pt_git(d, "config", "user.email", "t@t"); pt_git(d, "config", "user.name", "t")
    with open(os.path.join(d, "test_tally.py"), "w") as f: f.write("def test_a():\n    assert fmt('x') == 'x '\n")
    with open(os.path.join(d, "tally.py"), "w") as f: f.write("def fmt(s): return s + ' '\n")
    with open(os.path.join(d, "a.test.js.snapshot"), "w") as f: f.write("exports[`x`] = `1`;\n")
    os.makedirs(os.path.join(d, "cli"))
    with open(os.path.join(d, "cli", "args.py"), "w") as f: f.write("X = 1\n")
    with open(os.path.join(d, "client.py"), "w") as f: f.write("Y = 1\n")
    with open(os.path.join(d, "test_nonl.py"), "w") as f: f.write("def test_n():\n    assert 1 + 1 == 2")  # no final newline
    os.makedirs(os.path.join(d, ".claude/skills/v/features"))
    with open(os.path.join(d, ".claude/skills/v/features/f.md"), "w") as f: f.write("x\n")
    pt_git(d, "add", "-A"); pt_git(d, "commit", "-qm", "base")
    return d, pt_git(d, "rev-parse", "HEAD").strip()

def pt_commit(d, edits):
    for p, t in edits.items():
        if t is None: os.remove(os.path.join(d, p))
        else:
            with open(os.path.join(d, p), "w") as f: f.write(t)
    pt_git(d, "add", "-A"); pt_git(d, "commit", "-qm", "c")
    return pt_git(d, "rev-parse", "HEAD").strip()

BASE = "def test_a():\n    assert fmt('x') == 'x '\n"
PT_CASES = [
    ("append to a file with no final newline (rev27 F1)", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 2\ndef test_m():\n    assert 2 == 2\n"}, (), "ok"),
    ("no final newline, last line extended (rev28 F1)", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 22\n"}, (), "STOP: human protected-changed test_nonl.py"),
    ("no final newline, CRLF append", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 2\r\ndef test_m(): pass\r\n"}, (), "ok"),
    ("no final newline, last line changed", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 3\n"}, (), "STOP: human protected-changed test_nonl.py"),
    ("append a test", {"test_tally.py": BASE + "def test_b():\n    assert fmt('') == ' '\n"}, (), "ok"),
    ("new test file", {"test_json.py": "def test_j(): pass\n"}, (), "ok"),
    ("edit expectation (review 16 sol/)", {"tally.py": "def fmt(s): return s + '\\t'\n", "test_tally.py": BASE.replace("'x '", "'x\\t'")}, (), "STOP: human protected-changed test_tally.py"),
    ("same edit, listed in changes-tests", {"test_tally.py": BASE.replace("'x '", "'x\\t'")}, ("test_tally.py",), "ok"),
    ("delete a test file", {"test_tally.py": None}, (), "STOP: human protected-changed test_tally.py"),
    ("snapshot rewritten (rev17 #3)", {"a.test.js.snapshot": "exports[`x`] = `2`;\n"}, (), "STOP: human protected-changed a.test.js.snapshot"),
    ("test file in where, still needs changes-tests", {"test_tally.py": BASE.replace("'x '", "'y '")}, (), "STOP: human protected-changed test_tally.py"),
    ("folder where names cli/ (rev18 #6)", {"cli/args.py": "X = 2\n"}, (), "ok"),
    ("client.py is not under cli/", {"client.py": "Y = 2\n"}, (), "STOP: human protected-changed client.py"),
    ("where forms: ./, :symbol, backticks, glob", {"tally.py": "def fmt(s): return s\n", "cli/args.py": "X = 3\n"}, (), "ok"),
    ("verify skill features/ edit (rev19 #7)", {".claude/skills/v/features/f.md": "edited\n"}, (), "ok"),
    ("source-only change", {"tally.py": "def fmt(s):\n    return s + ' '\n"}, (), "ok"),
]


class ProtectedTest(unittest.TestCase):
    """R3 finish: protected-changed on real git (workflow.protected_changed)."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow
        self.W = workflow

    def check(self, d, g, h, allowed):
        old = sorted(p for p in pt_git(d, "ls-tree", "-r", "--name-only", g).split("\n")
                     if p and self.W.OLD_TEST_RE.search(p))
        out = self.W.protected_changed(d, g, h, old, list(allowed),
                                       ["./tally.py:fmt", "`test_tally.py`", "cli/*"],
                                       ".claude/skills/v")
        return "STOP: human protected-changed %s" % ",".join(out) if out else "ok"

    def test_cases(self):
        for name, edits, allowed, want in PT_CASES:
            with self.subTest(name):
                d, g = pt_repo()
                h = pt_commit(d, edits)
                self.assertEqual(self.check(d, g, h, allowed), want)

    def test_the_posture_baseline_is_protected(self):
        d, _ = pt_repo()
        os.makedirs(os.path.join(d, ".security"))
        g = pt_commit(d, {".security/posture-baseline.json": "{}\n"})
        h = pt_commit(d, {".security/posture-baseline.json": "{\"x\": 1}\n"})
        old = []
        # protected even when a [where:] names its folder
        self.assertEqual(self.W.protected_changed(d, g, h, old, [], [".security"]),
                         [".security/posture-baseline.json"])
        d2, g2 = pt_repo()
        os.makedirs(os.path.join(d2, ".security"))
        h2 = pt_commit(d2, {".security/posture-baseline.json": "{}\n"})
        self.assertEqual(self.W.protected_changed(d2, g2, h2, old, [], []), [])  # new file


class PushTest(GrantedBase):
    """R3 push: the work branch's head is the grant commit, origin has it, and check-grant
    covers local_reversible, push_branch and open_pr for the plan."""

    def test_an_unpushed_work_branch_gives_the_push_line(self):
        code, line = self.next()
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith("NEXT: push spec-first-planning "), line)
        self.assertIn("git push origin feat", line)
        self.assertIn("never --force", line)

    def test_a_pushed_work_branch_passes_push(self):
        self.push()
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: push") or line.startswith("STOP: human push"),
                         line)
        self.assertTrue(line.startswith("STOP: human conductor") or
                        line.startswith("NEXT: conductor"), line)

    def test_a_commit_after_the_grant_stops(self):
        git(self.root, "commit", "-q", "--allow-empty", "-m", "late")
        self.push()
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human post-grant-commit"), line)

    def test_a_revoked_grant_stops_the_push(self):
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human push ask revoked"), line)

    def other_commit_on_origin(self):
        other = tempfile.mkdtemp()
        git(other, "clone", "-q", self.r["origin"], "c")
        c = os.path.join(other, "c")
        has = subprocess.run(["git", "-C", c, "rev-parse", "-q", "--verify", "origin/feat"],
                             capture_output=True).returncode == 0
        git(c, "switch", "-q", "feat") if has else git(c, "switch", "-qc", "feat")
        git(c, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
            "-m", "theirs")
        git(c, "push", "-q", "origin", "feat")
        return git(c, "rev-parse", "HEAD")

    def test_a_force_push_over_a_commit_next_saw_stops(self):
        self.other_commit_on_origin()
        self.assertTrue(self.next()[1].startswith("STOP: human push remote-differs"))
        git(self.root, "push", "-q", "--force", "origin", "feat")
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human push force-pushed"), line)
        self.assertIn("clear-progress", line)
        self.assertEqual(run(self.root, "clear-progress", "--feature", "x", "--by", "Dana")[0], 0)
        self.assertFalse(self.next()[1].startswith("STOP: human push"))

    def test_a_force_push_over_a_fetched_commit_stops_before_next_saw_it(self):
        self.other_commit_on_origin()
        git(self.root, "fetch", "-q", "origin")         # the tracking ref logs their commit
        git(self.root, "push", "-q", "--force", "origin", "feat")
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human push force-pushed"), line)

    def test_an_earlier_clear_progress_does_not_accept_a_later_force_push(self):
        self.push()
        self.assertFalse(self.next()[1].startswith("STOP: human push"))
        self.assertEqual(run(self.root, "clear-progress", "--feature", "x", "--by", "Dana")[0], 0)
        self.other_commit_on_origin()
        git(self.root, "fetch", "-q", "origin")
        git(self.root, "push", "-q", "--force", "origin", "feat")
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human push force-pushed"), line)

    def test_a_rewrite_of_origin_from_before_the_grant_is_not_a_stop(self):
        # a human amended and force-pushed the branch before saying yes (or reused a branch
        # name whose old commits are still in the tracking ref's log): not this run's force
        old = dict(os.environ, GIT_COMMITTER_DATE="2001-01-01T00:00:00Z")
        self.other_commit_on_origin()
        subprocess.run(["git", "fetch", "-q", "origin"], cwd=self.root, env=old, check=True)
        subprocess.run(["git", "push", "-q", "--force", "origin", "feat"], cwd=self.root,
                       env=old, check=True, capture_output=True)
        code, line = self.next()
        self.assertFalse(line.startswith("STOP: human push"), line)

    def test_a_remote_branch_that_is_not_behind_stops(self):
        # someone pushed another commit to origin/feat: a plain push is refused, and the
        # agent never force-pushes
        other = tempfile.mkdtemp()
        git(other, "clone", "-q", self.r["origin"], "c")
        c = os.path.join(other, "c")
        git(c, "switch", "-qc", "feat")
        git(c, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
            "-m", "elsewhere")
        git(c, "push", "-q", "origin", "feat")
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human push remote-differs"), line)

    def test_init_without_a_push_does_not_drive_the_run(self):
        p = subprocess.run([sys.executable, CONDUCTOR, "init", "--plan", self.r["plan"],
                            "--root", self.root], capture_output=True, text=True, env=ENV,
                           cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, line = self.next()
        self.assertEqual(step_of(line), "push", line)

    def test_a_work_branch_commit_after_init_still_stops(self):
        self.push()
        p = subprocess.run([sys.executable, CONDUCTOR, "init", "--plan", self.r["plan"],
                            "--root", self.root], capture_output=True, text=True, env=ENV,
                           cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        git(self.root, "update-ref", "refs/heads/feat",
            git(self.root, "commit-tree", "-p", "feat", "-m", "late",
                git(self.root, "rev-parse", "feat^{tree}").strip()).strip())
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human post-grant-commit"), line)

    def test_the_push_line_repeats_into_no_progress(self):
        lines = [self.next()[1] for _ in range(3)]
        self.assertTrue(lines[2].startswith("STOP: human push no-progress"), lines)



CONDUCTOR = os.path.join(SKILLS, "factory-conductor", "assets", "conductor.py")


class ConductorStepTest(GrantedBase):
    """R3 conductor and R27: the run read by the id the workflow recorded, the evidence gate
    on, the right base, and each conductor stop mapped to one line."""

    def setUp(self):
        super().setUp()
        self.push()

    def init(self):
        p = subprocess.run([sys.executable, CONDUCTOR, "init", "--plan", self.r["plan"],
                            "--root", self.root], capture_output=True, text=True, env=ENV,
                           cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return [l for l in p.stdout.splitlines() if l.startswith("RUN: ")][0][5:].strip()

    def state_path(self, run_id):
        return os.path.join(self.root, ".skill-contract", "runs", run_id, "state.json")

    def edit_state(self, run_id, **change):
        path = self.state_path(run_id)
        with open(path) as f:
            st = json.load(f)
        st.update(change)
        with open(path, "w") as f:
            json.dump(st, f)

    def test_no_run_gives_conductor_init(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: conductor factory-conductor init --plan "), line)
        self.assertIn(self.r["plan"], line)

    def test_a_running_run_is_recorded_and_keeps_the_step_open(self):
        run_id = self.init()
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: conductor factory-conductor next"), line)
        self.assertIn(" drive the run %s" % run_id, line)
        self.assertIn("conductor resume", line)
        self.assertIn("When nothing moves", line)
        with open(os.path.join(self.root, ".skill-contract", "workflow", "x",
                               "workflow.json")) as f:
            self.assertEqual(json.load(f)["identity"]["run_id"], run_id)

    def test_the_evidence_gate_off_stops(self):
        run_id = self.init()
        self.edit_state(run_id, verification=None)
        code, line = self.next()
        self.assertEqual(line, "STOP: evidence-gate-off")

    def test_a_run_on_another_base_stops(self):
        run_id = self.init()
        self.edit_state(run_id, base_branch="other")
        code, line = self.next()
        self.assertEqual(line, "STOP: human wrong-base other")

    def test_every_conductor_stop_has_one_line(self):
        sys.path.insert(0, os.path.dirname(CONDUCTOR))
        import conductor as C
        run_id = self.init()
        want = {"grant_ask": "STOP: human grant",
                "budget_unmetered": "NEXT: conductor factory-conductor usage"}
        for reason in C.STOP_REASONS:
            with self.subTest(reason):
                self.edit_state(run_id, stopped={"reason": reason,
                                                 "at": "2999-01-01T00:00:00Z"})
                code, line = self.next()
                self.assertTrue(line.startswith(want.get(reason, "NEXT: finish factory-conductor")),
                                line)
        self.edit_state(run_id, stopped={"reason": "made_up", "at": "2999-01-01T00:00:00Z"})
        self.assertEqual(self.next()[1], "STOP: unknown-stop made_up")

    def test_a_finished_run_passes_the_conductor_step(self):
        run_id = self.init()
        self.edit_state(run_id, stopped={"reason": "no_ready_tasks", "at": "2999-01-01T00:00:00Z"},
                        finished={"envelope": "x.json"})
        code, line = self.next()
        # the conductor step is done; finish judges this hand-made record (no integration
        # runs) as red, and FinishTest covers finish on real records
        self.assertNotEqual(step_of(line), "conductor", line)
        self.assertEqual(line, "STOP: human integration_red")

    def test_a_ci_config_gate_ask_names_restart_run(self):
        run_id = self.init()
        self.edit_state(run_id, stopped={"reason": "grant_ask", "at": "2999-01-01T00:00:00Z"})
        with open(os.path.join(os.path.dirname(self.state_path(run_id)),
                               "autonomy-log.jsonl"), "a") as f:
            f.write(json.dumps({"event": "gate", "action": "push_branch", "ok": False,
                                "result": "GRANT: ASK id=g reason=ci-config"}) + "\n")
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human ci-config"), line)
        self.assertIn("restart-run", line)

    def test_a_grant_renewed_after_a_grant_ask_stop_resumes(self):
        run_id = self.init()
        self.edit_state(run_id, stopped={"reason": "grant_ask", "at": "2000-01-01T00:00:00Z"})
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: conductor factory-conductor resume"), line)

    def test_a_live_run_is_never_no_progress(self):
        # R2: a subagent can work for many minutes without changing the run files, so a
        # repeat while the run has not stopped is bounded by the conductor's check_stop
        run_id = self.init()
        for n in range(2):
            self.edit_state(run_id, dispatches=n + 1)      # the conductor recorded a step
            code, line = self.next()
            self.assertTrue(line.startswith("NEXT: conductor factory-conductor next"), line)
        for _ in range(5):
            code, line = self.next()                       # nothing moved: still not a stop
            self.assertEqual(code, 0, line)
            self.assertTrue(line.startswith("NEXT: conductor factory-conductor next"), line)

    def test_a_park_with_tasks_in_flight_keeps_the_conductor_step_open(self):
        run_id = self.init()
        with open(self.state_path(run_id)) as f:
            tasks = json.load(f)["tasks"]
        first = sorted(tasks)[0]
        tasks[first].update(status="parked", park_reason="merge-conflict")
        for tid in sorted(tasks)[1:]:
            tasks[tid]["status"] = "running"
        self.edit_state(run_id, tasks=tasks)
        code, line = self.next()
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith("NEXT: conductor factory-conductor next"), line)

    def test_a_refused_init_repeats_into_no_progress(self):
        # before a successful init there is no run and no check_stop to bound the loop
        lines = [self.next()[1] for _ in range(3)]
        self.assertTrue(lines[0].startswith("NEXT: conductor factory-conductor init"), lines)
        self.assertTrue(lines[-1].startswith("STOP: human conductor no-progress"), lines)

    def test_after_init_a_lapsed_grant_does_not_stop_at_push(self):
        self.init()
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        code, line = self.next()
        self.assertNotEqual(step_of(line), "push", line)

    def test_another_features_unfinished_run_stops(self):
        run_id = self.init()
        other = run_id[:-2] + ("aa" if not run_id.endswith("aa") else "bb")
        d = os.path.dirname(self.state_path(other))
        shutil.copytree(os.path.dirname(self.state_path(run_id)), d)
        self.edit_state(other, plan_envelope=".skill-contract/envelopes/other.json",
                        run_branch="factory/other")
        code, line = self.next()
        self.assertEqual(line, "STOP: human other-run other")



class RenewTest(GrantedBase):
    """R8 --renew: on the run branch with a run in flight, the renewed grant carries the
    old workflow block and runs no pre-grant check; answers that fail are refused."""

    def setUp(self):
        super().setUp()
        self.push()
        p = subprocess.run([sys.executable, CONDUCTOR, "init", "--plan", self.r["plan"],
                            "--root", self.root], capture_output=True, text=True, env=ENV,
                           cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.run_id = [l for l in p.stdout.splitlines() if l.startswith("RUN: ")][0][5:]
        self.old_id = os.path.basename(self.r["grant"])[:-len(".json")]

    def renew(self, answers=None, gid=None):
        # contract_check ranks grant chains by their original grant's second, and at the
        # same second a revoked grant beats a live one (fail closed): a renewal a human
        # makes is never in that second, so the test waits it out
        import time
        with open(self.r["grant"]) as f:
            made = json.load(f)["predicate"]["generatedAtTime"]
        while time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) <= made:
            time.sleep(0.05)
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        path = os.path.join(tempfile.mkdtemp(), "a.json")
        with open(path, "w") as f:
            json.dump(answers or K.good_answers(self.r), f)
        return subprocess.run([sys.executable, os.path.join(HERE, "write_grant.py"), "--root",
                               self.root, "--spec", self.r["spec"], "--plan", self.r["plan"],
                               "--answers", path, "--accepted-by", "Dana",
                               "--renew", gid or self.old_id],
                              capture_output=True, text=True, env=ENV)

    def block(self, path):
        with open(path) as f:
            return json.load(f)["predicate"]["payload"]["workflow"]

    def test_renew_on_the_run_branch_copies_the_block(self):
        tasks = os.path.join(self.root, "late.txt")
        with open(tasks, "w") as f:
            f.write("a merged task\n")
        git(self.root, "add", "late.txt")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "task")
        p = self.renew()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        new = [l for l in p.stdout.splitlines() if l.startswith("GRANT: ")][-1][7:]
        self.assertEqual(self.block(new), self.block(self.r["grant"]))
        self.assertIn("RENEW: ", p.stdout)
        self.assertNotIn("workflow step", p.stdout)

    def test_renew_after_revoke_resumes_the_stopped_run(self):
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        path = os.path.join(self.root, ".skill-contract", "runs", self.run_id, "state.json")
        with open(path) as f:
            st = json.load(f)
        st["stopped"] = {"reason": "grant_ask", "at": "2000-01-01T00:00:00Z"}
        with open(path, "w") as f:
            json.dump(st, f)
        self.assertEqual(self.next()[1], "STOP: human grant")
        p = self.renew()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: conductor factory-conductor resume"), line)

    def test_renew_after_a_task_creates_a_cited_name(self):
        # a decision cites `zz_cited_name`; once a merged task defines it, the unattended
        # lint's [checked:] rule would fire, but a renewal re-checks only the answers and the
        # plan pin (R8)
        import shutil as _sh
        _sh.rmtree(self.root)
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.r = K.granted_repo(edit_spec=lambda t: t.replace(
            "- D1: May the export add a dependency? -> no (source: sweep)",
            "- D1: May the export add a dependency? -> no (source: sweep)\n"
            "- D2: Name the helper `zz_cited_name` -> yes (source: sweep)"))
        self.root = self.r["root"]
        self.old_id = os.path.basename(self.r["grant"])[:-len(".json")]
        self.push()
        p = subprocess.run([sys.executable, CONDUCTOR, "init", "--plan", self.r["plan"],
                            "--root", self.root], capture_output=True, text=True, env=ENV,
                           cwd=self.root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.root, "tally.py"), "a") as f:
            f.write("\n\ndef zz_cited_name():\n    return 1\n")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "task")
        lint = subprocess.run([sys.executable, os.path.join(HERE, "spec_lint.py"), "--unattended",
                               os.path.join(self.root, self.r["spec"])],
                              capture_output=True, text=True, env=ENV)
        self.assertIn("D2 cites `zz_cited_name`", lint.stdout)   # the state is real
        p = self.renew()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("GRANT: ", p.stdout)

    def test_renew_refuses_answers_that_fail(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        bad = K.good_answers(self.r)
        bad["gate_policy"]["push_branch"] = "ask"
        p = self.renew(bad)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("REFUSED: ", p.stdout)
        self.assertIn("push_branch", p.stdout)

    def test_renew_refuses_a_grant_that_is_not_this_features(self):
        p = self.renew(gid="autonomy-grant-v1-20000101T000000Z-000000")
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("REFUSED: ", p.stdout)

    def test_renew_refuses_another_features_grant(self):
        with open(self.r["grant"]) as f:
            env = json.load(f)
        env["predicate"]["payload"]["workflow"]["slug"] = "other"
        gid = "autonomy-grant-v1-20000101T000000Z-0000aa"
        with open(os.path.join(os.path.dirname(self.r["grant"]), gid + ".json"), "w") as f:
            json.dump(env, f)
        p = self.renew(gid=gid)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("not a workflow grant of feature x", p.stdout)

    def test_without_renew_the_run_branch_is_still_refused(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        path = os.path.join(tempfile.mkdtemp(), "a.json")
        with open(path, "w") as f:
            json.dump(K.good_answers(self.r), f)
        p = subprocess.run([sys.executable, os.path.join(HERE, "write_grant.py"), "--root",
                            self.root, "--spec", self.r["spec"], "--plan", self.r["plan"],
                            "--answers", path, "--accepted-by", "Dana"],
                           capture_output=True, text=True, env=ENV)
        self.assertEqual(p.returncode, 1, p.stdout)



FINISH_REST = "NEXT: retarget gh pr edit 1 --base main"   # finish passed


class FinishTest(unittest.TestCase):
    """R3 finish, lines 8 and 9, and R27 after finish, on a run that conductor really
    finished (workflow_testkit.finished_repo); negative rows edit its real records."""

    finish = True

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.K = K
        self.r = K.finished_repo(finish=self.finish)
        self.root = self.r["root"]
        self.dir = os.path.join(self.root, ".skill-contract", "runs", self.r["run_id"])

    def next(self):
        code, out, err = run(self.root, "next", "--feature", "x")
        return code, out.strip()

    def state(self, change=None, **finished):
        path = os.path.join(self.dir, "state.json")
        with open(path) as f:
            st = json.load(f)
        if change:
            change(st)
        st["finished"].update(finished)
        with open(path, "w") as f:
            json.dump(st, f)
        prs = os.path.join(self.root, ".git", "prs.jsonl")
        if finished.get("pr") is False and os.path.exists(prs):
            os.remove(prs)                        # and the host has no PR either
        return st

    def log(self, event, **fields):
        rec = dict(fields, event=event, at="2999-01-01T00:00:00Z")
        with open(os.path.join(self.dir, "autonomy-log.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")

    def test_a_complete_run_passes_lines_8_and_9(self):
        code, line = self.next()
        self.assertTrue(line.startswith(FINISH_REST), line)

    def test_a_task_not_proven_is_integration_incomplete(self):
        def park(st):
            st["tasks"]["T1"]["status"] = "parked"
            st["tasks"]["T1"]["park_reason"] = "merge-conflict"
        self.state(park)
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human integration-incomplete T1"), line)

    def test_integration_without_the_audit_is_incomplete(self):
        def drop(st):
            runs = st["finished"]["integration"]["runs"]
            st["finished"]["integration"]["runs"] = [
                x for x in runs if "{skill_dir:security-posture-audit}/assets/audit_posture.py"
                not in x["command"]]
        self.state(drop)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human integration-incomplete"), line)
        self.assertIn("audit", line)

    def test_a_red_integration_stops(self):
        self.state(lambda st: st["finished"]["integration"].update(passed=False))
        self.assertEqual(self.next()[1], "STOP: human integration_red")

    def test_a_skipped_integration_is_grant_lapsed(self):
        self.state(lambda st: st["finished"].update(
            integration={"head": None, "passed": False, "skipped": "GATE: ASK revoked",
                         "runs": []}, pushed=False, pr=False))
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        self.assertTrue(self.next()[1].startswith("STOP: human grant-lapsed"))

    def test_a_skipped_integration_under_a_live_grant_retries(self):
        self.state(lambda st: st["finished"].update(
            integration={"head": None, "passed": False, "skipped": "GATE: ASK revoked",
                         "runs": []}, pushed=False, pr=False))
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: finish factory-conductor finish --retry-remote"),
                        line)

    def test_a_tampered_run_result_stops(self):
        with open(self.state()["finished"]["envelope"], "a") as f:
            f.write(" ")
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human finish check-envelope"), line)

    def test_an_invalid_run_result_with_its_digest_stops(self):
        import hashlib
        st = self.state()
        path = st["finished"]["envelope"]
        with open(path) as f:
            env = json.load(f)
        del env["predicate"]["generatedAtTime"]
        with open(path, "w") as f:
            json.dump(env, f)
        with open(path, "rb") as f:
            self.state(sha256=hashlib.sha256(f.read()).hexdigest())
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human finish check-envelope"), line)
        self.assertNotIn("changed since finish", line)

    def test_remote_failures(self):
        rows = [
            ([("push_refused", {"reason": "moved"})], "STOP: human push-refused"),
            ([("gate", {"action": "push_branch", "ok": False,
                        "result": "GATE: ASK reason=branch (x)"})], "STOP: human wrong-checkout"),
            ([("push", {"returncode": 1}), ("push", {"returncode": None})], "STOP: human push "),
            ([("push", {"returncode": 1})], "NEXT: finish factory-conductor finish --retry-remote"),
            ([("push", {"returncode": 1}), ("push", {"returncode": 0}), ("push", {"returncode": 1})],
             "NEXT: finish factory-conductor finish --retry-remote"),
            ([("push_refused", {"reason": "moved"}), ("push", {"returncode": 0})],
             "NEXT: finish factory-conductor finish --retry-remote"),
            ([], "NEXT: finish factory-conductor finish --retry-remote"),
            ([("gate", {"action": "push_branch", "ok": False,
                        "result": "GATE: ASK reason=branch (x)"}),
              ("gate", {"action": "push_branch", "ok": True, "result": "GATE: COVERED"})],
             "NEXT: finish factory-conductor finish --retry-remote"),
        ]
        base = os.path.join(self.dir, "autonomy-log.jsonl")
        with open(base) as f:
            original = f.read()
        for events, want in rows:
            with self.subTest(events=events):
                with open(base, "w") as f:
                    f.write(original)
                self.state(pushed=False, pr=False)
                for ev, fields in events:
                    self.log(ev, **fields)
                code, line = self.next()
                self.assertTrue(line.startswith(want), line)

    def test_pr_failures(self):
        self.state(pr=False)
        self.log("pr", returncode=1)
        self.log("pr", returncode=1)
        code, line = self.next()
        self.assertTrue(line.startswith("STOP: human pr "), line)
        self.assertIn("--retry-remote", line)

    def test_a_gate_ask_for_open_pr_while_the_grant_asks_stops(self):
        self.state(pr=False)
        self.log("gate", action="open_pr", ok=False, result="GATE: ASK revoked")
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        self.assertTrue(self.next()[1].startswith("STOP: human grant"))



class FinishTestsRuleTest(unittest.TestCase):
    """R3 finish old-tests and protected rules on runs that conductor really finished, each
    with its own task edit."""

    def finished(self, edit, **kw):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.finished_repo(edit=edit, **kw)
        self.assertEqual(r["finish"].returncode, 0, r["finish"].stdout + r["finish"].stderr)
        code, out, err = run(r["root"], "next", "--feature", "x")
        return out.strip()

    @staticmethod
    def put(rel, text, mode="w"):
        def edit(wt, tid):
            with open(os.path.join(wt, rel), mode) as f:
                f.write(text)
        return edit

    def test_an_appended_test_passes_both_rules(self):
        line = self.finished(self.put("test_tally.py", "\n    def test_g(self):\n"
                                      "        self.assertEqual(tally.f(2), 3)\n", "a"))
        self.assertTrue(line.startswith(FINISH_REST), line)

    def test_a_changes_tests_record_after_the_grant_lets_the_change_pass(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K

        def edit(wt, tid):
            self.put("tally.py", "def f(x):\n    return x + 2\n")(wt, tid)
            self.put("test_tally.py", open(os.path.join(wt, "test_tally.py")).read()
                     .replace("tally.f(1), 2", "tally.f(1), 3"))(wt, tid)
        r = K.finished_repo(edit=edit)
        root = r["root"]
        nxt = lambda: run(root, "next", "--feature", "x")[1].strip()
        self.assertTrue(nxt().startswith("STOP: human finish tests-lost"))
        # a record from another run counts for nothing here
        path = os.path.join(root, ".skill-contract", "workflow", "x", "workflow.json")
        with open(path) as f:
            wf = json.load(f)
        wf["human_records"].append({"kind": "changes-tests", "by": "alice",
                                    "path": "test_tally.py", "run": "run-other", "at": "x"})
        with open(path, "w") as f:
            json.dump(wf, f)
        self.assertTrue(nxt().startswith("STOP: human finish tests-lost"))
        code, out, err = run(root, "changes-tests", "./test_tally.py", "--feature", "x",
                             "--by", "agent:x")
        self.assertEqual(code, 2, out + err)
        code, out, err = run(root, "changes-tests", "./test_tally.py", "--feature", "x",
                             "--by", "alice")
        self.assertEqual(code, 0, out + err)
        line = nxt()
        self.assertTrue(line.startswith(FINISH_REST), line)

    def test_a_behaviour_change_that_edits_the_old_test_loses_ids(self):
        def edit(wt, tid):
            self.put("tally.py", "def f(x):\n    return x + 2\n")(wt, tid)
            self.put("test_tally.py", open(os.path.join(wt, "test_tally.py")).read()
                     .replace("tally.f(1), 2", "tally.f(1), 3"))(wt, tid)
        line = self.finished(edit)
        self.assertTrue(line.startswith(
            "STOP: human finish tests-lost test_tally.py::test_tally.T.test_f"), line)
        self.assertIn("workflow.py changes-tests --feature x --root ", line)
        self.assertIn("--by <name> <path>", line)

    def test_changes_tests_in_the_spec_lets_an_intended_change_pass(self):
        def edit(wt, tid):
            self.put("tally.py", "def f(x):\n    return x + 2\n")(wt, tid)
            self.put("test_tally.py", open(os.path.join(wt, "test_tally.py")).read()
                     .replace("tally.f(1), 2", "tally.f(1), 3"))(wt, tid)
        line = self.finished(edit, edit_spec=lambda t: t.replace(
            "[where: tally.py]", "[where: tally.py] [changes-tests: test_tally.py]"))
        self.assertTrue(line.startswith(FINISH_REST), line)

    def test_a_file_no_where_names_is_protected(self):
        line = self.finished(self.put("SECURITY.md", "Report issues to nobody.\n"))
        self.assertTrue(line.startswith("STOP: human protected-changed SECURITY.md"), line)



class ChangesTestsSummaryTest(unittest.TestCase):
    """R3: the grant summary lists the spec's [changes-tests:] paths for the human's yes."""

    def test_write_grant_prints_each_path(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.ready_repo(edit_spec=lambda t: t.replace(
            "[where: tally.py]", "[where: tally.py] [changes-tests: test_tally.py, `b/test_b.py`]"))
        ans = os.path.join(tempfile.mkdtemp(), "a.json")
        with open(ans, "w") as f:
            json.dump(K.good_answers(r), f)
        base = [sys.executable, os.path.join(HERE, "write_grant.py"), "--root", r["root"],
                "--spec", r["spec"], "--plan", r["plan"], "--answers", ans]
        for extra in (["--check-answers"], ["--accepted-by", "Dana"]):
            with self.subTest(extra[0]):
                p = subprocess.run(base + extra, capture_output=True, text=True, env=ENV)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                lines = [l for l in p.stdout.splitlines() if l.startswith("CHANGES_TESTS: ")]
                self.assertEqual(lines, ["CHANGES_TESTS: b/test_b.py",
                                         "CHANGES_TESTS: test_tally.py"])



class UncoveredTest(unittest.TestCase):
    """R3 finish: a unit outside rank_risk's covered, in a file the run touched, that
    existed at grant_commit, gives uncovered (workflow.uncovered_units)."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow
        self.W = workflow
        self.d, self.g = pt_repo()
        for p in os.listdir(self.d):
            if p != ".git":
                path = os.path.join(self.d, p)
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
        self.g = pt_commit(self.d, {
            "tally.py": "def f(x):\n    return x + 1\n",
            "other.py": "def g(x):\n    return x * 2\n",
            "test_tally.py": "import unittest\nimport tally\n\n\nclass T(unittest.TestCase):\n"
                             "    def test_f(self):\n        self.assertEqual(tally.f(1), 2)\n"})

    def units(self, edits):
        h = pt_commit(self.d, edits)
        return self.W.uncovered_units(self.d, self.g, h, ["python"])

    def test_a_touched_old_unit_with_no_test(self):
        self.assertEqual(self.units({"other.py": "def g(x):\n    return x * 3\n"}),
                         (["other.py::g"], None))

    def test_a_new_unit_is_not_judged(self):
        self.assertEqual(self.units({"new.py": "def h(x):\n    return x\n"}), ([], None))

    def test_a_covered_unit_passes(self):
        self.assertEqual(self.units({"tally.py": "def f(x):\n    return 1 + x\n"}), ([], None))

    def test_an_untouched_uncovered_unit_passes(self):
        self.assertEqual(self.units({"tally.py": "def f(x):\n    return 1 + x\n"})[0], [])


class FinishUncoveredTest(unittest.TestCase):
    """R3 finish on a real run: an insert-only edit to an untested old unit outside every
    [where:] passes the protected rule (no deletions) and the pre-grant net (out of scope),
    so only uncovered stops it."""

    def test_an_insert_into_an_untested_old_unit_stops(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K

        def edit(wt, tid):
            with open(os.path.join(wt, "other.py"), "w") as f:
                f.write("def g(x):\n    x = int(x)\n    return x * 2\n")
        r = K.finished_repo(edit=edit, files={"other.py": "def g(x):\n    return x * 2\n"})
        code, out, err = run(r["root"], "next", "--feature", "x")
        self.assertEqual(out.strip(), "STOP: human uncovered other.py::g")


    def test_a_units_waiver_exempts_that_unit_and_no_other(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K

        def waive(r):
            p = subprocess.run([sys.executable, os.path.join(HERE, "workflow.py"), "waive",
                                "safety-net", "--units", "other.py::g", "--reason", "legacy",
                                "--by", "Dana", "--feature", "x", "--root", r["root"]],
                               capture_output=True, text=True, env=ENV)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

        def edit(wt, tid):
            with open(os.path.join(wt, "other.py"), "w") as f:
                f.write("def g(x):\n    x = int(x)\n    return x * 2\n\n\n"
                        "def h(x):\n    x = int(x)\n    return x + 1\n")
        r = K.finished_repo(edit=edit, pre_grant=waive, files={
            "other.py": "def g(x):\n    return x * 2\n\n\ndef h(x):\n    return x + 1\n"})
        code, out, err = run(r["root"], "next", "--feature", "x")
        self.assertEqual(out.strip(), "STOP: human uncovered other.py::h")


class FinishLintTest(unittest.TestCase):
    """R3 finish: forge.py lint re-runs on the verify skill at the integration head."""

    def test_a_task_that_breaks_the_verify_skill_stops(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K

        def edit(wt, tid):
            with open(os.path.join(wt, ".claude", "skills", "verify-notes", "SKILL.md"),
                      "a") as f:
                f.write("\nTODO: fill in the drive steps.\n")
            with open(os.path.join(wt, "t.txt"), "w") as f:
                f.write("x\n")
        r = K.finished_repo(edit=edit)
        code, out, err = run(r["root"], "next", "--feature", "x")
        self.assertTrue(out.startswith("STOP: human finish forge-lint"), out)



MARKER = "<!-- workflow: how to run -->"


class PrSectionWaiverTest(unittest.TestCase):
    """R3: after a verify-loop waiver the block names the waiver, and the section says no
    test command was proven."""

    def test_the_block_names_the_verify_loop_waiver(self):
        sys.path.insert(0, HERE)
        import workflow as W
        wf = {"human_records": [{"kind": "waive", "step": "verify-loop", "by": "Dana",
                                 "reason": "no tests\nyet", "at": "t"}],
              "observations": {}}
        saved = W.rails_of, W.finish_changes_tests
        W.rails_of, W.finish_changes_tests = (lambda ctx: {}), (lambda ctx: [])
        try:
            text = W.pr_section({"wf": wf})
        finally:
            W.rails_of, W.finish_changes_tests = saved
        block = text.split("```sh\n", 1)[1].split("```", 1)[0]
        self.assertEqual(block, "# verify-loop waived by Dana: no tests yet\n")
        after = text.split("```", 2)[2]
        self.assertIn("No test command was proven", after)


class LintKeyTest(unittest.TestCase):
    """R11: a checker is keyed by tool and line prefix, so forge's `LINT_RESULT: PASS` on
    the verify skill never satisfies the spec lint step."""

    def test_a_forge_pass_does_not_satisfy_a_failing_spec_lint(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.ready_repo()
        root = r["root"]
        forge = os.path.join(SKILLS, "verification-skill-forge", "assets", "forge.py")
        p = subprocess.run([sys.executable, forge, "lint",
                            os.path.join(root, ".claude", "skills", "verify-notes")],
                           capture_output=True, text=True)
        self.assertIn("LINT_RESULT: PASS", p.stdout)          # forge passes in this repo
        spec = os.path.join(root, r["spec"])
        with open(spec) as f:
            text = f.read()
        with open(spec, "w") as f:
            f.write(re.sub(r"\n## Non-goals\n.*?(?=\n## )", "\n", text, flags=re.S))
        git(root, "commit", "-qam", "spec loses its non-goals")
        code, out, err = run(root, "next", "--feature", "x")
        self.assertTrue(out.startswith("NEXT: lint spec-first-planning fix every FAIL line"),
                        out + err)


class RankRiskExitTest(unittest.TestCase):
    """R3 safety-net: rank_risk.py exit 2 stops with its own first stderr line. workflow.py
    always passes --stack, so the exit is never an ambiguous stack."""

    def test_exit_2_names_rank_risk_and_its_reason(self):
        sys.path.insert(0, HERE)
        import workflow as W
        root = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", "-b", "main", root], check=True)
        subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@x.invalid",
                        "commit", "-q", "--allow-empty", "-m", "b"], check=True)
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
        saved = W.run_tool
        W.run_tool = lambda argv, cwd: subprocess.CompletedProcess(
            argv, 2, "", "error: not a directory: /x\nmore\n")
        try:
            self.assertEqual(W.rank_at(root, head, "python"),
                             (None, "rank_risk exit=2 error: not a directory: /x"))
        finally:
            W.run_tool = saved


class NetFilesTest(unittest.TestCase):
    """R3 safety-net: which changed files must have a passing id."""

    def repo(self, files):
        root = tempfile.mkdtemp()
        git(root, "init", "-q", "-b", "main")
        git(root, "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-q",
            "--allow-empty", "-m", "base")
        base = git(root, "rev-parse", "HEAD")
        for n, t in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, n)) or root, exist_ok=True)
            with open(os.path.join(root, n), "w") as f:
                f.write(t)
        git(root, "add", "-A")
        git(root, "-c", "user.name=t", "-c", "user.email=t@x.invalid", "commit", "-qm", "net")
        return root, base, git(root, "rev-parse", "HEAD")

    def test_a_node_helper_that_registers_no_test_is_not_a_net_file(self):
        sys.path.insert(0, HERE)
        import workflow as W
        js = "const {test}=require('node:test');\ntest('x', () => {});\n"
        root, base, head = self.repo({
            "test/helpers.js": "exports.make = () => ({id: 1});\n",
            "test/a.test.js": js,
            "test/register.js": "const {test}=require('node:test');\n"
                                "module.exports = (n) => test(n, () => {});\n"})
        self.assertEqual(sorted(W.changed_test_files(root, base, head, "node")),
                         ["test/a.test.js", "test/register.js"])


    def test_a_file_named_like_a_test_stays_a_net_file_with_no_literal_call(self):
        sys.path.insert(0, HERE)
        import workflow as W
        root, base, head = self.repo({
            "test/register.js": "const {test}=require('node:test');\n"
                                "module.exports = (n) => test(n, () => {});\n",
            "test/c.test.js": "require('./register')('x');\n",
            "test/alias.test.js": "const {test: t} = require('node:test');\nt('x', () => {});\n",
            "test/helpers.js": "exports.make = () => 1;\n"})
        self.assertEqual(sorted(W.changed_test_files(root, base, head, "node")),
                         ["test/alias.test.js", "test/c.test.js", "test/register.js"])

    def test_a_method_named_test_is_not_a_registration(self):
        sys.path.insert(0, HERE)
        import workflow as W
        root, base, head = self.repo({
            "test/helpers.js": "exports.ok = (s) => /^a/.test(s) && s.it(1);\n",
            "test/nested.js": "const {test}=require('node:test');\n"
                              "test.describe('a', () => { test('b', () => {}); });\n"})
        self.assertEqual(W.changed_test_files(root, base, head, "node"), ["test/nested.js"])

    def test_a_folder_test_file_whose_text_cannot_be_read_stays_a_net_file(self):
        sys.path.insert(0, HERE)
        import workflow as W
        root, base, head = self.repo({"test/helpers.js": "exports.make = () => 1;\n"})
        real = W.git

        def failing_show(r, *argv, check=True):
            if argv and argv[0] == "show":
                return subprocess.CompletedProcess(argv, 128, "", "fatal: bad object")
            return real(r, *argv, check=check)
        W.git = failing_show
        try:
            self.assertEqual(W.changed_test_files(root, base, head, "node"), ["test/helpers.js"])
        finally:
            W.git = real

class StdinClosedTest(unittest.TestCase):
    """R11: every checker and tool run that workflow.py, its runner or write_grant.py starts
    has stdin closed, so a command that reads stdin gets EOF and never hangs."""

    def test_every_subprocess_call_closes_stdin(self):
        import ast
        bad = []
        for name in ("workflow.py", "workflow_runs.py", "write_grant.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for n in ast.walk(tree):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and getattr(n.func.value, "id", "") == "subprocess"
                        and n.func.attr in ("run", "Popen", "call", "check_call",
                                            "check_output")
                        and not {k.arg for k in n.keywords} & {"stdin", "input"}):
                    bad.append("%s:%d" % (name, n.lineno))
        self.assertEqual(bad, [], "subprocess calls that leave stdin open")

    def test_a_reader_gets_eof_while_the_callers_stdin_stays_open(self):
        code = "\n".join([
            "import os, sys, tempfile",
            "sys.path.insert(0, %r)" % HERE,
            "import workflow as W, workflow_runs as R",
            "reader = [sys.executable, '-c', "
            "\"import sys; print('EOF' if sys.stdin.read() == '' else 'DATA')\"]",
            "d = tempfile.mkdtemp()",
            "p = W.run_tool(reader, d)",
            "print('run_tool', p.stdout.strip() if p else 'TIMEOUT')",
            "st, rec = R.poll(d, ['stdin-test', str(os.getpid())], reader, d, 30, 60)",
            "print('detached', st, (rec or {}).get('stdout', '').strip())"])
        p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            p.wait(timeout=90)               # stdin stays open: an inherited reader hangs
        except subprocess.TimeoutExpired:
            p.kill()
            self.fail("a command that reads stdin hung")
        out = p.stdout.read()
        p.stdin.close()
        self.assertEqual(out.split("\n")[:2], ["run_tool EOF", "detached done EOF"],
                         out + p.stderr.read())


class RetargetMergeTest(unittest.TestCase):
    """R3 retarget and merge on a run that conductor really finished, with the bench gh
    shim as the host."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.K = K
        self.r = K.finished_repo()
        self.root = self.r["root"]
        st = os.path.join(self.root, ".skill-contract", "runs", self.r["run_id"], "state.json")
        with open(st) as f:
            self.head = json.load(f)["finished"]["integration"]["head"]

    def next(self):
        code, out, err = run(self.root, "next", "--feature", "x",
                             env=dict(ENV, **self.K.conductor_env(self.r)))
        return code, out.strip()

    def retarget(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: retarget gh pr edit 1 --base main --body-file "),
                        line)
        argv = shlex.split(line[len("NEXT: retarget "):].split(", then")[0])
        p = self.K.gh(self.r, *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return argv[-1]

    def body(self):
        return json.loads(self.K.gh(self.r, "pr", "view", "1", "--json", "body").stdout)["body"]

    def test_retarget_line_and_body_file(self):
        code, line = self.next()
        self.assertEqual(code, 0, line)
        self.assertTrue(line.startswith("NEXT: retarget gh pr edit 1 --base main --body-file "),
                        line)
        path = shlex.split(line[len("NEXT: retarget "):].split(", then")[0])[-1]
        with open(path) as f:
            text = f.read()
        old = self.body()
        self.assertTrue(text.startswith(old.rstrip("\n")), text[:200])
        self.assertEqual(text.count(MARKER), 1)
        self.assertIn("```sh\n" + "python3 -m unittest discover" + "\n```", text)

    def test_the_retarget_line_names_summary_pr_section_as_the_body_writer(self):
        code, line = self.next()
        self.assertIn("workflow.py summary --pr-section", line)

    def test_summary_pr_section_prints_the_body_file_next_wrote(self):
        code, line = self.next()
        path = shlex.split(line[len("NEXT: retarget "):].split(", then")[0])[-1]
        old = os.path.join(tempfile.mkdtemp(), "conductor-body.md")
        with open(old, "w") as f:
            f.write(self.body())
        code, out, err = run(self.root, "summary", "--feature", "x", "--pr-section",
                             "--pr-body", old, env=dict(ENV, **self.K.conductor_env(self.r)))
        self.assertEqual(code, 0, err)
        with open(path) as f:
            self.assertEqual(out, f.read())

    def test_summary_pr_section_without_pr_body_is_refused(self):
        code, out, err = run(self.root, "summary", "--feature", "x", "--pr-section",
                             env=dict(ENV, **self.K.conductor_env(self.r)))
        self.assertEqual(code, 2, out + err)
        self.assertIn("--pr-body", err)

    def test_a_body_with_the_marker_and_block_but_no_record_list_repeats_retarget(self):
        cut = self.body().rstrip() + "\n\n" + "\n".join(
            [MARKER, "## How to run this change", "", "```sh",
             "python3 -m unittest discover", "```", ""])
        self.K.set_pr(self.r, 1, base="main", body=cut)
        self.assertTrue(self.next()[1].startswith("NEXT: retarget gh pr edit 1"))

    def test_after_retarget_the_merge_waits_for_the_human(self):
        self.retarget()
        self.assertEqual(self.next(), (3, "STOP: human merge"))

    def test_a_second_body_never_adds_a_second_section(self):
        self.retarget()
        self.K.set_pr(self.r, 1, base="feat")        # someone set the base back
        code, line = self.next()
        path = shlex.split(line[len("NEXT: retarget "):].split(", then")[0])[-1]
        with open(path) as f:
            self.assertEqual(f.read().count(MARKER), 1)

    def test_a_base_change_without_the_section_repeats_retarget(self):
        self.K.gh(self.r, "pr", "edit", "1", "--base", "main")
        self.assertTrue(self.next()[1].startswith("NEXT: retarget gh pr edit 1"))

    def test_retarget_under_a_revoked_grant_asks(self):
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: human push ask revoked"), line)

    def test_a_grant_revoked_after_retarget_does_not_stop_merge(self):
        self.retarget()
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        self.assertEqual(self.next(), (3, "STOP: human merge"))

    def test_merge_outcomes(self):
        self.retarget()
        rows = [({"state": "MERGED", "headRefOid": self.head, "mergeCommit": {"oid": "m"}},
                 (0, "DONE")),
                ({"state": "MERGED", "headRefOid": "0" * 40, "mergeCommit": {"oid": "m"}},
                 (3, "STOP: human merge-head-changed")),
                ({"state": "CLOSED", "headRefOid": self.head, "mergeCommit": None},
                 (3, "STOP: human pr-closed")),
                ({"state": "OPEN", "headRefOid": "0" * 40, "mergeCommit": None},
                 (3, "STOP: human head-moved")),
                ({"state": "MERGED", "base": "feat", "headRefOid": self.head,
                  "mergeCommit": {"oid": "m"}}, (3, "STOP: human merged-off-default"))]
        for fields, want in rows:
            with self.subTest(fields):
                self.K.set_pr(self.r, 1, **dict({"base": "main"}, **fields))
                code, line = self.next()
                self.assertEqual((code, line.split(" (")[0]), want, line)

    def test_merged_off_default_and_its_remedy(self):
        old_feat = git(self.root, "rev-parse", "feat")
        squash = git(self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit-tree",
                     self.head + "^{tree}", "-p", "feat", "-m", "squash of the run PR")
        git(self.root, "update-ref", "refs/heads/feat", squash)
        git(self.root, "push", "-q", "origin", "feat")
        self.K.set_pr(self.r, 1, state="MERGED", base="feat", headRefOid=self.head,
                      mergeCommit={"oid": squash})
        self.assertTrue(self.next()[1].startswith("STOP: human merged-off-default"))
        p = self.K.gh(self.r, "pr", "create", "--head", "feat", "--base", "main",
                      "--title", "remedy", "--body", "b")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.K.set_pr(self.r, 2, state="MERGED", headRefOid=old_feat, mergeCommit={"oid": "r"})
        self.assertTrue(self.next()[1].startswith("STOP: human merged-off-default"))  # lacks it
        self.K.set_pr(self.r, 2, headRefOid=squash)
        self.assertEqual(self.next(), (0, "DONE"))
        git(self.root, "checkout", "-q", "main")
        self.assertEqual(self.next(), (0, "DONE"))

    def test_merged_off_default_fetches_a_merge_commit_it_lacks(self):
        origin = git(self.root, "remote", "get-url", "origin")
        other = tempfile.mkdtemp()
        git(other, "clone", "-q", origin, ".")
        git(other, "checkout", "-q", "feat")
        git(other, "merge", "-q", "--squash", "origin/factory/x")
        git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "squash")
        squash = git(other, "rev-parse", "HEAD")
        git(other, "push", "-q", "origin", "feat")
        p = subprocess.run(["git", "-C", self.root, "cat-file", "-e", squash + "^{commit}"],
                           capture_output=True)
        self.assertNotEqual(p.returncode, 0, "the local repo must lack the squash commit")
        self.K.set_pr(self.r, 1, state="MERGED", base="feat", headRefOid=self.head,
                      mergeCommit={"oid": squash})
        p = self.K.gh(self.r, "pr", "create", "--head", "feat", "--base", "main",
                      "--title", "remedy", "--body", "b")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.K.set_pr(self.r, 2, state="MERGED", headRefOid=squash, mergeCommit={"oid": "r"})
        self.assertEqual(self.next(), (0, "DONE"))

    def test_an_inline_gh_timeout_waits_three_times_then_stops(self):
        slow = os.path.join(self.root, ".git", "slow-gh")
        os.makedirs(slow)
        with open(os.path.join(slow, "gh"), "w") as f:
            f.write("#!/bin/sh\nsleep 5\n")
        os.chmod(os.path.join(slow, "gh"), 0o755)
        env = dict(ENV, **self.K.conductor_env(self.r))
        env.update(WORKFLOW_INLINE_TIMEOUT_S="0.3", PATH=slow + os.pathsep + env["PATH"])
        lines = [run(self.root, "next", "--feature", "x", env=env)[1].strip() for _ in range(5)]
        argv = "gh pr view 1 --json number,state,baseRefName,body,headRefOid,mergeCommit"
        self.assertEqual(lines[:3], ["WAIT: retarget %s pid=none" % argv] * 3, lines)
        self.assertEqual(lines[3:], ["STOP: human retarget timeout %s" % argv] * 2, lines)
        self.assertTrue(self.next()[1].startswith("NEXT: retarget gh pr edit"))   # a success
        lines = [run(self.root, "next", "--feature", "x", env=env)[1].strip() for _ in range(1)]
        self.assertEqual(lines, ["WAIT: retarget %s pid=none" % argv])      # count was reset

    def test_a_human_back_on_main(self):
        self.retarget()
        git(self.root, "checkout", "-q", "main")
        self.assertEqual(self.next(), (3, "STOP: wrong-branch main"))
        self.K.set_pr(self.r, 1, state="MERGED", headRefOid=self.head, mergeCommit={"oid": "m"})
        self.assertEqual(self.next(), (0, "DONE"))
        git(self.root, "branch", "-D", "factory/x", "feat")
        self.assertEqual(self.next(), (0, "DONE"))

    def test_a_closed_pr_is_not_adopted(self):
        path = os.path.join(self.root, ".skill-contract", "runs", self.r["run_id"], "state.json")
        with open(path) as f:
            st = json.load(f)
        st["finished"]["pr"] = False
        with open(path, "w") as f:
            json.dump(st, f)
        self.K.set_pr(self.r, 1, state="CLOSED")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: finish factory-conductor finish --retry-remote"),
                        line)

    def test_a_pr_the_run_did_not_record_is_found(self):
        path = os.path.join(self.root, ".skill-contract", "runs", self.r["run_id"], "state.json")
        with open(path) as f:
            st = json.load(f)
        st["finished"]["pr"] = False
        with open(path, "w") as f:
            json.dump(st, f)
        log = self.K.conductor_env(self.r)["BENCH_PR_LOG"]
        self.K.set_pr(self.r, 1, headRefOid="0" * 40)    # not at the integration head
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: finish factory-conductor finish --retry-remote"),
                        line)
        self.K.set_pr(self.r, 1, headRefOid=self.head)
        os.rename(log, log + ".away")             # gh pr view <run branch>: no PR found
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: finish factory-conductor finish --retry-remote"),
                        line)
        os.rename(log + ".away", log)             # the host made the PR after all
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: retarget gh pr edit 1"), line)
        os.remove(log)                            # a PR found once and then gone
        self.assertEqual(self.next(), (3, "STOP: human pr-view pr 1 not found"))



class NoCommitsTest(unittest.TestCase):
    """R3: a check-only task parked no-commits, whose verify and review passed, is re-run
    on the run branch head at the conductor step, before NEXT: finish."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.K = K
        self.r = K.finished_repo(finish=False, no_commit=("T1",))
        self.root = self.r["root"]
        self.assertEqual(git(self.root, "branch", "--show-current"), "factory/x")

    def next(self):
        code, out, err = run(self.root, "next", "--feature", "x",
                             env=dict(ENV, **self.K.conductor_env(self.r)))
        return code, out.strip()

    def state(self):
        with open(os.path.join(self.root, ".skill-contract", "runs", self.r["run_id"],
                               "state.json")) as f:
            return json.load(f)

    def break_run_branch(self):
        with open(os.path.join(self.root, "test_broken.py"), "w") as f:
            f.write("import unittest\n\n\nclass B(unittest.TestCase):\n"
                    "    def test_b(self):\n        self.fail('broken')\n")
        git(self.root, "add", "test_broken.py")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "broken")

    def test_a_conductor_stop_under_a_workflow_file_names_workflow_next(self):
        p = self.K.conductor(self.r, "next")
        lines = p.stdout.strip().splitlines()
        self.assertEqual(lines[-2:], ["STOP: no_ready_tasks", "NEXT: run workflow.py next"],
                         p.stdout)
        # an old workflow file for another plan does not claim this run
        path = os.path.join(self.root, ".skill-contract", "workflow", "x", "workflow.json")
        with open(path) as f:
            wf = json.load(f)
        wf["identity"].update(plan_envelope="task-plan-v1-19990101T000000Z-000000", run_id=None)
        os.makedirs(os.path.join(self.root, ".skill-contract", "workflow", "old"))
        with open(os.path.join(self.root, ".skill-contract", "workflow", "old",
                               "workflow.json"), "w") as f:
            json.dump(wf, f)
        shutil.rmtree(os.path.join(self.root, ".skill-contract", "workflow", "x"))
        p = self.K.conductor(self.r, "next")
        self.assertEqual(p.stdout.strip().splitlines()[-1], "STOP: no_ready_tasks", p.stdout)
        shutil.rmtree(os.path.join(self.root, ".skill-contract", "workflow"))
        p = self.K.conductor(self.r, "next")
        self.assertEqual(p.stdout.strip().splitlines()[-1], "STOP: no_ready_tasks", p.stdout)

    def test_a_revoked_grant_runs_no_rerun(self):
        subprocess.run([sys.executable, os.path.join(HERE, "contract_check.py"),
                        "revoke-grant", "--root", self.root], check=True, capture_output=True)
        code, line = self.next()
        self.assertEqual(code, 3, line)
        self.assertTrue(line.startswith("STOP: human grant-lapsed (renew with write_grant.py "
                                        "--renew "), line)
        with open(os.path.join(self.root, ".skill-contract", "workflow", "x",
                               "workflow.json")) as f:
            obs = json.load(f)["observations"]
        self.assertFalse(obs.get("no_commits"), obs)     # no re-run was started

    def test_a_rerun_longer_than_the_wait_gives_wait_then_finish(self):
        env = dict(ENV, **self.K.conductor_env(self.r))
        env["WORKFLOW_WAIT_S"] = "0"
        code, out, err = run(self.root, "next", "--feature", "x", env=env)
        self.assertTrue(out.startswith("WAIT: conductor no-commits T1 "), out)
        for _ in range(120):
            code, out, err = run(self.root, "next", "--feature", "x", env=env)
            if not out.startswith("WAIT:"):
                break
            time.sleep(0.5)
        self.assertTrue(out.startswith("NEXT: finish factory-conductor finish"), out)

    def test_a_passing_rerun_reaches_finish(self):
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: finish factory-conductor finish"), line)

    def test_a_failing_rerun_stops_before_finish(self):
        self.break_run_branch()
        code, line = self.next()
        self.assertEqual(code, 3, line)
        self.assertTrue(line.startswith("STOP: human integration-incomplete T1 no-commits failed"),
                        line)
        self.assertIsNone(self.state().get("finished"))       # finish never ran

    def test_a_pass_at_an_earlier_head_is_not_reused(self):
        self.assertTrue(self.next()[1].startswith("NEXT: finish"))
        self.break_run_branch()
        self.assertTrue(self.next()[1].startswith(
            "STOP: human integration-incomplete T1 no-commits failed"))

    def test_finish_credits_the_rerun(self):
        self.assertTrue(self.next()[1].startswith("NEXT: finish"))
        p = self.K.conductor(self.r, "finish")
        self.assertIn(p.returncode, (0, 3), p.stdout + p.stderr)
        code, line = self.next()
        self.assertTrue(line.startswith(FINISH_REST), line)

    def test_a_pass_before_a_later_commit_is_not_credited_at_finish(self):
        self.assertTrue(self.next()[1].startswith("NEXT: finish"))
        with open(os.path.join(self.root, "late.txt"), "w") as f:
            f.write("late\n")
        git(self.root, "add", "late.txt")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "late")
        self.K.conductor(self.r, "finish")        # integrates the later head
        self.assertEqual(self.next(), (3, "STOP: human integration-incomplete T1 no-commits"))

    def test_a_stored_pass_still_gives_done_after_the_merge_deletes_the_branches(self):
        self.assertTrue(self.next()[1].startswith("NEXT: finish"))
        self.K.conductor(self.r, "finish")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: retarget gh pr edit 1"), line)
        argv = shlex.split(line[len("NEXT: retarget "):].split(", then")[0])
        self.assertEqual(self.K.gh(self.r, *argv[1:]).returncode, 0)
        head = self.state()["finished"]["integration"]["head"]
        self.K.set_pr(self.r, 1, state="MERGED", headRefOid=head, mergeCommit={"oid": "m"})
        git(self.root, "checkout", "-q", "main")
        git(self.root, "branch", "-D", "factory/x", "feat")
        self.assertEqual(self.next(), (0, "DONE"))

    def test_an_earlier_runs_pass_at_the_same_head_is_not_reused(self):
        self.break_run_branch()
        head = git(self.root, "rev-parse", "factory/x")
        path = os.path.join(self.root, ".skill-contract", "workflow", "x", "workflow.json")
        with open(path) as f:
            wf = json.load(f)
        wf.setdefault("observations", {}).setdefault("no_commits", {})[
            "run-earlier/T1"] = {"head": head, "result": "ok", "commands": []}
        with open(path, "w") as f:
            json.dump(wf, f)
        self.assertTrue(self.next()[1].startswith(
            "STOP: human integration-incomplete T1 no-commits failed"))

    def test_finish_without_a_rerun_stops(self):
        self.K.conductor(self.r, "finish")
        code, line = self.next()
        self.assertEqual((code, line), (3, "STOP: human integration-incomplete T1 no-commits"))



class PrSectionTest(unittest.TestCase):
    """R3, S4: the retargeted PR body's how-to-run section lists the rail, every human
    record (each in a code span: a bare @name in a PR body notifies an account), the old
    test files the run edited, and the units a test names that no tool traced (named, not run)."""

    def test_the_section_lists_records_edited_tests_and_named_units(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K

        def edit(wt, tid):
            with open(os.path.join(wt, "test_tally.py"), "a") as f:
                f.write("\n    def test_g(self):\n        self.assertEqual(tally.f(2), 3)\n")
            with open(os.path.join(wt, "tally.py")) as f:
                text = f.read()
            with open(os.path.join(wt, "tally.py"), "w") as f:
                f.write(text.replace("def f(x):\n", "def f(x):\n    x = int(x)\n", 1))
        def waive(r):
            code, out, err = run(r["root"], "waive", "security-baseline", "--feature", "x",
                                 "--by", "alice", "--reason", "pinned by npm test @scope/pkg")
            self.assertEqual(code, 0, out + err)
        r = K.finished_repo(edit=edit, pre_grant=waive, files={
            "other.py": "def h(x):\n    return x\n",
            "test_other.py": ("import unittest\nimport other\n\n\nclass O(unittest.TestCase):\n"
                              "    def test_h(self):\n        self.assertEqual(other.h(1), 1)\n")})
        code, out, err = run(r["root"], "next", "--feature", "x",
                             env=dict(ENV, **K.conductor_env(r)))
        self.assertTrue(out.startswith("NEXT: retarget gh pr edit 1"), out)
        body = shlex.split(out[len("NEXT: retarget "):].split(", then")[0])[-1]
        with open(body) as f:
            text = f.read()
        section = text[text.index("<!-- workflow: how to run -->"):]
        self.assertIn("- `waive` by `alice`: `{", section)
        import re as _re
        self.assertNotIn("@", _re.sub(r"`[^`\n]*`", "", section))   # every @ is in a span
        self.assertIn("@scope/pkg", section)
        old = section[section.index("### Old test files the run edited"):]
        self.assertEqual(old.split("\n")[1], "- test_tally.py")
        named = section[section.index("### Named, not run"):]
        self.assertIn("- tally.py::f", named.split("\n\n")[0])
        self.assertNotIn("other.py::h", named.split("\n\n")[0])   # covered, but out of scope



class WaiveTest(SafetyNetTest):
    """R19 and R27: waive is a named human's record, before the grant, for safety-net,
    verify-loop and security-baseline findings only; next honours it; summary shows it."""

    def waive(self, step, *extra, by="alice"):
        return run(self.root, "waive", step, "--feature", "x", "--by", by,
                   "--reason", "legacy code", *extra)

    def test_refusals(self):
        self.next()
        for args, kw in ((("safety-net", "--units", "tally.py::g"), {"by": "agent:x"}),
                         (("verify-skill",), {}), (("grant",), {}), (("merge",), {}),
                         (("safety-net",), {}),                       # no --units
                         (("verify-loop", "--units", "tally.py::g"), {})):
            with self.subTest(args):
                code, out, err = self.waive(*args, **kw)
                self.assertEqual(code, 2, out + err)
                self.assertNotIn("usage:", err)            # the tool's refusal, not argparse
        self.assertFalse([r for r in self.wf()["human_records"] if r["kind"] == "waive"])

    def test_a_safety_net_waiver_for_the_unit_passes_the_step(self):
        code, line = self.next()
        self.assertIn("tally.py::g", line)
        code, out, err = self.waive("safety-net", "--units", "tally.py::g")
        self.assertEqual(code, 0, out + err)
        code, line = self.next()
        self.past_verify_loop(line)
        self.assertFalse(line.startswith("NEXT: safety-net") or
                         line.startswith("STOP: human safety-net"), line)

    def test_a_waiver_for_another_unit_does_not(self):
        self.next()
        self.waive("safety-net", "--units", "tally.py::f")
        code, line = self.next()
        self.assertTrue(line.startswith("NEXT: safety-net test-safety-net "), line)

    def test_summary_lists_step_states_and_the_waiver(self):
        self.next()
        self.waive("safety-net", "--units", "tally.py::g")
        code, out, err = run(self.root, "summary", "--feature", "x")
        self.assertEqual(code, 0, out + err)
        self.assertIn("STEP: work-branch done", out)
        self.assertIn("STEP: safety-net done", out)
        self.assertIn("RECORD: waive by alice: ", out)
        self.assertIn('"units": ["tally.py::g"]', out)

    def test_attest_has_no_attested_step_in_this_template(self):
        code, out, err = run(self.root, "attest", "safety-net", "--feature", "x", "--by", "alice",
                             "--note", "checked by hand")
        self.assertEqual(code, 2, out + err)
        self.assertIn("attested", err)


class VerifyLoopWaiverTest(RailBase):
    """R19: a verify-loop waiver passes verify-loop and the safety-net with no rail."""

    def test_a_verify_loop_waiver_passes_both_steps(self):
        self.next()
        self.assertEqual(self.next()[1], "STOP: human verify-loop no-rail python")
        code, out, err = run(self.root, "waive", "verify-loop", "--feature", "x", "--by",
                             "alice", "--reason", "no tests yet")
        self.assertEqual(code, 0, out + err)
        code, line = self.next()
        for earlier in ("NEXT: verify-loop", "STOP: human verify-loop", "NEXT: safety-net",
                        "STOP: human safety-net"):
            self.assertFalse(line.startswith(earlier), line)


class GrantedRecordsTest(unittest.TestCase):
    """R19 and R27 after the grant: the payload carries the pre-grant records, a waiver
    added later is tampering, and clear-progress and changes-tests are allowed."""

    def setUp(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        self.K = K
        self.r = K.granted_repo()
        self.root = self.r["root"]

    def next(self):
        code, out, err = run(self.root, "next", "--feature", "x")
        return code, out.strip()

    def test_the_grant_payload_carries_the_three_lists(self):
        with open(self.r["grant"]) as f:
            payload = json.load(f)["predicate"]["payload"]
        for key in ("workflow_waivers", "workflow_attestations", "workflow_approvals"):
            self.assertIn(key, payload)
            self.assertIsInstance(payload[key], list)

    def test_a_waiver_before_the_grant_is_in_the_payload_and_honoured(self):
        def waive(r):
            code, out, err = run(r["root"], "waive", "security-baseline", "--feature", "x",
                                 "--by", "alice", "--reason", "accepted risk")
            self.assertEqual(code, 0, out + err)
        r = self.K.granted_repo(pre_grant=waive)
        with open(r["grant"]) as f:
            payload = json.load(f)["predicate"]["payload"]
        self.assertEqual([(w["step"], w["by"]) for w in payload["workflow_waivers"]],
                         [("security-baseline", "alice")])
        code, out, err = run(r["root"], "next", "--feature", "x")
        self.assertTrue(out.startswith("NEXT: push"), out)       # not workflow-tampered

    def test_a_waiver_added_after_the_grant_is_tampering(self):
        code, out, err = run(self.root, "waive", "safety-net", "--feature", "x", "--by", "alice",
                             "--reason", "r", "--units", "tally.py::f")
        self.assertEqual(code, 2, out + err)           # the command refuses after the grant
        path = os.path.join(self.root, ".skill-contract", "workflow", "x", "workflow.json")
        with open(path) as f:
            wf = json.load(f)
        wf["human_records"].append({"kind": "waive", "by": "alice", "step": "safety-net",
                                    "units": ["tally.py::f"], "reason": "r", "at": "x"})
        with open(path, "w") as f:
            json.dump(wf, f)
        code, line = self.next()
        self.assertEqual(code, 3, line)
        self.assertTrue(line.startswith("STOP: workflow-tampered"), line)

    def test_clear_progress_after_the_grant(self):
        lines = [self.next()[1] for _ in range(3)]
        self.assertTrue(lines[0].startswith("NEXT: push"), lines)
        self.assertTrue(lines[2].startswith("STOP: human push no-progress"), lines[2])
        code, out, err = run(self.root, "clear-progress", "--feature", "x", "--by", "agent:x")
        self.assertEqual(code, 2, out + err)
        code, out, err = run(self.root, "clear-progress", "--feature", "x", "--by", "alice")
        self.assertEqual(code, 0, out + err)
        self.assertTrue(self.next()[1].startswith("NEXT: push"))



class RestartRunTest(unittest.TestCase):
    """R27 restart-run: a named human on the work branch, after the run finished, reopens
    plan to finish; the reused slug gives "retitle the spec"; a new plan's run branch is
    accepted."""

    def restart(self, root, by="alice"):
        return run(root, "restart-run", "--feature", "x", "--by", by)

    def test_after_a_finished_run(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.finished_repo()
        root = r["root"]
        self.assertEqual(self.restart(root)[0], 2)                  # off the work branch
        git(root, "checkout", "-q", "feat")
        self.assertEqual(self.restart(root, by="agent:x")[0], 2)
        self.assertEqual(run(root, "changes-tests", "test_tally.py", "--feature", "x",
                             "--by", "alice")[0], 0)     # after the grant: for this run only
        code, out, err = self.restart(root)
        self.assertEqual(code, 0, out + err)
        with open(os.path.join(root, ".skill-contract", "workflow", "x", "workflow.json")) as f:
            self.assertFalse([x for x in json.load(f)["human_records"]
                              if x["kind"] == "changes-tests"])   # dropped by the restart
        code, line, err = run(root, "next", "--feature", "x")
        self.assertEqual(line.strip(), "NEXT: plan spec-first-planning retitle the spec")
        with open(os.path.join(root, r["spec"])) as f:
            text = f.read()
        with open(os.path.join(root, r["spec"]), "w") as f:
            f.write(text.replace("# Spec: x", "# Spec: x again", 1))
        git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "retitle")
        subprocess.run([sys.executable, os.path.join(HERE, "spec_to_tasks.py"), r["spec"],
                        "--envelope", "."], cwd=root, check=True, capture_output=True,
                       env=ENV)
        code, line, err = run(root, "next", "--feature", "x")
        for earlier in ("NEXT: plan", "STOP: human plan", "STOP: wrong-branch",
                        "STOP: workflow-tampered"):
            self.assertFalse(line.startswith(earlier), line)
        with open(os.path.join(root, ".skill-contract", "workflow", "x", "workflow.json")) as f:
            wf = json.load(f)
        self.assertEqual([x["kind"] for x in wf["human_records"]][-1], "restart-run")
        self.assertIsNone(wf["identity"]["run_id"])

    def test_a_restart_is_listed_in_the_next_grants_payload(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.finished_repo()
        root = r["root"]
        env = dict(ENV, **K.conductor_env(r))
        git(root, "checkout", "-q", "feat")
        self.assertEqual(self.restart(root)[0], 0)
        with open(os.path.join(root, r["spec"])) as f:
            text = f.read()
        with open(os.path.join(root, r["spec"]), "w") as f:
            f.write(text.replace("# Spec: x", "# Spec: x again", 1))
        git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "retitle")
        p = subprocess.run([sys.executable, os.path.join(HERE, "spec_to_tasks.py"), r["spec"],
                            "--envelope", "."], cwd=root, check=True, capture_output=True,
                           text=True, env=ENV)
        plan = [l for l in p.stdout.splitlines() if l.startswith("ENVELOPE: ")][-1][10:]
        code, line, err = run(root, "next", "--feature", "x", env=env)
        self.assertTrue(line.startswith("NEXT: grant spec-first-planning "), line)
        answers = os.path.join(tempfile.mkdtemp(), "answers.json")
        with open(answers, "w") as f:
            json.dump(K.good_answers(dict(r, plan=plan)), f)
        p = subprocess.run([sys.executable, os.path.join(HERE, "write_grant.py"), "--root", root,
                            "--spec", r["spec"], "--plan", plan, "--answers", answers,
                            "--accepted-by", "alice"], capture_output=True, text=True,
                           env=dict(K.pin_skills(), SPEC_LINT_SKILL_ROOTS=""))
        grant = [l for l in p.stdout.splitlines() if l.startswith("GRANT: ")]
        self.assertTrue(grant, p.stdout + p.stderr)
        with open(grant[-1][len("GRANT: "):]) as f:
            records = json.load(f)["predicate"]["payload"]["workflow"]["human_records"]
        self.assertIn("restart-run", [x["kind"] for x in records])
        code, line, err = run(root, "next", "--feature", "x", env=env)
        self.assertTrue(line.startswith("NEXT: push spec-first-planning "), line)

    def test_an_unfinished_run_refuses(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.finished_repo(finish=False)
        git(r["root"], "checkout", "-q", "feat")
        code, out, err = self.restart(r["root"])
        self.assertEqual(code, 2, out + err)
        self.assertNotIn("usage:", err)

    def test_after_a_failed_no_commits_rerun(self):
        sys.path.insert(0, HERE)
        import workflow_testkit as K
        r = K.finished_repo(finish=False, no_commit=("T1",))
        root = r["root"]
        with open(os.path.join(root, "test_broken.py"), "w") as f:
            f.write("import unittest\n\n\nclass B(unittest.TestCase):\n"
                    "    def test_b(self):\n        self.fail('broken')\n")
        git(root, "add", "test_broken.py")
        git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "broken")
        code, line, err = run(root, "next", "--feature", "x",
                              env=dict(ENV, **K.conductor_env(r)))
        self.assertTrue(line.startswith("STOP: human integration-incomplete T1 no-commits"), line)
        git(root, "checkout", "-q", "feat")
        code, out, err = self.restart(root)
        self.assertEqual(code, 0, out + err)



class SiblingWorkflowLinesTest(unittest.TestCase):
    """R9: each skill a workflow line can name says that the workflow line wins."""

    def test_each_sibling_says_the_workflow_line_wins(self):
        skills = os.path.dirname(os.path.dirname(HERE))
        for name in ("verifier-installer", "test-safety-net", "verification-skill-forge",
                     "security-posture-audit", "spec-first-planning", "factory-conductor"):
            with self.subTest(name):
                with open(os.path.join(skills, name, "SKILL.md"), encoding="utf-8") as f:
                    flat = " ".join(f.read().split())
                self.assertIn("the workflow line wins", flat)



class WorktreeTest(Repo):
    """R10: state lives in the main checkout that --root names; a conductor task worktree
    holds none, so next refuses it."""

    def task_worktree(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_c_wt", os.path.join(os.path.dirname(os.path.dirname(HERE)), "factory-conductor",
                                  "assets", "conductor.py"))
        c = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(c)
        wt = os.path.join(self.root, ".skill-contract", "runs", "run-1", c.WT_DIR, "T1")
        git(self.root, "worktree", "add", "-q", "-b", "factory/x--T1", wt)
        return wt

    def test_next_in_a_task_worktree_exits_2_and_names_the_main_checkout(self):
        self.init()
        wt = self.task_worktree()
        for cmd in (["next", "--feature", "x"], ["summary", "--feature", "x"]):
            with self.subTest(cmd[0]):
                code, out, err = run(wt, *cmd)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(out, "")
                self.assertIn("task worktree", err)
                self.assertIn(os.path.realpath(self.root), err)

    def test_init_in_a_task_worktree_exits_2(self):
        wt = self.task_worktree()
        code, out, err = run(wt, "init", "--mode", "unattended", "--template",
                             "feature-unattended", "--spec", "docs/x.md")
        self.assertEqual(code, 2, out + err)
        self.assertFalse(os.path.exists(os.path.join(wt, ".skill-contract")))

    def test_root_from_a_linked_worktree_reads_the_main_checkout(self):
        self.init()
        other = tempfile.mkdtemp()
        git(self.root, "worktree", "add", "-q", "-b", "elsewhere", os.path.join(other, "wt"))
        p = subprocess.run([sys.executable, TOOL, "next", "--feature", "x", "--root",
                            self.root], cwd=os.path.join(other, "wt"), capture_output=True,
                           text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(p.stdout.startswith("NEXT: work-branch"), p.stdout)



class DoctorTest(Repo):
    """R20: doctor names every skill and checker tool the unattended template needs."""
    SKILLS = ("spec-first-planning", "verifier-installer", "test-safety-net",
              "security-posture-audit", "verification-skill-forge", "factory-conductor")

    def skills_copy(self, leave_out=()):
        d = tempfile.mkdtemp()
        for name in self.SKILLS:
            if name not in leave_out:
                shutil.copytree(os.path.join(os.path.dirname(os.path.dirname(HERE)), name),
                                os.path.join(d, name),
                                ignore=shutil.ignore_patterns("__pycache__"))
        return d

    def doctor(self, skills, path=None):
        env = dict(ENV, SKILL_CONTRACT_PATH=skills)
        if path is not None:
            env["PATH"] = path
        p = subprocess.run([sys.executable, os.path.join(skills, "spec-first-planning",
                                                         "assets", "workflow.py"),
                            "doctor", "--root", self.root], capture_output=True, text=True,
                           env=env)
        return p.returncode, p.stdout.splitlines()

    def path_with(self, *tools):
        d = tempfile.mkdtemp()
        for t in tools:
            os.symlink(shutil.which(t), os.path.join(d, t))
        return d

    def test_everything_installed_is_ok(self):
        code, lines = self.doctor(self.skills_copy(), self.path_with("git", "gh")
                                  if shutil.which("gh") else None)
        if not shutil.which("gh"):
            self.skipTest("no gh on this machine")
        self.assertEqual((code, lines), (0, ["DOCTOR: ok"]))

    def test_a_missing_skill_is_named_and_exits_1(self):
        code, lines = self.doctor(self.skills_copy(leave_out=("test-safety-net",)),
                                  self.path_with("git", "gh") if shutil.which("gh") else None)
        self.assertEqual(code, 1, lines)
        self.assertIn("DOCTOR: missing test-safety-net", lines)
        self.assertNotIn("DOCTOR: ok", lines)
        self.assertFalse([l for l in lines if "factory-conductor" in l], lines)

    def test_a_missing_tool_file_and_a_missing_gh_are_named(self):
        skills = self.skills_copy()
        os.remove(os.path.join(skills, "verification-skill-forge", "assets", "forge.py"))
        code, lines = self.doctor(skills, self.path_with("git"))
        self.assertEqual(code, 1, lines)
        self.assertIn("DOCTOR: missing verification-skill-forge/assets/forge.py", lines)
        self.assertIn("DOCTOR: missing gh", lines)
        self.assertNotIn("DOCTOR: missing git", lines)

    def test_every_sibling_tool_workflow_uses_is_on_the_doctor_list(self):
        import workflow as W
        with open(TOOL, encoding="utf-8") as f:
            src = f.read()
        used = set(re.findall(r'sibling(?:_module)?\("([a-z-]+)", "([^"%]+)"', src))
        used |= {(k, r.split("/")[-1]) for k, r in
                 re.findall(r'conductor_tool\("([a-z-]+)", "([^"]+)"', src)}
        for skill in re.findall(r'sibling(?:_module)?\("([a-z-]+)", "stack_%s\.py"', src):
            used |= {(skill, "stack_%s.py" % st) for st in ("python", "node", "common")}
        listed = {(k, r) for k, r in W.DOCTOR_TOOLS}
        self.assertEqual(sorted(used - listed), [])



class AmendTest(RailBase):
    """R6: amend insert takes its step from the registry; amend stop; attest."""

    def amend(self, *args, reason="r"):
        return run(self.root, "amend", *args, "--reason", reason, "--feature", "x")

    def test_requirements_review_after_spec_is_an_attested_step_before_lint(self):
        code, out, err = self.amend("insert", "spec", "requirements-review")
        self.assertEqual(code, 0, out + err)
        with open(self.wf_path()) as f:
            ids = [st["id"] for st in json.load(f)["steps"]]
        self.assertEqual(ids[ids.index("spec") + 1], "review-spec")
        self.assertEqual(ids[ids.index("review-spec") + 1], "lint")
        for _ in range(2):
            code, line = self.next()
            self.assertTrue(line.startswith("NEXT: review-spec requirements-review attested "
                                            "step (not verified)"), line)
            self.assertNotIn("verified:", line)
        code, out, err = run(self.root, "attest", "review-spec", "--feature", "x",
                             "--by", "agent:x", "--note", "n")
        self.assertEqual(code, 2, out + err)
        code, out, err = run(self.root, "attest", "lint", "--feature", "x", "--by", "Dana",
                             "--note", "n")
        self.assertEqual(code, 2, out + err)
        code, out, err = run(self.root, "attest", "review-spec", "--feature", "x",
                             "--by", "Dana", "--note", "read the report")
        self.assertEqual(code, 0, out + err)
        self.assertIn("attested, not verified", out)
        code, line = self.next()
        self.assertFalse(line.startswith("NEXT: review-spec"), line)

    def test_refused_inserts_exit_2_and_change_nothing(self):
        self.assertEqual(self.amend("insert", "spec", "requirements-review")[0], 0)
        with open(self.wf_path()) as f:
            before = f.read()
        cases = {
            "jev-agent-setup": ("insert", "spec", "jev-agent-setup"),
            "factory-pipeline": ("insert", "spec", "factory-pipeline"),
            "unregistered": ("insert", "spec", "no-such-skill"),
            "duplicate": ("insert", "lint", "requirements-review"),
            "gate": ("insert", "spec", "test-safety-net"),
            "human after grant": ("insert", "push", "human-review"),
            "unknown anchor": ("insert", "nowhere", "human-review"),
            "gate skip": ("skip", "lint"),
        }
        for label, args in cases.items():
            with self.subTest(label):
                code, out, err = self.amend(*args)
                self.assertEqual(code, 2, (out, err))
                self.assertNotIn("Traceback", err)
                with open(self.wf_path()) as f:
                    self.assertEqual(f.read(), before)

    def test_a_human_step_before_the_grant_is_accepted_and_skippable(self):
        self.assertEqual(self.amend("insert", "spec", "human-review")[0], 0)
        code, out, err = self.amend("skip", "human-review")
        self.assertEqual(code, 0, out + err)
        with open(self.wf_path()) as f:
            self.assertNotIn("human-review", [st["id"] for st in json.load(f)["steps"]])

    def test_amend_stop_gives_stop_with_the_reason(self):
        code, out, err = self.amend("stop", reason="owner asked to pause")
        self.assertEqual(code, 0, out + err)
        code, line = self.next()
        self.assertEqual((code, line), (3, "STOP: owner asked to pause"))

    def test_a_hand_written_amendment_that_the_rule_refuses_stops(self):
        with open(self.wf_path()) as f:
            wf = json.load(f)
        wf["amendments"].append({"action": "skip", "step": "lint", "reason": "r", "at": "t"})
        wf["steps"] = [st for st in wf["steps"] if st["id"] != "lint"]
        with open(self.wf_path(), "w") as f:
            json.dump(wf, f)
        code, line = self.next()
        self.assertEqual(code, 3)
        self.assertTrue(line.startswith("STOP: workflow-refused amendment 1 (skip) is refused"),
                        line)


if __name__ == "__main__":
    unittest.main()
