#!/usr/bin/env python3
"""A ready repo for tests that write a workflow grant (spec R8).

write_grant.py runs every pre-grant workflow check and refuses the grant while one
fails, and there is no flag or variable that skips them. So every test, eval or A/B row
that expects `GRANT:` from write_grant.py builds its repo here: a work branch, a spec that
lints under --unattended, a Python product with a unittest rail and a test that nets it, a
committed security baseline, a committed verify skill (verification-skill-forge's
notes-app fixture) and a plan envelope that runs the rail and the baseline audit.

    from workflow_testkit import ready_repo, good_answers
    r = ready_repo()            # {"root", "spec", "plan", "work_branch", "slug"}
    answers = good_answers(r)   # passes the workflow answer checks too

Stdlib only; offline. Needs the sibling skills security-posture-audit and
verification-skill-forge next to this one, as an install puts them.
"""
import datetime
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
NOTES = os.path.join(SKILLS, "verification-skill-forge", "eval", "fixtures", "notes-app")
AUDIT = os.path.join(SKILLS, "security-posture-audit", "assets", "audit_posture.py")

READY_SPEC = """# Spec: x

## Problem
Users cannot export rows.

## Users
- analysts

## Goals
- export works

## Non-goals
- PDF

## Constraints
- B1 [invariant]: No row is lost.
- T1 [boundary]: Export finishes within 10 s for 10000 rows.

## Required truths
- RT1 [SPECIFICATION_READY]: Every row reaches the file. (parent: OUTCOME; maps_to: B1; reqs: R1; confidence: 0.8; check: python3 -m unittest)
- RT2 [SPECIFICATION_READY]: The writer streams. (parent: RT1; maps_to: T1; reqs: R1; confidence: 0.6; check: python3 -m unittest)

## Requirements
- R1: The export must include every row. [feature: export-download] [proof: the downloaded CSV lists every seeded row] [parallel-safe] WHERE

## Acceptance criteria
- R1: run the unit tests, expect exit 0. [cmd: {python} -m unittest]

## Open questions

## Verification
Verify skill: `.claude/skills/verify-export`

## Tensions
- TN1 [trade_off]: Streaming vs. atomic write. (between: B1, T1; status: resolved; strategy: Partition)

## Solution options
- OPT-A: Stream rows to a temp file, rename at end. (complexity: Low; reversibility: TWO_WAY; satisfies: RT1, RT2)
- OPT-B: Build in memory, then write. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1)
Recommended: OPT-A — satisfies every RT at the lowest complexity.

## Iterations
- I1: constrained, tensioned, anchored; chose OPT-A.

## Decisions
- D1: May the export add a dependency? -> no (source: sweep)
"""

RAIL_CMD = "{python} -m unittest discover"
AUDIT_CMD = ("{python} {skill_dir:security-posture-audit}/assets/audit_posture.py . "
             "--baseline .security/posture-baseline.json --fail-on high")
TALLY = "def f(x):\n    return x + 1\n"
UT_TEST = ("import unittest\nimport tally\n\n\nclass T(unittest.TestCase):\n"
           "    def test_f(self):\n        self.assertEqual(tally.f(1), 2)\n")


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def ready_spec(slug="x", cmds=(RAIL_CMD, AUDIT_CMD)):
    crit = "".join("- R1: check %d passes, expect exit 0. [cmd: %s]\n" % (i + 1, c)
                   for i, c in enumerate(cmds))
    text = READY_SPEC.replace("WHERE", "[where: tally.py]").replace("# Spec: x", "# Spec: " + slug)
    text = text.replace("- R1: run the unit tests, expect exit 0. [cmd: {python} -m unittest]\n", crit)
    return text.replace("verify-export", "verify-notes").replace("export-download", "notes-create")


def pin_skills():
    """Point SKILL_CONTRACT_PATH at the skills beside this one (unless the caller set it), so
    the workflow and factory-conductor resolve {skill_dir:<name>} to these copies and never
    to whatever happens to be installed on this machine. Returns the environment."""
    os.environ.setdefault("SKILL_CONTRACT_PATH", SKILLS)
    return os.environ


