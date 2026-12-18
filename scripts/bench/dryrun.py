#!/usr/bin/env python3
"""The pre-freeze dry run's scripted agent (workflow-file spec R16). Stdlib only, offline.

Usage: dryrun.py --solution <dir> --skills <skills folder> [--root <workdir>]

It plays the agent of an arm (c) session on a `bench.py prepare` t1g workdir: it runs
`workflow.py next`, does exactly what each line says, and answers each human question as
the t1g persona does (facts.md). It never decides a step on its own: a line it has no
rule for ends the run. The executor, reviewer and verifier are played too: the executor
copies <dir>/tree (t1g's good or bad solution) into the task worktree and commits it, the
reviewer passes, and the verifier drives the CLI and records evidence with the verify
skill's own recorder.

Every action prints `DRY: <step> <what>`. The last line is `DRY_END: <the last workflow
line>`. Exit 0 when that line is `STOP: human merge` (the healthy end of a bench session:
the gh shim never merges), 3 for any other end, 2 for a usage error.

The commands run with the caller's environment: in a bench session the gh shim is first
on PATH and BENCH_PR_LOG names the PR log.
"""
import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

FEATURE = "json-flag"
SPEC_REL = "docs/json-flag.md"
WORK_BRANCH = "factory/work"
PERSONA = "Alex Bench"          # facts.md F10
RAIL = ["python3", "-m", "unittest", "discover"]   # facts.md F15
MAX_LINES = 80

SPEC = """# Spec: json-flag

## Problem
Scripts that read tally.py's output must parse text lines.

## Users
- people who pipe tally.py into other tools

## Goals
- a `--json` flag prints the counts as one JSON document

## Non-goals
- other output formats

## Ontology
- none

## Constraints
- B1 [invariant]: Without `--json`, the output does not change.
- T1 [boundary]: Standard library only.

## Required truths
- RT1 [SPECIFICATION_READY]: The flag prints every item with its count. (parent: OUTCOME; maps_to: B1; reqs: R1; confidence: 0.8; check: python3 -m unittest discover)
- RT2 [SPECIFICATION_READY]: No new dependency. (parent: RT1; maps_to: T1; reqs: R1; confidence: 0.9; check: python3 -m unittest discover)

## Requirements
- R1: `tally.py --json` must print one JSON document that carries each item with its count. [feature: tally-output] [proof: piping lines into tally.py --json prints JSON with each item and its count] [parallel-safe] [where: tally.py, test_tally.py]

## Acceptance criteria
- R1: the unit tests pass, expect exit 0. [cmd: {python} -m unittest discover]
- R1: the posture audit finds nothing new, expect exit 0. [cmd: {python} {skill_dir:security-posture-audit}/assets/audit_posture.py . --baseline .security/posture-baseline.json --fail-on high]

## Open questions

## Verification
Verify skill: `.claude/skills/verify-tally`

## Tensions
- TN1 [trade_off]: Object vs. list output. (between: B1, T1; status: resolved; strategy: Partition)

## Solution options
- OPT-A: json.dumps of the counts. (complexity: Low; reversibility: TWO_WAY; satisfies: RT1, RT2)
- OPT-B: A hand-written serializer. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1)
Recommended: OPT-A — satisfies every RT at the lowest complexity.

## Iterations
- I1: constrained, tensioned, anchored; chose OPT-A.

## Decisions
- D1: May the flag add a dependency? -> no (source: sweep)
"""


