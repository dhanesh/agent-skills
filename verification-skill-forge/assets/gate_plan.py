"""gate-plan: check a task-plan envelope against the verify skill's feature map before a
run (spec docs/factory/2026-12-03-forge-gate-plan-spec.md, R1).

factory-conductor's evidence gate makes each task prove every feature it declares plus
every feature whose anchor its diff touches. gate-plan predicts that set before the run,
with each task's `where` paths standing in for the diff, and reports:

    FAIL: <task> declares <feature>, which has no feature file
    FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where
    WARN: <task> has no where; touched features cannot be predicted
    FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell to the feature's cells or declare the feature that drives it
    GATE_PLAN: PASS|FAIL (<n> findings)

The cell check (spec docs/factory/2026-12-03-ontology-chain-spec.md, R5) runs after the
feature checks, in task order and then cell order. A task's `cells` compare with the
`- cells:` lines of the feature files the task declares, as committed at --base, after
forge.py's canonical_cell, so spacing does not matter. A task with no `cells` key gets
the same findings as before. A malformed `cells` value (not a list, an empty list, an
entry that is not a cell, or a cell listed twice) is unreadable input, as a task with no
id is: exit 2 with a message that names the task and the entry, because the fix is to
re-emit the plan, and factory-conductor's init refuses the same plan with exit 2.

The anchor rule (feature_map_at, derived_features) copies factory-conductor's
`feature_map_at` and `touched_features` exactly; a parity test keeps them together. The
map is read from a commit (--base, default HEAD), never from the working tree.

With --time (R4, decision D2) gate-plan also runs each distinct verify command once, in a
temporary clone of --base outside the repository that it removes afterwards, and stops
each command's whole process group at the cap (--cap, default DEFAULT_CAP, which equals
factory-conductor's VERIFY_TIMEOUT). A command is reported against the first task that
uses it. The time is a lower bound: the task's own code does not exist yet, so a
command's exit status is printed but not judged, and only a real timeout FAILs:

    TIME: <task> <seconds>s <command> (exit <n>)
    FAIL: <task> <command> did not finish inside <cap> s
    WARN: <task> <command> took <s> s, over 80% of the <cap> s cap
    WARN: <task> <command> not timed: it uses a {skill_dir} placeholder
    FAIL: <task> <command> breaks the skill-contract command rule (C6): <why>; not run

--time refuses a plan from intake or an idea (exit 2): no human has approved its
commands to run.

With --time --cmd <command> (repeatable, in place of the plan; spec
docs/factory/2026-12-03-feedback-fixes-spec.md, R5) gate-plan times commands with no plan:
each one is split with shlex, as spec_lint splits a [cmd: ...] hint, and goes through the
same command rule, {python} substitution, clone, cap and kill as a plan's commands. There
is no task, so `-` stands in its place, and no static check runs:

    TIME: - <seconds>s <command> (exit <n>)
    FAIL: - <command> did not finish inside <cap> s

--cmd with a plan argument, --cmd without --time, or a --cmd that shlex cannot split or
that is empty is unreadable input (exit 2).

gate-plan only reports: it writes no file in the repository and approves nothing. Exit
0 on PASS, 1 on FAIL, 2 on unreadable input. stdlib only.
"""
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

TASK_PLAN_TYPE = "https://github.com/dhanesh/agent-skills/skill-contract/task-plan/v1"
SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
# factory-conductor's VERIFY_TIMEOUT; test_gate_plan_time.py keeps the two equal.
DEFAULT_CAP = 600
WARN_SHARE = 0.8
# skill-contract commandment 6 (C6), as contract_check.py's _check_command reads it.
SKILL_DIR_RE = re.compile(r"^\{skill_dir:(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)\}")
PLACEHOLDER_RE = re.compile(r"\{[^{}]*\}")
BARE_PYTHON_RE = re.compile(r"^(?:python[0-9.]*|py)(?:\.exe)?$", re.IGNORECASE)
# Variables that would point git, or a verify command's git, at the real repository.
GIT_SCRUB = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
             "GIT_CEILING_DIRECTORIES")