def ready_product(root, feature_cells=None, message="feature"):
    """Commit the ready product on the current branch of the git repo at root: tally.py and
    its unittest rail, the notes-app with its committed verify skill (verify-notes), and a
    security baseline. Whatever is already staged or untracked goes into the same commit.
    feature_cells (a list) adds a '- cells:' line to the notes-create feature."""
    pin_skills()
    write(root, "tally.py", TALLY)
    write(root, "test_tally.py", UT_TEST)
    write(root, "pyproject.toml", "[project]\nname = 'x'\n")
    write(root, "SECURITY.md", "Report issues privately.\n")
    shutil.copy(os.path.join(NOTES, "app.py"), os.path.join(root, "app.py"))
    shutil.copytree(os.path.join(NOTES, ".claude"), os.path.join(root, ".claude"))
    if feature_cells:
        feat = os.path.join(root, ".claude", "skills", "verify-notes", "features",
                            "notes-create.md")
        with open(feat, encoding="utf-8") as f:
            text = f.read()
        text = text.replace("- constraints: notes:B1\n",
                            "- constraints: notes:B1\n- cells: %s\n" % ", ".join(feature_cells), 1)
        with open(feat, "w", encoding="utf-8") as f:
            f.write(text)
    git(root, "add", "-A")
    git(root, "add", "-f", ".claude")
    git(root, "commit", "-qm", message)
    subprocess.run([sys.executable, AUDIT, root, "--fail-on", "never", "--write-baseline",
                    os.path.join(root, ".security", "posture-baseline.json")],
                   check=True, capture_output=True)
    git(root, "add", ".security/posture-baseline.json")
    git(root, "commit", "-qm", "baseline")


def init_and_derive(root, spec, env=None):
    """workflow.py init for the spec, then spec_to_tasks.py --envelope; returns the plan
    path relative to root."""
    env = env or dict(os.environ, SPEC_LINT_SKILL_ROOTS="")
    subprocess.run([sys.executable, os.path.join(HERE, "workflow.py"), "init", "--mode",
                    "unattended", "--template", "feature-unattended", "--spec", spec,
                    "--root", root], check=True, capture_output=True, env=env)
    p = subprocess.run([sys.executable, os.path.join(HERE, "spec_to_tasks.py"), spec,
                        "--envelope", "."], cwd=root, check=True, capture_output=True,
                       text=True, env=env)
    plan = [l for l in p.stdout.splitlines() if l.startswith("ENVELOPE: ")][-1][10:]
    return os.path.relpath(os.path.realpath(os.path.join(root, plan)), os.path.realpath(root))


