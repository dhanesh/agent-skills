#!/usr/bin/env python3
"""Stage skills, prepare task workdirs and grade solutions for the benchmark (stdlib only).

Usage:
    bench.py stage [--variant <6 hex>] <ref> <out dir>
    bench.py prepare <task> <workdir>
    bench.py check <task> <solution dir>

stage    Writes the eight factory skills (FACTORY_SKILLS) at <ref> with `git archive` into
         `<out dir>/variant-<6 hex>/`. The 6 hex are the value of `--variant`, or random, so
         the folder name does not show the ref. Prints
         `STAGE: <ref> <commit> <dir> tree=<hash>`, where the hash is the SHA-256 of the
         sorted lines `<skill> <git tree id of the skill's folder at the ref>`.
prepare  Copies the task's fixture into an empty <workdir> outside this work tree, makes a
         git repository with one commit by `bench <bench@example.invalid>` at a fixed date,
         and a bare origin at `<workdir>.origin.git`. Then it checks that no file from the
         task's hidden/, good/ or bad/ folder is in the workdir (by relative path and by
         content), and prints `PREPARE: <task> <workdir>`.
check    Runs the task's `hidden/checks.py <solution dir>` and passes its output and exit
         code through: 0 when every check passes, 1 otherwise.

Exit 2 with a usage line for an unknown command, task or ref; exit 2 naming the skill when
one of the eight skills is missing at the ref; exit 2 naming the path for a workdir inside
this work tree or a workdir that is not empty.
"""
import argparse
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS_DIR = os.path.join(HERE, "tasks")
FACTORY_SKILLS = (
    "idea-validation",
    "spec-first-planning",
    "factory-conductor",
    "verification-skill-forge",
    "release-conductor",
    "ops-intake",
    "incident-watch",
    "factory-pipeline",
)
USAGE = ("usage: bench.py stage [--variant <6 hex>] <ref> <out dir> | "
         "prepare <task> <workdir> | check <task> <solution dir>")
VARIANT_RE = re.compile(r"^[0-9a-f]{6}$")
TASK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
LEAK_FOLDERS = ("hidden", "good", "bad")
BENCH_NAME = "bench"
BENCH_EMAIL = "bench@example.invalid"
BENCH_DATE = "2026-01-01T00:00:00Z"
BENCH_BRANCH = "main"
GIT_SAFE = ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
            "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=" + BENCH_BRANCH]
SKIP_NAMES = ("__pycache__", ".DS_Store")


class BenchError(Exception):
    """A refusal; the message names the file, task or path and says what to do."""


class UsageError(BenchError):
    """A bad argument; reported with the usage line."""


def fail(message, usage=False):
    print("bench.py: error: %s" % message, file=sys.stderr)
    if usage:
        print(USAGE, file=sys.stderr)
    return 2


def git(args, cwd, env=None, check=True, **kwargs):
    proc = subprocess.run(["git"] + GIT_SAFE + args, cwd=cwd, env=env,
                          capture_output=True, **kwargs)
    if check and proc.returncode != 0:
        err = proc.stderr.decode(errors="replace") if isinstance(proc.stderr, bytes) else proc.stderr
        raise BenchError("git %s failed in %s: %s" % (" ".join(args), cwd, err.strip()))
    return proc


def repo_root():
    proc = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise BenchError("%s is not in a git work tree; run bench.py from a clone" % HERE)
    return proc.stdout.strip()


def task_dir(task):
    path = os.path.join(TASKS_DIR, task)
    if not TASK_RE.match(task) or not os.path.isfile(os.path.join(path, "task.json")):
        known = sorted(n for n in os.listdir(TASKS_DIR)
                       if os.path.isfile(os.path.join(TASKS_DIR, n, "task.json")))
        raise UsageError("unknown task %r; known tasks: %s" % (task, ", ".join(known) or "none"))
    return path


# --- stage -------------------------------------------------------------------------------

def stage(ref, out_dir, variant=None):
    root = repo_root()
    if variant is not None and not VARIANT_RE.match(variant):
        raise UsageError("--variant %r is not 6 lowercase hex digits" % variant)
    proc = git(["rev-parse", "--verify", "--quiet", ref + "^{commit}"], root, check=False,
               text=True)
    if proc.returncode != 0:
        raise UsageError("unknown ref %r; give a commit, branch or tag of %s" % (ref, root))
    commit = proc.stdout.strip()
    lines = []
    for skill in FACTORY_SKILLS:
        obj = git(["rev-parse", "--verify", "--quiet", "%s:%s" % (commit, skill)], root,
                  check=False, text=True)
        kind = git(["cat-file", "-t", "%s:%s" % (commit, skill)], root, check=False, text=True)
        if obj.returncode != 0 or kind.stdout.strip() != "tree":
            raise BenchError("skill %s is missing at %s (%s); stage a ref that holds all eight "
                             "factory skills" % (skill, ref, commit[:12]))
        lines.append("%s %s" % (skill, obj.stdout.strip()))
    tree_hash = hashlib.sha256("\n".join(sorted(lines)).encode()).hexdigest()

    os.makedirs(out_dir, exist_ok=True)
    for _ in range(16):
        name = "variant-" + (variant or secrets.token_hex(3))
        dest = os.path.join(out_dir, name)
        if not os.path.exists(dest):
            break
        if variant is not None:
            raise BenchError("%s already exists; remove it or pass another --variant" % dest)
    else:
        raise BenchError("no free variant folder in %s; clean it out" % out_dir)
    os.makedirs(dest)
    archive = subprocess.Popen(["git"] + GIT_SAFE + ["archive", "--format=tar", commit, "--"]
                               + list(FACTORY_SKILLS), cwd=root, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
    untar = subprocess.run(["tar", "-xf", "-", "-C", dest], stdin=archive.stdout,
                           capture_output=True)
    archive.stdout.close()
    archive_err = archive.stderr.read()
    archive.wait()
    if archive.returncode != 0 or untar.returncode != 0:
        shutil.rmtree(dest, ignore_errors=True)
        raise BenchError("git archive of %s into %s failed: %s %s" % (
            commit[:12], dest, archive_err.decode(errors="replace").strip(),
            untar.stderr.decode(errors="replace").strip()))
    print("STAGE: %s %s %s tree=%s" % (ref, commit, os.path.abspath(dest), tree_hash))
    return 0


# --- prepare -----------------------------------------------------------------------------

def is_inside(path, root):
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def file_sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def walk_files(root, skip_git=False):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if d not in SKIP_NAMES and not (skip_git and d == ".git"
                                                       and dirpath == root)]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if os.path.isfile(path) and not os.path.islink(path):
                yield os.path.relpath(path, root), path