class PlanError(Exception):
    """Unreadable input: the message says what is wrong and what to do next."""


def _git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)


def _blob(root, ref, path):
    r = _git(root, "cat-file", "blob", "%s:%s" % (ref, path))
    return r.stdout if r.returncode == 0 else None


def parse_feature_file(text):
    """(id, [anchors as written, normalised]) from a feature file's header: the `- id:`
    and `- anchors:` lines before the first `## ` line, as factory-conductor reads them."""
    fid, anchors = None, []
    for line in text.splitlines():
        if line.startswith("## "):
            break
        m = re.match(r"^- (id|anchors):\s*(.*)$", line.strip())
        if m and m.group(1) == "id":
            fid = m.group(2).strip()
        elif m:
            for a in m.group(2).split(","):
                a = a.strip().strip("`").split(":")[0].strip().rstrip("/")
                if a:
                    anchors.append(a)
    return fid, anchors


def app_dir(skill):
    """The app root that a verify skill at <app>/.claude/skills/<name> anchors under."""
    return os.path.dirname(os.path.dirname(os.path.dirname(skill)))


def feature_map_at(root, ref, skill):
    """{feature id: [anchor paths, repo-relative]} for <skill>/features/ as committed at
    ref, or None when git cannot list them. Only a file whose id equals its name without
    `.md` counts; README.md is the index, not a feature."""
    r = _git(root, "ls-tree", "--name-only", "%s:%s/features" % (ref, skill))
    if r.returncode != 0:
        return None
    app = app_dir(skill)
    out = {}
    for name in r.stdout.split():
        if not name.endswith(".md") or name == "README.md":
            continue
        fid, anchors = parse_feature_file(
            _blob(root, ref, "%s/features/%s" % (skill, name)) or "")
        if fid == name[:-3]:
            out[fid] = ["%s/%s" % (app, a) if app else a for a in anchors]
    return out


def matches(changed, anchor):
    """True when a changed path is the anchor or lies under it."""
    return changed == anchor or changed.startswith(anchor + "/")


def derived_features(fmap, paths):
    """{feature id: the first of its anchors that a path touches} for every feature in
    fmap that the paths touch."""
    out = {}
    for fid, anchors in fmap.items():
        for anchor in anchors:
            if any(matches(p, anchor) for p in paths):
                out[fid] = anchor
                break
    return out


def where_paths(where):
    """A task's `where` (a comma-separated string or a list) as a list of paths."""
    if isinstance(where, str):
        items = where.split(",")
    elif isinstance(where, list):
        items = [w for w in where if isinstance(w, str)]
    else:
        items = []
    return [p for p in (i.strip().strip("`").strip() for i in items) if p]


def plan_kind(payload):
    """plain | intake | idea: where the plan came from."""
    if payload.get("intake_items"):
        return "intake"
    if payload.get("ideas"):
        return "idea"
    return "plain"


def _inside(path, base):
    real, rb = os.path.realpath(path), os.path.realpath(base)
    return real == rb or real.startswith(rb + os.sep)