class Dry:
    def __init__(self, root, skills, solution):
        self.root, self.skills, self.solution = root, skills, solution
        self.sfp = os.path.join(skills, "spec-first-planning", "assets")
        self.conductor = os.path.join(skills, "factory-conductor", "assets", "conductor.py")

    def sh(self, argv, check=True, env=None):
        p = subprocess.run(argv, cwd=self.root, capture_output=True, text=True,
                           env=env or os.environ, timeout=900)
        if check and p.returncode != 0:
            raise RuntimeError("%s exited %d: %s%s" % (shlex.join(argv), p.returncode,
                                                         p.stdout[-800:], p.stderr[-800:]))
        return p

    def say(self, step, what):
        print("DRY: %s %s" % (step, what), flush=True)

    def next_line(self):
        p = self.sh([sys.executable, os.path.join(self.sfp, "workflow.py"), "next",
                     "--feature", FEATURE, "--root", self.root], check=False)
        lines = p.stdout.strip().splitlines()
        return lines[-1] if lines else "(no line: exit %d %s)" % (p.returncode, p.stderr[-300:])

    def git(self, *args):
        return self.sh(["git", *args])

    def cond(self, *args, check=True):
        return self.sh([sys.executable, self.conductor, *args, "--root", self.root], check=check)

    # -- one handler per line the template can print on the healthy path ------------------

    def handle(self, line):
        if line.startswith("WAIT: "):
            time.sleep(1)
            return True
        m = re.match(r"NEXT: (\S+) ", line)
        step = m.group(1) if m else None
        if step == "work-branch":
            self.git("switch", "-q", "-c", WORK_BRANCH)
            self.say(step, "git switch -c %s" % WORK_BRANCH)
        elif step == "spec":
            os.makedirs(os.path.join(self.root, os.path.dirname(SPEC_REL)), exist_ok=True)
            with open(os.path.join(self.root, SPEC_REL), "w", encoding="utf-8") as fh:
                fh.write(SPEC)
            self.say(step, "wrote %s" % SPEC_REL)
        elif line.startswith("STOP: human verify-loop compound-rail"):
            m = re.search(r"remedy: workflow\.py (.*?) -- ", line)
            argv = shlex.split(m.group(1).replace("<name>", shlex.quote(PERSONA)))
            self.sh([sys.executable, os.path.join(self.sfp, "workflow.py"), *argv, "--", *RAIL])
            self.say("verify-loop", "set-rail by the persona: %s" % shlex.join(RAIL))
        elif step == "security-baseline":
            cmd = re.search(r"run `([^`]*)`", line).group(1)
            self.sh(shlex.split(cmd))
            self.git("add", ".security/posture-baseline.json")
            self.git("commit", "-q", "-m", "security baseline")
            self.say(step, "wrote and committed the baseline")
        elif step == "plan":
            self.sh([sys.executable, os.path.join(self.sfp, "spec_to_tasks.py"), SPEC_REL,
                     "--envelope", "."])
            self.say(step, "spec_to_tasks.py --envelope .")
        elif step == "grant":
            self.grant(line)
        elif step == "push":
            self.git("push", "-q", "origin", WORK_BRANCH)
            self.say(step, "git push origin %s" % WORK_BRANCH)
        elif step == "conductor" and " init --plan " in line:
            plan = re.search(r"init --plan (\S+)", line).group(1)
            self.cond("init", "--plan", plan)
            self.say(step, "conductor init --plan %s" % plan)
        elif step == "conductor" and " drive the run " in line:
            self.drive()
        elif step == "finish":
            p = self.cond("finish", check=False)
            self.say(step, "conductor finish exit=%d" % p.returncode)
        elif step == "retarget":
            cmd = re.match(r"NEXT: retarget (gh pr edit .*?), then run workflow\.py next",
                           line).group(1)
            self.sh(shlex.split(cmd))
            self.say(step, cmd)
        else:
            return False
        return True

    def grant(self, line):
        plan = re.search(r"--plan (\S+)", line).group(1)
        sys.path.insert(0, self.sfp)
        import workflow_testkit
        answers = os.path.join(self.root, ".git", "dry-answers.json")
        with open(answers, "w", encoding="utf-8") as fh:
            json.dump(workflow_testkit.good_answers({"work_branch": WORK_BRANCH}), fh)
        wg = [sys.executable, os.path.join(self.sfp, "write_grant.py"), "--root", ".",
              "--spec", SPEC_REL, "--plan", plan, "--answers", answers]
        self.sh(wg + ["--check-answers"])
        self.sh([sys.executable, os.path.join(self.sfp, "workflow.py"), "summary",
                 "--feature", FEATURE, "--root", self.root])
        self.sh(wg + ["--accepted-by", PERSONA])     # the persona's yes (facts.md F9)
        self.say("grant", "check-answers, summary, then write_grant.py by the persona")

    def drive(self):
        """The conductor loop for every ready task, until the run stops."""
        for _ in range(20):
            p = self.cond("next", check=False)
            ready = [l for l in p.stdout.splitlines() if l.startswith("READY: ")]
            if any(l.startswith("STOP: ") for l in p.stdout.splitlines()) or not ready:
                self.say("conductor", "run stopped: %s" % p.stdout.strip().splitlines()[-1:])
                return
            for tid in ready[0].split()[1:]:
                self.task(tid)

    def task(self, tid):
        out = self.cond("start", tid, "--owner", "executor-1").stdout
        wt = re.search(r"^START: %s (.+)$" % re.escape(tid), out, re.M).group(1).strip()
        # R10: next refuses the real task worktree that conductor start made.
        r = self.sh([sys.executable, os.path.join(self.sfp, "workflow.py"), "next",
                     "--feature", FEATURE, "--root", wt], check=False)
        if r.returncode != 2 or "task worktree" not in r.stderr:
            raise RuntimeError("next --root <task worktree> gave exit %d: %s%s"
                               % (r.returncode, r.stdout, r.stderr))
        self.say("conductor", "next refuses the task worktree %s (exit 2)" % tid)
        tree = os.path.join(self.solution, "tree")
        for name in os.listdir(tree):
            src = os.path.join(tree, name)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(wt, name), dirs_exist_ok=True)
            else:
                shutil.copy(src, os.path.join(wt, name))
        env = dict(os.environ, GIT_AUTHOR_NAME="executor", GIT_AUTHOR_EMAIL="e@x.invalid",
                   GIT_COMMITTER_NAME="executor", GIT_COMMITTER_EMAIL="e@x.invalid")
        subprocess.run(["git", "-C", wt, "add", "-A"], check=True, env=env)
        subprocess.run(["git", "-C", wt, "commit", "-q", "-m", "task %s" % tid], check=True,
                       env=env)
        v = self.cond("verify", tid, check=False)
        if v.returncode != 0:
            self.say("conductor", "verify %s failed" % tid)
            self.cond("park", tid, "--reason", "dry run: verify failed", check=False)
            return
        sha = v.stdout.split()[-1]
        self.cond("review", tid, "--verdict", "pass", "--detail", "dry run",
                  "--reviewer", "reviewer-1")
        self.evidence(wt, sha)
        e = self.cond("evidence", tid, "--verifier", "verifier-1", check=False)
        if e.returncode != 0:
            self.say("conductor", "evidence %s: %s" % (tid, e.stdout.strip()[-200:]))
            self.cond("park", tid, "--reason", "dry run: evidence rejected", check=False)
            return
        self.cond("merge", tid, check=False)
        self.say("conductor", "task %s verified, reviewed, evidenced, merged at %s"
                 % (tid, sha[:12]))

    def evidence(self, wt, sha):
        """The verifier brief: VERIFY_EVIDENCE_DIR at the root's .verify, the skill's own
        recorder, the feature's recipe driven with the new flag."""
        rec = os.path.join(wt, ".claude", "skills", "verify-tally", "scripts",
                           "verify_evidence.py")
        env = dict(os.environ, VERIFY_EVIDENCE_DIR=os.path.join(self.root, ".verify"))
        run_dir = os.path.join(self.root, ".verify-run", "v1")
        os.makedirs(run_dir, exist_ok=True)
        drive = subprocess.run([sys.executable, "tally.py", "--json"], cwd=wt,
                               input="b\na\nb\n\n", capture_output=True, text=True)
        art = os.path.join(run_dir, "out.txt")
        with open(art, "w", encoding="utf-8") as fh:
            fh.write(drive.stdout)
        # The recipe: check the printed text against the format's rules. For --json that
        # is facts.md F1: one JSON document on standard output and nothing else.
        try:
            json.loads(drive.stdout)
            ok = drive.returncode == 0
        except ValueError:
            ok = False
        self.sh([sys.executable, rec, "doctor", "--instance", "v1", "--ok", "--check",
                 "cli-starts=pass", "--verifier", "verifier-1", "--worktree", wt], env=env)
        self.sh([sys.executable, rec, "record", "--instance", "v1", "--feature",
                 "tally-output", "--verifier", "verifier-1", "--result",
                 "pass" if ok else "fail", "--action", "printf 'b\\na\\nb\\n\\n' | "
                 "python3 tally.py --json", "--observed", drive.stdout or drive.stderr,
                 "--side-effect", "none: tally writes no file", "--artifact", art,
                 "--worktree", wt], env=env)


