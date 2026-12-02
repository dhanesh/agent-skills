"""gate-plan: check a task-plan envelope against the verify skill's feature map before a
run (spec docs/factory/2026-12-03-forge-gate-plan-spec.md, R1).

factory-conductor's evidence gate makes each task prove every feature it declares plus
every feature whose anchor its diff touches. gate-plan predicts that set before the run,
with each task's `where` paths standing in for the diff, and reports:

    FAIL: <task> declares <feature>, which has no feature file
    FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where
    WARN: <task> has no where; touched features cannot be predicted
    GATE_PLAN: PASS|FAIL (<n> findings)

The anchor rule (feature_map_at, derived_features) copies factory-conductor's
`feature_map_at` and `touched_features` exactly; a parity test keeps them together. The
map is read from a commit (--base, default HEAD), never from the working tree.

gate-plan only reports: it writes no file and approves nothing. Exit 0 on PASS, 1 on
FAIL, 2 on unreadable input. stdlib only.
"""
import hashlib
import json
import os
import re
import subprocess
import sys

TASK_PLAN_TYPE = "https://github.com/dhanesh/agent-skills/skill-contract/task-plan/v1"
SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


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
    return payload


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


def run(plan, root=".", base="HEAD", out=None, err=None):
    """Run the static checks; return the exit status."""
    out = out or sys.stdout
    err = err or sys.stderr
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        err.write("--root %s is not a directory: pass the repository root\n" % root)
        return 2
    try:
        payload = load_plan(plan, root)
    except PlanError as e:
        err.write("%s\n" % e)
        return 2
    skill = (payload.get("verification") or {}).get("skill") \
        if isinstance(payload.get("verification"), dict) else None
    if not payload.get("verification"):
        out.write("INFO: the plan has no verification block; feature checks skipped\n")
        out.write("GATE_PLAN: PASS (0 findings)\n")
        return 0
    if not isinstance(skill, str) or not skill or os.path.isabs(skill) \
            or ".." in skill.split("/"):
        err.write("the plan's verification.skill %r is not a repo-relative path: "
                  "re-emit the plan with a valid Verification section\n" % (skill,))
        return 2
    skill = skill.rstrip("/")
    sha = resolve_commit(root, base)
    if not sha:
        err.write("--base %s does not resolve to a commit in %s: pass a branch, tag or "
                  "SHA that exists there\n" % (base, root))
        return 2
    fmap = feature_map_at(root, sha, skill)
    if fmap is None:
        err.write("cannot read %s/features at %s (%s): commit the verify skill's "
                  "feature map or pass the --base that carries it\n"
                  % (skill, base, sha[:12]))
        return 2
    found = findings(payload, fmap)
    for level, line in found:
        out.write("%s: %s\n" % (level, line))
    failed = any(level == "FAIL" for level, _ in found)
    out.write("GATE_PLAN: %s (%d findings)\n" % ("FAIL" if failed else "PASS",
                                                 len(found)))
    return 1 if failed else 0