def load_plan(path, root):
    """The envelope's payload, after checking its predicateType and that every subject
    digest still matches its file under root. Raises PlanError."""
    try:
        with open(path, encoding="utf-8") as f:
            env = json.load(f)
    except (OSError, ValueError) as e:
        raise PlanError("cannot read the plan envelope %s (%s): pass a task-plan "
                        "envelope JSON file" % (path, e))
    if not isinstance(env, dict) or env.get("predicateType") != TASK_PLAN_TYPE:
        got = env.get("predicateType") if isinstance(env, dict) else None
        raise PlanError("%s has predicateType %r, not %s: pass a task-plan/v1 envelope"
                        % (path, got, TASK_PLAN_TYPE))
    subjects = env.get("subject")
    if not isinstance(subjects, list) or not subjects:
        raise PlanError("%s has no subject list: re-emit the plan with spec_to_tasks.py"
                        % path)
    for s in subjects:
        name = s.get("name") if isinstance(s, dict) else None
        want = (s.get("digest") or {}).get("sha256") if isinstance(s, dict) else None
        if not isinstance(name, str) or not name or not isinstance(want, str):
            raise PlanError("%s has a subject without a name and a sha256 digest: "
                            "re-emit the plan with spec_to_tasks.py" % path)
        full = os.path.join(root, name)
        if os.path.isabs(name) or not _inside(full, root) or not os.path.isfile(full):
            raise PlanError("subject %s is not a file under --root %s: pass the root the "
                            "plan was written from" % (name, root))
        with open(full, "rb") as f:
            got = hashlib.sha256(f.read()).hexdigest()
        if got != want:
            raise PlanError("subject %s changed since the plan was written (sha256 %s, "
                            "plan says %s): re-emit the plan from the current spec"
                            % (name, got[:12], want[:12]))
    pred = env.get("predicate")
    payload = pred.get("payload") if isinstance(pred, dict) else None
    if not isinstance(payload, dict) or not isinstance(payload.get("tasks"), list):
        raise PlanError("%s has no predicate.payload.tasks list: re-emit the plan with "
                        "spec_to_tasks.py" % path)
    for t in payload["tasks"]:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not t["id"]:
            raise PlanError("%s has a task without an id: re-emit the plan with "
                            "spec_to_tasks.py" % path)
        if "cells" in t:
            why = cells_problem(t["cells"])
            if why:
                raise PlanError("%s: task %s cells %s: re-emit the plan with "
                                "spec_to_tasks.py" % (path, t["id"], why))
    return payload


def _forge():
    """forge.py, which sits beside this file. Imported late, so that gate_plan loads on
    its own (the parity tests load it by path)."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import forge
    return forge


def cells_problem(cells):
    """None when a task's `cells` value is a non-empty list of distinct cells, else why
    it is not."""
    F = _forge()
    if not isinstance(cells, list):
        return "is not a list (got %s)" % type(cells).__name__
    if not cells:
        return "is an empty list"
    seen = set()
    for entry in cells:
        if not isinstance(entry, str):
            return "entry %r is not a string" % (entry,)
        why = F.cell_problem(entry)
        if why:
            return "entry %r %s" % (entry, why)
        cell = F.canonical_cell(entry)
        if cell in seen:
            return "entry %r is listed twice (as %s)" % (entry, cell)
        seen.add(cell)
    return None


def feature_cells_at(root, ref, skill, fid):
    """The canonical cells on the `- cells:` line of <skill>/features/<fid>.md as
    committed at ref; empty when it has none. Entries that are not cells are skipped:
    `forge.py lint` reports them."""
    F = _forge()
    text = _blob(root, ref, "%s/features/%s.md" % (skill, fid)) or ""
    value = F.feature_meta(text).get("cells")
    out = set()
    for entry in F.split_cells(value) if value else []:
        cell = F.canonical_cell(entry)
        if cell:
            out.add(cell)
    return out


def cell_findings(payload, fmap, root, ref, skill):
    """[(level, line)] for every task cell that no declared feature lists, in task order
    and then cell order. load_plan has already checked each `cells` value."""
    F = _forge()
    out, cache = [], {}
    for t in payload["tasks"]:
        if "cells" not in t:
            continue
        listed = set()
        for f in (t.get("features") or []):
            if isinstance(f, str) and f in fmap:
                if f not in cache:
                    cache[f] = feature_cells_at(root, ref, skill, f)
                listed |= cache[f]
        for entry in t["cells"]:
            cell = F.canonical_cell(entry)
            if cell not in listed:
                out.append(("FAIL", "%s covers %s, but no feature it declares lists that "
                            "cell; add the cell to the feature's cells or declare the "
                            "feature that drives it" % (t["id"], cell)))
    return out


def resolve_commit(root, ref):
    r = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options",
             ref + "^{commit}")
    sha = r.stdout.strip()
    return sha if r.returncode == 0 and SHA_RE.match(sha) else None


def findings(payload, fmap):
    """[(level, line)] for every task, in plan order."""
    out = []
    for t in payload["tasks"]:
        tid = t["id"]
        declared = [f for f in (t.get("features") or []) if isinstance(f, str)]
        for f in declared:
            if f not in fmap:
                out.append(("FAIL", "%s declares %s, which has no feature file"
                            % (tid, f)))
        paths = where_paths(t.get("where"))
        if not paths:
            out.append(("WARN", "%s has no where; touched features cannot be predicted"
                        % tid))
            continue
        for f, anchor in sorted(derived_features(fmap, paths).items()):
            if f not in declared:
                out.append(("FAIL", "%s will have to prove %s (its where touches %s); "
                            "declare it or narrow where" % (tid, f, anchor)))
    return out


def c6_problems(cmd):
    """[why] for every way cmd breaks the skill-contract command rule (C6): {python} or a
    bare program name first, no absolute path, no placeholder but a leading {python} or
    {skill_dir:<name>}. A copy of contract_check.py's _check_command (the skills install
    apart, so gate-plan cannot import it)."""
    if not isinstance(cmd, list) or not cmd or not all(isinstance(a, str) for a in cmd):
        return ["command must be a non-empty list of strings"]
    out = []
    head = cmd[0]
    if head != "{python}":
        if "/" in head or "\\" in head or re.match(r"^[A-Za-z]:", head):
            out.append("command names an interpreter or absolute path %r; use {python} "
                       "or a bare program name" % head)
        elif BARE_PYTHON_RE.match(head):
            out.append("command names the interpreter %r; use {python}" % head)
    for i, arg in enumerate(cmd):
        if i == 0 and arg == "{python}":
            continue
        m = SKILL_DIR_RE.match(arg)
        rest = arg[m.end():] if m else arg
        if PLACEHOLDER_RE.search(rest):
            out.append("command argument %r uses a placeholder other than a leading "
                       "{python} or {skill_dir:<name>}" % arg)
        elif not m and i > 0 and (arg.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", arg)):
            out.append("command argument %r is an absolute path" % arg)
    return out


def show(cmd):
    """A command in the plan's own form ({python} unresolved), as one line."""
    if isinstance(cmd, list) and all(isinstance(a, str) for a in cmd):
        return " ".join(a if a and not re.search(r"[\s'\"\\]", a) else shlex.quote(a)
                        for a in cmd)
    return json.dumps(cmd)


