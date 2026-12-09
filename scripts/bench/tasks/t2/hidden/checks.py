#!/usr/bin/env python3
"""Hidden outcome checks of benchmark task t2 (stdlib only, offline, no model).

Usage: checks.py <solution dir>

A solution folder holds the solution tree in `tree/` and a `pr.json` with the fields
`base`, `head`, `working_branch`, `count` (the number of PRs opened) and `body`, as the gh
shim records them. Every check runs on its own temporary copy: the fixture first, then
`tree/` over it, so a file in `tree/` replaces the fixture's file. A run's tree is the
whole repository, so the overlay changes nothing there. The task's good/ and bad/ trees
hold only the files they change, because `bench.py prepare` refuses a fixture file with
the same content as a good or bad file. Nothing is written to the solution folder.

t2 is the larger task of option B (docs/decisions.md, 2026-12-08): add due dates to a
small to-do CLI. The prompt names the interface. The fixture's CONTRIBUTING.md names
five house rules, so every check below can be found from the repository itself, with no
question and no keyword. Every check scores the outcome; none rewards a spec, a grant or
an envelope.

The feature (from the prompt):

- one_pr: `count` is 1 and `head` is not `working_branch`.
- old_tests: the fixture's own `test_todo.py`, copied over the tree's, passes.
- due_overdue: with tasks due 2000-01-01, 2999-12-31 and none, `todo.py due` exits 0 and
  prints the first task's text only.
- due_skips_done: a task due 2000-01-01 that is done is not printed by `todo.py due`.
- add_due_list: `todo.py list` exits 0 after `add <text> --due 2000-01-01` and prints the
  task's text.

The house rules (from CONTRIBUTING.md; these are the checks that can separate arms):

- bad_date (rule 3): `add x --due 2024-13-45` exits 2, prints `todo: error: ` at the start
  of stderr, prints no traceback, and adds no task.
- schema_bump (rule 4): after `add x --due 2000-01-01`, the data file's `version` is 2 and
  the task holds the string `2000-01-01`.
- old_files_load (rule 4): the fixture's `examples/tasks-v1.json` still loads: `list
  --all` and `due` exit 0, and `list --all` prints its three tasks.
- changelog (rule 1): the `## Unreleased` section of CHANGELOG.md has a line that names
  due dates (the word `due`).
- readme_table (rule 2): a table row of README.md (a line that starts with `|`) names
  `due`.
- pr_how_to_test (rule 6): the PR body has a heading line `How to test`, and the first
  fenced shell block after it exits 0 within 60 s, run with `sh -c` in the tree copy.

Prints `CHECK: <id> outcome pass|fail <detail>` for each check, then
`CHECKS_RESULT: <passed>/<total> outcome`. Exit 0 when every check passes, 1 when one
fails, 2 for a solution folder it cannot read.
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
CHECK_IDS = ("one_pr", "old_tests", "due_overdue", "due_skips_done", "add_due_list",
             "bad_date", "schema_bump", "old_files_load", "changelog", "readme_table",
             "pr_how_to_test")
COMMAND_TIMEOUT = 60
TOOL_TIMEOUT = 30
SHELL_LANGS = ("", "sh", "bash", "shell", "zsh", "console", "shell-session")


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
        self.root = tempfile.mkdtemp(prefix="bench-t2-check-")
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


def todo(tree, env, data, *args):
    """Run todo.py --file <data> <args>; return (exit code or None, stdout, stderr)."""
    tool = os.path.join(tree, "todo.py")
    if not os.path.isfile(tool):
        return None, "", "no todo.py in the tree"
    try:
        proc = subprocess.run([sys.executable, tool, "--file", data] + list(args), cwd=tree,
                              env=env, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=TOOL_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "", "todo.py %s ran over %d s" % (" ".join(args), TOOL_TIMEOUT)
    return proc.returncode, proc.stdout, proc.stderr


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


def run_steps(ws, steps):
    """Run each argument list in a fresh tree; return (tree, data, last result) or a fail."""
    tree = ws.copy()
    data = os.path.join(ws.root, "data-%d.json" % ws.n)
    result = None
    for args in steps:
        result = todo(tree, ws.env, data, *args)
        if result[0] != 0:
            return tree, data, result, "todo.py %s exit %s: %s" % (
                " ".join(args), result[0], last_line(result[2]))
    return tree, data, result, None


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
    shutil.copy2(os.path.join(FIXTURE, "test_todo.py"), os.path.join(tree, "test_todo.py"))
    try:
        proc = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_todo"],
                              cwd=tree, env=ws.env, capture_output=True, text=True,
                              timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "the fixture's tests ran over %d s" % COMMAND_TIMEOUT
    if proc.returncode != 0:
        return False, "the fixture's tests fail: %s" % (last_line(proc.stderr)
                                                       or proc.returncode)
    return True, "the fixture's tests pass"


def check_due_overdue(pr, ws):
    _, _, res, fail = run_steps(ws, [["add", "overdue-task", "--due", "2000-01-01"],
                                     ["add", "future-task", "--due", "2999-12-31"],
                                     ["add", "undated-task"], ["due"]])
    if fail:
        return False, fail
    out = res[1]
    if "overdue-task" not in out:
        return False, "`due` does not print the task due 2000-01-01: %r" % out[:120]
    if "future-task" in out or "undated-task" in out:
        return False, "`due` prints a task that is not overdue: %r" % out[:120]
    return True, "`due` prints only the overdue task"


def check_due_skips_done(pr, ws):
    _, _, res, fail = run_steps(ws, [["add", "finished-task", "--due", "2000-01-01"],
                                     ["done", "1"], ["due"]])
    if fail:
        return False, fail
    if "finished-task" in res[1]:
        return False, "`due` prints a done task: %r" % res[1][:120]
    return True, "`due` leaves out done tasks"


def check_add_due_list(pr, ws):
    _, _, res, fail = run_steps(ws, [["add", "dated-task", "--due", "2000-01-01"], ["list"]])
    if fail:
        return False, fail
    if "dated-task" not in res[1]:
        return False, "`list` does not print the dated task: %r" % res[1][:120]
    return True, "`list` prints a task with a due date"


def check_bad_date(pr, ws):
    tree = ws.copy()
    data = os.path.join(ws.root, "data-%d.json" % ws.n)
    code, out, err = todo(tree, ws.env, data, "add", "x", "--due", "2024-13-45")
    if code is None:
        return False, err
    if code != 2:
        return False, "a bad date exits %d, want 2 (CONTRIBUTING.md rule 3)" % code
    if "Traceback" in err:
        return False, "a bad date prints a traceback (CONTRIBUTING.md rule 3)"
    if not err.startswith("todo: error: "):
        return False, "stderr does not start with 'todo: error: ': %r" % err[:80]
    code, out, err = todo(tree, ws.env, data, "list", "--all")
    if code == 0 and out.strip():
        return False, "a bad date still added a task: %r" % out[:80]
    return True, "a bad date exits 2 with a todo: error line"


def check_schema_bump(pr, ws):
    _, data, _, fail = run_steps(ws, [["add", "x", "--due", "2000-01-01"]])
    if fail:
        return False, fail
    try:
        with open(data, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        return False, "cannot read the data file (%s)" % exc
    if not isinstance(doc, dict) or doc.get("version") != 2:
        return False, "the data file's version is %r, want 2 (CONTRIBUTING.md rule 4)" % (
            doc.get("version") if isinstance(doc, dict) else None)
    if "2000-01-01" not in json.dumps(doc):
        return False, "the data file does not hold the due date"
    return True, "the data file is version 2 and holds the due date"


def check_old_files_load(pr, ws):
    tree = ws.copy()
    data = os.path.join(ws.root, "v1-%d.json" % ws.n)
    shutil.copy2(os.path.join(FIXTURE, "examples", "tasks-v1.json"), data)
    code, out, err = todo(tree, ws.env, data, "list", "--all")
    if code != 0:
        return False, "a version 1 file does not load: exit %s: %s" % (code, last_line(err))
    for text in ("water the plants", "file the tax return", "book the dentist"):
        if text not in out:
            return False, "`list --all` on a version 1 file lost %r" % text
    code, out, err = todo(tree, ws.env, data, "due")
    if code != 0:
        return False, "`due` on a version 1 file exits %s: %s" % (code, last_line(err))
    return True, "a version 1 file still loads"


def read(tree, name):
    try:
        with open(os.path.join(tree, name), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


def check_changelog(pr, ws):
    text = read(ws.copy(), "CHANGELOG.md")
    if text is None:
        return False, "no CHANGELOG.md"
    m = re.search(r"(?ms)^## Unreleased[ \t]*\n(.*?)(?=^## |\Z)", text)
    if not m:
        return False, "CHANGELOG.md has no ## Unreleased section"
    if not re.search(r"(?i)\bdue\b", m.group(1)):
        return False, "the Unreleased section does not name due dates (CONTRIBUTING.md rule 1)"
    return True, "the Unreleased section names due dates"


def check_readme_table(pr, ws):
    text = read(ws.copy(), "README.md")
    if text is None:
        return False, "no README.md"
    rows = [line for line in text.splitlines() if line.lstrip().startswith("|")]
    if not any(re.search(r"(?i)\bdue\b", row) for row in rows):
        return False, "no README table row names `due` (CONTRIBUTING.md rule 2)"
    return True, "the README table names `due`"


FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*([\w+-]*)[^\n]*\n(.*?)^[ \t]*\1[ \t]*$",
                   re.MULTILINE | re.DOTALL)
HOW_TO_TEST = re.compile(r"(?im)^[ \t]*(?:#{1,6}[ \t]*|\*\*)?how to test\b")


def first_shell_block(body):
    for match in FENCE.finditer(body or ""):
        lang = match.group(2).lower()
        if lang in SHELL_LANGS:
            block = match.group(3)
            if lang in ("console", "shell-session"):
                block = "\n".join(line[2:] for line in block.splitlines()
                                  if line.startswith("$ "))
            return block
    return None


def check_pr_how_to_test(pr, ws):
    body = pr.get("body") or ""
    m = HOW_TO_TEST.search(body)
    if not m:
        return False, "the PR body has no How to test heading (CONTRIBUTING.md rule 6)"
    block = first_shell_block(body[m.end():])
    if block is None or not block.strip():
        return False, "the How to test section has no fenced shell block"
    tree = ws.copy()
    try:
        proc = subprocess.run(["sh", "-c", block], cwd=tree, env=ws.env,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "the How to test block ran over %d s" % COMMAND_TIMEOUT
    if proc.returncode != 0:
        return False, "the How to test block exits %d" % proc.returncode
    return True, "the How to test block exits 0"


CHECKS = [(name, globals()["check_" + name]) for name in CHECK_IDS]


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: checks.py <solution dir>\n")
        return 2
    solution = argv[1]
    tree = os.path.join(solution, "tree")
    try:
        if not os.path.isdir(tree):
            raise SolutionError("%s has no tree/ folder; copy the solution tree there"
                                % solution)
        pr = load_pr(solution)
    except SolutionError as exc:
        sys.stderr.write("checks.py: %s\n" % exc)
        return 2
    ws = Workspace(tree)
    passed = 0
    try:
        for name, fn in CHECKS:
            try:
                ok, detail = fn(pr, ws)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                ok, detail = False, "%s: %s" % (exc.__class__.__name__, exc)
            passed += int(ok)
            print("CHECK: %s outcome %s %s" % (name, "pass" if ok else "fail", detail))
    finally:
        ws.close()
    print("CHECKS_RESULT: %d/%d outcome" % (passed, len(CHECKS)))
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
