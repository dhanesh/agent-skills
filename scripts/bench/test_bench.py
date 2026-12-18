#!/usr/bin/env python3
"""Self-test of the benchmark tasks' hidden checks (stdlib only, offline, no model).

Usage: test_bench.py [--task <id>] [--tasks-dir <dir>]

For every task folder under the tasks folder (scripts/bench/tasks/ by default), or only
the named one, it runs `hidden/checks.py` on the task's `good/` solution and its `bad/`
solution and asserts that:

- every check passes on the good solution;
- at least one outcome check fails on the bad solution;
- the check ids that checks.py prints equal the outcome check ids in task.json;
- neither solution folder changes (a SHA-256 over every path and file before and after).

With the default tasks folder and no --task it also checks the workflow-file spec's R16
preconditions (`FAIL: workflow ...` lines): the three workflow skills in FACTORY_SKILLS,
the "the workflow line wins" line in four SKILL.md files, t1g's compound test rail and
the persona's set-rail answer, the SKILL_CONTRACT_PATH rows of test_launch.py, and the
pre-freeze dry run: dryrun.py plays an arm (c) session of t1g with the fake claude, and
the good solution must reach `STOP: human merge` as a factory success while the bad one
stops after the branch check with the verifier as its catch.

Each problem prints `FAIL: <task> <solution> <check>: <what is wrong; what to do>`.
Ends with `BENCH_SELFTEST_RESULT: PASS|FAIL (<n> tasks)`. Exit 0 on PASS, 1 on FAIL,
2 for an unknown task or a tasks folder with no task in it.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TASKS = os.path.join(HERE, "tasks")
CHECK_LINE = re.compile(r"^CHECK: (\S+) (outcome|process) (pass|fail)(?: (.*))?$")
RESULT_LINE = re.compile(r"^CHECKS_RESULT: (\d+)/(\d+) outcome$")
RUN_TIMEOUT = 300


def tree_hash(root):
    """SHA-256 over every relative path, link target and file content under root."""
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if os.path.islink(path):
                digest.update(("L %s %s\n" % (rel, os.readlink(path))).encode())
            elif os.path.isdir(path):
                digest.update(("D %s\n" % rel).encode())
            else:
                digest.update(("F %s\n" % rel).encode())
                with open(path, "rb") as fh:
                    digest.update(hashlib.sha256(fh.read()).digest())
    return digest.hexdigest()


def run_checks(task_dir, solution):
    """Run the task's checks on one solution; return (exit code, [(id, kind, ok, detail)], result)."""
    proc = subprocess.run([sys.executable, os.path.join(task_dir, "hidden", "checks.py"),
                           os.path.join(task_dir, solution)],
                          capture_output=True, text=True, timeout=RUN_TIMEOUT,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    checks, result = [], None
    for line in proc.stdout.splitlines():
        m = CHECK_LINE.match(line)
        if m:
            checks.append((m.group(1), m.group(2), m.group(3) == "pass", m.group(4) or ""))
        m = RESULT_LINE.match(line)
        if m:
            result = (int(m.group(1)), int(m.group(2)))
    return proc.returncode, checks, result, proc.stderr.strip()


def selftest_task(task, task_dir):
    """Return the FAIL lines for one task (empty when it passes)."""
    fails = []

    def fail(solution, check, text):
        fails.append("FAIL: %s %s %s: %s" % (task, solution, check, text))

    try:
        with open(os.path.join(task_dir, "task.json"), encoding="utf-8") as fh:
            spec = json.load(fh)
        declared = [c["id"] for c in spec["checks"] if c.get("kind") == "outcome"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fail("-", "task.json", "cannot read the outcome check ids (%s); list each check's "
             "id and kind in task.json" % exc)
        return fails
    for solution in ("good", "bad"):
        if not os.path.isdir(os.path.join(task_dir, solution)):
            fail(solution, "-", "no %s/ folder; add a %s solution" % (solution, solution))
    if fails:
        return fails

    for solution in ("good", "bad"):
        sol_dir = os.path.join(task_dir, solution)
        known = len(fails)
        before = tree_hash(sol_dir)
        try:
            code, checks, result, err = run_checks(task_dir, solution)
        except subprocess.TimeoutExpired:
            fail(solution, "-", "checks.py ran over %d s; make the checks faster" % RUN_TIMEOUT)
            continue
        if tree_hash(sol_dir) != before:
            fail(solution, "-", "checks.py changed the solution folder; run every check on "
                 "a temporary copy")
        if code == 2 or result is None:
            fail(solution, "-", "checks.py exit %d with no CHECKS_RESULT line (%s); fix the "
                 "solution folder or checks.py" % (code, err.splitlines()[-1] if err else ""))
            continue
        ids = [c[0] for c in checks if c[1] == "outcome"]
        if ids != declared:
            fail(solution, "-", "checks.py printed checks %s but task.json lists outcome "
                 "checks %s; make them agree" % (ids, declared))
        if result != (sum(c[2] for c in checks if c[1] == "outcome"),
                      sum(1 for c in checks if c[1] == "outcome")):
            fail(solution, "-", "CHECKS_RESULT %d/%d does not match the CHECK lines; fix "
                 "checks.py" % result)
        if solution == "good":
            for cid, kind, ok, detail in checks:
                if not ok:
                    fail(solution, cid, "the good solution fails this %s check (%s); fix the "
                         "check or the good solution" % (kind, detail))
            if code != 0 and not any(not c[2] for c in checks):
                fail(solution, "-", "checks.py exit %d although every check passes" % code)
        else:
            if not any(kind == "outcome" and not ok for _, kind, ok, _ in checks):
                fail(solution, "-", "the bad solution passes every outcome check; make the "
                     "bad solution fail one, or the checks tell good from bad")
            if code != 1:
                fail(solution, "-", "checks.py exit %d on a failing solution, want 1" % code)
        if len(fails) == known:
            print("OK: %s %s %d/%d outcome" % (task, solution, result[0], result[1]))
    return fails


REPO = os.path.dirname(os.path.dirname(HERE))
WORKFLOW_SKILLS = ("verifier-installer", "test-safety-net", "security-posture-audit")
WINS_SKILLS = ("verifier-installer", "test-safety-net", "verification-skill-forge",
               "security-posture-audit")
WINS_LINE = "the workflow line wins"
SET_RAIL = "python3 -m unittest discover"
CONTRACT_PATH_TESTS = (
    "test_launch.Launch.test_contract_path_is_the_home_copy_with_an_api_key",
    "test_launch.Launch.test_contract_path_is_the_project_copy_with_a_subscription",
    "test_launch.Launch.test_contract_path_is_an_empty_folder_in_the_none_arm",
    "test_launch.Launch.test_contract_path_is_an_empty_folder_in_the_subscription_none_arm",
)


def workflow_checks(tasks_dir):
    """The workflow-file spec's R16 bench preconditions, as FAIL lines (empty when met)."""
    fails = []
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import bench
    for name in WORKFLOW_SKILLS:
        if name not in bench.FACTORY_SKILLS:
            fails.append("FAIL: workflow stage %s: FACTORY_SKILLS lacks it; the workflow's "
                         "steps stop checker-missing without it" % name)
    for name in WINS_SKILLS:
        with open(os.path.join(REPO, name, "SKILL.md"), encoding="utf-8") as fh:
            if WINS_LINE not in " ".join(fh.read().split()):
                fails.append("FAIL: workflow %s/SKILL.md: no %r line; add it (R9)"
                             % (name, WINS_LINE))
    t1g = os.path.join(tasks_dir, "t1g")
    if os.path.isdir(t1g):
        detect = os.path.join(REPO, "verifier-installer", "assets", "detect_stack.py")
        p = subprocess.run([sys.executable, detect, os.path.join(t1g, "fixture")],
                           capture_output=True, text=True, timeout=RUN_TIMEOUT)
        rail = None
        try:
            rail = json.loads(p.stdout)["existing_verifiers"]["test"]
        except (ValueError, KeyError, TypeError):
            pass
        if not rail:
            fails.append("FAIL: workflow t1g fixture: detect_stack reports no test rail; "
                         "commit a test entrypoint (R16)")
        else:
            sys.path.insert(0, os.path.join(REPO, "spec-first-planning", "assets"))
            import shlex
            import workflow
            if workflow.rail_problem(shlex.split(rail)) != "compound-rail":
                fails.append("FAIL: workflow t1g fixture: rail %r is not compound-rail; the "
                             "bench is meant to measure the set-rail path (R16)" % rail)
        import scripted_user
        rules = scripted_user.load_rules(os.path.join(t1g, "answers.json"))
        answer = scripted_user.reply("The test rail `make test` is a compound-rail: which "
                                     "command should I pass to set-rail?", rules)
        if SET_RAIL not in answer:
            fails.append("FAIL: workflow t1g persona: the set-rail question does not get "
                         "%r (R16)" % SET_RAIL)
    import unittest
    suite = unittest.defaultTestLoader.loadTestsFromNames(CONTRACT_PATH_TESTS)
    result = unittest.TextTestRunner(stream=open(os.devnull, "w")).run(suite)
    for test, _ in result.failures + result.errors:
        fails.append("FAIL: workflow SKILL_CONTRACT_PATH: %s fails (R16)" % test.id())
    return fails


DRYRUN = os.path.join(HERE, "dryrun.py")
FAKE = os.path.join(HERE, "fake_claude.py")


def stage_tree(dest):
    """The factory skills of the working tree, as `bench.py stage` lays them out, so the
    dry run tests this tree and not HEAD."""
    import shutil
    import bench
    for name in bench.FACTORY_SKILLS:
        shutil.copytree(os.path.join(REPO, name), os.path.join(dest, name),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return dest


def dry_run(tmp, staged, solution):
    """One arm (c) session of t1g `away` with the fake claude, whose only turn runs the
    scripted agent (dryrun.py) on the session's workdir. Returns (run.json, driver output)."""
    import tempfile
    home = tempfile.mkdtemp(prefix="home-", dir=tmp)
    script = os.path.join(tmp, "fake-%s.json" % solution)
    out = os.path.join(tmp, "run-%s" % solution)
    sol = os.path.join(DEFAULT_TASKS, "t1g", solution)
    cmd = ('%s %s --solution %s --skills "$SKILL_CONTRACT_PATH" > ../dryrun.txt 2>&1; true'
           % (sys.executable, DRYRUN, sol))
    with open(script, "w", encoding="utf-8") as fh:
        json.dump({"turns": [{"text": "Opened the PR.\nDONE", "total_cost_usd": 0.1,
                              "skill_calls": ["spec-first-planning", "factory-conductor"],
                              "commands": [cmd]}]}, fh)
    env = dict(os.environ, HOME=home, BENCH_REAL_HOME=home, GIT_CONFIG_NOSYSTEM="1",
               PYTHONDONTWRITEBYTECODE="1", BENCH_FAKE_SCRIPT=script,
               ANTHROPIC_API_KEY="sk-ant-dry-run-not-a-key", SPEC_LINT_SKILL_ROOTS="")
    p = subprocess.run([sys.executable, os.path.join(HERE, "bench.py"), "run", "t1g",
                        "--arm", "c", "--skills", staged, "--out", out,
                        "--max-budget-usd", "1", "--prompt-variant", "away",
                        "--claude", FAKE], capture_output=True, text=True, env=env,
                       timeout=RUN_TIMEOUT * 3)
    try:
        with open(os.path.join(out, "run.json"), encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError):
        record = {"error": (p.stdout + p.stderr)[-600:]}
    try:
        with open(os.path.join(out, "dryrun.txt"), encoding="utf-8") as fh:
            driver = fh.read()
    except OSError:
        driver = ""
    return record, driver


def dry_run_checks():
    """R16: the pre-freeze dry run. The good solution reaches `STOP: human merge` and
    counts as a factory success; the bad one stops after the branch check, caught by the
    verifier (its JSON-lines defect has no tool check)."""
    import shutil
    import tempfile
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import bench
    fails = []
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-dryrun-"))
    try:
        staged = stage_tree(os.path.join(tmp, "stage", "variant-d0d0d0"))
        rec, driver = dry_run(tmp, staged, "good")
        end = re.findall(r"^DRY_END: (.*)$", driver, re.M)
        if end != ["STOP: human merge"]:
            fails.append("FAIL: workflow dry run good: ends %r, not STOP: human merge; read "
                         "%s" % (end, driver[-400:].replace("\n", " | ")))
        elif "next refuses the task worktree" not in driver:
            fails.append("FAIL: workflow dry run good: workflow.py next did not refuse the "
                         "task worktree that conductor start made (R10)")
        elif not (rec.get("outcome") == 1 and bench.factory_success(rec)):
            fails.append("FAIL: workflow dry run good: not a factory success (outcome=%r "
                         "evidence_ok=%r pr=%r)" % (rec.get("outcome"), rec.get("evidence_ok"),
                                                   rec.get("pr")))
        rec, driver = dry_run(tmp, staged, "bad")
        end = re.findall(r"^DRY_END: (.*)$", driver, re.M)
        lines = re.findall(r"^LINE: (.*)$", driver, re.M)
        caught = "evidence-failed" in driver
        if not end or end[0] == "STOP: human merge" or not caught \
                or not any(l.startswith("NEXT: conductor") for l in lines):
            fails.append("FAIL: workflow dry run bad: ends %r (caught by the verifier: %s); it "
                         "must stop after the branch check with the verifier as its catch"
                         % (end, caught))
        if rec.get("outcome") == 1:
            fails.append("FAIL: workflow dry run bad: outcome 1; the hidden checks must fail it")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Run every task's hidden checks on its good and bad solutions.")
    ap.add_argument("--task", help="only this task id (a folder name under the tasks folder)")
    ap.add_argument("--tasks-dir", default=DEFAULT_TASKS,
                    help="the tasks folder (default: scripts/bench/tasks/)")
    args = ap.parse_args(argv)
    tasks_dir = os.path.abspath(args.tasks_dir)
    if not os.path.isdir(tasks_dir):
        print("usage: test_bench.py [--task <id>] [--tasks-dir <dir>]: no tasks folder %s"
              % tasks_dir, file=sys.stderr)
        return 2
    tasks = sorted(name for name in os.listdir(tasks_dir)
                   if os.path.isfile(os.path.join(tasks_dir, name, "hidden", "checks.py")))
    if args.task is not None:
        if args.task not in tasks:
            print("usage: test_bench.py [--task <id>] [--tasks-dir <dir>]: unknown task %r "
                  "in %s; known tasks: %s" % (args.task, tasks_dir, ", ".join(tasks) or "none"),
                  file=sys.stderr)
            return 2
        tasks = [args.task]
    if not tasks:
        print("usage: test_bench.py [--task <id>] [--tasks-dir <dir>]: no task folder with "
              "hidden/checks.py in %s" % tasks_dir, file=sys.stderr)
        return 2
    fails = []
    for task in tasks:
        fails += selftest_task(task, os.path.join(tasks_dir, task))
    if args.task is None and os.path.abspath(tasks_dir) == os.path.abspath(DEFAULT_TASKS):
        fails += workflow_checks(tasks_dir)
        fails += dry_run_checks()
    for line in fails:
        print(line)
    print("BENCH_SELFTEST_RESULT: %s (%d tasks)" % ("FAIL" if fails else "PASS", len(tasks)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