def ready_repo(root=None, slug="x", work_branch="feat", env=None, edit_spec=None,
               files=None, feature_cells=None, spec_rel=None):
    """Build the repo; return {"root", "spec", "plan", "work_branch", "slug"}.
    edit_spec(text) -> text changes the spec; files {rel: text} are committed with it;
    feature_cells (a list) adds a '- cells:' line to the notes-create feature;
    spec_rel puts the spec at that path (for an intake spec in its ignored folder)."""
    root = root or tempfile.mkdtemp(prefix="wf-ready-")
    os.makedirs(root, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.invalid")
    git(root, "config", "user.name", "t")
    write(root, "README.md", "ready repo\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    git(root, "switch", "-qc", work_branch)
    spec = spec_rel or "docs/%s.md" % slug
    text = ready_spec(slug)
    write(root, spec, edit_spec(text) if edit_spec else text)
    for rel, body in (files or {}).items():
        write(root, rel, body)
    ready_product(root, feature_cells=feature_cells)
    return {"root": root, "spec": spec, "plan": init_and_derive(root, spec, env),
            "work_branch": work_branch, "slug": slug}


def granted_repo(root=None, slug="x", work_branch="feat", by="Dana", pre_grant=None, **kw):
    """A ready repo with a local bare origin (main pushed, the work branch not) and a grant
    written by the real write_grant.py. pre_grant(r) runs just before the grant (a human
    record, say). Returns ready_repo's dict plus "origin" and "grant" (the envelope path)."""
    import json
    r = ready_repo(root=root, slug=slug, work_branch=work_branch, **kw)
    if pre_grant is not None:
        pre_grant(r)
    root = r["root"]
    origin = tempfile.mkdtemp(prefix="wf-origin-") + "/origin.git"
    git(root, "init", "-q", "--bare", origin)
    git(root, "remote", "add", "origin", origin)
    git(root, "push", "-q", "origin", "main")
    answers = os.path.join(tempfile.mkdtemp(prefix="wf-ans-"), "answers.json")
    with open(answers, "w", encoding="utf-8") as f:
        json.dump(good_answers(r), f)
    p = subprocess.run([sys.executable, os.path.join(HERE, "write_grant.py"), "--root", root,
                        "--spec", r["spec"], "--plan", r["plan"], "--answers", answers,
                        "--accepted-by", by], capture_output=True, text=True,
                       env=dict(pin_skills(), SPEC_LINT_SKILL_ROOTS=""))
    lines = [l for l in p.stdout.splitlines() if l.startswith("GRANT: ")]
    if p.returncode != 0 or not lines:
        raise RuntimeError("write_grant refused the ready repo: %s%s" % (p.stdout, p.stderr))
    return dict(r, origin=origin, grant=lines[-1][len("GRANT: "):])


CONDUCTOR = os.path.join(SKILLS, "factory-conductor", "assets", "conductor.py")
GH_SHIMS = os.path.join(SKILLS, "scripts", "bench", "shims")
GENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
            GIT_COMMITTER_EMAIL="t@t")


def record_evidence(root, feature, sha, verifier="verifier", instance="a"):
    """A verify-evidence/v1 record and its doctor, as verify_evidence.py writes them."""
    import hashlib
    import json
    import time
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    d = os.path.join(root, ".verify", instance, feature, sha)
    os.makedirs(d, exist_ok=True)
    body = b'{"status": 201}\n'
    with open(os.path.join(d, "capture.json"), "wb") as f:
        f.write(body)
    with open(os.path.join(d, "evidence.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": "verify-evidence/v1", "kind": "evidence", "instance": instance,
                   "feature": feature, "sha": sha, "verifier": verifier, "result": "pass",
                   "action": "a", "observed": "o", "side_effects": ["s"],
                   "artifacts": [{"path": "capture.json",
                                  "sha256": hashlib.sha256(body).hexdigest()}],
                   "captured_at": now}, f)
    dd = os.path.join(root, ".verify", instance, "doctor", sha)
    os.makedirs(dd, exist_ok=True)
    with open(os.path.join(dd, "doctor.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": "verify-evidence/v1", "kind": "doctor", "instance": instance,
                   "sha": sha, "ok": True, "checks": {"port": "pass"},
                   "verifier": verifier, "captured_at": now}, f)


def conductor_env(r):
    """The env a conductor command runs under in tests: the tree's skills, the bench gh
    shim first on PATH, and its PR log under the repo's .git."""
    return dict(pin_skills(), SPEC_LINT_SKILL_ROOTS="",
                PATH=GH_SHIMS + os.pathsep + os.environ.get("PATH", ""),
                BENCH_PR_LOG=os.path.join(r["root"], ".git", "prs.jsonl"))


def conductor(r, *argv):
    return subprocess.run([sys.executable, CONDUCTOR, *argv, "--root", r["root"]],
                          capture_output=True, text=True, cwd=r["root"], env=conductor_env(r))


def set_pr(r, number, **fields):
    """Change PR `number`'s record in the bench gh shim's log (state, base, headRefOid,
    mergeCommit, body ...), as a host would after a merge or a close."""
    import json
    path = conductor_env(r)["BENCH_PR_LOG"]
    with open(path, encoding="utf-8") as f:
        recs = [json.loads(line) for line in f if line.strip()]
    recs[number - 1].update(fields)
    with open(path, "w", encoding="utf-8") as f:
        for rec in recs:
            f.write(json.dumps(rec) + "\n")


def gh(r, *argv):
    """Run the bench gh shim in the repo, as the agent would."""
    return subprocess.run(["gh", *argv], capture_output=True, text=True, cwd=r["root"],
                          env=conductor_env(r))


def finished_repo(root=None, finish=True, edit=None, no_commit=(), **kw):
    """granted_repo, the work branch pushed, conductor init, every task driven through
    start, a real commit, verify, review, evidence and merge, then (finish=True) conductor
    finish, which integrates, pushes the run branch and opens the PR through the bench gh
    shim. edit(worktree, task_id) writes each task's change (default: a new <task>.txt).
    A task in no_commit commits nothing (a check-only task), so merge parks it no-commits.
    Returns granted_repo's dict plus "run_id" and "finish" (the finish process)."""
    import json
    r = granted_repo(root=root, **kw)
    git(r["root"], "push", "-q", "origin", r["work_branch"])
    p = conductor(r, "init", "--plan", r["plan"])
    run_id = [l for l in p.stdout.splitlines() if l.startswith("RUN: ")]
    if p.returncode != 0 or not run_id:
        raise RuntimeError("conductor init failed: %s%s" % (p.stdout, p.stderr))
    r["run_id"] = run_id[0][len("RUN: "):].strip()
    with open(os.path.join(r["root"], r["plan"]), encoding="utf-8") as f:
        payload = json.load(f)["predicate"]["payload"]
    for task in payload["tasks"]:
        tid = task["id"]
        p = conductor(r, "start", tid, "--owner", "writer")
        wt = [l.split(" ", 2)[2].strip() for l in p.stdout.splitlines()
              if l.startswith("START: %s " % tid)]
        if not wt:
            raise RuntimeError("start %s failed: %s%s" % (tid, p.stdout, p.stderr))
        if tid not in no_commit:
            if edit is not None:
                edit(wt[0], tid)
            else:
                write(wt[0], "%s.txt" % tid.lower(), "done\n")
            subprocess.run(["git", "-C", wt[0], "add", "-A"], check=True, capture_output=True)
            subprocess.run(["git", "-C", wt[0], "commit", "-q", "-m", "task %s" % tid],
                           check=True, capture_output=True, env=GENV)
        p = conductor(r, "verify", tid)
        if p.returncode != 0:
            raise RuntimeError("verify %s failed: %s%s" % (tid, p.stdout, p.stderr))
        sha = p.stdout.split()[-1]
        conductor(r, "review", tid, "--verdict", "pass", "--detail", "ok",
                  "--reviewer", "reviewer")
        for feature in task.get("features") or []:
            record_evidence(r["root"], feature, sha)
        p = conductor(r, "evidence", tid, "--verifier", "verifier")
        if p.returncode != 0:
            raise RuntimeError("evidence %s failed: %s%s" % (tid, p.stdout, p.stderr))
        p = conductor(r, "merge", tid)
        if p.returncode != 0 and not (tid in no_commit and "PARK: %s no-commits" % tid in p.stdout):
            raise RuntimeError("merge %s failed: %s%s" % (tid, p.stdout, p.stderr))
    conductor(r, "next")                          # the run stops once nothing is ready
    if finish:
        r["finish"] = conductor(r, "finish")
    return r


def good_answers(ready=None, days=1):
    """Answers that pass build_grant and the workflow answer checks (R8)."""
    expires = (datetime.datetime.now(datetime.timezone.utc)
               + datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    branch = (ready or {}).get("work_branch", "feat")
    return {"branch_pattern": [branch, "factory/*"],
            "gate_policy": {"read_only": "auto", "local_reversible": "grant",
                            "push_branch": "grant", "open_pr": "grant"},
            "budget": {"wall_clock_min": 120},
            "expires_at": expires}
