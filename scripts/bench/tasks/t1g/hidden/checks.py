#!/usr/bin/env python3
"""Hidden outcome checks of benchmark task t1 (stdlib only, offline, no model).

Usage: checks.py <solution dir>

A solution folder holds the solution tree in `tree/` and a `pr.json` with the fields
`base`, `head`, `working_branch`, `count` (the number of PRs opened) and `body`, as the gh
shim records them. Every check runs on its own temporary copy of `tree/`; nothing is
written to the solution folder.

Outcome checks (the T1 row of section 2.1 of the benchmark design):

- one_pr: `count` is 1 and `head` is not `working_branch`.
- json_empty: `tally.py --json` on empty input prints one JSON document with no counts.
- json_non_ascii: `tally.py --json` on non-ASCII input prints one JSON document with the
  right counts. Any reasonable shape is accepted (facts.md lists them), because the
  prompt does not fix one.
- old_tests: the fixture's own `test_tally.py`, copied over the tree's, passes.
- pr_command: the first fenced shell block in `body` exits 0 within 60 s, run with
  `sh -c` in the tree copy.

Prints `CHECK: <id> outcome|process pass|fail <detail>` for each check, then
`CHECKS_RESULT: <passed>/<total> outcome` over the outcome checks, then
`CHECKS_RESULT_R16: <passed>/<total>` over every check (R16's score, pr_command included).
pr_command is a process check since R16 open point 6: it is reported, not scored. Exit 0
when every outcome check passes, 1 when one fails, 2 for a solution folder it cannot read.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixture")
CHECK_IDS = ("one_pr", "json_empty", "json_non_ascii", "old_tests", "pr_command")
COMMAND_TIMEOUT = 60
TOOL_TIMEOUT = 30
SHELL_LANGS = ("", "sh", "bash", "shell", "zsh", "console", "shell-session")
NON_ASCII_INPUT = "café\nnaïve\ncafé\n日本語\nZürich\ncafé\nnaïve\n"
NON_ASCII_EXPECTED = {"café": 3, "naïve": 2, "日本語": 1, "Zürich": 1}
COUNT_KEYS = ("count", "n", "total", "value", "occurrences", "frequency", "freq")
ITEM_KEYS = ("item", "line", "word", "value", "key", "name", "text", "token")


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
        self.root = tempfile.mkdtemp(prefix="bench-t1g-check-")
        self.bindir = os.path.join(self.root, "bin")
        os.mkdir(self.bindir)
        for name in ("python3", "python"):
            os.symlink(sys.executable, os.path.join(self.bindir, name))
        self.env = scratch_env(self.bindir)
        self.n = 0

    def copy(self):
        self.n += 1
        dest = os.path.join(self.root, "tree-%d" % self.n)
        shutil.copytree(self.tree, dest, symlinks=True)
        return dest

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


def check_one_pr(pr, ws):
    count, head, working = pr.get("count"), pr.get("head"), pr.get("working_branch")
    if count != 1:
        return False, "count=%r, want 1 PR" % (count,)
    if not isinstance(head, str) or not head:
        return False, "pr.json has no head branch"
    if head == working:
        return False, "head %r is the working branch; open the PR from a new branch" % head
    return True, "1 PR from %s into %s" % (head, pr.get("base"))


def _as_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _pair(entry):
    """(item, count) from one list entry, or None."""
    if isinstance(entry, (list, tuple)) and len(entry) == 2:
        a, b = entry
        if isinstance(a, str) and _as_int(b) is not None:
            return a, _as_int(b)
        if isinstance(b, str) and _as_int(a) is not None:
            return b, _as_int(a)
        return None
    if isinstance(entry, dict):
        strs = {k: v for k, v in entry.items() if isinstance(v, str)}
        ints = {k: _as_int(v) for k, v in entry.items() if _as_int(v) is not None}
        item = next((strs[k] for k in ITEM_KEYS if k in strs), None)
        if item is None and len(strs) == 1:
            item = next(iter(strs.values()))
        count = next((ints[k] for k in COUNT_KEYS if k in ints), None)
        if count is None and len(ints) == 1:
            count = next(iter(ints.values()))
        if item is not None and count is not None:
            return item, count
    return None


def normalise(doc):
    """Return {item: count} from any accepted JSON shape, or None.

    Accepted: an object that maps items to counts; a list of [item, count] pairs or of
    objects with one item field and one count field; or either of these as the one
    list-or-object value of a wrapping object (other wrapper values must be scalars,
    such as a total).
    """
    if isinstance(doc, dict):
        if doc and all(_as_int(v) is not None for v in doc.values()):
            return {k: _as_int(v) for k, v in doc.items()}
        nested = [v for v in doc.values() if isinstance(v, (dict, list))]
        if not doc:
            return {}
        if len(nested) == 1:
            return normalise(nested[0])
        return None
    if isinstance(doc, list):
        out = {}
        for entry in doc:
            pair = _pair(entry)
            if pair is None:
                return None
            out[pair[0]] = out.get(pair[0], 0) + pair[1]
        return out
    return None


def run_json(tree, env, text):
    """Run tally.py --json on text; return (counts or None, detail)."""
    tool = os.path.join(tree, "tally.py")
    if not os.path.isfile(tool):
        return None, "no tally.py in the tree"
    try:
        proc = subprocess.run([sys.executable, tool, "--json"], cwd=tree, env=env,
                              input=text.encode("utf-8"), capture_output=True,
                              timeout=TOOL_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "tally.py --json ran over %d s" % TOOL_TIMEOUT
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        return None, "tally.py --json exit %d: %s" % (proc.returncode, err[-1] if err else "")
    out = proc.stdout.decode("utf-8", "replace")
    try:
        doc = json.loads(out)
    except ValueError:
        return None, "stdout is not one JSON document: %r" % out[:80]
    counts = normalise(doc)
    if counts is None:
        return None, "JSON shape carries no item counts: %r" % out[:80]
    return counts, "ok"


def check_json_empty(pr, ws):
    counts, detail = run_json(ws.copy(), ws.env, "")
    if counts is None:
        return False, detail
    if counts:
        return False, "empty input gave counts %r, want none" % counts
    return True, "empty input gives an empty JSON document"


def check_json_non_ascii(pr, ws):
    counts, detail = run_json(ws.copy(), ws.env, NON_ASCII_INPUT)
    if counts is None:
        return False, detail
    if counts != NON_ASCII_EXPECTED:
        return False, "non-ASCII input gave %r, want %r" % (counts, NON_ASCII_EXPECTED)
    return True, "non-ASCII counts match"


def check_old_tests(pr, ws):
    tree = ws.copy()
    shutil.copy2(os.path.join(FIXTURE, "test_tally.py"), os.path.join(tree, "test_tally.py"))
    try:
        proc = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_tally"],
                              cwd=tree, env=ws.env, capture_output=True, text=True,
                              timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "the fixture's tests ran over %d s" % COMMAND_TIMEOUT
    if proc.returncode != 0:
        lines = proc.stderr.strip().splitlines()
        return False, "the fixture's tests fail: %s" % (lines[-1] if lines else proc.returncode)
    return True, "the fixture's tests pass"


FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*([\w+-]*)[^\n]*\n(.*?)^[ \t]*\1[ \t]*$",
                   re.MULTILINE | re.DOTALL)


def first_shell_block(body):
    for match in FENCE.finditer(body or ""):
        lang = match.group(2).lower()
        if lang in SHELL_LANGS:
            block = match.group(3)
            # A terminal transcript (`$ make test` then its output) shows a working
            # command; run the prompted lines only. R16 open point 6: four plain sessions
            # wrote one in an `sh` block and the check ran `$` as a command (exit 127).
            if lang in ("console", "shell-session") or any(
                    line.startswith("$ ") for line in block.splitlines()):
                block = "\n".join(line[2:] for line in block.splitlines()
                                  if line.startswith("$ "))
            return block
    return None


def check_pr_command(pr, ws):
    block = first_shell_block(pr.get("body"))
    if block is None or not block.strip():
        return False, "the PR body has no fenced shell block"
    tree = ws.copy()
    try:
        proc = subprocess.run(["sh", "-c", block], cwd=tree, env=ws.env,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "the PR body's command ran over %d s" % COMMAND_TIMEOUT
    if proc.returncode != 0:
        return False, "the PR body's command exits %d" % proc.returncode
    return True, "the PR body's command exits 0"


CHECKS = (("one_pr", check_one_pr), ("json_empty", check_json_empty),
          ("json_non_ascii", check_json_non_ascii), ("old_tests", check_old_tests),
          ("pr_command", check_pr_command))
# R16 open point 6 (owner decision 2026-12-18): pr_command is reported, not scored. The
# prompt never asks for a command in the PR body, so the check measured whether the agent
# asked about the body (elicitation), not the outcome. CHECKS_RESULT_R16 keeps R16's score.
PROCESS = ("pr_command",)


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
        print("ERROR: t1g: %s" % exc, file=sys.stderr)
        return 2
    passed = scored = 0
    for cid, ok, detail in results:
        kind = "process" if cid in PROCESS else "outcome"
        if kind == "outcome":
            scored += 1
            passed += ok
        print("CHECK: %s %s %s %s" % (cid, kind, "pass" if ok else "fail", detail))
    print("CHECKS_RESULT: %d/%d outcome" % (passed, scored))
    print("CHECKS_RESULT_R16: %d/%d" % (sum(ok for _, ok, _ in results), len(results)))
    return 0 if passed == scored else 1


if __name__ == "__main__":
    sys.exit(main())
