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
        ids = [c[0] for c in checks]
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
    for line in fails:
        print(line)
    print("BENCH_SELFTEST_RESULT: %s (%d tasks)" % ("FAIL" if fails else "PASS", len(tasks)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