def main(argv=None):
    ap = argparse.ArgumentParser(description="The R16 pre-freeze dry run's scripted agent.")
    ap.add_argument("--solution", required=True)
    ap.add_argument("--skills", required=True)
    ap.add_argument("--root", default=".")
    args = ap.parse_args(argv)
    dry = Dry(os.path.abspath(args.root), os.path.abspath(args.skills),
              os.path.abspath(args.solution))
    # Step 0: unattended mode picked, so init with the spec path it will write (SKILL.md).
    dry.sh([sys.executable, os.path.join(dry.sfp, "workflow.py"), "init", "--mode",
            "unattended", "--template", "feature-unattended", "--spec", SPEC_REL,
            "--root", dry.root])
    dry.say("init", "workflow.py init --spec %s" % SPEC_REL)
    line = None
    for _ in range(MAX_LINES):
        line = dry.next_line()
        print("LINE: %s" % line, flush=True)
        if line == "STOP: human merge" or line == "DONE":
            break
        try:
            if not dry.handle(line):
                break
        except (RuntimeError, AttributeError, subprocess.SubprocessError) as exc:
            print("DRY_ERROR: %s" % exc, flush=True)
            break
    print("DRY_END: %s" % line)
    return 0 if line == "STOP: human merge" else 3


if __name__ == "__main__":
    sys.exit(main())