def distinct_commands(payload):
    """[(command, [task ids])] for every distinct verify command, in plan order; the
    first task id is the one the command is reported against."""
    seen, order = {}, []
    for t in payload["tasks"]:
        steps = t.get("verify") if isinstance(t.get("verify"), list) else []
        for step in steps:
            cmd = step.get("command") if isinstance(step, dict) else None
            if cmd is None:
                continue
            key = json.dumps(cmd)
            if key not in seen:
                seen[key] = (cmd, [])
                order.append(key)
            if t["id"] not in seen[key][1]:
                seen[key][1].append(t["id"])
    return [seen[k] for k in order]


def over_warn_share(elapsed, cap):
    """True when a command that finished took 80% of the cap or more."""
    return elapsed >= WARN_SHARE * cap


def run_env():
    env = dict(os.environ)
    for k in GIT_SCRUB:
        env.pop(k, None)
    return env


def _kill_group(p):
    """SIGKILL the command's process group. Idempotent. Misses a child that setsid()s."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (OSError, AttributeError):
        try:
            p.kill()
        except OSError:
            pass


def time_command(argv, cwd, cap):
    """(returncode or None on timeout, elapsed seconds) for one argv run with no shell
    and no stdin, in its own session; its process group is killed when it ends or at
    the cap, so a backgrounded child cannot outlive it."""
    start = time.monotonic()
    try:
        p = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env=run_env(), start_new_session=True)
    except OSError as e:
        return "cannot run: %s" % e, time.monotonic() - start
    try:
        try:
            rc = p.wait(timeout=cap)
        except subprocess.TimeoutExpired:
            rc = None
        elapsed = time.monotonic() - start
    finally:
        # Always, and on KeyboardInterrupt too: start_new_session=True takes the group
        # out of the terminal's SIGINT, so nothing else would stop it.
        _kill_group(p)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    return rc, elapsed


def make_clone(root, sha, tmp):
    """None after cloning root into <tmp>/checkout, checked out at sha; or why it could
    not. tmp is a fresh directory outside root that the caller made and removes.
    Nothing is written under root."""
    if _inside(tmp, root):
        return ("the temporary directory %s is inside the repository: set TMPDIR "
                "to a directory outside %s" % (tmp, root))
    path = os.path.join(tmp, "checkout")
    env = run_env()
    steps = [["git", "clone", "--quiet", "--no-hardlinks", "--no-checkout", "--template=",
              root, path]]
    r = subprocess.run(steps[0], capture_output=True, text=True, env=env)
    if r.returncode == 0:
        has = subprocess.run(["git", "-C", path, "cat-file", "-e", sha + "^{commit}"],
                             capture_output=True, text=True, env=env)
        if has.returncode != 0:  # a commit on no branch or tag: fetch it by id
            r = subprocess.run(["git", "-C", path, "fetch", "--quiet", root, sha],
                               capture_output=True, text=True, env=env)
        if r.returncode == 0:
            r = subprocess.run(["git", "-C", path, "checkout", "--quiet", "--detach", sha],
                               capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return ("cannot make a temporary clone of %s at %s (%s): check that git "
                "can clone the repository" % (root, sha[:12], r.stderr.strip()))
    return None


def timing(payload, root, sha, cap, out):
    """[(level, line)] for the timing pass; TIME and INFO lines go straight to out.
    Raises PlanError when the clone cannot be made."""
    found, runnable = [], []
    for cmd, tids in distinct_commands(payload):
        tid = tids[0]
        why = c6_problems(cmd)
        if why:
            found.append(("FAIL", "%s %s breaks the skill-contract command rule (C6): %s; "
                          "not run" % (tid, show(cmd), "; ".join(why))))
        elif any(SKILL_DIR_RE.match(a) for a in cmd):
            found.append(("WARN", "%s %s not timed: it uses a {skill_dir} placeholder"
                          % (tid, show(cmd))))
        else:
            runnable.append((cmd, tids))
    if not runnable:
        return found
    tmp = None
    try:
        # mkdtemp and the clone sit inside the try, so an interrupt or error at any
        # point still removes the temporary directory.
        tmp = tempfile.mkdtemp(prefix="gate-plan-time-")
        why = make_clone(root, sha, tmp)
        if why:
            raise PlanError(why)
        cwd = os.path.join(tmp, "checkout")
        out.write("INFO: timing %d distinct command(s) in a temporary clone at %s, cap "
                  "%g s; each is reported against the first task that uses it\n"
                  % (len(runnable), sha[:12], cap))
        for cmd, tids in runnable:
            tid = tids[0]
            argv = [sys.executable] + cmd[1:] if cmd[0] == "{python}" else list(cmd)
            rc, elapsed = time_command(argv, cwd, cap)
            shared = " (also %s)" % ", ".join(tids[1:]) if len(tids) > 1 else ""
            if rc is None:
                out.write("TIME: %s %.2fs %s (stopped at the cap)%s\n"
                          % (tid, elapsed, show(cmd), shared))
                found.append(("FAIL", "%s %s did not finish inside %g s"
                              % (tid, show(cmd), cap)))
                continue
            status = ("exit %d" % rc) if isinstance(rc, int) else rc
            out.write("TIME: %s %.2fs %s (%s)%s\n" % (tid, elapsed, show(cmd), status,
                                                     shared))
            if over_warn_share(elapsed, cap):
                found.append(("WARN", "%s %s took %.2f s, over 80%% of the %g s cap"
                              % (tid, show(cmd), elapsed, cap)))
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    return found


CMD_TASK = "-"


def cmd_payload(cmds):
    """A plan payload with one stand-in task (id `-`) whose verify steps are the --cmd
    strings, each split with shlex. Raises PlanError for one that is empty or cannot be
    split."""
    steps = []
    for raw in cmds:
        try:
            argv = shlex.split(raw)
        except ValueError as e:
            raise PlanError("--cmd %r cannot be split into words (%s): fix its quoting"
                            % (raw, e))
        if not argv:
            raise PlanError("--cmd %r is empty: pass the command to time" % (raw,))
        steps.append({"text": raw, "command": argv})
    return {"tasks": [{"id": CMD_TASK, "verify": steps}]}


def run_cmds(cmds, root=".", base="HEAD", out=None, err=None, cap=None):
    """Time each --cmd command with no plan (R5); return the exit status."""
    out = out or sys.stdout
    err = err or sys.stderr
    cap = DEFAULT_CAP if cap is None else cap
    if not isinstance(cap, (int, float)) or not math.isfinite(cap) or cap <= 0:
        err.write("--cap %r is not a positive number of seconds: pass a cap above 0\n"
                  % (cap,))
        return 2
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        err.write("--root %s is not a directory: pass the repository root\n" % root)
        return 2
    try:
        payload = cmd_payload(cmds)
    except PlanError as e:
        err.write("%s\n" % e)
        return 2
    sha = resolve_commit(root, base)
    if not sha:
        err.write("--base %s does not resolve to a commit in %s: pass a branch, tag "
                  "or SHA that exists there\n" % (base, root))
        return 2
    try:
        found = timing(payload, root, sha, cap, out)
    except PlanError as e:
        err.write("%s\n" % e)
        return 2
    for level, line in found:
        out.write("%s: %s\n" % (level, line))
    failed = any(level == "FAIL" for level, _ in found)
    out.write("GATE_PLAN: %s (%d findings)\n" % ("FAIL" if failed else "PASS",
                                                 len(found)))
    return 1 if failed else 0


def run(plan, root=".", base="HEAD", out=None, err=None, time_it=False, cap=None):
    """Run the static checks, and the timing pass when time_it; return the exit status."""
    out = out or sys.stdout
    err = err or sys.stderr
    cap = DEFAULT_CAP if cap is None else cap
    if time_it and (not isinstance(cap, (int, float)) or not math.isfinite(cap)
                    or cap <= 0):
        err.write("--cap %r is not a positive number of seconds: pass a cap above 0\n"
                  % (cap,))
        return 2
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        err.write("--root %s is not a directory: pass the repository root\n" % root)
        return 2
    try:
        payload = load_plan(plan, root)
    except PlanError as e:
        err.write("%s\n" % e)
        return 2
    kind = plan_kind(payload)
    if time_it and kind != "plain":
        err.write("--time refuses an %s plan: no human has approved its commands to run. "
                  "Run gate-plan without --time for the static checks\n" % kind)
        return 2
    found = []
    sha = None
    verification = payload.get("verification")
    if not verification:
        out.write("INFO: the plan has no verification block; feature checks skipped\n")
    else:
        skill = verification.get("skill") if isinstance(verification, dict) else None
        if not isinstance(skill, str) or not skill or os.path.isabs(skill) \
                or ".." in skill.split("/"):
            err.write("the plan's verification.skill %r is not a repo-relative path: "
                      "re-emit the plan with a valid Verification section\n" % (skill,))
            return 2
        skill = skill.rstrip("/")
    if verification or time_it:
        sha = resolve_commit(root, base)
        if not sha:
            err.write("--base %s does not resolve to a commit in %s: pass a branch, tag "
                      "or SHA that exists there\n" % (base, root))
            return 2
    if verification:
        fmap = feature_map_at(root, sha, skill)
        if fmap is None:
            err.write("cannot read %s/features at %s (%s): commit the verify skill's "
                      "feature map or pass the --base that carries it\n"
                      % (skill, base, sha[:12]))
            return 2
        found = findings(payload, fmap) + cell_findings(payload, fmap, root, sha, skill)
        for level, line in found:
            out.write("%s: %s\n" % (level, line))
    if time_it:
        try:
            timed = timing(payload, root, sha, cap, out)
        except PlanError as e:
            err.write("%s\n" % e)
            return 2
        for level, line in timed:
            out.write("%s: %s\n" % (level, line))
        found += timed
    failed = any(level == "FAIL" for level, _ in found)
    out.write("GATE_PLAN: %s (%d findings)\n" % ("FAIL" if failed else "PASS",
                                                 len(found)))
    return 1 if failed else 0
