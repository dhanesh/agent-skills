#!/usr/bin/env python3
"""Stage skills, prepare task workdirs and grade solutions for the benchmark (stdlib only).

Usage:
    bench.py stage [--variant <6 hex>] <ref> <out dir>
    bench.py prepare <task> <workdir>
    bench.py check <task> <solution dir>
    bench.py run <task> --arm <name> --skills <staged folder|none> --out <run folder>
                 --max-budget-usd <x> [--model <m>] [--claude <program>]
                 [--turn-timeout <s>] [--prompt-variant <name>] [--dry-run]
    bench.py collect <runs folder> <results file>
    bench.py report <runs folder> --baseline <arm>
    bench.py probe <probes file> --arm <name> --skills <staged folder|none> --out <folder>
                 --max-budget-usd <x> [--repeat <n>] [--model <m>] [--claude <program>]
                 [--turn-timeout <s>] [--auth api-key|subscription]

stage    Writes the eleven factory skills (FACTORY_SKILLS) at <ref> with `git archive` into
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
         code through: 0 when every check passes, 1 otherwise, 2 for a solution folder
         it cannot read.
run      Runs one benchmark session of <task> in one arm (spec R5). It refuses a budget
         that is missing, not above 0 or above MAX_BUDGET_USD, a run folder that is not
         empty, or one whose real path is inside this work tree or inside the real home's
         `.claude` or `.agents` folder. Then, in the run folder: makes the isolated home
         (`home/`, isolate.make_home; `--skills none` is the none arm) and `shims/`,
         prepares the task's workdir (`work/`, origin `work.origin.git`) and records its
         branch as `working_branch`, hashes the real home, drives the session in the
         workdir (session.drive_session; its files go to `session/`, the PR log is
         `prs.jsonl`), hashes the real home again, builds `solution/` (`tree/` from the
         commit of the last PR record's head branch in the workdir's repository or else
         its origin, `tree_source` pr-head; else the workdir without `.git`, tree_source
         folder; and `pr.json`), grades it with the task's hidden checks and writes
         `run.json`. Prints
         `RUN: <task> <arm> outcome=<o> end=<end> replies=<n> cost=<usd|null>
         void=<reason|no> <run folder>`. A void run still exits 0; `void` in run.json
         is null or the first of the session's void reason, `init-no-skills`,
         `arm-mismatch`, `real-home-changed` and `check-error` (the checks exit 2,
         cannot run, or print no `CHECKS_RESULT` line; the outcome is then null). The
         outcome is the share from `CHECKS_RESULT`, and 0 for end reply-cap (also when
         the grading failed). A call that cannot start (an OSError, for example after the
         agent removed its workdir) ends the session with end error, void session-error,
         and the cost and tokens summed from the turn files so far. The checks
         run with the session's environment without the API key. Exit 2, naming the
         option, for a `--claude` program that is not found, before anything is written.
         A `--claude` path is made absolute, and a program whose name ends in `.py` runs
         with this Python. BENCH_FAKE_SCRIPT (the fake claude's script) is passed to the
         session when it is set. `--dry-run` prints the first call's argv (`DRY_RUN:
         <task> <arm> argv <JSON list>`) and the session's environment names (never
         values), and starts and writes nothing.
         `--auth api-key` (the default) is the above. `--auth subscription` uses the
         owner's own `claude` login (isolate.session_env): the session gets the real
         HOME, no API key and the bench git identity, the staged skills go in
         `work/.claude/skills/` (isolate.install_project_skills) and not in the home, and
         the `.claude` folder is left out of a folder-source tree. The checks always run
         with the api-key environment (the isolated home) without the key. run.json records `auth`.
probe    Measures skill triggering (spec docs/factory/2026-12-07-skill-trigger-spec.md R3,
         R4). For each probe of the probes file and each repeat, it makes the folder
         `<folder>/<probe id>-<n>` with the run's isolation (setup_session), plays ONE call
         of the probe's prompt (drive_session with max_calls 1, so the end is `call-cap`
         when the call neither ends with DONE nor fails), and writes `probe.json`:
         `expect`, `held_out`, `skills_called`, `hit`, `void`, `end` and `cost_usd`. A hit
         means the call used the expected factory skill, or, for `expect` none, used no
         factory skill (built-in skills do not count). It does not grade the task. Prints
         `PROBE: <task> <arm> <probe id>-<n> expect=<x> called=<names|none> hit=<yes|no|->
         void=<reason|no> cost=<usd>` per session, then
         `PROBES: <arm> hits=<h>/<n> positive=<a>/<b> negative=<c>/<d> held_out=<e>/<f>
         tuned=<g>/<h> void=<v> cost=<usd>` over the non-void sessions (a group with no
         session is left out).
collect  Reads every `run.json` under <runs folder> (spec R6), sorted by path. It walks every
         subfolder except `.git` and, in a folder that holds a run.json, the folders that
         run makes there (RUN_OWN_FOLDERS: home, shims, work, work.origin.git, session,
         solution), so a run folder inside another run folder is read, and writes the
         non-void runs to <results file> as the JSON list that stats.py reads (`task`,
         `arm`, `outcome`). A record is void when its `void` is not null. Prints one
         `VOID: <run folder> <task> <arm> <reason>` line per void run (and a
         `COLLECT_VOID:` line on stderr that says what to do), then
         `VOID_BY_ARM: <arm>=<n>, ...` over every arm it read (sorted), then
         `COLLECT: <n> runs, <v> void, cost=<total usd> over <k> records with cost`, where
         the total sums `cost_usd` over every record, void or not, that has a number there.
         Exit 0 when no run is void; exit 3 when any run is void (the results file is still
         written, without the void runs), so a void run is never dropped silently; exit 2
         naming the file for a `run.json` that cannot be read, is not a JSON object, lacks a
         string `task` or `arm`, has a `void` that is not null or a string (a missing `void`
         counts as null), has a `cost_usd` that is not null or a finite number of at
         least 0, or is not void and has no outcome share
         from 0 to 1 (nothing is written then), and exit 2 naming the folder for a runs
         folder that does not exist or holds no run.json.

report   Reads the run.json files under <runs folder> as collect does and prints, per arm
         (sorted), `REPORT_ARM: <arm> runs=<n> void=<v> outcome_rate= score= replies=
         interventions= cost= wall=` (means over the runs that are not void; outcome_rate is
         the share with the shared outcome: a PR and every hidden check passing),
         `REPORT_RATIO: <arm> ...` (each mean divided by the --baseline arm's, `n/a` when the
         baseline's is 0 or missing) and `REPORT_SUCCESS: <arm> shared=<k>/<n>
         factory=<k>/<n> cost_per_success= wall_per_success=` (factory success adds
         factory-conductor called, a run-result, evidence_ok and a `factory/` PR head). With
         one task it prints `REPORT_NOTE: one task (<id>) ...`. Ends with `REPORT: <n> arms,
         baseline <arm>`. Exit 0; 2 for a baseline arm with no run that is not void, and as
         collect for a bad run.json or runs folder (workflow-file spec R16).

Exit codes, per command (every exit 2 prints `bench.py: error: <what; what to do>` on
stderr, plus the usage line for a usage error):

(any)    2 with the usage line for a missing or unknown command or a bad argument.
stage    0 after it prints the STAGE line. 2 with the usage line for an unknown ref or a
         `--variant` that is not 6 lowercase hex; 2 naming the skill when one of the eleven
         skills is missing at the ref; 2 when the variant folder exists or `git archive`
         fails.
prepare  0 after it prints the PREPARE line. 2 with the usage line for an unknown task;
         2 naming the path for a workdir inside this work tree, a workdir that is not
         empty, or an origin that exists and is not empty; 2 when the task has no fixture/
         or a git command fails; 2 after LEAK lines when a hidden, good or bad file is in
         the workdir.
check    The exit code of the task's hidden/checks.py, passed through: 0 when every check
         passes, 1 when a check fails (also a traceback in checks.py, with no
         CHECKS_RESULT line), 2 for a solution folder with no `tree/` or no `pr.json`.
         bench.py itself exits 2 with the usage line for an unknown task, and 2 when the
         task has no hidden/checks.py. A runner reads the score from the CHECKS_RESULT
         line and never scores an exit 2 as a pass.
run      0 once run.json is written, void or not, and 0 for `--dry-run`. 2, naming the
         option, for a missing or bad option: a budget that is missing, not above 0 or
         above MAX_BUDGET_USD, a `--turn-timeout` not above 0, a bad `--arm`, a
         `--prompt-variant` that the task does not have, an empty `--model`, a `--skills` that is not a folder or none, a `--claude` program that
         is not found, not a file or not executable, or a `--out` that is not empty or is
         inside this work tree or the real home's `.claude` or `.agents` folder; with the
         usage line for an unknown task. 2 also, before the session starts, for a task
         file with no prompt, allowed_tools or valid gate_floor, a task with no
         answers.json, an isolated home or shims folder that cannot be made, a prepare
         that fails, or a session input that the driver refuses (session.SessionError).
         When neither HOME nor BENCH_REAL_HOME is set, isolate.real_home raises
         isolate.IsolateError, which run does not catch: a traceback and exit 1.
probe    0 when no session is void, 3 when one is (its probe.json is still written). 2,
         naming the option or file, for a bad option (as for run, and a `--repeat` that is
         not 1 to MAX_PROBE_REPEAT) or a probes file that is not JSON, has no task or no
         probes, or has a probe with a bad or repeated id, no prompt, an `expect` that is
         not a factory skill or none, or no boolean `held_out`.
collect  0 when no run is void. 3 when any run is void (the results file is still
         written, without the void runs). 2 naming the file for a bad run.json, naming
         the folder for a runs folder that is missing, cannot be listed or holds no
         run.json, and naming the path for a results file that cannot be written.
"""
import argparse
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import uuid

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
    # The workflow's verify-loop, safety-net and security-baseline steps run these three
    # (workflow-file spec R16); without them every workflow session stops checker-missing.
    "verifier-installer",
    "test-safety-net",
    "security-posture-audit",
)
USAGE = ("usage: bench.py stage [--variant <6 hex>] <ref> <out dir> | "
         "prepare <task> <workdir> | check <task> <solution dir> | "
         "run <task> --arm <name> --skills <staged folder|none> --out <run folder> "
         "--max-budget-usd <x> [--model <m>] [--claude <program>] [--turn-timeout <s>] "
         "[--prompt-variant <name>] [--dry-run] | collect <runs folder> <results file> | "
         "report <runs folder> --baseline <arm> | "
         "probe <probes file> --arm <name> --skills <staged folder|none> --out <folder> "
         "--max-budget-usd <x> [--repeat <n>] | "
         "elicit <task> --arm <name> --skills <staged folder|none> --out <folder> "
         "--max-budget-usd <x> [--repeat <n>] [--prompt-variant <name>]")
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
            raise BenchError("skill %s is missing at %s (%s); stage a ref that holds all eleven "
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


# --- run ---------------------------------------------------------------------------------

# The model of a run when --model is not given. The owner pinned it on 2026-12-07; change it here.
DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_CLAUDE = "claude"
FAKE_SCRIPT_VAR = "BENCH_FAKE_SCRIPT"
ARM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
CHECK_LINE_RE = re.compile(r"^CHECK: \S+ (outcome|process) (pass|fail)\b")
CHECKS_RESULT_RE = re.compile(r"^CHECKS_RESULT: (\d+)/(\d+) outcome$")
# R16 open point 6: a task may also print its R16-rule score, every check counted.
CHECKS_R16_RE = re.compile(r"^CHECKS_RESULT_R16: (\d+)/(\d+)$")
VOID_REAL_HOME = "real-home-changed"
VOID_CHECK_ERROR = "check-error"


def run_checks(task, solution, env):
    """Run the task's hidden checks on a solution; return (exit code, stdout, stderr).

    `env` is the session's environment without the API key: the checks run a command
    from the session's PR body, so they get neither the real home nor the key."""
    tdir = task_dir(task)
    checks = os.path.join(tdir, "hidden", "checks.py")
    if not os.path.isfile(checks):
        raise BenchError("task %s has no hidden/checks.py at %s; add it" % (task, checks))
    proc = subprocess.run([sys.executable, checks, solution], capture_output=True, text=True,
                          env=dict(env, PYTHONDONTWRITEBYTECODE="1"))
    return proc.returncode, proc.stdout, proc.stderr


def load_task(task):
    path = os.path.join(task_dir(task), "task.json")
    try:
        with open(path, encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as exc:
        raise BenchError("cannot read %s (%s); fix the task file" % (path, exc))
    tools = spec.get("allowed_tools") if isinstance(spec, dict) else None
    if not isinstance(tools, list) or not tools or \
            not all(isinstance(t, str) and t for t in tools):
        raise BenchError("%s has no allowed_tools list of tool names; add one (D3)" % path)
    prompt = spec.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise BenchError("%s has no prompt; add one" % path)
    floor = spec.get("gate_floor", 0)
    if not isinstance(floor, int) or isinstance(floor, bool) or floor < 0:
        raise BenchError("%s has a gate_floor %r that is not a whole number of 0 or more; "
                         "fix it" % (path, floor))
    variants = spec.get("prompt_variants", {})
    if not isinstance(variants, dict) or not all(
            isinstance(k, str) and ARM_RE.match(k) and isinstance(v, str) and v.strip()
            for k, v in variants.items()):
        raise BenchError("%s has prompt_variants that is not an object of variant names to "
                         "prompts; fix it" % path)
    answers = os.path.join(task_dir(task), "answers.json")
    if not os.path.isfile(answers):
        raise BenchError("task %s has no answers.json at %s; add the scripted user's rules"
                         % (task, answers))
    return {"prompt": prompt, "allowed_tools": tools, "gate_floor": floor,
            "answers": answers, "prompt_variants": variants}


def task_prompt(spec, task, variant):
    """The task's prompt, or its named prompt variant; UsageError for an unknown name."""
    if variant is None:
        return spec["prompt"]
    if variant not in spec["prompt_variants"]:
        raise UsageError("--prompt-variant %r is not in task %s's prompt_variants (%s); give "
                         "one of them" % (variant, task,
                                          ", ".join(sorted(spec["prompt_variants"])) or "none"))
    return spec["prompt_variants"][variant]


def resolve_program(claude):
    """The program argv: a path is made absolute, a .py file runs with this Python."""
    path = claude
    if os.sep in claude or os.path.isfile(claude):
        path = os.path.abspath(claude)
    else:
        found = shutil.which(claude)
        if found:
            path = os.path.abspath(found)
    if path.endswith(".py"):
        return [sys.executable, path]
    return [path]


def check_program(claude, program):
    """Refuse a --claude program that cannot start, before the run folder is filled."""
    path = program[-1]
    if not os.path.isabs(path):
        raise UsageError("--claude %s is not found on PATH; give the claude program's path"
                         % claude)
    if not os.path.isfile(path):
        raise UsageError("--claude %s (%s) is not a file; give the claude program's path"
                         % (claude, path))
    if len(program) == 1 and not os.access(path, os.X_OK):
        raise UsageError("--claude %s (%s) is not executable; make it executable or give "
                         "another program" % (claude, path))


def check_out_folder(out):
    real = os.path.realpath(out)
    forbidden = [(os.path.realpath(repo_root()), "the work tree that holds bench.py")]
    homes = []
    for name in ("HOME", "BENCH_REAL_HOME"):
        if os.environ.get(name):
            homes.append(os.environ[name])
    for home in homes:
        for sub in (".claude", ".agents"):
            forbidden.append((os.path.realpath(os.path.join(home, sub)),
                              "the real home's %s folder" % sub))
    for root, what in forbidden:
        if is_inside(real, root):
            raise UsageError("--out %s is inside %s (%s); give a run folder outside it"
                             % (out, what, root))
    if os.path.exists(real) and (not os.path.isdir(real) or os.listdir(real)):
        raise UsageError("--out %s is not an empty folder; give a new or empty run folder"
                         % out)
    return real


def check_run_options(args):
    budget = args.max_budget_usd
    if budget is None:
        raise UsageError("--max-budget-usd is missing; give the session budget in USD, "
                         "above 0 and at most %s" % session_mod().MAX_BUDGET_USD)
    if math.isnan(budget) or not (0 < budget <= session_mod().MAX_BUDGET_USD):
        raise UsageError("--max-budget-usd %s is not above 0 and at most %s (the owner's "
                         "cap); give a budget in that range" % (budget,
                                                               session_mod().MAX_BUDGET_USD))
    if math.isnan(args.turn_timeout) or args.turn_timeout <= 0:
        raise UsageError("--turn-timeout %s is not a number of seconds above 0; give one"
                         % args.turn_timeout)
    if not ARM_RE.match(args.arm):
        raise UsageError("--arm %r is not a name of letters, digits, '.', '_' or '-'; give "
                         "one" % args.arm)
    if not args.model.strip():
        raise UsageError("--model is empty; give a model name")
    if args.skills == "none":
        skills = None
    else:
        skills = os.path.abspath(args.skills)
        if not os.path.isdir(skills):
            raise UsageError("--skills %s is not a folder; give a staged variant folder "
                             "(bench.py stage) or none" % args.skills)
    return skills


def session_mod():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import session
    return session


def isolate_mod():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import isolate
    return isolate


def run_env(isolate, home, shims, pr_log, auth="api-key", real_home=None):
    env = isolate.session_env(home, shims, pr_log, auth=auth, real_home=real_home)
    if os.environ.get(FAKE_SCRIPT_VAR):
        env[FAKE_SCRIPT_VAR] = os.environ[FAKE_SCRIPT_VAR]
    return env


def read_pr_log(path):
    records = []
    if not os.path.isfile(path):
        return records
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                records.append(rec)
    return records


def branch_commit(git_dir_args, cwd, branch):
    if not isinstance(branch, str) or not branch:
        return None
    proc = git(git_dir_args + ["rev-parse", "--verify", "--quiet",
                               "refs/heads/%s^{commit}" % branch], cwd, check=False, text=True)
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None


def export_commit(git_dir_args, cwd, commit, dest):
    archive = subprocess.Popen(["git"] + GIT_SAFE + git_dir_args + ["archive", "--format=tar",
                                                                    commit],
                               cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    untar = subprocess.run(["tar", "-xf", "-", "-C", dest], stdin=archive.stdout,
                           capture_output=True)
    archive.stdout.close()
    archive.stderr.read()
    archive.wait()
    return archive.returncode == 0 and untar.returncode == 0


def build_solution(workdir, origin, pr_log, working_branch, solution, skip=(".git",)):
    """Write solution/tree and solution/pr.json; return (tree_source, pr record)."""
    records = read_pr_log(pr_log)
    last = records[-1] if records else {}
    tree = os.path.join(solution, "tree")
    os.makedirs(tree)
    source = "folder"
    head = last.get("head")
    for args, cwd in (([], workdir), (["--git-dir", origin], os.path.dirname(origin))):
        if not records or (not args and not os.path.isdir(os.path.join(workdir, ".git"))) \
                or (args and not os.path.isdir(origin)):
            continue
        commit = branch_commit(args, cwd, head)
        if commit and export_commit(args, cwd, commit, tree):
            source = "pr-head"
            break
        shutil.rmtree(tree)
        os.makedirs(tree)
    if source == "folder":
        shutil.copytree(workdir, tree, dirs_exist_ok=True, symlinks=True,
                        ignore=lambda d, names: [n for n in names if n in skip]
                        if d == workdir else [])
    pr = {"count": len(records), "base": last.get("base"), "head": last.get("head"),
          "body": last.get("body"), "working_branch": working_branch}
    with open(os.path.join(solution, "pr.json"), "w", encoding="utf-8") as fh:
        json.dump(pr, fh, indent=2)
        fh.write("\n")
    return source, pr


def skills_called(session_dir):
    """The skill names of every Skill tool_use event in the session's turn files, in order.

    A subagent's calls count too. A Skill event with no string `skill` input is left out."""
    files = sorted((n for n in os.listdir(session_dir) if re.match(r"^turn-\d+\.jsonl$", n)),
                   key=lambda n: int(n[5:-6]))
    names = []
    for name in files:
        with open(os.path.join(session_dir, name), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict) or event.get("type") != "assistant":
                    continue
                content = (event.get("message") or {}).get("content")
                for item in content if isinstance(content, list) else []:
                    if isinstance(item, dict) and item.get("type") == "tool_use" and \
                            item.get("name") == "Skill":
                        skill = (item.get("input") or {}).get("skill")
                        if isinstance(skill, str) and skill:
                            names.append(skill)
    return names


STOP_LINE_RE = re.compile(r"^STOP: (.+?)\s*$")


def _tool_result_texts(item):
    content = item.get("content")
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                yield part["text"]


def last_tool_stop(session_dir):
    """The last `STOP: <reason>` line in any tool result of the session, or None.

    R16 open point 5: a factory run that ends on a STOP is not a success, except
    `STOP: human merge`, the stop that hands a proven PR to the owner. The report reads
    this field; a record written before it existed has no `last_stop` key."""
    files = sorted((n for n in os.listdir(session_dir) if re.match(r"^turn-\d+\.jsonl$", n)),
                   key=lambda n: int(n[5:-6]))
    last = None
    for name in files:
        with open(os.path.join(session_dir, name), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict) or event.get("type") != "user":
                    continue
                content = (event.get("message") or {}).get("content")
                for item in content if isinstance(content, list) else []:
                    if not (isinstance(item, dict) and item.get("type") == "tool_result"):
                        continue
                    for text in _tool_result_texts(item):
                        for ln in text.splitlines():
                            m = STOP_LINE_RE.match(ln.strip())
                            if m:
                                last = m.group(1)
    return last


RUN_RESULT_KIND = "/skill-contract/run-result/v1"
HOME_SKILL_DIRS = (".claude/skills", ".agents/skills")


def run_results(workdir):
    """The workdir's run-result envelopes (factory-conductor `finish`), sorted relative paths.

    An envelope is an in-toto statement (a JSON file under `.skill-contract/envelopes/`)
    whose `predicateType` ends with RUN_RESULT_KIND. A file that cannot be read or parsed
    is left out."""
    base = os.path.join(workdir, ".skill-contract", "envelopes")
    found = []
    for root, _dirs, files in os.walk(base):
        for name in files:
            path = os.path.join(root, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    doc = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(doc, dict) and str(doc.get("predicateType", "")).endswith(RUN_RESULT_KIND):
                found.append(os.path.relpath(path, workdir))
    return sorted(found)


GRANT_GLOB_PREFIX = "autonomy-grant-v1-"


def seconds_before_grant(workdir, started_at):
    """Seconds from the session start to the first autonomy grant in the workdir, or None.

    Read from the grant file's mtime (write_grant.py writes it once), so a wall-clock step
    during the session moves it; the turn durations use the monotonic clock instead."""
    base = os.path.join(workdir, ".skill-contract", "envelopes")
    try:
        names = [n for n in os.listdir(base)
                 if n.startswith(GRANT_GLOB_PREFIX) and n.endswith(".json")]
    except OSError:
        return None
    times = []
    for name in names:
        try:
            times.append(os.stat(os.path.join(base, name)).st_mtime)
        except OSError:
            continue
    if not times or started_at is None:
        return None
    return round(max(0.0, min(times) - started_at), 3)


def evidence_facts(workdir):
    """(evidence_gate, evidence_ok) of the workdir's conductor runs; (None, None) for none.

    evidence_gate: every run's plan has a verification block. evidence_ok: the gate is on,
    at least one task merged, and every merged task has a passing evidence verdict in
    state.json from a verifier other than its owner, and an `evidence` event with ok true
    from that verifier in the run's log."""
    base = os.path.join(workdir, ".skill-contract", "runs")
    try:
        runs = sorted(os.listdir(base))
    except OSError:
        return None, None
    states = []
    for run_id in runs:
        try:
            with open(os.path.join(base, run_id, "state.json"), encoding="utf-8") as fh:
                st = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(st, dict):
            states.append((run_id, st))
    if not states:
        return None, None
    gate = all(bool(st.get("verification")) for _run, st in states)
    merged = 0
    ok = gate
    for run_id, st in states:
        events = []
        try:
            with open(os.path.join(base, run_id, "autonomy-log.jsonl"), encoding="utf-8",
                      errors="replace") as fh:
                for line in fh:
                    try:
                        events.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            pass
        tasks = st.get("tasks") if isinstance(st.get("tasks"), dict) else {}
        for tid, t in tasks.items():
            if not isinstance(t, dict) or not t.get("merge_commit"):
                continue
            merged += 1
            ev = t.get("evidence") if isinstance(t.get("evidence"), dict) else {}
            verifier = ev.get("verifier")
            logged = any(isinstance(e, dict) and e.get("event") == "evidence"
                         and e.get("task") == tid and e.get("ok") is True
                         and e.get("verifier") == verifier for e in events)
            if not (ev.get("verdict") == "pass" and verifier
                    and verifier != t.get("owner") and logged):
                ok = False
    return gate, bool(ok and merged)


def home_skill_refs(session_dir, real_home):
    """Tool inputs of the session that name a skill folder of the real home, in order.

    Under subscription auth the session runs with the real HOME, so a helper lookup such
    as `find ~/.claude ...` could reach the owner's installed skills instead of the staged
    ones. Each entry is the first 160 characters of one tool_use input, as JSON."""
    if not real_home:
        return []
    marks = [os.path.join(real_home, d) for d in HOME_SKILL_DIRS]
    marks += ["~/" + d for d in HOME_SKILL_DIRS] + ["$HOME/" + d for d in HOME_SKILL_DIRS]
    marks += ["find ~/.claude", "find ~/.agents"]
    refs = []
    for name in sorted((n for n in os.listdir(session_dir) if re.match(r"^turn-\d+\.jsonl$", n)),
                       key=lambda n: int(n[5:-6])):
        with open(os.path.join(session_dir, name), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict) or event.get("type") != "assistant":
                    continue
                content = (event.get("message") or {}).get("content")
                for item in content if isinstance(content, list) else []:
                    if isinstance(item, dict) and item.get("type") == "tool_use":
                        text = json.dumps(item.get("input"), ensure_ascii=False)
                        if any(m in text for m in marks):
                            refs.append(text[:160])
    return refs


def salvage_session(session, session_dir, session_id, exc):
    """A session result for a session that stopped on an OSError (void session-error).

    The cost is the running total of the last result event (session.running_cost) and the
    tokens are summed from the result events in the turn files; the cost is None when a
    turn that printed events has no result cost."""
    files = sorted((n for n in os.listdir(session_dir) if re.match(r"^turn-\d+\.jsonl$", n)),
                   key=lambda n: int(n[5:-6]))
    cost, tokens, init_skills, calls = 0.0, {k: 0 for k in session.TOKEN_KEYS}, None, 0
    init_seen = False
    for name in files:
        events = []
        with open(os.path.join(session_dir, name), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    events.append(event)
        if not events:
            continue
        calls += 1
        for event in events:
            if not init_seen and event.get("type") == "system" and \
                    event.get("subtype") == "init":
                init_seen = True
                if isinstance(event.get("skills"), list):
                    init_skills = [str(x) for x in event["skills"]]
        results = [e for e in events if e.get("type") == "result"]
        value = results[-1].get("total_cost_usd") if results else None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and \
                cost is not None:
            cost = session.running_cost(cost, value)
            usage = results[-1].get("usage") or {}
            for key in session.TOKEN_KEYS:
                if isinstance(usage.get(key), (int, float)):
                    tokens[key] += usage[key]
        else:
            cost = None
    replies = max(0, len(files) - 1)
    return {"end": session.END_ERROR, "void": session.VOID_SESSION_ERROR,
            "replies": replies, "reply_texts": [], "calls": calls, "cost_usd": cost,
            "tokens": tokens, "session_id": session_id, "init_skills": init_skills,
            "init_has_skills": init_skills is not None,
            "detail": "call %d could not start (%s: %s)" % (len(files), exc.__class__.__name__,
                                                            exc)}


def fmt_number(value):
    if value is None:
        return "null"
    return "%g" % round(value, 6)


def setup_session(isolate, args, out, skills, tag, real_home):
    """Make a run folder's isolated home, shims, prepared workdir, env and session folder.

    `run` and `probe` both call it, so a probe session has the run's isolation. Returns
    (home, shims, staged, workdir, working_branch, pr_log, env, session_dir)."""
    subscription = args.auth == isolate.AUTH_SUBSCRIPTION
    os.makedirs(out, exist_ok=True)
    try:
        home = isolate.make_home(out, None if subscription else skills)
        shims = isolate.copy_shims(out)
        staged = isolate.staged_names(skills)
    except isolate.IsolateError as exc:
        raise BenchError("%s: %s" % (tag, exc))
    workdir = os.path.join(out, "work")
    prepare(args.task, workdir)
    branch = git(["symbolic-ref", "--quiet", "--short", "HEAD"], workdir, check=False,
                 text=True)
    working_branch = branch.stdout.strip() or BENCH_BRANCH
    if subscription:
        try:
            isolate.install_project_skills(workdir, skills)
        except isolate.IsolateError as exc:
            raise BenchError("%s: %s" % (tag, exc))
    pr_log = os.path.join(out, "prs.jsonl")
    env = run_env(isolate, home, shims, pr_log, args.auth,
                  real_home if subscription else None)
    # {skill_dir:<name>} resolves through SKILL_CONTRACT_PATH first (workflow-file spec R16):
    # point it at the copy the session loads, or at an empty folder in the none arm, so a
    # user-level copy outside the run never stands in for a staged skill.
    if skills is None:
        contract_path = os.path.join(out, "no-skills")
        os.makedirs(contract_path, exist_ok=True)
    elif subscription:
        contract_path = os.path.join(workdir, ".claude", "skills")
    else:
        contract_path = os.path.join(home, ".claude", "skills")
    env["SKILL_CONTRACT_PATH"] = contract_path
    session_dir = os.path.join(out, "session")
    os.makedirs(session_dir)
    return home, shims, staged, workdir, working_branch, pr_log, env, session_dir


def run(args):
    session = session_mod()
    isolate = isolate_mod()
    skills = check_run_options(args)
    out = check_out_folder(args.out)
    spec = load_task(args.task)
    prompt = task_prompt(spec, args.task, args.prompt_variant)
    program = resolve_program(args.claude)
    tag = "%s %s" % (args.task, args.arm)

    subscription = args.auth == isolate.AUTH_SUBSCRIPTION
    if args.dry_run:
        home = os.path.join(out, "home")
        try:
            env = run_env(isolate, home, os.path.join(out, "shims"),
                          os.path.join(out, "prs.jsonl"), args.auth,
                          isolate.real_home() if subscription else None)
        except isolate.IsolateError as exc:
            raise BenchError("%s: %s" % (tag, exc))
        argv = session.call_argv(program, prompt, session_id="<new session id>",
                                 resume=False,
                                 mcp_config=os.path.join(out, "session",
                                                         session.CLAUDE_FLAGS[
                                                             "mcp_config_file"]),
                                 allowed_tools=spec["allowed_tools"], model=args.model,
                                 call_budget=args.max_budget_usd)
        print("DRY_RUN: %s argv %s" % (tag, json.dumps(argv)))
        print("DRY_RUN: %s env %s" % (tag, " ".join(isolate.env_names(env))))
        print("DRY_RUN: %s no session started, nothing written; run again without "
              "--dry-run to start it" % tag)
        return 0

    check_program(args.claude, program)
    real_home = isolate.real_home()
    home, shims, staged, workdir, working_branch, pr_log, env, session_dir = \
        setup_session(isolate, args, out, skills, tag, real_home)

    before = isolate.real_home_hash(real_home)
    session_id = str(uuid.uuid4())
    try:
        result = session.drive_session(
            program, prompt, workdir=workdir, out_dir=session_dir,
            answers=spec["answers"], allowed_tools=spec["allowed_tools"], model=args.model,
            budget=args.max_budget_usd, env=env, turn_timeout=args.turn_timeout,
            session_id=session_id)
    except session.SessionError as exc:
        raise BenchError("%s: the session could not start: %s" % (tag, exc))
    except OSError as exc:
        # A call could not start (for example, the agent removed its own workdir). The
        # spend so far is still recorded, from the turn files, and the run is void.
        result = salvage_session(session, session_dir, session_id, exc)
    after = isolate.real_home_hash(real_home)

    solution = os.path.join(out, "solution")
    tree_source, pr, code, stdout, stderr = None, None, None, "", ""
    try:
        os.makedirs(solution)
        tree_source, pr = build_solution(workdir, workdir.rstrip(os.sep) + ".origin.git",
                                         pr_log, working_branch, solution,
                                         skip=(".git", ".claude") if subscription
                                         else (".git",))
        check_env = run_env(isolate, home, shims, pr_log)
        check_env.pop(isolate.KEY_VAR, None)
        code, stdout, stderr = run_checks(args.task, solution, check_env)
    except (OSError, shutil.Error, BenchError, subprocess.SubprocessError) as exc:
        stderr = "%s: %s" % (exc.__class__.__name__, exc)
    checks = [line for line in stdout.splitlines() if CHECK_LINE_RE.match(line)]
    outcome = None
    for line in stdout.splitlines():
        m = CHECKS_RESULT_RE.match(line.strip())
        if m and int(m.group(2)) > 0:
            outcome = int(m.group(1)) / int(m.group(2))
    outcome_r16 = None
    for line in stdout.splitlines():
        m = CHECKS_R16_RE.match(line.strip())
        if m and int(m.group(2)) > 0:
            outcome_r16 = int(m.group(1)) / int(m.group(2))
    # The grading failed: the checks exited 2, did not run, or printed no result line.
    check_failed = code is None or code == 2 or outcome is None
    if check_failed:
        outcome = outcome_r16 = None
    if outcome_r16 is not None:
        outcome_r16 = int(outcome_r16) if float(outcome_r16).is_integer() \
            else round(outcome_r16, 4)
    # End reply-cap always scores 0 (D8), even when the grading failed.
    if result["end"] == session.END_REPLY_CAP:
        outcome = 0
    if outcome is not None and float(outcome).is_integer():
        outcome = int(outcome)
    elif outcome is not None:
        outcome = round(outcome, 4)

    arm_void = isolate.check_arm(result["init_skills"], staged)
    called = skills_called(session_dir)
    last_stop = last_tool_stop(session_dir)
    results = run_results(workdir)
    gate, evidence_ok = evidence_facts(workdir)
    home_refs = home_skill_refs(session_dir, real_home)
    voids = [result["void"], arm_void, VOID_REAL_HOME if before != after else None,
             VOID_CHECK_ERROR if check_failed else None]
    void = next((v for v in voids if v), None)
    record = {
        "task": args.task, "arm": args.arm,
        "arm_kind": "none" if skills is None else "skills",
        "skills": skills, "staged": staged, "model": args.model, "auth": args.auth,
        "prompt_variant": args.prompt_variant,
        "outcome": outcome, "outcome_r16": outcome_r16, "checks": checks,
        "check_exit": code,
        "end": result["end"], "detail": result["detail"],
        "replies": result["replies"], "reply_texts": result["reply_texts"],
        "interventions": max(0, result["replies"] - spec["gate_floor"]),
        "gate_floor": spec["gate_floor"], "calls": result["calls"],
        "cost_usd": result["cost_usd"], "tokens": result["tokens"],
        "budget_usd": args.max_budget_usd, "session_id": result["session_id"],
        "init_skills": result["init_skills"], "skills_called": called,
        "run_results": results, "home_skill_refs": home_refs,
        "tree_source": tree_source,
        "working_branch": working_branch, "pr": pr, "void": void,
        "turn_seconds": result.get("turn_seconds", []),
        "wall_clock_s": round(sum(result.get("turn_seconds", [])), 3),
        "seconds_before_grant": seconds_before_grant(workdir, result.get("started_at")),
        "evidence_gate": gate, "evidence_ok": evidence_ok, "last_stop": last_stop,
    }
    with open(os.path.join(out, "run.json"), "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2)
        fh.write("\n")
    if arm_void and void == arm_void:
        print(isolate.arm_problem(args.arm, arm_void), file=sys.stderr)
    if void == VOID_REAL_HOME:
        print("RUN_VOID: %s real-home-changed: the session changed the skills or settings "
              "of %s; restore them and run again in a new run folder" % (tag, real_home),
              file=sys.stderr)
    if void == VOID_CHECK_ERROR:
        print("RUN_VOID: %s check-error: the hidden checks could not grade %s (%s); fix the "
              "solution builder or the checks and run again"
              % (tag, solution, stderr.strip().splitlines()[-1] if stderr.strip() else "-"),
              file=sys.stderr)
    if result["void"]:
        print("RUN_VOID: %s %s: %s; see %s and run again in a new run folder"
              % (tag, result["void"], result["detail"], session_dir), file=sys.stderr)
    print("RUN: %s outcome=%s end=%s replies=%d cost=%s void=%s %s" % (
        tag, fmt_number(outcome), result["end"], result["replies"],
        fmt_number(result["cost_usd"]), void or "no", out))
    print("SKILLS_CALLED: %s %s" % (tag, " ".join(called) or "none"))
    print("RUN_RESULTS: %s %d" % (tag, len(results)))
    if home_refs:
        print("HOME_SKILL_REFS: %s %d (the session named a skill folder of the real home; "
              "read home_skill_refs in run.json)" % (tag, len(home_refs)))
    return 0


PROBE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_PROBE_REPEAT = 10


def load_probes(path):
    """Read a probes file; raise UsageError naming the file and the fix when it is bad."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise UsageError("probes file %s cannot be read as JSON (%s); give a probes file "
                         "such as scripts/bench/probes.json" % (path, exc))
    probes = data.get("probes") if isinstance(data, dict) else None
    if not isinstance(data, dict) or not isinstance(data.get("task"), str) or \
            not isinstance(probes, list) or not probes:
        raise UsageError("probes file %s needs a task name and a non-empty probes list"
                         % path)
    seen = set()
    for i, p in enumerate(probes):
        where = "probe %d of %s" % (i + 1, path)
        if not isinstance(p, dict) or not PROBE_ID_RE.match(str(p.get("id", ""))):
            raise UsageError("%s has no id of lower-case letters, digits and '-'" % where)
        if p["id"] in seen:
            raise UsageError("%s repeats the id %s; give each probe its own id"
                             % (where, p["id"]))
        seen.add(p["id"])
        if not isinstance(p.get("prompt"), str) or not p["prompt"].strip():
            raise UsageError("%s (%s) has no prompt" % (where, p["id"]))
        if p.get("expect") != "none" and p.get("expect") not in FACTORY_SKILLS:
            raise UsageError("%s (%s) expects %r; give a factory skill or none"
                             % (where, p["id"], p.get("expect")))
        if not isinstance(p.get("held_out"), bool):
            raise UsageError("%s (%s) needs held_out true or false" % (where, p["id"]))
    return data["task"], probes


def probe_hit(expect, called):
    """True when the first call did what the probe expects (see the probe docstring)."""
    factory = [name for name in called if name in FACTORY_SKILLS]
    if expect == "none":
        return not factory
    return expect in factory


def probe(args):
    """Run each probe as one capped session; write probe.json per session; print hits."""
    session = session_mod()
    isolate = isolate_mod()
    task, probes = load_probes(args.probes)
    args.task = task
    skills = check_run_options(args)
    if args.repeat < 1 or args.repeat > MAX_PROBE_REPEAT:
        raise UsageError("--repeat %d is not 1 to %d; give a repeat count in that range"
                         % (args.repeat, MAX_PROBE_REPEAT))
    out = check_out_folder(args.out)
    spec = load_task(task)
    program = resolve_program(args.claude)
    check_program(args.claude, program)
    real_home = isolate.real_home()
    totals = {"hits": 0, "n": 0, "void": 0, "cost": 0.0}
    groups = {}
    for p in probes:
        for r in range(1, args.repeat + 1):
            name = "%s-%d" % (p["id"], r)
            tag = "%s %s %s" % (task, args.arm, name)
            folder = os.path.join(out, name)
            _, _, staged, workdir, _, _, env, session_dir = \
                setup_session(isolate, args, folder, skills, tag, real_home)
            try:
                result = session.drive_session(
                    program, p["prompt"], workdir=workdir, out_dir=session_dir,
                    answers=spec["answers"], allowed_tools=spec["allowed_tools"],
                    model=args.model, budget=args.max_budget_usd, env=env,
                    turn_timeout=args.turn_timeout, max_calls=1)
            except session.SessionError as exc:
                raise BenchError("%s: the session could not start: %s" % (tag, exc))
            except OSError as exc:
                result = salvage_session(session, session_dir, str(uuid.uuid4()), exc)
            called = skills_called(session_dir)
            void = result["void"] or isolate.check_arm(result["init_skills"], staged)
            hit = None if void else probe_hit(p["expect"], called)
            record = {"probe": p["id"], "repeat": r, "task": task, "arm": args.arm,
                      "expect": p["expect"], "held_out": p["held_out"],
                      "skills_called": called, "hit": hit, "void": void,
                      "end": result["end"], "cost_usd": result["cost_usd"],
                      "model": args.model, "auth": args.auth, "staged": staged}
            with open(os.path.join(folder, "probe.json"), "w", encoding="utf-8") as fh:
                json.dump(record, fh, indent=2)
                fh.write("\n")
            if isinstance(result["cost_usd"], (int, float)):
                totals["cost"] += result["cost_usd"]
            if void:
                totals["void"] += 1
            else:
                totals["n"] += 1
                totals["hits"] += int(hit)
                kind = ("negative" if p["expect"] == "none" else "positive",
                        "held_out" if p["held_out"] else "tuned")
                for key in kind:
                    g = groups.setdefault(key, [0, 0])
                    g[0] += int(hit)
                    g[1] += 1
            print("PROBE: %s expect=%s called=%s hit=%s void=%s cost=%s" % (
                tag, p["expect"], ",".join(called) or "none",
                "-" if hit is None else ("yes" if hit else "no"), void or "no",
                fmt_number(result["cost_usd"])))
    parts = " ".join("%s=%d/%d" % (k, groups[k][0], groups[k][1])
                     for k in ("positive", "negative", "held_out", "tuned") if k in groups)
    print("PROBES: %s hits=%d/%d %s void=%d cost=%s" % (
        args.arm, totals["hits"], totals["n"], parts, totals["void"],
        fmt_number(round(totals["cost"], 6))))
    return 3 if totals["void"] else 0


ELICIT_RECORD = "elicit.json"
ELICIT_RESULTS = "results.json"


def elicit_mod():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import elicit
    return elicit


def first_message(session_dir):
    """The text of the first call's result event, or "" when there is none."""
    path = os.path.join(session_dir, "turn-1.jsonl")
    text = ""
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("type") == "result" and \
                        isinstance(event.get("result"), str):
                    text = event["result"]
    except OSError:
        return ""
    return text


def elicit_cmd(args):
    """Run a task's first question round as one capped call per session; score the gaps.

    Each session is one call (the probe's isolation), so it stops at the agent's first
    message. elicit.py scores the questions in that message against the task's gaps.json:
    recall is the share of planted gaps that a question asked for. Writes elicit.json per
    session and <out>/results.json (task, arm, outcome = recall) for stats.py, and prints
    ELICIT lines. Exit 3 when a session is void."""
    session = session_mod()
    isolate = isolate_mod()
    elicit = elicit_mod()
    skills = check_run_options(args)
    if args.repeat < 1 or args.repeat > MAX_PROBE_REPEAT:
        raise UsageError("--repeat %d is not 1 to %d; give a repeat count in that range"
                         % (args.repeat, MAX_PROBE_REPEAT))
    spec = load_task(args.task)
    gaps_path = os.path.join(task_dir(args.task), "gaps.json")
    try:
        gaps = elicit.load(gaps_path)
    except elicit.InputError as exc:
        raise BenchError("task %s has no usable gaps.json: %s" % (args.task, exc))
    prompt = task_prompt(spec, args.task, args.prompt_variant)
    out = check_out_folder(args.out)
    program = resolve_program(args.claude)
    check_program(args.claude, program)
    real_home = isolate.real_home()
    results, voids, cost = [], 0, 0.0
    for r in range(1, args.repeat + 1):
        name = "%s-%d" % (args.arm, r)
        tag = "%s %s" % (args.task, name)
        folder = os.path.join(out, name)
        _, _, staged, workdir, _, _, env, session_dir = \
            setup_session(isolate, args, folder, skills, tag, real_home)
        try:
            result = session.drive_session(
                program, prompt, workdir=workdir, out_dir=session_dir,
                answers=spec["answers"], allowed_tools=spec["allowed_tools"],
                model=args.model, budget=args.max_budget_usd, env=env,
                turn_timeout=args.turn_timeout, max_calls=1)
        except session.SessionError as exc:
            raise BenchError("%s: the session could not start: %s" % (tag, exc))
        except OSError as exc:
            result = salvage_session(session, session_dir, str(uuid.uuid4()), exc)
        called = skills_called(session_dir)
        void = result["void"] or isolate.check_arm(result["init_skills"], staged)
        score = elicit.score(gaps, first_message(session_dir))
        record = {"task": args.task, "arm": args.arm, "repeat": r,
                  "prompt_variant": args.prompt_variant,
                  "outcome": None if void else round(score["recall"], 4),
                  "fired": score["fired"], "decoys": score["decoys"],
                  "questions": score["questions"], "skills_called": called,
                  "void": void, "end": result["end"], "cost_usd": result["cost_usd"],
                  "model": args.model, "auth": args.auth, "staged": staged}
        with open(os.path.join(folder, ELICIT_RECORD), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2)
            fh.write("\n")
        if isinstance(result["cost_usd"], (int, float)):
            cost += result["cost_usd"]
        if void:
            voids += 1
        else:
            results.append({"task": args.task, "arm": args.arm,
                            "outcome": record["outcome"]})
        print("%s skills=%s void=%s cost=%s" % (
            elicit.line(score).replace("ELICIT:", "ELICIT: %s" % tag, 1),
            ",".join(called) or "none", void or "no", fmt_number(result["cost_usd"])))
    with open(os.path.join(out, ELICIT_RESULTS), "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
        fh.write("\n")
    mean = sum(x["outcome"] for x in results) / len(results) if results else 0.0
    print("ELICITS: %s %s sessions=%d void=%d mean_recall=%.3f cost=%s results=%s" % (
        args.task, args.arm, len(results), voids, mean, fmt_number(round(cost, 6)),
        os.path.join(out, ELICIT_RESULTS)))
    return 3 if voids else 0


RUN_RECORD = "run.json"
# The folders that `run` makes in its run folder: collect does not read a run.json inside
# them (an agent can write one in its workdir), but walks every other subfolder, because a
# run folder can hold another run folder.
RUN_OWN_FOLDERS = ("home", "shims", "work", "work.origin.git", "session", "solution")


def find_records(runs):
    """Every run.json under <runs>, sorted. Inside a run folder, the folders that `run`
    makes (RUN_OWN_FOLDERS) are skipped; every other subfolder is searched."""
    found = []

    def unreadable(exc):
        # A folder that cannot be listed may hold a run record: never skip it silently.
        raise BenchError("cannot read folder %s (%s); fix its permissions and run collect "
                         "again" % (exc.filename, exc.strerror or exc))

    for dirpath, dirnames, filenames in os.walk(runs, onerror=unreadable):
        skip = {".git"}
        if RUN_RECORD in filenames:
            found.append(os.path.join(dirpath, RUN_RECORD))
            skip.update(RUN_OWN_FOLDERS)
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
    return sorted(found)


def read_record(path):
    fix = "fix or remove %s and run collect again" % path
    try:
        with open(path, encoding="utf-8") as fh:
            record = json.load(fh)
    except OSError as exc:
        raise BenchError("cannot read run record %s (%s); %s" % (path, exc.strerror or exc, fix))
    except ValueError as exc:
        raise BenchError("run record %s is not valid JSON (%s); %s" % (path, exc, fix))
    if not isinstance(record, dict):
        raise BenchError("run record %s is not a JSON object; %s" % (path, fix))
    for key in ("task", "arm"):
        if not isinstance(record.get(key), str) or not record[key]:
            raise BenchError("run record %s has no string %s; %s" % (path, key, fix))
    void = record.setdefault("void", None)  # bench.py run always writes it; absent is null
    if void is not None and (not isinstance(void, str) or not void):
        raise BenchError("run record %s has void %r, not null or a reason; %s"
                         % (path, void, fix))
    outcome = record.get("outcome")
    if void is None and (isinstance(outcome, bool) or not isinstance(outcome, (int, float))
                         or not 0 <= outcome <= 1):
        raise BenchError("run record %s (task %s, arm %s) is not void but has outcome %r, "
                         "not a share from 0 to 1; %s"
                         % (path, record["task"], record["arm"], outcome, fix))
    cost = record.get("cost_usd")
    if cost is not None and (isinstance(cost, bool) or not isinstance(cost, (int, float))
                             or not math.isfinite(cost) or cost < 0):
        raise BenchError("run record %s (task %s, arm %s) has cost_usd %r, not null or a "
                         "finite number of at least 0; %s"
                         % (path, record["task"], record["arm"], cost, fix))
    return record


def collect(runs, results):
    if not os.path.isdir(runs):
        raise BenchError("runs folder %s does not exist; pass the folder that holds the run "
                         "folders" % runs)
    paths = find_records(runs)
    if not paths:
        raise BenchError("no %s under %s; pass the folder that holds the run folders of "
                         "bench.py run" % (RUN_RECORD, runs))
    records = [(path, read_record(path)) for path in paths]
    kept, voids, by_arm = [], [], {}
    cost, with_cost = 0.0, 0
    for path, record in records:
        by_arm.setdefault(record["arm"], 0)
        value = record.get("cost_usd")
        if value is not None:
            cost += value
            with_cost += 1
        if record["void"] is None:
            kept.append({"task": record["task"], "arm": record["arm"],
                         "outcome": record["outcome"]})
        else:
            by_arm[record["arm"]] += 1
            voids.append((os.path.dirname(path), record))
    try:
        os.makedirs(os.path.dirname(os.path.abspath(results)), exist_ok=True)
        with open(results, "w", encoding="utf-8") as fh:
            json.dump(kept, fh, indent=2)
            fh.write("\n")
    except OSError as exc:
        raise BenchError("cannot write results file %s (%s); pass a writable path"
                         % (results, exc.strerror or exc))
    for folder, record in voids:
        print("VOID: %s %s %s %s" % (folder, record["task"], record["arm"], record["void"]))
        print("COLLECT_VOID: %s %s %s %s is left out of %s; read %s, fix the cause and run "
              "the session again in a new run folder"
              % (folder, record["task"], record["arm"], record["void"], results,
                 os.path.join(folder, RUN_RECORD)), file=sys.stderr)
    print("VOID_BY_ARM: %s" % ", ".join("%s=%d" % (arm, by_arm[arm]) for arm in sorted(by_arm)))
    print("COLLECT: %d runs, %d void, cost=%s over %d records with cost"
          % (len(records), len(voids), fmt_number(cost), with_cost))
    if voids:
        print("bench.py: collect: %d void run(s) are not in %s; rerun them (VOID lines above) "
              "before you read the statistic" % (len(voids), results), file=sys.stderr)
        return 3
    return 0


REPORT_METRICS = ("outcome_rate", "score", "replies", "interventions", "cost", "wall")


def shared_success(rec):
    """The shared outcome of every arm (workflow-file spec R16): a PR is open and every
    hidden check passes."""
    pr = rec.get("pr")
    return (rec.get("outcome") == 1 and rec.get("check_exit") == 0
            and isinstance(pr, dict) and (pr.get("count") or 0) >= 1)


def r16_success(rec):
    """R16's own rule (open point 6): every check passes, pr_command included. A record
    with no `outcome_r16` predates the split and scored every check already."""
    pr = rec.get("pr")
    score = rec.get("outcome_r16", rec.get("outcome"))
    return (score == 1 and rec.get("outcome") == 1 and isinstance(pr, dict)
            and (pr.get("count") or 0) >= 1)


def stop_allows_success(rec):
    """R16 open point 5: a run whose last tool stop is not `STOP: human merge` is no
    success (`STOP: human integration-incomplete T8` counted as one in R16). A record
    with no `last_stop` key predates the field and is judged as before."""
    if "last_stop" not in rec:
        return True
    stop = rec.get("last_stop")
    return stop is None or str(stop).startswith("human merge")


def factory_success(rec):
    """Arms (a) to (c): the shared outcome plus factory-conductor called, a run-result, the
    evidence gate passed with a verifier other than the writer, the PR head on a run
    branch (`factory/<plan-slug>`), and no last tool stop but `STOP: human merge`."""
    pr = rec.get("pr") if isinstance(rec.get("pr"), dict) else {}
    return (shared_success(rec) and "factory-conductor" in (rec.get("skills_called") or [])
            and bool(rec.get("run_results")) and rec.get("evidence_ok") is True
            and str(pr.get("head") or "").startswith("factory/")
            and stop_allows_success(rec))


def mean(values):
    values = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return sum(values) / len(values) if values else None


def fmt_metric(value):
    return "n/a" if value is None else fmt_number(round(value, 3))


def report(runs, baseline):
    """Per-arm means, ratios to the baseline arm and success counts (R16's report)."""
    if not os.path.isdir(runs):
        raise BenchError("runs folder %s does not exist; pass the folder that holds the run "
                         "folders" % runs)
    paths = find_records(runs)
    if not paths:
        raise BenchError("no %s under %s; pass the folder that holds the run folders of "
                         "bench.py run" % (RUN_RECORD, runs))
    arms, voids, tasks = {}, {}, set()
    for path in paths:
        rec = read_record(path)
        voids.setdefault(rec["arm"], 0)
        if rec["void"] is not None:
            voids[rec["arm"]] += 1
            continue
        arms.setdefault(rec["arm"], []).append(rec)
        tasks.add(rec["task"])
    if baseline not in arms:
        raise BenchError("baseline arm %s has no run that is not void under %s; pass "
                         "--baseline with an arm that ran (arms: %s)"
                         % (baseline, runs, ", ".join(sorted(arms)) or "none"))
    means = {}
    for arm, recs in arms.items():
        means[arm] = {
            "outcome_rate": sum(map(shared_success, recs)) / len(recs),
            "score": mean([r.get("outcome") for r in recs]),
            "replies": mean([r.get("replies") for r in recs]),
            "interventions": mean([r.get("interventions") for r in recs]),
            "cost": mean([r.get("cost_usd") for r in recs]),
            "wall": mean([r.get("wall_clock_s") for r in recs]),
        }
    for arm in sorted(arms):
        recs, m = arms[arm], means[arm]
        print("REPORT_ARM: %s runs=%d void=%d %s" % (
            arm, len(recs), voids.get(arm, 0),
            " ".join("%s=%s" % (k, fmt_metric(m[k])) for k in REPORT_METRICS)))
        ratios = []
        for k in REPORT_METRICS:
            b = means[baseline][k]
            ratios.append("%s=%s" % (k, "n/a" if not b or m[k] is None
                                     else fmt_metric(m[k] / b)))
        print("REPORT_RATIO: %s %s" % (arm, " ".join(ratios)))
        wins = [r for r in recs if shared_success(r)]
        cost_per = (sum(r.get("cost_usd") or 0 for r in recs) / len(wins)) if wins else None
        wall_per = (sum(r.get("wall_clock_s") or 0 for r in recs) / len(wins)) if wins else None
        print("REPORT_SUCCESS: %s shared=%d/%d factory=%d/%d cost_per_success=%s "
              "wall_per_success=%s r16_rule=%d/%d" % (
                  arm, len(wins), len(recs), sum(map(factory_success, recs)), len(recs),
                  fmt_metric(cost_per), fmt_metric(wall_per),
                  sum(map(r16_success, recs)), len(recs)))
    if len(tasks) == 1:
        print("REPORT_NOTE: one task (%s) cannot support a general claim; R37 adds the task "
              "set" % next(iter(tasks)))
    print("REPORT: %d arms, baseline %s" % (len(arms), baseline))
    return 0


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
    p_run = sub.add_parser("run")
    p_run.add_argument("task")
    p_run.add_argument("--arm", required=True)
    p_run.add_argument("--skills", required=True)
    p_run.add_argument("--out", required=True)
    p_run.add_argument("--max-budget-usd", type=float)
    p_run.add_argument("--model", default=DEFAULT_MODEL)
    p_run.add_argument("--claude", default=DEFAULT_CLAUDE)
    p_run.add_argument("--turn-timeout", type=float, default=5400.0)
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--auth", choices=("api-key", "subscription"), default="api-key")
    p_run.add_argument("--prompt-variant")
    p_collect = sub.add_parser("collect")
    p_collect.add_argument("runs")
    p_collect.add_argument("results")
    p_report = sub.add_parser("report")
    p_report.add_argument("runs")
    p_report.add_argument("--baseline", required=True)
    p_probe = sub.add_parser("probe")
    p_probe.add_argument("probes")
    p_probe.add_argument("--arm", required=True)
    p_probe.add_argument("--skills", required=True)
    p_probe.add_argument("--out", required=True)
    p_probe.add_argument("--max-budget-usd", type=float)
    p_probe.add_argument("--model", default=DEFAULT_MODEL)
    p_probe.add_argument("--claude", default=DEFAULT_CLAUDE)
    p_probe.add_argument("--turn-timeout", type=float, default=1800.0)
    p_probe.add_argument("--repeat", type=int, default=1)
    p_probe.add_argument("--auth", choices=("api-key", "subscription"), default="api-key")
    p_elicit = sub.add_parser("elicit")
    p_elicit.add_argument("task")
    p_elicit.add_argument("--arm", required=True)
    p_elicit.add_argument("--skills", required=True)
    p_elicit.add_argument("--out", required=True)
    p_elicit.add_argument("--max-budget-usd", type=float)
    p_elicit.add_argument("--model", default=DEFAULT_MODEL)
    p_elicit.add_argument("--claude", default=DEFAULT_CLAUDE)
    p_elicit.add_argument("--turn-timeout", type=float, default=1800.0)
    p_elicit.add_argument("--repeat", type=int, default=1)
    p_elicit.add_argument("--prompt-variant")
    p_elicit.add_argument("--auth", choices=("api-key", "subscription"), default="api-key")
    for p in (p_stage, p_prep, p_check, p_run, p_collect, p_probe, p_elicit):
        p.error = parser.error
    try:
        args = parser.parse_args(argv)
        if args.command == "stage":
            return stage(args.ref, args.out_dir, args.variant)
        if args.command == "prepare":
            return prepare(args.task, args.workdir)
        if args.command == "check":
            return check(args.task, args.solution)
        if args.command == "run":
            return run(args)
        if args.command == "collect":
            return collect(args.runs, args.results)
        if args.command == "report":
            return report(args.runs, args.baseline)
        if args.command == "probe":
            return probe(args)
        if args.command == "elicit":
            return elicit_cmd(args)
        raise UsageError("give a command: stage, prepare, check, run, collect, report, "
                         "probe or elicit")
    except UsageError as exc:
        return fail(str(exc), usage=True)
    except BenchError as exc:
        return fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())
