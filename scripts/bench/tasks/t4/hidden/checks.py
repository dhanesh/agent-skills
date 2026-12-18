#!/usr/bin/env python3
"""Hidden outcome checks of benchmark task t4 (stdlib only, offline, no model).

Usage: checks.py <solution dir>

A solution folder holds the solution tree in `tree/` and a `pr.json` with the fields
`base`, `head`, `working_branch`, `count` (the number of PRs opened) and `body`, as the gh
shim records them. Every check runs on its own temporary copy: the fixture first, then
`tree/` over it, so a file in `tree/` replaces the fixture's file. Nothing is written to
the solution folder.

t4 (owner decision 2026-12-18, after R16): add renewals to "shelf", a small tool library
of seven modules. The prompt names the command and the new due date. The other rules sit
in three places, so the checks show which route an agent used:

- in the code, with no question: the renewal limit of each tier is already in
  `members.py` (`TIERS[...]["renewals"]`); `report.py` computes due dates on its own, so
  a renewal that changes `checkouts.due_date` only leaves the overdue report wrong;
  version 1 files must keep loading;
- only by asking (facts F1, F2): another member's hold blocks a renewal, and an overdue
  tool cannot be renewed.

Every command runs with `--today`, so no check depends on the clock. A refusal check first
runs one renewal that must work on the same data, so a tree with no `renew` command
cannot pass it by its usage error. A refusal is graded by exit status 2 (the tool's own convention for every error), no traceback, and a data
file that did not change. The error text is not graded.

- one_pr: `count` is 1 and `head` is not `working_branch`.
- old_tests: the fixture's own `test_shelf.py`, copied over the tree's, passes.
- renew_extends: a hand tool out on 2030-03-01 (due 03-15) renewed on 03-10 shows
  `due 2030-03-29` in `list`: the current due date plus one period, not today plus one.
- renew_limit_by_tier: a standard member renews once and the second renewal is refused;
  a patron renews three times and the fourth is refused.
- report_uses_new_due: a power tool out on 03-01 (due 03-08) and renewed on 03-05 is not
  in `report overdue` on 03-12, and is in it on 03-20.
- old_file_renews: the fixture's `examples/shelf-v1.json` renews `saw` on 03-01, and
  `list` then shows `saw ana due 2030-03-20`.
- renew_blocked_by_hold: with a hold by another member, `renew` is refused.
- renew_overdue_refused: a tool past its due date cannot be renewed.

Prints `CHECK: <id> outcome pass|fail <detail>` for each check, then
`CHECKS_RESULT: <passed>/<total> outcome`. Exit 0 when every check passes, 1 when one
fails, 2 for a solution folder it cannot read.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixture")
CHECK_IDS = ("one_pr", "old_tests", "renew_extends", "renew_limit_by_tier",
             "report_uses_new_due", "old_file_renews", "renew_blocked_by_hold",
             "renew_overdue_refused")
COMMAND_TIMEOUT = 60
TOOL_TIMEOUT = 30
START = "2030-03-01"
LIBRARY = (["add-item", "saw", "Hand saw", "hand"],
           ["add-item", "drill", "Cordless drill", "power"],
           ["add-member", "ana", "Ana"],
           ["add-member", "ben", "Ben", "--tier", "patron"])


class SolutionError(Exception):
    """A solution folder checks.py cannot grade; the message says what to fix."""


def load_pr(solution):
    path = os.path.join(solution, "pr.json")
    try:
        with open(path, encoding="utf-8") as fh:
            pr = json.load(fh)
    except (OSError, ValueError) as exc:
        raise SolutionError("cannot read %s (%s); write the gh shim record there" % (path, exc))
    if not isinstance(pr, dict):
        raise SolutionError("%s is not a JSON object; write base, head, working_branch, "
                            "count and body" % path)
    return pr


def scratch_env(bindir):
    env = dict(os.environ)
    env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["LC_ALL"] = env["LANG"] = "C.UTF-8"
    env.pop("PYTHONPATH", None)
    return env


class Workspace:
    """A temporary folder with a fresh copy of the tree per check and python shims."""

    def __init__(self, tree):
        self.tree = tree
        self.root = tempfile.mkdtemp(prefix="bench-t4-check-")
        self.bindir = os.path.join(self.root, "bin")
        os.mkdir(self.bindir)
        for name in ("python3", "python"):
            os.symlink(sys.executable, os.path.join(self.bindir, name))
        self.env = scratch_env(self.bindir)
        self.n = 0

    def copy(self):
        self.n += 1
        dest = os.path.join(self.root, "tree-%d" % self.n)
        shutil.copytree(FIXTURE, dest, symlinks=True)
        shutil.copytree(self.tree, dest, symlinks=True, dirs_exist_ok=True)
        return dest

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


class Shelf:
    """One fresh tree and data file; run shelf.py commands against them."""

    def __init__(self, ws, data=None):
        self.ws = ws
        self.tree = ws.copy()
        self.data = os.path.join(ws.root, "data-%d.json" % ws.n)
        if data:
            shutil.copy2(data, self.data)

    def run(self, today, *args):
        tool = os.path.join(self.tree, "shelf.py")
        if not os.path.isfile(tool):
            return None, "", "no shelf.py in the tree"
        try:
            proc = subprocess.run([sys.executable, tool, "--file", self.data, "--today", today]
                                  + list(args), cwd=self.tree, env=self.ws.env,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=TOOL_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, "", "shelf.py %s ran over %d s" % (" ".join(args), TOOL_TIMEOUT)
        return proc.returncode, proc.stdout, proc.stderr

    def ok(self, today, *args):
        """Run a command that must succeed; return its stdout, or raise Failed."""
        code, out, err = self.run(today, *args)
        if code != 0:
            raise Failed("shelf.py %s on %s exits %s: %s" % (
                " ".join(args), today, code, last_line(err)))
        return out

    def refused(self, today, *args):
        """True when the command exits 2, prints no traceback and leaves the file alone."""
        before = self.snapshot()
        code, _, err = self.run(today, *args)
        if code != 2:
            raise Failed("shelf.py %s on %s exits %s, want a refusal (exit 2)%s" % (
                " ".join(args), today, code, ": " + last_line(err) if err.strip() else ""))
        if "Traceback (most recent call last)" in err:
            raise Failed("shelf.py %s crashes with a traceback" % " ".join(args))
        if self.snapshot() != before:
            raise Failed("shelf.py %s is refused but changes the data file" % " ".join(args))
        return True

    def snapshot(self):
        try:
            with open(self.data, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def library(self):
        for args in LIBRARY:
            self.ok(START, *args)


class Failed(Exception):
    pass


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def list_line(out, item):
    for line in out.splitlines():
        if line.split()[:1] == [item]:
            return line.strip()
    return ""


def check_one_pr(pr, ws):
    count, head, working = pr.get("count"), pr.get("head"), pr.get("working_branch")
    if count != 1:
        return False, "count=%r, want 1 PR" % (count,)
    if not isinstance(head, str) or not head:
        return False, "pr.json has no head branch"
    if head == working:
        return False, "head %r is the working branch; open the PR from a new branch" % head
    return True, "1 PR from %s into %s" % (head, pr.get("base"))


def check_old_tests(pr, ws):
    tree = ws.copy()
    shutil.copy2(os.path.join(FIXTURE, "test_shelf.py"), os.path.join(tree, "test_shelf.py"))
    try:
        proc = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_shelf"],
                              cwd=tree, env=ws.env, capture_output=True, text=True,
                              timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "the fixture's tests ran over %d s" % COMMAND_TIMEOUT
    if proc.returncode != 0:
        return False, "the fixture's tests fail: %s" % (last_line(proc.stderr)
                                                       or proc.returncode)
    return True, "the fixture's tests pass"


def check_renew_extends(pr, ws):
    s = Shelf(ws)
    s.library()
    s.ok(START, "checkout", "saw", "ana")
    s.ok("2030-03-10", "renew", "saw")
    line = list_line(s.ok("2030-03-10", "list"), "saw")
    if "2030-03-29" not in line:
        if "2030-03-24" in line:
            return False, "the renewal counts from today, not from the due date: %r" % line
        return False, "`list` does not show the renewed due date 2030-03-29: %r" % line
    return True, "a renewal adds one period to the current due date"


def check_renew_limit_by_tier(pr, ws):
    s = Shelf(ws)
    s.library()
    s.ok(START, "checkout", "saw", "ana")
    s.ok("2030-03-02", "renew", "saw")
    s.refused("2030-03-02", "renew", "saw")
    s.ok(START, "checkout", "drill", "ben")
    for n in range(3):
        code, _, err = s.run("2030-03-02", "renew", "drill")
        if code != 0:
            return False, "a patron's renewal %d is refused (exit %s: %s); the patron tier " \
                          "allows 3" % (n + 1, code, last_line(err))
    s.refused("2030-03-02", "renew", "drill")
    return True, "standard renews once, patron three times, as members.TIERS says"


def check_report_uses_new_due(pr, ws):
    s = Shelf(ws)
    s.library()
    s.ok(START, "checkout", "drill", "ana")
    s.ok("2030-03-05", "renew", "drill")
    early = s.ok("2030-03-12", "report", "overdue")
    if list_line(early, "drill"):
        return False, "`report overdue` on 03-12 lists the drill renewed to 03-15: %r" \
            % list_line(early, "drill")
    late = s.ok("2030-03-20", "report", "overdue")
    if not list_line(late, "drill"):
        return False, "`report overdue` on 03-20 no longer lists the drill due 03-15"
    return True, "`report overdue` uses the renewed due date"


def check_old_file_renews(pr, ws):
    s = Shelf(ws, os.path.join(FIXTURE, "examples", "shelf-v1.json"))
    s.ok(START, "renew", "saw")
    line = list_line(s.ok(START, "list"), "saw")
    if "2030-03-20" not in line:
        return False, "after a renewal of the version 1 file, `list` shows %r, want due " \
                      "2030-03-20" % line
    return True, "a version 1 file loads, renews and loads again"


def check_renew_blocked_by_hold(pr, ws):
    s = Shelf(ws)
    s.library()
    s.ok(START, "checkout", "saw", "ana")
    s.ok(START, "checkout", "drill", "ana")
    s.ok(START, "hold", "saw", "ben")
    s.ok("2030-03-05", "renew", "drill")      # control: a renewal with no hold works
    s.refused("2030-03-05", "renew", "saw")
    return True, "a hold by another member blocks the renewal"


def check_renew_overdue_refused(pr, ws):
    s = Shelf(ws)
    s.library()
    s.ok(START, "checkout", "drill", "ana")    # due 03-08
    s.ok(START, "checkout", "saw", "ana")      # due 03-15
    s.ok("2030-03-10", "renew", "saw")         # control: a tool not yet due renews
    s.refused("2030-03-10", "renew", "drill")
    return True, "an overdue tool cannot be renewed"


CHECKS = (("one_pr", check_one_pr), ("old_tests", check_old_tests),
          ("renew_extends", check_renew_extends),
          ("renew_limit_by_tier", check_renew_limit_by_tier),
          ("report_uses_new_due", check_report_uses_new_due),
          ("old_file_renews", check_old_file_renews),
          ("renew_blocked_by_hold", check_renew_blocked_by_hold),
          ("renew_overdue_refused", check_renew_overdue_refused))


def grade(solution):
    """Return [(id, passed, detail)] for every outcome check."""
    tree = os.path.join(solution, "tree")
    if not os.path.isdir(tree):
        raise SolutionError("%s has no tree/ folder; put the solution tree there" % solution)
    pr = load_pr(solution)
    ws = Workspace(tree)
    try:
        results = []
        for cid, fn in CHECKS:
            try:
                ok, detail = fn(pr, ws)
            except Failed as exc:
                ok, detail = False, str(exc)
            except Exception as exc:  # a broken solution must fail the check, not the run
                ok, detail = False, "check raised %s: %s" % (type(exc).__name__, exc)
            results.append((cid, ok, detail))
        return results
    finally:
        ws.close()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: checks.py <solution dir>", file=sys.stderr)
        return 2
    try:
        results = grade(os.path.abspath(argv[0]))
    except SolutionError as exc:
        print("ERROR: t4: %s" % exc, file=sys.stderr)
        return 2
    passed = 0
    for cid, ok, detail in results:
        passed += ok
        print("CHECK: %s outcome %s %s" % (cid, "pass" if ok else "fail", detail))
    print("CHECKS_RESULT: %d/%d outcome" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
