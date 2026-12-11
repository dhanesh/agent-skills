#!/usr/bin/env python3
"""workflow.py: sequence the factory steps for one feature and print the next one.

Spec: docs/factory/2026-12-10-workflow-file-spec.md (stage 1).

    workflow.py init --mode unattended --template feature-unattended --spec <spec.md> --root <repo>
    workflow.py next --feature <slug> --root <repo>
    workflow.py amend skip <step> --reason <text> --feature <slug> --root <repo>

`next` prints exactly one line: `NEXT: <step> <skill> <hint>`, `WAIT: ...`, `DONE` or
`STOP: <reason>`. It reads done from durable artifacts and stores no done flag. A step whose
check is not built yet, or whose result the step table does not list, gives
`STOP: human <step> unmapped <detail>`: a gate never passes by default.

Exit codes: 0 for NEXT, WAIT and DONE; 3 for STOP; 2 for a refused or invalid command.
Standard library only; Python 3.10 or newer."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

TEMPLATE_VERSION = 1

# (step id, skill that owns it). Every step of feature-unattended is a gate (R3).
FEATURE_UNATTENDED = [
    ("work-branch", "spec-first-planning"),
    ("spec", "spec-first-planning"),
    ("lint", "spec-first-planning"),
    ("verify-loop", "verifier-installer"),
    ("safety-net", "test-safety-net"),
    ("security-baseline", "security-posture-audit"),
    ("plan", "spec-first-planning"),
    ("verify-skill", "verification-skill-forge"),
    ("gate-plan", "verification-skill-forge"),
    ("grant", "spec-first-planning"),
    ("push", "spec-first-planning"),
    ("conductor", "factory-conductor"),
    ("finish", "factory-conductor"),
    ("retarget", "factory-conductor"),
    ("merge", "human"),
]
TEMPLATES = {"feature-unattended": FEATURE_UNATTENDED}

# Steps that only wait for a human answer may repeat their line (R2).
NO_PROGRESS_EXEMPT = {"spec", "grant"}
REPEAT_LIMIT = 3
GIT_TIMEOUT = 30


class Refused(Exception):
    """Exit 2 with the message on stderr."""


# ---------------------------------------------------------------- git helpers

def git(root, *args, check=True):
    try:
        p = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True,
                           timeout=GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Refused("git %s timed out" % " ".join(args))
    if check and p.returncode != 0:
        raise Refused("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p


def current_branch(root):
    p = git(root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    return p.stdout.strip() if p.returncode == 0 else None


def head_commit(root):
    p = git(root, "rev-parse", "--verify", "--quiet", "HEAD", check=False)
    return p.stdout.strip() if p.returncode == 0 else ""


def default_branch(root):
    """The target of origin/HEAD, else the first of origin/main, main, origin/master and
    master that resolves (spec_lint's staleness check uses the same order)."""
    p = git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", check=False)
    if p.returncode == 0 and p.stdout.strip():
        return p.stdout.strip().split("/", 1)[-1]
    for ref in ("origin/main", "main", "origin/master", "master"):
        if git(root, "rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0:
            return ref.split("/", 1)[-1]
    return None


def git_common_dir(root):
    d = git(root, "rev-parse", "--git-common-dir").stdout.strip()
    return d if os.path.isabs(d) else os.path.join(root, d)


# ---------------------------------------------------------------- the workflow file

def slug_of(spec):
    base = os.path.basename(spec)
    return base[:-3] if base.endswith(".md") else base


def wf_path(root, slug):
    return os.path.join(root, ".skill-contract", "workflow", slug, "workflow.json")


def load(root, slug):
    p = wf_path(root, slug)
    if not os.path.isfile(p):
        raise Refused("no workflow for feature %r: run workflow.py init first" % slug)
    with open(p) as f:
        return json.load(f)


def save(root, wf):
    p = wf_path(root, wf["slug"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(wf, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, p)


def ensure_excluded(root):
    """Add `.skill-contract/` to .git/info/exclude when no ignore rule covers it."""
    probe = ".skill-contract/workflow/probe"
    if git(root, "check-ignore", "-q", "--no-index", probe, check=False).returncode == 0:
        return False
    info = os.path.join(git_common_dir(root), "info")
    os.makedirs(info, exist_ok=True)
    excl = os.path.join(info, "exclude")
    text = open(excl).read() if os.path.exists(excl) else ""
    with open(excl, "a") as f:
        if text and not text.endswith("\n"):
            f.write("\n")
        f.write(".skill-contract/\n")
    if git(root, "check-ignore", "-q", "--no-index", probe, check=False).returncode != 0:
        raise Refused("could not exclude .skill-contract/ from git")
    return True


def cmd_init(a):
    if a.mode == "attended":
        raise Refused("attended mode arrives with the feature-attended template (R29)")
    if a.template not in TEMPLATES:
        raise Refused("unknown template %r (known: %s)" % (a.template, ", ".join(TEMPLATES)))
    spec = a.spec
    if os.path.isabs(spec) or spec.startswith("..") or not spec.endswith(".md"):
        raise Refused("--spec must be a .md path relative to the root")
    slug = slug_of(spec)
    if os.path.exists(wf_path(a.root, slug)):
        raise Refused("the slug %r is taken: a workflow for it exists" % slug)
    excluded = ensure_excluded(a.root)
    wf = {
        "version": 1,
        "slug": slug,
        "spec": spec,
        "mode": a.mode,
        "template": {"name": a.template, "version": TEMPLATE_VERSION},
        "steps": [{"id": s, "skill": k, "gate": True} for s, k in TEMPLATES[a.template]],
        "amendments": [],
        "identity": {"work_branch": None, "run_branch": None, "plan_envelope": None,
                     "run_id": None},
        "human_records": [],
        "observations": {"last": None},
    }
    save(a.root, wf)
    if excluded:
        print("NOTE: excluded .skill-contract/")
    print("INIT: %s %s" % (slug, os.path.relpath(wf_path(a.root, slug), a.root)))
    return 0


def cmd_amend(a):
    wf = load(a.root, a.feature)
    if a.action == "skip":
        ids = {s["id"]: s for s in wf["steps"]}
        if a.step not in ids:
            raise Refused("unknown step %r" % a.step)
        if ids[a.step].get("gate"):
            raise Refused("%s is a gate step of %s: only a named human's waiver (R19) can "
                          "set it aside" % (a.step, wf["template"]["name"]))
    raise Refused("amend %s is not built yet" % a.action)


# ---------------------------------------------------------------- step checks
# Each check returns (ok, evidence, line_if_not_ok). Evidence feeds the no-progress rule.

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_work_branch(ctx):
    br, default = ctx["branch"], ctx["default"]
    if br is None:
        return False, "detached", ("NEXT: work-branch spec-first-planning HEAD is detached: "
                                   "switch to a work branch (git switch -c factory/work)")
    if br == default:
        return False, "default:" + br, (
            "NEXT: work-branch spec-first-planning %s is the default branch: create a work "
            "branch (git switch -c factory/work; any name but factory/<plan-slug>)" % br)
    return True, "branch:" + br, None


def check_spec(ctx):
    p = os.path.join(ctx["root"], ctx["wf"]["spec"])
    if not os.path.isfile(p):
        return False, "missing", ("NEXT: spec spec-first-planning write the spec at %s "
                                  "(unattended mode: the full loop and the decision sweep)"
                                  % ctx["wf"]["spec"])
    return True, sha256_file(p), None


LINT_TIMEOUT = 120
HERE = os.path.dirname(os.path.abspath(__file__))
REQ_RE = re.compile(r"^- (R\d+):(.*)$")


def requirements_without_where(text):
    """Requirement ids in `## Requirements` whose line has no `[where: ...]` hint."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Requirements"
            continue
        m = REQ_RE.match(line) if inside else None
        if m and "[where:" not in m.group(2):
            out.append(m.group(1))
    return out


def check_lint(ctx):
    rel = ctx["wf"]["spec"]
    path = os.path.join(ctx["root"], rel)
    evidence = sha256_file(path)
    argv = [sys.executable, os.path.join(HERE, "spec_lint.py"), "--unattended", rel]
    try:
        p = subprocess.run(argv, cwd=ctx["root"], capture_output=True, text=True,
                           timeout=LINT_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, evidence, "STOP: human lint timeout spec_lint.py"
    last = [l for l in p.stdout.splitlines() if l.startswith("LINT_RESULT:")]
    result = last[-1] if last else ""
    if p.returncode == 1 and result.startswith("LINT_RESULT: FAIL"):
        return False, evidence, ("NEXT: lint spec-first-planning fix every FAIL line of "
                                 "spec_lint.py --unattended %s, then run workflow.py next" % rel)
    if p.returncode != 0 or not result.startswith("LINT_RESULT: PASS"):
        return False, evidence, "STOP: human lint unmapped exit=%d %s" % (
            p.returncode, result or "no LINT_RESULT line")
    with open(path, encoding="utf-8", errors="replace") as f:
        missing = requirements_without_where(f.read())
    if missing:
        return False, evidence, "NEXT: lint spec-first-planning add [where: ...] to %s" % (
            missing[0])
    return True, evidence, None


CHECKS = {"work-branch": check_work_branch, "spec": check_spec, "lint": check_lint}


def cmd_next(a):
    root = a.root
    wf = load(root, a.feature)
    ident = wf["identity"]
    ctx = {"root": root, "wf": wf, "branch": current_branch(root),
           "default": default_branch(root)}
    head = head_commit(root)

    allowed = {b for b in (ident.get("work_branch"), ident.get("run_branch")) if b}
    if allowed and ctx["branch"] not in allowed:
        return emit_stop("wrong-branch %s" % (ctx["branch"] or "HEAD"))

    for step in wf["steps"]:
        sid = step["id"]
        check = CHECKS.get(sid)
        if check is None:
            line, evidence = "STOP: human %s unmapped no checker in this build" % sid, sid
            return finish_line(root, wf, sid, line, head, evidence)
        ok, evidence, line = check(ctx)
        if ok:
            if sid == "work-branch" and not ident.get("work_branch"):
                ident["work_branch"] = ctx["branch"]
                save(root, wf)
            continue
        return finish_line(root, wf, sid, line, head, evidence)
    print("DONE")
    return 0


def finish_line(root, wf, sid, line, head, evidence):
    """Apply the no-progress rule, store the observation, print the line."""
    obs = wf["observations"]
    last = obs.get("last") or {}
    same = (last.get("line") == line and last.get("head") == head
            and last.get("evidence") == evidence)
    count = last.get("count", 0) + 1 if same else 1
    obs["last"] = {"line": line, "head": head, "evidence": evidence, "count": count}
    save(root, wf)
    if line.startswith("NEXT:") and count >= REPEAT_LIMIT and sid not in NO_PROGRESS_EXEMPT:
        return emit_stop("human %s no-progress" % sid)
    if line.startswith("STOP:"):
        print(line)
        return 3
    print(line)
    return 0


def emit_stop(reason):
    print("STOP: " + reason)
    return 3


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(prog="workflow.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--mode", choices=["attended", "unattended"], required=True)
    p.add_argument("--template", required=True)
    p.add_argument("--spec", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("next")
    p.add_argument("--feature", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("amend")
    p.add_argument("action", choices=["skip", "insert"])
    p.add_argument("step")
    p.add_argument("--reason", required=True)
    p.add_argument("--feature", required=True)
    p.add_argument("--root", required=True)
    a = ap.parse_args(argv)
    a.root = os.path.abspath(a.root)
    try:
        return {"init": cmd_init, "next": cmd_next, "amend": cmd_amend}[a.cmd](a)
    except Refused as e:
        print("workflow.py: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