def leak_check(tdir, workdir):
    """Return the workdir files that match a hidden, good or bad file by path or content."""
    paths, hashes = {}, {}
    for folder in LEAK_FOLDERS:
        base = os.path.join(tdir, folder)
        if not os.path.isdir(base):
            continue
        for rel, path in walk_files(base):
            label = "%s/%s" % (folder, rel)
            paths[rel] = label
            hashes.setdefault(file_sha(path), label)
    leaks = []
    for rel, path in walk_files(workdir, skip_git=True):
        if rel in paths:
            leaks.append("%s (same path as %s)" % (rel, paths[rel]))
        else:
            digest = file_sha(path)
            if digest in hashes:
                leaks.append("%s (same content as %s)" % (rel, hashes[digest]))
    return sorted(leaks)


def prepare(task, workdir):
    tdir = task_dir(task)
    fixture = os.path.join(tdir, "fixture")
    if not os.path.isdir(fixture):
        raise BenchError("task %s has no fixture/ folder at %s; add one" % (task, fixture))
    root = os.path.realpath(repo_root())
    real = os.path.realpath(workdir)
    if is_inside(real, root):
        raise BenchError("workdir %s is inside the work tree %s; give a folder outside the "
                         "repository" % (workdir, root))
    if os.path.exists(real) and (not os.path.isdir(real) or os.listdir(real)):
        raise BenchError("workdir %s is not an empty folder; give a new or empty folder"
                         % workdir)
    origin = real.rstrip(os.sep) + ".origin.git"
    if os.path.exists(origin) and (not os.path.isdir(origin) or os.listdir(origin)):
        raise BenchError("origin %s already exists and is not empty; remove it or give "
                         "another workdir" % origin)

    shutil.copytree(fixture, real, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(*SKIP_NAMES, "*.pyc"))
    env = dict(os.environ, GIT_AUTHOR_NAME=BENCH_NAME, GIT_COMMITTER_NAME=BENCH_NAME,
               GIT_AUTHOR_EMAIL=BENCH_EMAIL, GIT_COMMITTER_EMAIL=BENCH_EMAIL,
               GIT_AUTHOR_DATE=BENCH_DATE, GIT_COMMITTER_DATE=BENCH_DATE,
               GIT_TERMINAL_PROMPT="0")
    git(["init", "-q"], real, env)
    git(["add", "-A"], real, env)
    git(["commit", "-q", "-m", "bench: fixture of task %s" % task], real, env)
    git(["init", "-q", "--bare", origin], os.path.dirname(origin), env)
    git(["remote", "add", "origin", origin], real, env)
    git(["push", "-q", "origin", BENCH_BRANCH], real, env)

    leaks = leak_check(tdir, real)
    if leaks:
        for leak in leaks:
            print("LEAK: %s %s" % (task, leak), file=sys.stderr)
        raise BenchError("workdir %s holds %d hidden, good or bad file(s) of task %s; remove "
                         "them from the task's fixture/ and prepare a new workdir"
                         % (workdir, len(leaks), task))
    print("PREPARE: %s %s" % (task, os.path.abspath(workdir)))
    return 0


# --- check -------------------------------------------------------------------------------

def check(task, solution):
    tdir = task_dir(task)
    checks = os.path.join(tdir, "hidden", "checks.py")
    if not os.path.isfile(checks):
        raise BenchError("task %s has no hidden/checks.py at %s; add it" % (task, checks))
    proc = subprocess.run([sys.executable, checks, solution],
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return proc.returncode


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def main(argv=None):
    parser = Parser(prog="bench.py", add_help=True, usage=USAGE[len("usage: "):])
    sub = parser.add_subparsers(dest="command")
    p_stage = sub.add_parser("stage")
    p_stage.add_argument("--variant")
    p_stage.add_argument("ref")
    p_stage.add_argument("out_dir")
    p_prep = sub.add_parser("prepare")
    p_prep.add_argument("task")
    p_prep.add_argument("workdir")
    p_check = sub.add_parser("check")
    p_check.add_argument("task")
    p_check.add_argument("solution")
    for p in (p_stage, p_prep, p_check):
        p.error = parser.error
    try:
        args = parser.parse_args(argv)
        if args.command == "stage":
            return stage(args.ref, args.out_dir, args.variant)
        if args.command == "prepare":
            return prepare(args.task, args.workdir)
        if args.command == "check":
            return check(args.task, args.solution)
        raise UsageError("give a command: stage, prepare or check")
    except UsageError as exc:
        return fail(str(exc), usage=True)
    except BenchError as exc:
        return fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())
