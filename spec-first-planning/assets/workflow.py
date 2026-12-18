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
import collections
import datetime
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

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
                           timeout=GIT_TIMEOUT, stdin=subprocess.DEVNULL)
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


# R14: every field of workflow.json, as a dotted path. `[]` marks a list's items, `*` a
# map key that is data (a run/task id, a command) and `**` a subtree nobody reads.
# assets/schemas/workflow.v1.json must name exactly these (test_workflow_schema.py), and
# save() refuses to write any other field, so a new field fails the suites until both
# list it.
KNOWN_WF_FIELDS = (
    "version", "slug", "spec", "mode", "template.name", "template.version",
    "steps[].id", "steps[].skill", "steps[].gate",
    "amendments[].action", "amendments[].reason", "amendments[].at", "amendments[].step",
    "amendments[].after", "amendments[].skill", "amendments[].id",
    "identity.plan_envelope", "identity.run_branch", "identity.run_id",
    "identity.work_branch",
    "human_records[].kind", "human_records[].by", "human_records[].at",
    "human_records[].step", "human_records[].reason", "human_records[].units[]",
    "human_records[].argv[]", "human_records[].stack", "human_records[].commands[]",
    "human_records[].checked[][]",
    "human_records[].plan", "human_records[].plan_sha256", "human_records[].grant",
    "human_records[].grants[]", "human_records[].path", "human_records[].run",
    "human_records[].note",
    "observations.last.count", "observations.last.evidence", "observations.last.head",
    "observations.last.line", "observations.installer_hint",
    "observations.iteration_cap.at", "observations.iteration_cap.evidence",
    "observations.net_base", "observations.push_cleared[]",
    "observations.push_seen[][]",
    "observations.net_last.head",
    "observations.finish.head", "observations.finish.named_not_run[]",
    "observations.finish.old_files_edited[]", "observations.finish.where_files_edited[]",
    "observations.grant_refused.head", "observations.grant_refused.reason",
    "observations.grant_refused.stop",
    "observations.no_commits.*.commands[][]", "observations.no_commits.*.head",
    "observations.no_commits.*.result",
    "observations.plan_audit.head", "observations.plan_audit.problem",
    "observations.plan_audit.tool",
    "observations.run_pr.number", "observations.run_pr.run",
    "observations.timeouts.*",
    # R4: kept as written, read by nothing.
    "done.**", "status.**", "evidence.**",
    "steps[].done.**", "steps[].status.**", "steps[].evidence.**",
)


def _field_patterns():
    return [tuple(p.split(".")) for p in KNOWN_WF_FIELDS]


def unknown_fields(wf):
    """The paths of wf that KNOWN_WF_FIELDS does not name ([] when it names them all)."""
    pats, out = _field_patterns(), []

    def free(segs):             # inside a `**` subtree
        return any("**" in p and len(segs) >= p.index("**")
                   and p[:p.index("**")] == segs[:p.index("**")] for p in pats)

    def known(segs):
        return free(segs) or any(p[:len(segs)] == segs for p in pats)

    def walk(v, segs, shown):
        if free(segs):
            return
        if isinstance(v, dict):
            for k, x in v.items():
                name = shown + "." + k if shown else k
                segs_try = [(key + m) for key in (k, "*")
                            for m in (("[]", "[][]") if isinstance(x, list) else ("",))]
                for seg in segs_try:
                    if known(segs + (seg,)):
                        walk(x, segs + (seg,), name)
                        break
                else:
                    out.append(name + ("[]" if isinstance(x, list) else ""))
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, list) and not segs[-1].endswith("[][]"):
                    out.append(shown + "[][]")
                    return
                walk(x, segs, shown + "[]")

    walk(wf, (), "")
    return sorted(set(out))


def save(root, wf):
    bad = unknown_fields(wf)
    if bad:
        raise Refused("workflow.json would hold field(s) %s that KNOWN_WF_FIELDS lacks: a "
                      "hand edit, or a workflow.py change that must add them there and to "
                      "assets/schemas/workflow.v1.json" % ", ".join(bad))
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


def new_workflow(root, spec, mode, template, write=True):
    """Write a new workflow file; return (wf, excluded). Refused on a bad request."""
    if mode == "attended":
        raise Refused("attended mode arrives with the feature-attended template (R29)")
    if template not in TEMPLATES:
        raise Refused("unknown template %r (known: %s)" % (template, ", ".join(TEMPLATES)))
    if os.path.isabs(spec) or spec.startswith("..") or not spec.endswith(".md"):
        raise Refused("--spec must be a .md path relative to the root")
    slug = slug_of(spec)
    if os.path.exists(wf_path(root, slug)):
        raise Refused("the slug %r is taken: a workflow for it exists" % slug)
    excluded = ensure_excluded(root)   # even in memory: check runs keep their captures under it
    wf = {
        "version": 1,
        "slug": slug,
        "spec": spec,
        "mode": mode,
        "template": {"name": template, "version": TEMPLATE_VERSION},
        "steps": [{"id": s, "skill": k, "gate": True} for s, k in TEMPLATES[template]],
        "amendments": [],
        "identity": {"work_branch": None, "run_branch": None, "plan_envelope": None,
                     "run_id": None},
        "human_records": [],
        "observations": {"last": None},
    }
    if write:
        save(root, wf)
    return wf, excluded


def cmd_init(a):
    wf, excluded = new_workflow(a.root, a.spec, a.mode, a.template)
    slug = wf["slug"]
    if excluded:
        print("NOTE: excluded .skill-contract/")
    print("INIT: %s %s" % (slug, os.path.relpath(wf_path(a.root, slug), a.root)))
    return 0


def cmd_amend(a):
    wf = load(a.root, a.feature)
    want = {"skip": 1, "insert": 2, "stop": 0}[a.action]
    if len(a.args) != want:
        raise Refused("amend %s takes %s" % (a.action, {
            "skip": "<step>", "insert": "<after-step> <skill>", "stop": "no step"}[a.action]))
    if not a.reason.strip():
        raise Refused("give --reason")
    bad = tamper_line(wf)
    if bad:
        raise Refused("the workflow file does not derive: %s" % bad)
    am = {"action": a.action, "reason": a.reason.strip(), "at": now_utc()}
    if a.action == "skip":
        am["step"] = a.args[0]
    elif a.action == "insert":
        am["after"], am["skill"] = a.args
    why, steps = accept(wf["steps"], am, wf.get("mode"), wf_waivers(wf))
    if why:
        raise Refused(why)
    if a.action == "insert":
        am["id"] = REGISTRY[am["skill"]]["step"]
    wf["amendments"].append(am)
    wf["steps"] = steps
    save(a.root, wf)
    print("AMEND: %s %s" % (a.action, " ".join(a.args) or am["reason"]))
    return 0


# ---------------------------------------------------------------- step contracts (R23)
# The closed fact vocabulary, one kind each: `env` (a registry checker decides it),
# `assumed` (the human is present) or `produced` (one step provides it). The contracts
# are FactoryPlan.lean's, fact names verbatim; `workflow.py lean-export` writes the Lean
# block from this table (R25). They check the template's ORDER only: a step is done only
# when its checker says so (R4).
FACT_KINDS = dict(
    [(f, "env") for f in ("gitignored", "skillsCurrent", "freshSubagents", "runBranchFree",
                          "noCiChange")]
    + [(f, "assumed") for f in ("humanStart", "humanEnd")]
    + [(f, "produced") for f in (
        "onWorkBranch", "specWritten", "specLinted", "testLoop", "regressionNet",
        "securityBaseline", "planEnv", "suiteInPlan", "securityInPlan", "verifySkillExists",
        "featuresMapped", "planGated", "grantWritten", "pushGranted", "onPatternBranch",
        "basePushed", "grantCovered", "runInit", "newFeaturesProven", "tasksEvidenced",
        "verifySkillLive", "regressionsCaught", "integrationGreen", "runResult", "prOpen",
        "securityChecked", "prRetargeted", "mergedDefault", "netWaived", "loopWaived",
        "baselineWaived", "specReviewed", "humanReviewed")])

Contract = collections.namedtuple(
    "Contract", "step lean lean_id human requires provides destroys")

# One contract per Lean step, in template order; factory-conductor has two (the run, then
# the regression property). The last three are the waiver contracts (R19, R23).
CONTRACT_TABLE = (
    Contract('work-branch', 'sWorkBranch', 'workBranch', False, (), ("onWorkBranch",), ()),
    Contract('spec', 'sSpec', 'spec', True, ("humanStart",), ("specWritten",), ()),
    Contract('lint', 'sLint', 'lint', False, ("specWritten", "skillsCurrent"), ("specLinted",), ()),
    Contract('verify-loop', 'sVerifyLoop', 'verifyLoop', False, ("onWorkBranch", "humanStart"), ("testLoop",), ()),
    Contract('safety-net', 'sSafetyNet', 'safetyNet', False, ("onWorkBranch", "specLinted", "testLoop", "humanStart"), ("regressionNet",), ()),
    Contract('security-baseline', 'sSecBaseline', 'secBaseline', False, ("humanStart", "onWorkBranch"), ("securityBaseline",), ()),
    Contract('plan', 'sPlan', 'plan', False, ("specLinted", "testLoop", "securityBaseline"), ("planEnv", "suiteInPlan", "securityInPlan"), ()),
    Contract('verify-skill', 'sVerifySkill', 'verifySkill', False, ("planEnv", "onWorkBranch"), ("verifySkillExists", "featuresMapped"), ()),
    Contract('gate-plan', 'sGatePlan', 'gatePlan', False, ("planEnv", "verifySkillExists", "featuresMapped"), ("planGated",), ()),
    Contract('grant', 'sGrant', 'grant', True, ("planGated", "specLinted", "gitignored", "humanStart", "onWorkBranch", "securityBaseline"), ("grantWritten", "pushGranted", "onPatternBranch"), ("humanStart",)),
    Contract('push', 'sPush', 'push', False, ("grantWritten", "onPatternBranch", "pushGranted", "noCiChange"), ("basePushed", "grantCovered"), ()),
    Contract('conductor', 'sConductor', 'conductor', False, ("planEnv", "grantCovered", "onPatternBranch", "basePushed", "verifySkillExists", "featuresMapped", "freshSubagents", "runBranchFree"), ("runInit", "newFeaturesProven", "tasksEvidenced", "verifySkillLive"), ()),
    Contract('conductor', 'sConductorNet', 'conductor', False, ("runInit", "suiteInPlan", "regressionNet"), ("regressionsCaught",), ()),
    Contract('finish', 'sFinish', 'finish', False, ("runInit", "tasksEvidenced", "securityInPlan", "pushGranted", "noCiChange"), ("integrationGreen", "runResult", "prOpen", "securityChecked"), ()),
    Contract('retarget', 'sRetarget', 'retarget', False, ("prOpen", "pushGranted"), ("prRetargeted",), ()),
    Contract('merge', 'sMerge', 'merge', True, ("prRetargeted", "humanEnd"), ("mergedDefault",), ()),
    Contract('waive-net', 'sWaiveNet', 'waiveNet', True, ("humanStart", "onWorkBranch"), ("netWaived",), ()),
    Contract('waive-loop', 'sWaiveLoop', 'waiveLoop', True, ("humanStart", "onWorkBranch"), ("loopWaived", "netWaived"), ()),
    Contract('plan-loop-waived', 'sPlanLoopWaived', 'planLoopWaived', False, ("specLinted", "loopWaived", "securityBaseline"), ("planEnv", "securityInPlan"), ()),
)
DELIVERY_GOAL = ("mergedDefault", "tasksEvidenced", "newFeaturesProven", "regressionsCaught",
                 "integrationGreen", "specLinted", "planGated", "securityChecked", "runResult",
                 "verifySkillLive")
WAIVED_GOAL = tuple("netWaived" if f == "regressionsCaught" else f for f in DELIVERY_GOAL)


def template_contracts(step_id):
    return [c for c in CONTRACT_TABLE if c.step == step_id]


def waiver_contract(step_id):
    return next(c for c in CONTRACT_TABLE if c.step == step_id)


# The step registry (R6 seed; R28 completes it in stage 2). A class says how a step is
# done: verified (a built-in checker), attested (a named human's attest record), human
# (the same, and only while the human is present) or setup (never a step). `gate` steps
# are the template's own; an insert of one is refused.
REGISTRY = {
    "spec-first-planning": {"class": "verified", "gate": True},
    "verifier-installer": {"class": "verified", "gate": True},
    "test-safety-net": {"class": "verified", "gate": True},
    "security-posture-audit": {"class": "verified", "gate": True},
    "verification-skill-forge": {"class": "verified", "gate": True},
    "factory-conductor": {"class": "verified", "gate": True},
    "human": {"class": "human", "gate": True},             # the merge
    "requirements-review": {
        "class": "attested", "gate": False, "step": "review-spec",
        "hint": "run requirements-review on the spec and fix what it finds",
        "contracts": (Contract("review-spec", None, None, False, ("specWritten", "humanStart"),
                               ("specReviewed",), ()),)},
    "human-review": {
        "class": "human", "gate": False, "step": "human-review",
        "hint": "the user reviews the work so far",
        "contracts": (Contract("human-review", None, None, True, ("humanStart",),
                               ("humanReviewed",), ()),)},
    "factory-pipeline": {"class": "opaque", "gate": False},
    "context-hygiene-kit": {"class": "setup", "gate": False},
    "world-model-ledger": {"class": "setup", "gate": False},
    "jev-agent-setup": {"class": "setup", "gate": False},
    "tmux-agent-herdr-lite": {"class": "setup", "gate": False},
}
RESERVED_STEP_IDS = ("goal", "human", "run", "workflow", "done", "waive-net", "waive-loop",
                     "plan-loop-waived")


def inserted_entry(step_id):
    """The registry entry of an inserted step, or None."""
    for skill, e in REGISTRY.items():
        if e.get("step") == step_id:
            return skill, e
    return None


def validate_contracts(contracts):
    """R23's data rules over one effective step list; raises Refused (exit 2)."""
    producers = {}
    for c in contracts:
        for f in c.requires + c.provides + c.destroys:
            if f not in FACT_KINDS:
                raise Refused("step %s names fact %s, which is not in the fact vocabulary"
                              % (c.step, f))
        for f in c.provides:
            if FACT_KINDS[f] != "produced":
                raise Refused("step %s provides %s, an %s fact that only a checker or the "
                              "human decides" % (c.step, f, FACT_KINDS[f]))
            if f in producers and producers[f] != c.step:
                raise Refused("fact %s has two producers, %s and %s" % (f, producers[f], c.step))
            producers[f] = c.step
    for c in contracts:
        for f in c.destroys:
            if f in producers:
                raise Refused("step %s destroys %s, which step %s provides: a destroys names "
                              "only a fact no step provides" % (c.step, f, producers[f]))


def effective_contracts(steps, waivers):
    """The contract list that the order check runs, and its goal. A waiver is a human step
    in the waived step's place that provides <x>Waived, never the step's own facts; a loop
    or net waiver drops the regression contract and makes the goal the waived goal, as
    sPlanLoopWaived and waivedGoal in FactoryPlan.lean."""
    loop, net, base = ("verify-loop" in waivers, "safety-net" in waivers,
                       "security-baseline" in waivers)
    out = []
    for st in steps:
        sid = st["id"]
        if sid == "verify-loop" and loop:
            out.append(waiver_contract("waive-loop"))
        elif sid == "safety-net" and (loop or net):
            if not loop:
                out.append(waiver_contract("waive-net"))
        elif sid == "plan" and loop:
            out.append(waiver_contract("plan-loop-waived"))
        elif sid == "security-baseline" and base:
            out.append(Contract("security-baseline", None, None, True,
                                ("humanStart", "onWorkBranch"), ("baselineWaived",), ()))
        elif template_contracts(sid):
            out += [c for c in template_contracts(sid)
                    if not (c.lean == "sConductorNet" and (loop or net))]
        elif inserted_entry(sid):
            out += list(inserted_entry(sid)[1]["contracts"])
    if base:
        out = [c._replace(requires=tuple("baselineWaived" if f == "securityBaseline" else f
                                         for f in c.requires)) for c in out]
    return out, (WAIVED_GOAL if (loop or net) else DELIVERY_GOAL)


def order_problem(steps, waivers):
    """None, or (step, fact) for the first required fact that is not there in order, or
    ("goal", fact) for a goal fact that does not hold at the end (R23)."""
    contracts, goal = effective_contracts(steps, waivers)
    validate_contracts(contracts)
    avail = {f for f, k in FACT_KINDS.items() if k in ("env", "assumed")}
    for c in contracts:
        for f in c.requires:
            if f not in avail:
                return c.step, f
        avail = (avail - set(c.destroys)) | set(c.provides)
    for f in goal:
        if f not in avail:
            return "goal", f
    return None


def wf_waivers(wf):
    return {r.get("step") for r in wf.get("human_records") or [] if r.get("kind") == "waive"}


def accept(steps, amend, mode, waivers):
    """R6's acceptance rule, one amendment: (None, new steps) or (why refused, steps). A
    pure function: amend, the tamper check (derive) and the vector test all call it."""
    ids = [st["id"] for st in steps]
    act = amend.get("action")
    if act == "stop":
        return None, steps
    if act == "skip":
        x = amend.get("step")
        if x not in ids:
            return "unknown step %r" % x, steps
        if any(st["id"] == x and st.get("gate") for st in steps):
            return ("%s is a gate step: only a named human's waiver (R19) can set it aside"
                    % x), steps
        return None, [st for st in steps if st["id"] != x]
    if act != "insert":
        return "unknown amendment %r" % act, steps
    skill, after = amend.get("skill"), amend.get("after")
    e = REGISTRY.get(skill)
    if e is None:
        return "%s has no registry entry" % skill, steps
    if e["class"] == "setup":
        return ("%s is a setup skill: it writes outside the repository, so it is never a "
                "workflow step" % skill), steps
    if e["class"] == "opaque":
        return ("%s is a sequencer, not a step: run it on its own, never inside a workflow"
                % skill), steps
    if e.get("gate"):
        return "%s is a gate skill of the template, not a step to insert" % skill, steps
    if after not in ids:
        return "unknown anchor %r" % after, steps
    sid = e["step"]
    if sid in RESERVED_STEP_IDS:
        return "step id %s is reserved" % sid, steps
    if sid in ids:
        return "duplicate step id %s" % sid, steps
    if (mode == "unattended" and e["class"] == "human" and "grant" in ids
            and ids.index(after) >= ids.index("grant")):
        return ("%s is a human-class step after the grant, and the grant ends the human's "
                "presence" % sid), steps
    i = ids.index(after) + 1
    new = steps[:i] + [{"id": sid, "skill": skill, "gate": False}] + steps[i:]
    bad = order_problem(new, waivers)
    if bad:
        return "the insert breaks the step order: %s needs %s" % bad, steps
    return None, new


def derive(wf):
    """The template with every recorded amendment re-accepted in order, as the Lean
    `derive`: (steps, stop reason or None, None) or (None, None, why) when one is refused."""
    t = wf.get("template") or {}
    steps = [{"id": a, "skill": k, "gate": True} for a, k in TEMPLATES[t["name"]]]
    stop = None
    for n, am in enumerate(wf.get("amendments") or [], 1):
        why, steps = accept(steps, am, wf.get("mode"), wf_waivers(wf))
        if why:
            return None, None, "amendment %d (%s) is refused: %s" % (n, am.get("action"), why)
        if am.get("action") == "stop":
            stop = stop or am.get("reason")
    return steps, stop, None


# ---------------------------------------------------------------- graph, export, coverage
# (R24, R25, R26), all from the contract table above.

def step_contracts(steps):
    """[(step id, [contracts])] for a step list, no waivers."""
    return [(st["id"], effective_contracts([st], set())[0]) for st in steps]


def graph_edges(pairs):
    """Edges (from, to, fact): provider -> each step that requires the fact, and each step
    that requires a destroyed fact -> the step that destroys it."""
    prov, edges = {}, []
    for sid, cs in pairs:
        for c in cs:
            for f in c.provides:
                prov.setdefault(f, sid)
    for sid, cs in pairs:
        need = {f for c in cs for f in c.requires}
        for f in sorted(need):
            if f in prov and prov[f] != sid:
                edges.append((prov[f], sid, f))
    for did, dcs in pairs:
        for d in sorted({f for c in dcs for f in c.destroys}):
            for sid, cs in pairs:
                if sid != did and any(d in c.requires for c in cs):
                    edges.append((sid, did, d))
    return edges


def graph_waves(pairs):
    """The waves of spec_to_tasks.py --waves (the same function), over T<position> ids;
    raises Refused with the cycle's steps on a cyclic graph."""
    stt = sibling_module("spec-first-planning", "spec_to_tasks.py", "_wf_spec_to_tasks")
    ids = [sid for sid, _ in pairs]
    tid = {sid: "T%d" % (i + 1) for i, sid in enumerate(ids)}
    back = {v: k for k, v in tid.items()}
    tasks = {tid[sid]: {"depends_on": sorted({tid[a] for a, b, _ in graph_edges(pairs)
                                              if b == sid and a != sid})} for sid in ids}
    try:
        return [[back[t] for t in w] for w in stt.waves(tasks)]
    except stt.PlanError as e:
        cyc = re.findall(r"T\d+", str(e))
        raise Refused("the step graph has a cycle among: %s" % ", ".join(back[t] for t in cyc))


def cmd_graph(a):
    steps = (load(a.root, a.feature)["steps"] if a.feature else
             [{"id": x, "skill": k, "gate": True} for x, k in TEMPLATES["feature-unattended"]])
    pairs = step_contracts(steps)
    waves = graph_waves(pairs)
    edges = graph_edges(pairs)
    if a.format == "mermaid":
        print("graph TD")
        for x, y, f in edges:
            print("  %s -->|%s| %s" % (x.replace("-", "_"), f, y.replace("-", "_")))
    else:
        for x, y, f in edges:
            print("EDGE: %s -> %s %s" % (x, y, f))
        for n, w in enumerate(waves, 1):
            print("WAVE: %d %s" % (n, " ".join(w)))
    return 0


LEAN_BEGIN = "-- BEGIN workflow.py lean-export (R25): generated, do not edit by hand"
LEAN_END = "-- END workflow.py lean-export"


def lean_list(fs):
    return "[%s]" % ", ".join(fs)


def lean_block():
    """The step and template definitions of FactoryPlan.lean, one Lean step per contract."""
    out = [LEAN_BEGIN]
    for c in CONTRACT_TABLE:
        line = "def %s : Step := st %s %s %s %s" % (c.lean, c.lean_id, str(c.human).lower(),
                                                    lean_list(c.requires), lean_list(c.provides))
        out.append(line + (" %s" % lean_list(c.destroys) if c.destroys else ""))
    tmpl = [c.lean for x, _k in TEMPLATES["feature-unattended"] for c in template_contracts(x)]
    out.append("def featureUnattended : List Step := %s" % lean_list(tmpl))
    out.append("def deliveryGoal : List Fact := %s" % lean_list(DELIVERY_GOAL))
    out.append("def waivedGoal : List Fact := %s" % lean_list(WAIVED_GOAL))
    out.append(LEAN_END)
    return "\n".join(out) + "\n"


def lean_splice(text):
    """text with its block between the markers replaced by lean_block()."""
    if text.count(LEAN_BEGIN) != 1 or text.count(LEAN_END) != 1:
        raise Refused("the Lean file needs exactly one pair of lean-export marker lines")
    head, rest = text.split(LEAN_BEGIN, 1)
    tail = rest.split(LEAN_END, 1)[1]
    return head + lean_block() + (tail[1:] if tail.startswith("\n") else tail)


def run_contracts(contracts, goal):
    avail = {f for f, k in FACT_KINDS.items() if k in ("env", "assumed")}
    for c in contracts:
        if any(f not in avail for f in c.requires):
            return False
        avail = (avail - set(c.destroys)) | set(c.provides)
    return all(f in avail for f in goal)


def unused_facts(steps, waivers=frozenset()):
    """`UNUSED: <step> <fact>` for each provided fact that the goal and every later step do
    without: deleting it once still reaches the goal (R25)."""
    contracts, goal = effective_contracts(steps, set(waivers))
    out = []
    for i, c in enumerate(contracts):
        for f in c.provides:
            cut = contracts[:i] + [c._replace(provides=tuple(x for x in c.provides if x != f))] \
                + contracts[i + 1:]
            if run_contracts(cut, goal):
                out.append("UNUSED: %s %s" % (c.step, f))
    return out


def cmd_lean_export(a):
    with open(a.file, encoding="utf-8") as f:
        text = f.read()
    new = lean_splice(text)
    if new != text:
        with open(a.file, "w", encoding="utf-8") as f:
            f.write(new)
    steps = [{"id": x, "skill": k, "gate": True} for x, k in TEMPLATES["feature-unattended"]]
    for line in unused_facts(steps):
        print(line)
    print("LEAN_EXPORT: %s %s" % (a.file, "updated" if new != text else "unchanged"))
    return 0


# R26: each registry step's repo stage (the README table "Which skills cover which stage")
# and its AI-DLC stage ids (docs/research/2026-12-11-agent-workflow-adherence/lifecycle_map.md).
REPO_STAGES = ("Idea validation", "Requirements / spec", "Design / plan", "Build / execute",
               "Test / verify", "Review", "Release / deploy", "Operate → planning",
               "Operate / incident", "Support / feedback", "Growth / monetise",
               "Knowledge / docs", "Stage handoffs", "Governance")
AIDLC_STAGES = (
    "0.1", "0.2", "0.3", "1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "2.1", "2.2", "2.3",
    "2.4", "2.5", "2.6", "2.7", "2.8", "2.9", "3.1", "3.2", "3.3", "3.4", "3.5", "3.6", "3.7",
    "4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7")
AIDLC_ALWAYS = (("0.1", "Workspace Scaffold"), ("0.2", "Workspace Detection"),
                ("0.3", "State Initialization"), ("1.1", "Intent Capture & Framing"),
                ("1.4", "Scope Definition"), ("1.7", "Approval & Handoff"),
                ("2.3", "Requirements Analysis"), ("2.7", "Units Generation"),
                ("2.9", "Delivery Planning"), ("3.5", "Code Generation"),
                ("3.6", "Build and Test"))
COVERAGE_TOOLS = {"0.3": "workflow.py init (the tool, not a step)"}
STEP_TAGS = {
    "work-branch": ("Requirements / spec", ("0.1",)),
    "spec": ("Requirements / spec", ("1.1", "2.3")),
    "review-spec": ("Requirements / spec", ("2.3", "2.4")),
    "lint": ("Requirements / spec", ("1.4", "2.3")),
    "verify-loop": ("Test / verify", ("0.2", "3.6")),
    "safety-net": ("Test / verify", ("2.1",)),
    "security-baseline": ("Review", ("3.2",)),
    "plan": ("Design / plan", ("2.7",)),
    "verify-skill": ("Test / verify", ("2.8",)),
    "gate-plan": ("Design / plan", ("2.9",)),
    "grant": ("Design / plan", ("1.7", "2.9")),
    "push": ("Stage handoffs", ()),
    "conductor": ("Build / execute", ("3.5", "3.6")),
    "finish": ("Test / verify", ("3.6",)),
    "retarget": ("Stage handoffs", ()),
    "merge": ("Review", ()),
    "human-review": ("Review", ()),
}


def tag_problems(tags=None):
    tags = STEP_TAGS if tags is None else tags
    out = []
    for sid, (stage, ids) in sorted(tags.items()):
        if stage not in REPO_STAGES:
            out.append("step %s: stage %r is not a README stage" % (sid, stage))
        out += ["step %s: aidlc %r is not an AI-DLC stage id" % (sid, x)
                for x in ids if x not in AIDLC_STAGES]
    return out


def cmd_coverage(a):
    bad = tag_problems()
    if bad:
        raise Refused("; ".join(bad))
    steps = [x for x, _k in TEMPLATES["feature-unattended"]]
    for sid, name in AIDLC_ALWAYS:
        cov = [x for x in steps if sid in STEP_TAGS.get(x, ("", ()))[1]]
        what = " ".join(cov) or COVERAGE_TOOLS.get(sid) or "GAP"
        print("COVERAGE: %s %s: %s" % (sid, name, what))
    return 0


# ---------------------------------------------------------------- step checks
# Each check returns (ok, evidence, line_if_not_ok). Evidence feeds the no-progress rule.

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def shallow_without_default(root):
    """A shallow clone that holds no ref named like a default branch (a single-branch clone
    of a feature branch): the CI-file rule would count every file and every unattended push
    would ask. A depth-1 clone of the default branch keeps origin/<default> and works."""
    if git(root, "rev-parse", "--is-shallow-repository", check=False).stdout.strip() != "true":
        return False
    for ref in ("refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/heads/main",
                "refs/remotes/origin/master", "refs/heads/master"):
        if git(root, "rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0:
            return False
    return True


def check_work_branch(ctx):
    br, default = ctx["branch"], ctx["default"]
    if shallow_without_default(ctx["root"]):
        return False, "shallow", (
            "STOP: human work-branch shallow-clone (remedy: git remote set-branches --add "
            "origin %s, then git fetch --unshallow origin: in a shallow clone the CI-file "
            "check cannot find where the branch leaves the default branch)" % (default or "main"))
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
    argv = [sys.executable, os.path.join(HERE, "spec_lint.py"), "--unattended"]
    ontology = ctx.get("ontology") or "docs/ontology.md"
    if ctx.get("ontology") or os.path.isfile(os.path.join(ctx["root"], ontology)):
        argv += ["--ontology", ontology]      # a spec that imports terms lints only with it
    argv.append(rel)
    try:
        p = subprocess.run(argv, cwd=ctx["root"], capture_output=True, text=True,
                           timeout=LINT_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False, evidence, "STOP: human lint timeout spec_lint.py"
    last = [l for l in p.stdout.splitlines() if l.startswith("LINT_RESULT:")]
    result = last[-1] if last else ""
    obs = ctx["wf"]["observations"]
    if "iteration cap exceeded" in p.stdout and not obs.get("iteration_cap"):
        obs["iteration_cap"] = {"evidence": evidence, "at": now_utc()}   # sticky (R17 c12)
        remember(ctx, ctx["wf"])
    if obs.get("iteration_cap"):
        return False, evidence, (
            "STOP: human lint iteration-cap (5 full-loop passes did not converge: ask the "
            "human how to proceed; deleting Iterations lines does not clear this; to go on, "
            "the human runs %s --by <name>)" % wf_cmd(ctx, "clear-progress"))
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


# ---------------------------------------------------------------- verify-loop (R3)

TOOL_TIMEOUT = 120
SKILLS_DIR = os.path.dirname(os.path.dirname(HERE))   # skills are installed side by side
STACK_EXTS = {".py": "python", ".go": "go", ".rs": "rust"}
for _e in (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts"):
    STACK_EXTS[_e] = "node"
RUNNER_STACK = {"unittest": "python", "node": "node"}
UNSUPPORTED = ("pytest", "go", "cargo", "jest", "vitest", "mocha")
UT_DISCOVER_VALUE = {"-s", "--start-directory", "-p", "--pattern", "-t", "--top-level-directory"}
UT_PLAIN = {"-v", "--verbose", "-q", "--quiet", "-b", "--buffer", "--locals"}
RAIL_FORMS = "`python3 -m unittest ...`, `python -m unittest ...` or `node --test ...`"
_MODULES = {}


class Missing(Exception):
    """A sibling skill's tool is not installed: STOP: human <step> checker-missing."""


def sibling(skill, rel):
    path = os.path.join(SKILLS_DIR, skill, "assets", rel)
    if not os.path.isfile(path):
        raise Missing("%s (%s)" % (skill, rel))
    return path


def sibling_module(skill, rel, name):
    if name not in _MODULES:
        spec = importlib.util.spec_from_file_location(name, sibling(skill, rel))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODULES[name] = mod
    return _MODULES[name]


def where_paths(text):
    """Every [where: ...] path of the spec's requirements, through conductor's one parser."""
    parse = sibling_module("factory-conductor", "conductor.py", "_wf_conductor")._where_paths
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Requirements"
            continue
        if inside and REQ_RE.match(line):
            for m in re.finditer(r"\[where:([^\]]*)\]", line):
                out.extend(p for p in parse(m.group(1)) if p not in out)
    return out


def tracked(root, path="."):
    p = git(root, "ls-files", "-z", "--", path)
    return [f for f in p.stdout.split("\0") if f]


def stacks_of(root, paths):
    """The stacks that own the paths, by file extension; a folder (or `.`) owns the
    stacks of its tracked files; a path that does not exist yet counts by its name."""
    found = set()
    for path in paths:
        full = os.path.join(root, path)
        files = tracked(root, path) if os.path.isdir(full) else [path]
        for f in files:
            st = STACK_EXTS.get(os.path.splitext(f)[1])
            if st:
                found.add(st)
    return sorted(found)


def run_tool(argv, root):
    try:
        return subprocess.run(argv, cwd=root, capture_output=True, text=True,
                              timeout=TOOL_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None


def units_discovered(root, stack):
    p = run_tool([sys.executable, sibling("test-safety-net", "rank_risk.py"), "--stack",
                  stack, root], root)
    if p is None:
        return None, "timeout rank_risk.py"
    try:
        return int(json.loads(p.stdout)["units_discovered"]), None
    except (ValueError, KeyError, TypeError):
        return None, "rank_risk.py exit=%d" % p.returncode


def detected_test_rail(root):
    p = run_tool([sys.executable, sibling("verifier-installer", "detect_stack.py"), root], root)
    if p is None:
        return None, "timeout detect_stack.py"
    try:
        d = json.loads(p.stdout)
    except ValueError:
        return None, "detect_stack.py exit=%d" % p.returncode
    if "test" in d.get("missing", []) or not d.get("existing_verifiers", {}).get("test"):
        return [], None
    return shlex.split(d["existing_verifiers"]["test"]), None


def runner_of(argv):
    """`unittest` or `node` for an accepted runner, else None."""
    if len(argv) >= 3 and argv[0] in ("python3", "python") and argv[1:3] == ["-m", "unittest"]:
        return "unittest"
    if len(argv) >= 2 and argv[0] == "node" and argv[1] == "--test":
        return "node"
    return None


def unsupported_runner(argv):
    """The runner name of a rail whose runner stage 1 has no captured summary for."""
    words = [os.path.basename(w) for w in argv[:4]]
    if len(argv) >= 3 and re.fullmatch(r"python[0-9.]*", words[0]) and argv[1] == "-m":
        return argv[2] if argv[2] in UNSUPPORTED else None
    for w in words:
        if w in UNSUPPORTED:
            return w
    return None


def rail_flag(kind, argv):
    """The first token outside the accepted grammar, or None (rail_accept_dryrun.py)."""
    if kind == "node":
        return next((t for t in argv[2:] if t.startswith("-")), None)
    rest, i = argv[3:], 0
    while i < len(rest) and rest[i] in UT_PLAIN:
        i += 1
    if i < len(rest) and rest[i] == "discover":
        i += 1
        while i < len(rest):
            t = rest[i]
            if t in UT_PLAIN:
                i += 1
            elif t in UT_DISCOVER_VALUE and i + 1 < len(rest) and not rest[i + 1].startswith("-"):
                i += 2
            elif t.startswith("-"):
                return t
            else:
                i += 1
        return None
    return next((t for t in rest[i:] if t.startswith("-") and t not in UT_PLAIN), None)


def wf_cmd(ctx, sub):
    """A workflow.py command with this feature's --feature and --root filled in, so a
    remedy line runs verbatim once the agent puts in what only it or the human knows."""
    return "workflow.py %s --feature %s --root %s" % (sub, shlex.quote(ctx["wf"]["slug"]),
                                                       shlex.quote(ctx["root"]))


def rail_problem(argv):
    """None for an accepted rail, else the verify-loop stop reason."""
    bad = unsupported_runner(argv)
    if bad:
        return "unsupported-runner %s" % bad
    kind = runner_of(argv)
    if kind is None:
        return "compound-rail"
    bad = rail_flag(kind, argv)
    if bad:
        return "rail-flag %s" % bad
    return None


class Unready(Exception):
    """A step read a result of an earlier step that this evaluation never produced."""


def rails_of(ctx):
    """The accepted rails, set only by verify-loop (or, later, its waiver)."""
    if "rails" not in ctx:
        raise Unready("verify-loop")
    return ctx["rails"]


def plan_of(ctx):
    """This feature's plan, set only by the plan step."""
    if "plan" not in ctx:
        raise Unready("plan")
    return ctx["plan"]


def remember(ctx, wf):
    """Save the workflow file unless this evaluation is read-only (the grant path)."""
    if not ctx.get("readonly"):
        save(ctx["root"], wf)


def recorded_rail(wf, stack):
    recs = [r for r in wf["human_records"] if r["kind"] == "set-rail" and r["stack"] == stack]
    return recs[-1]["argv"] if recs else None


def check_verify_loop(ctx):
    root, wf = ctx["root"], ctx["wf"]
    if waived(wf, "verify-loop"):
        return True, "waived", None          # R19: a named human's waiver, before the grant
    with open(os.path.join(root, wf["spec"]), encoding="utf-8", errors="replace") as f:
        paths = where_paths(f.read())
    if nested_dependencies(root, paths):
        return False, "nested", "STOP: human verify-loop nested-dependencies"
    needed = []
    for stack in stacks_of(root, paths):
        n, problem = units_discovered(root, stack)
        if problem:
            return False, problem, "STOP: human verify-loop unmapped %s" % problem
        if n > 0:
            needed.append(stack)
    if not needed:
        ctx["rails"] = {}
        return True, "no-stack", None
    detected = None
    rails = {}
    for stack in needed:
        argv = recorded_rail(wf, stack)
        if argv is None:
            if detected is None:
                detected, problem = detected_test_rail(root)
                if problem:
                    return False, problem, "STOP: human verify-loop unmapped %s" % problem
            argv = detected or None
            kind = runner_of(argv) if argv else None
            if kind and RUNNER_STACK[kind] != stack:
                argv = None          # a rail of another stack is no rail for this one
        if argv is None:
            obs = wf["observations"]
            if not obs.get("installer_hint"):
                obs["installer_hint"] = True
                remember(ctx, wf)
                return False, "no-rail:" + stack, (
                    "NEXT: verify-loop verifier-installer test rail only: decline the ci "
                    "proposal (this step runs before the grant, so verifier-installer's rule "
                    "for work under a grant does not apply); commit the rail on the work "
                    "branch, or have the human run %s --stack %s --by "
                    "<name> -- <argv>" % (wf_cmd(ctx, "set-rail"), stack))
            return False, "no-rail:" + stack, "STOP: human verify-loop no-rail %s" % stack
        problem = rail_problem(argv)
        if problem:
            return False, "rail:" + " ".join(argv), "STOP: human verify-loop %s (remedy: " \
                "%s --stack %s --by <name> -- %s)" % (problem, wf_cmd(ctx, "set-rail"), stack,
                                                      RAIL_FORMS)
        rails[stack] = argv
    ctx["rails"] = rails
    head = ctx["head"]
    for stack in needed:
        argv = rails[stack]
        line = detached_line(ctx, "verify-loop", ["rail", head, argv],
                             ["job", "rail", root, head, json.dumps(argv)], argv)
        if line:
            return False, "rail:%s:%s" % (head, " ".join(argv)), line
    return check_ci_files(ctx)


def check_ci_files(ctx):
    """The step fails while a path the branch's commits change relative to the default
    branch is CI configuration: a CI file on the run's branch makes every unattended push
    ask (ci-config), so it goes in a separate human-merged PR. The same functions check-grant
    uses (contract_check.changed_since_default, which lists what a push of HEAD brings to
    origin, and is_ci_config), so verify-loop and check-grant agree."""
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    changed = cc.changed_since_default(ctx["root"], cc.detect_default_branches(ctx["root"]))
    if changed is None:
        return False, "ci:unknown", "STOP: human verify-loop unmapped ci diff unknown"
    ci = sorted(p for p in changed if cc.is_ci_config(p))
    if ci:
        return False, "ci:" + ",".join(ci), (
            "NEXT: verify-loop verifier-installer test rail only: remove %s from the work "
            "branch and put CI changes in a separate human-merged PR (a CI file on the run's "
            "branch makes every unattended push ask)" % ", ".join(ci))
    return True, "ci:none", None


def nested_dependencies(root, paths):
    """True when a [where:] path sits under a folder below the root that holds its own
    untracked node_modules: a clone under the root resolves only the root's node_modules."""
    for path in paths:
        parts = path.split("/")
        for i in range(1, len(parts)):
            folder = os.path.join(root, *parts[:i])
            nm = os.path.join(folder, "node_modules")
            if os.path.isdir(nm) and not tracked(root, os.path.relpath(nm, root)):
                return True
    return False


def detached_line(ctx, step, key, job, shown, out=None):
    """Run a workflow_runs job detached (R9); None when it finished with result "ok" (its
    whole result goes into `out` when given), else the WAIT or STOP line for `next`."""
    runs = sibling_runs()
    workdir = os.path.join(ctx["root"], ".skill-contract", "workflow", ctx["wf"]["slug"], "runs")
    argv = [sys.executable, os.path.join(HERE, "workflow_runs.py")] + job
    wait = wait_seconds()
    if ctx.get("fresh"):
        # the grant path: a new run every call (capture reuse is held for the owner), and
        # it waits for the end, because a refusal must name a finished result
        key = list(key) + ["fresh", uuid.uuid4().hex]
        wait = runs.JOB_TIMEOUT
    state, cap = runs.poll(workdir, key, argv, ctx["root"], wait, runs.JOB_TIMEOUT)
    words = " ".join(shown)
    if state == "wait":
        return "WAIT: %s %s pid=%s" % (step, words, cap)
    if state == "lost":
        return "STOP: human %s run-lost" % step
    if state == "timeout":
        return "STOP: human %s timeout %s" % (step, words)
    try:
        doc = json.loads(cap["stdout"].strip().splitlines()[-1])
        result = doc["result"]
        if out is not None:
            out.update(doc)
    except (ValueError, KeyError, IndexError, AttributeError, TypeError):
        return "STOP: human %s unmapped job exit=%s" % (step, cap.get("exit"))
    if cap.get("exit") != 0:
        return "STOP: human %s unmapped job exit=%s" % (step, cap.get("exit"))
    return None if result == "ok" else "STOP: human %s %s" % (step, result)


def wait_seconds():
    try:
        return float(os.environ.get("WORKFLOW_WAIT_S", "60"))
    except ValueError:
        return 60.0


def sibling_runs():
    if "_wf_runs" not in _MODULES:
        spec = importlib.util.spec_from_file_location("_wf_runs",
                                                      os.path.join(HERE, "workflow_runs.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODULES["_wf_runs"] = mod
    return _MODULES["_wf_runs"]


# ---------------------------------------------------------------- safety-net (R3)

RANK_AND_REPORT = (("jest", ("jest.config.js", "jest.config.cjs", "jest.config.mjs",
                             "jest.config.ts", "jest.config.json")),
                   ("vitest", ("vitest.config.js", "vitest.config.mjs", "vitest.config.ts",
                               "vitest.config.mts")),
                   ("mocha", (".mocharc.js", ".mocharc.cjs", ".mocharc.json", ".mocharc.yml",
                              ".mocharc.yaml")))


def stack_module(stack):
    """test-safety-net's own stack module (is_test_path, discover_units)."""
    assets = os.path.dirname(sibling("test-safety-net", "stack_%s.py" % stack))
    if assets not in sys.path:
        sys.path.insert(0, assets)
    return sibling_module("test-safety-net", "stack_%s.py" % stack, "_wf_stack_" + stack)


def in_scope(path, paths):
    return any(p == "." or path == p or path.startswith(p.rstrip("/") + "/") for p in paths)


def rank_at_head(ctx, stack):
    """rank_risk.py --stack <stack> on a clean clone of HEAD: (dict, problem)."""
    return rank_at(ctx["root"], ctx["head"], stack)


def rank_at(root, commit, stack):
    """rank_risk.py --stack <stack> on a clean clone of `commit`: (dict, problem)."""
    runs = sibling_runs()
    clone = runs.clean_clone(root, commit, "rank-%s-%s" % (stack, commit[:12]))
    try:
        p = run_tool([sys.executable, sibling("test-safety-net", "rank_risk.py"), "--stack",
                      stack, clone], clone)
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    if p is None:
        return None, "timeout rank_risk.py"
    if p.returncode == 2:                # --stack is always given: never an ambiguous stack
        why = (p.stderr or "").strip().split("\n")[0] or "no message"
        return None, "rank_risk exit=2 %s" % why
    try:
        return json.loads(p.stdout), None
    except ValueError:
        return None, "unmapped rank_risk.py exit=%d" % p.returncode


def units_in_file(root, rel, stack):
    """Units the stack's own extractor finds in one file, wherever it lives (a skip by
    folder name hid real source in review 16)."""
    mod = stack_module(stack)
    tmp = tempfile.mkdtemp()
    try:
        shutil.copy(os.path.join(root, rel), os.path.join(tmp, os.path.basename(rel)))
        units, _ = mod.discover_units(tmp, precise=False)
        return len(units)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


NODE_TEST_CALL = re.compile(r"(?<![\w$.])(?:test|it|describe|suite)\s*(?:\.\s*\w+\s*)?\(")


def changed_test_files(root, base, head, stack):
    """The test files the net's commits added or changed. A node file that is a test path
    only by its folder (its own name is not a test name) and whose text calls no test(),
    it(), describe() or suite() is a helper (`node --test` runs every file under test/), so
    no passing id is asked of it (R3). A file named like a test, or one whose text cannot
    be read, always stays: dropping it would take a test out of the net unseen."""
    p = git(root, "diff", "--name-only", "--diff-filter=AMR", base, head)
    mod = stack_module(stack)
    out = []
    for f in p.stdout.split("\n"):
        if not (f and STACK_EXTS.get(os.path.splitext(f)[1]) == stack and mod.is_test_path(f)):
            continue
        if stack == "node" and not mod.is_test_path(os.path.basename(f)):
            shown = git(root, "show", "%s:%s" % (head, f), check=False)
            if shown.returncode == 0 and not NODE_TEST_CALL.search(shown.stdout):
                continue
        out.append(f)
    return out


def check_safety_net(ctx):
    root, wf, head = ctx["root"], ctx["wf"], ctx["head"]
    waived_all, waived_ids = finish_waivers(wf)
    if waived_all:
        return True, "waived", None          # a verify-loop waiver waives the net (R19)
    obs = wf["observations"]
    with open(os.path.join(root, wf["spec"]), encoding="utf-8", errors="replace") as f:
        paths = where_paths(f.read())
    rails = rails_of(ctx)
    evidence, todo = [], []
    for stack in sorted(rails):
        if stack == "node":
            for runner, names in RANK_AND_REPORT:
                if any(os.path.exists(os.path.join(root, n)) for n in names):
                    return False, "rank-and-report", \
                        "STOP: human safety-net rank-and-report %s" % runner
        rank, problem = rank_at_head(ctx, stack)
        if problem:
            return False, problem, "STOP: human safety-net %s" % problem
        evidence.append(json.dumps(rank, sort_keys=True))
        for u in rank["not_netted"]:
            if (in_scope(u["path"], paths) and not u.get("covered_by")
                    and u["id"] not in waived_ids):
                return False, u["id"], "STOP: human safety-net not-netted %s" % u["id"]
        claimed = {u["path"] for k in ("ranked", "remainder", "not_netted") for u in rank[k]}
        claimed |= {c.split("::")[0] for c in rank["covered"]}
        mod = stack_module(stack)
        for path in paths:
            if (STACK_EXTS.get(os.path.splitext(path)[1]) == stack and tracked(root, path)
                    and os.path.isfile(os.path.join(root, path)) and not mod.is_test_path(path)
                    and path not in claimed and units_in_file(root, path, stack) > 0):
                return False, path, "STOP: human safety-net unclaimed %s" % path
        todo += [(stack, u["id"]) for k in ("ranked", "remainder") for u in rank[k]
                 if in_scope(u["path"], paths) and u["id"] not in waived_ids]
    digest = hashlib.sha256("\n".join(evidence).encode()).hexdigest()
    last = obs.get("net_last")
    if todo:
        if last and last["head"] != head:
            for stack in sorted({s for s, _ in todo}):
                if changed_test_files(root, last["head"], head, stack):
                    unit = next(u for s, u in todo if s == stack)
                    return False, digest, "STOP: human safety-net %s" % unit
        obs["net_last"] = {"head": head}
        obs.setdefault("net_base", head)
        remember(ctx, wf)
        return False, digest, ("NEXT: safety-net test-safety-net net %s; commit the net's tests "
                               "on the work branch where the rail discovers them"
                               % ", ".join(u for _, u in todo))
    base = obs.get("net_base")
    if base:
        for stack in sorted(rails):
            files = changed_test_files(root, base, head, stack)
            if not files:
                continue
            out = {}
            line = detached_line(ctx, "safety-net", ["listing", head, rails[stack]],
                                 ["job", "listing", root, head, json.dumps(rails[stack])],
                                 rails[stack], out)
            if line:
                return False, digest, line
            have = set(out.get("files", []))
            for f in files:
                if f not in have:
                    return False, digest, "STOP: human safety-net not-collected %s" % f
    return True, digest, None


# ---------------------------------------------------------------- security-baseline (R3, R22)

BASELINE = ".security/posture-baseline.json"


def check_security_baseline(ctx):
    """The audit of a clean clone of HEAD (so an uncommitted deletion of a tracked .env
    cannot hide a finding, and a git-ignored one adds no key) must give exactly the keys
    of the committed baseline, and no high finding. A named human's waiver (R19) passes
    the step; finish still runs the audit command."""
    if waived(ctx["wf"], "security-baseline"):
        return True, "waived", None
    root, head = ctx["root"], ctx["head"]
    tool = conductor_tool("security-posture-audit", "assets/audit_posture.py", root)
    runs = sibling_runs()
    name = "audit-" + head[:12]
    clones = os.path.join(root, ".skill-contract", "clones")
    if os.path.isdir(clones):
        for old in os.listdir(clones):
            if old.startswith("audit-") and old != name:      # a hint's clone of an older HEAD
                shutil.rmtree(os.path.join(clones, old), ignore_errors=True)
    clone = runs.clean_clone(root, head, name)
    keep = False
    try:
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, "keys.json")
            p = run_tool([sys.executable, tool, clone, "--format", "json", "--fail-on", "never",
                          "--write-baseline", out], root)
            if p is None:
                return False, "timeout", "STOP: human security-baseline timeout audit_posture.py"
            try:
                with open(out, encoding="utf-8") as f:
                    keys = json.load(f)["keys"]
                findings = json.loads(p.stdout)["findings"]
            except (OSError, ValueError, KeyError, TypeError):
                return False, "unmapped", ("STOP: human security-baseline unmapped "
                                           "audit_posture.py exit=%d" % p.returncode)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        evidence = hashlib.sha256(json.dumps(keys).encode()).hexdigest()
        committed = None
        try:
            with open(os.path.join(clone, BASELINE), encoding="utf-8") as f:
                doc = json.load(f)
            if (isinstance(doc, dict) and doc.get("version") == 1
                    and isinstance(doc.get("keys"), list)
                    and all(isinstance(k, list) and len(k) == 3
                            and all(isinstance(x, str) for x in k) for k in doc["keys"])):
                committed = doc["keys"]
        except (OSError, ValueError):
            pass
        if committed is None or sorted(committed) != sorted(keys):
            keep = True
            cmd = shlex.join([sys.executable, tool, clone, "--fail-on", "never",
                              "--write-baseline", BASELINE])
            return False, evidence, (
                "NEXT: security-baseline security-posture-audit run `%s` from the repo root "
                "while the human is present, then commit %s on the work branch"
                % (cmd, BASELINE))
        for f in findings:
            if f.get("severity") == "HIGH":
                return False, evidence, "STOP: human security-baseline high %s %s" % (
                    f["check"], f["path"])
        return True, evidence, None
    finally:
        if not keep:
            shutil.rmtree(clone, ignore_errors=True)


# ---------------------------------------------------------------- plan (R3)

TASK_PLAN_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/task-plan/v1"
AUDIT_ARGV = ["{python}", "{skill_dir:security-posture-audit}/assets/audit_posture.py", ".",
              "--baseline", BASELINE, "--fail-on", "high"]
COMPOUND = {"make", "npm", "npx", "yarn", "pnpm", "tox", "nox"}
RUNNERS = (["{python}", "-m", "unittest"], ["node", "--test"])


def planned(argv):
    """A rail as a plan command writes it: a leading python3 or python becomes {python}."""
    argv = list(argv)
    if argv and argv[0] in ("python3", "python"):
        argv[0] = "{python}"
    return argv


def show(argv):
    return " ".join(a if re.fullmatch(r"[\w@%+=:,./{}-]+", a) else shlex.quote(a)
                    for a in argv)


def find_plan(root, spec_rel):
    """The newest task-plan envelope whose subject digest matches the spec file now; None
    when there is none (an envelope of an older spec text is stale)."""
    with open(os.path.join(root, spec_rel), "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    folder = os.path.join(root, ".skill-contract", "envelopes")
    best = None
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                env = json.load(f)
            if env.get("predicateType") != TASK_PLAN_KIND:
                continue
            if not any(s.get("name") == spec_rel and s.get("digest", {}).get("sha256") == digest
                       for s in env.get("subject", [])):
                continue
            key = (env["predicate"].get("generatedAtTime", ""), name)
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            continue
        if best is None or key > best[0]:
            best = (key, path, env)
    return (best[1], best[2]) if best else (None, None)


def shell_command(argv):
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    if not argv:
        return False
    if argv[0] in cc.SHELLS:
        return True
    return argv[0] in cc.LAUNCHERS and any(a in cc.SHELLS for a in argv[1:])


def earlier_run_branches(root):
    out = set()
    runs = os.path.join(root, ".skill-contract", "runs")
    for name in os.listdir(runs) if os.path.isdir(runs) else []:
        try:
            with open(os.path.join(runs, name, "state.json"), encoding="utf-8") as f:
                out.add(json.load(f)["run_branch"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def branch_exists(root, branch):
    """(exists, problem): the branch locally, as a remote-tracking ref, or on origin."""
    for ref in ("refs/heads/" + branch, "refs/remotes/origin/" + branch):
        if git(root, "rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0:
            return True, None
    if git(root, "remote", "get-url", "origin", check=False).returncode != 0:
        return False, None
    try:
        p = subprocess.run(["git", "-C", root, "ls-remote", "--heads", "origin", branch],
                           capture_output=True, text=True, timeout=TOOL_TIMEOUT,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False, "timeout git ls-remote origin"
    if p.returncode != 0:
        return False, "unmapped git ls-remote exit=%d" % p.returncode
    return bool(p.stdout.strip()), None


def plan_hint(ctx, spec_rel):
    rails = [planned(a) for _, a in sorted(rails_of(ctx).items())]
    cmds = ["[cmd: %s]" % show(a) for a in rails + [AUDIT_ARGV]]
    return ("NEXT: plan spec-first-planning run spec_to_tasks.py %s --envelope . after the last "
            "requirement of the spec carries these acceptance criteria, one [cmd:] each: %s; "
            "a test [cmd:] is the rail, not a single test filter; add [changes-tests: <path>] "
            "for each net test the change must edit" % (spec_rel, " ".join(cmds)))


def plan_audit_problem(ctx):
    """None when the plan's audit command runs in a clean clone of HEAD with the tool that
    factory-conductor resolves for {skill_dir:security-posture-audit} (R16), else why not.
    An exit 2 means the command cannot run (a copy that predates --baseline, say), which
    would fail every task's verify after the grant; the result is kept per head."""
    root, head = ctx["root"], ctx["head"]
    tool = conductor_tool("security-posture-audit", "assets/audit_posture.py", root)
    obs = ctx["wf"].setdefault("observations", {})
    kept = obs.get("plan_audit") or {}
    if kept.get("head") == head and kept.get("tool") == tool:
        return kept.get("problem")
    clone = sibling_runs().clean_clone(root, head, "paudit-" + head[:12])
    try:
        p = run_tool([sys.executable, tool] + AUDIT_ARGV[2:], clone)
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    if p is None:
        problem = "timeout"
    elif p.returncode == 2:
        first = next((l for l in (p.stderr or "").splitlines() if l.strip()), "")
        problem = "exit=2 %s" % first.strip()[:160]
    else:
        problem = None
    obs["plan_audit"] = {"head": head, "tool": tool, "problem": problem}
    return problem


def check_plan(ctx):
    root, wf = ctx["root"], ctx["wf"]
    spec_rel = wf["spec"]
    path, env = find_plan(root, spec_rel)
    if path is None:
        return False, "no-plan", plan_hint(ctx, spec_rel)
    with open(path, "rb") as f:
        evidence = hashlib.sha256(f.read()).hexdigest()
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    report = cc.check_envelope(path, root=root)
    if report["violations"] or report["stale"]:
        first = (report["violations"] or report["stale"])[0]
        return False, evidence, "STOP: human plan check-envelope %s" % str(first).split("\n")[0]
    payload = env["predicate"]["payload"]
    errs = sibling_module("spec-first-planning", "spec_to_tasks.py",
                          "_wf_spec_to_tasks").payload_errors(payload)
    if errs:
        return False, evidence, "STOP: human plan check-envelope %s" % errs[0]
    parse = sibling_module("factory-conductor", "conductor.py", "_wf_conductor")._where_paths
    rails = {k: planned(v) for k, v in rails_of(ctx).items()}
    commands = []
    for t in payload["tasks"]:
        if not t.get("where") or not parse(t["where"]):
            return False, evidence, "STOP: human plan no-where %s" % t["id"]
        if "." in parse(t["where"]):
            return False, evidence, "STOP: human plan where-root %s" % t["id"]
        for step in t.get("verify", []):
            argv = step.get("command") or []
            if shell_command(argv):
                return False, evidence, "STOP: human plan shell-command %s" % t["id"]
            if argv and argv[0] in COMPOUND:
                return False, evidence, "STOP: human plan compound-command %s" % t["id"]
            commands.append(argv)
            for rail in rails.values():
                runner = next((r for r in RUNNERS if rail[:len(r)] == r), None)
                if runner and argv[:len(runner)] == runner and argv != rail:
                    return False, evidence, (
                        'NEXT: plan spec-first-planning rail-mismatch %s "%s": edit that '
                        "acceptance criterion's [cmd:] hint in the spec to the recorded rail "
                        "[cmd: %s], then re-run spec_to_tasks.py"
                        % (t["id"], step.get("text", "")[:80], show(rail)))
    if any(r not in commands for r in rails.values()) or AUDIT_ARGV not in commands:
        return False, evidence, plan_hint(ctx, spec_rel)
    problem = plan_audit_problem(ctx)
    if problem:
        return False, evidence, "STOP: human plan audit-command %s" % problem
    branch = run_branch_of(payload)     # conductor's own _slug: the branch init creates
    if branch in earlier_run_branches(root):
        return False, evidence, "NEXT: plan spec-first-planning retitle the spec"
    exists, problem = branch_exists(root, branch)
    if problem:
        return False, evidence, "STOP: human plan %s" % problem
    if exists:
        return False, evidence, "STOP: human plan run-branch-exists"
    ctx["plan"] = {"path": os.path.relpath(path, root), "id": env["predicate"].get("id"),
                   "run_branch": branch, "payload": payload}
    return True, evidence, None


# ---------------------------------------------------------------- verify-skill (R3)

COMMIT_SKILL = ("then commit the whole verify skill on the work branch, not only features/, with "
                "`git add -f` under .claude/ (the bench's isolate.py excludes /.claude/ in "
                ".git/info/exclude), and run workflow.py next")


def check_verify_skill(ctx):
    """forge.py lint passes on the plan's verify skill in a clean clone of HEAD (an
    untracked SKILL.md or script passes on disk and fails every evidence gate), and every
    feature the plan names has a feature file committed at HEAD."""
    root, head = ctx["root"], ctx["head"]
    payload = plan_of(ctx)["payload"]
    skill = (payload.get("verification") or {}).get("skill")
    if not isinstance(skill, str) or not skill.strip():
        return False, "no-verification", (
            "NEXT: verify-skill verification-skill-forge forge a verify skill, name it in the "
            "spec's ## Verification as `Verify skill: <path>`, re-run spec_to_tasks.py, "
            + COMMIT_SKILL)
    skill = skill.strip().strip("`").rstrip("/")
    parts = skill.replace("\\", "/").split("/")
    if os.path.isabs(skill) or ".." in parts or (len(skill) > 1 and skill[1] == ":"):
        # os.path.join would drop the clean clone and lint the working tree, or a folder
        # outside the repo
        return False, "verification-path", (
            "NEXT: verify-skill spec-first-planning name the verify skill in the spec's "
            "## Verification by a path inside the repo (no absolute path, no ..), then "
            "re-run spec_to_tasks.py")
    forge = sibling("verification-skill-forge", "forge.py")
    clone = sibling_runs().clean_clone(root, head, "vskill-" + head[:12])
    try:
        sdir = os.path.join(clone, skill)
        if not os.path.isfile(os.path.join(sdir, "SKILL.md")):
            return False, "missing:" + skill, (
                "NEXT: verify-skill verification-skill-forge forge mode: forge %s for this app, "
                % skill + COMMIT_SKILL)
        p = run_tool([sys.executable, forge, "lint", sdir], clone)
        if p is None:
            return False, "timeout", "STOP: human verify-skill timeout forge.py lint"
        out = p.stdout.strip().splitlines()
        evidence = hashlib.sha256(p.stdout.encode()).hexdigest()
        if not out or out[-1] != "LINT_RESULT: PASS":
            if out and out[-1].startswith("LINT_RESULT: FAIL") and p.returncode == 1:
                return False, evidence, (
                    "NEXT: verify-skill verification-skill-forge maintain mode: fix every FAIL "
                    "line of forge.py lint %s, " % skill + COMMIT_SKILL)
            return False, evidence, "STOP: human verify-skill unmapped forge.py lint exit=%d" % (
                p.returncode)
        features = sorted({f for t in payload["tasks"] for f in t.get("features") or []})
        for f in features:
            if not os.path.isfile(os.path.join(sdir, "features", f + ".md")):
                return False, evidence + ":" + f, (
                    "NEXT: verify-skill verification-skill-forge maintain mode: map feature %s "
                    "in %s/features/, " % (f, skill) + COMMIT_SKILL)
        return True, evidence, None
    finally:
        shutil.rmtree(clone, ignore_errors=True)


# ---------------------------------------------------------------- gate-plan (R3, R11)

def decision_checks(root, spec_rel):
    """[[decision id, argv]] of each Decisions bullet's [checked: <argv>] hint in the spec
    (R17 c32), in spec order; [] when it has none. An unreadable spec raises Missing, so the
    step stops rather than run no checks."""
    lint = sibling_module("spec-first-planning", "spec_lint.py", "_wf_spec_lint")
    try:
        with open(os.path.join(root, spec_rel), encoding="utf-8", errors="replace") as f:
            spec = lint.parse_spec(f.read())
    except (OSError, ValueError) as e:
        raise Missing("the spec %s for its [checked:] hints (%s)" % (spec_rel, e)) from e
    return [[d["id"], d["checked"]] for d in spec.get("decisions") or [] if d.get("checked")]


def check_gate_plan(ctx):
    """forge.py gate-plan --time on the plan, detached and keyed by commit and plan; the
    output is kept as evidence for the commit."""
    root, head, wf = ctx["root"], ctx["head"], ctx["wf"]
    plan = plan_of(ctx)
    payload = plan["payload"]
    with open(os.path.join(root, plan["path"]), "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    forge = sibling("verification-skill-forge", "forge.py")
    checked = decision_checks(root, wf["spec"])
    out = {}
    if payload.get("intake_items") or payload.get("ideas"):
        # Its commands came partly from untrusted text: gate-plan refuses --time on it, and
        # nothing runs until a named human approved these exact commands (R3), the
        # decisions' checked commands with them (R17 c32).
        recs = [r for r in wf["human_records"] if r["kind"] == "approve-commands"
                and r.get("plan_sha256") == digest and (r.get("checked") or []) == checked]
        if not recs:
            shown = "; ".join("CHECK_COMMAND: %s %s" % tuple(c)
                              for c in plan_commands(payload) + checked)
            return False, "approve:" + digest, (
                "NEXT: gate-plan spec-first-planning show the human every line (%s), then the "
                "human runs %s --by <name>"
                % (shown, wf_cmd(ctx, "approve-commands")))
        cmds = recs[-1]["commands"]
        line = detached_line(ctx, "gate-plan",
                             ["gate-plan-intake", head, digest, cmds, checked],
                             ["job", "gate-plan-intake", root, forge, plan["path"],
                              json.dumps(cmds), json.dumps(checked)],
                             ["forge.py", "gate-plan", "--time", "--cmd"], out)
    else:
        line = detached_line(ctx, "gate-plan", ["gate-plan", head, digest, checked],
                             ["job", "gate-plan", root, forge, plan["path"],
                              json.dumps(checked)],
                             ["forge.py", "gate-plan", "--time"], out)
    if "stdout" in out:
        folder = os.path.join(root, ".skill-contract", "workflow", wf["slug"], "evidence")
        os.makedirs(folder, exist_ok=True)
        ev = os.path.join(folder, "gate-plan-%s.txt" % head)
        data = out["stdout"].encode("utf-8")
        with open(ev, "wb") as f:
            f.write(data)
        with open(ev + ".sha256", "w") as f:
            f.write("%s  %s\n" % (hashlib.sha256(data).hexdigest(), os.path.basename(ev)))
    if line:
        return False, "gate:" + digest, line
    bad = out.get("checked_fail")
    if out.get("verdict") == "fail" and isinstance(bad, list) and len(bad) == 3:
        if str(bad[2]).startswith("exited "):
            return False, "gate:" + digest, (
                "NEXT: gate-plan spec-first-planning decision %s [checked: %s] %s, so its "
                "claim about the code does not hold: correct the decision and its command "
                "(a claim about code the plan will build cannot hold yet: write those names "
                "without backticks and drop the hint), lint again, re-derive the plan, then "
                "run workflow.py next" % tuple(bad))
        return False, "gate:" + digest, (
            "NEXT: gate-plan spec-first-planning decision %s [checked: %s] %s: gate-plan "
            "refused it, did not time it (a {skill_dir} placeholder) or stopped it at the "
            "cap; write a command it can run to an exit, lint again, re-derive the plan, "
            "then run workflow.py next" % tuple(bad))
    if out.get("verdict") == "fail":
        return False, "gate:" + digest, (
            "NEXT: gate-plan verification-skill-forge fix every FAIL line of `forge.py gate-plan "
            "%s --root . --time` in the spec or the verify skill's feature map, re-derive the "
            "plan, then run workflow.py next" % plan["path"])
    return True, "gate:" + digest, None


def conductor_tool(skill, rel, root):
    """The path of a tool that a plan command names as {skill_dir:<skill>}, found the way
    factory-conductor's verify finds it (contract_check.skill_index from the repo, no
    sibling root): the baseline checked here must be the audit conductor re-runs, and a
    sibling copy can differ from the installed one. Missing when no root holds it."""
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    d = cc.skill_index(cwd=root).get(skill)
    path = os.path.join(d, rel) if d else None
    if not path or not os.path.isfile(path):
        raise Missing("%s/%s (as conductor resolves {skill_dir:%s})" % (skill, rel, skill))
    return path


# ---------------------------------------------------------------- grant (R3, R8, R2)

GRANT_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/autonomy-grant/v1"


def run_branch_of(payload):
    slug = sibling_module("factory-conductor", "conductor.py", "_wf_conductor")._slug(
        payload.get("title"))
    return "factory/%s" % slug


def workflow_answer_problem(answers, work_branch, run_branch):
    """None, or why these grant answers would fail the grant step or block a later step."""
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    gp = answers.get("gate_policy") if isinstance(answers.get("gate_policy"), dict) else {}
    for cls in ("push_branch", "open_pr"):
        if gp.get(cls) != "grant":
            return ("gate_policy must give %s the value grant: the push step and finish "
                    "need it, and check-grant treats a missing class as ask" % cls)
    if gp.get("local_reversible") not in ("grant", "auto"):
        return "gate_policy must give local_reversible grant or auto: conductor init needs it"
    pattern = (answers.get("scope") or {}).get("branch_pattern", answers.get("branch_pattern"))
    for branch in (work_branch, run_branch):
        if not branch or not cc.branch_matches(pattern, branch):
            return ("branch_pattern must match the work branch and the run branch; it does "
                    "not match %s" % branch)
    budget = answers.get("budget") if isinstance(answers.get("budget"), dict) else {}
    wc = budget.get("wall_clock_min")
    if not (isinstance(wc, int) and not isinstance(wc, bool) and wc > 0):
        return "budget.wall_clock_min must be a positive whole number of minutes"
    return None


def find_workflow_grant(root, slug):
    """(path, envelope) of the newest grant whose payload carries this feature's workflow
    block, whatever its later revisions say (R2); (None, None) when there is none. A grant
    that a restart-run record ended (R27) is skipped."""
    folder = os.path.join(root, ".skill-contract", "envelopes")
    ended = set()
    try:
        for rec in load(root, slug).get("human_records") or []:
            if rec.get("kind") == "restart-run":
                ended.update(rec.get("grants") or [])
    except (OSError, ValueError, KeyError, TypeError, Refused):
        pass
    best = None
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not name.startswith("autonomy-grant") or name[:-len(".json")] in ended:
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                env = json.load(f)
            p = env["predicate"]["payload"]
            if env.get("predicateType") != GRANT_KIND or "derived_from" in p:
                continue
            block = p.get("workflow") or {}
            if block.get("slug") != slug:
                continue
            names = [x.get("name") for x in env.get("subject", []) if isinstance(x, dict)]
            if (block.get("plan") or {}).get("path") not in names:
                continue                  # R3: a grant whose subject is this plan
            key = (env["predicate"].get("generatedAtTime", ""), name)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if best is None or key > best[0]:
            best = (key, os.path.join(folder, name), env)
    return (best[1], best[2]) if best else (None, None)


def check_grant(ctx):
    """Reached only while no workflow grant exists: the human's yes is next."""
    wf = ctx["wf"]
    plan = plan_of(ctx)
    refused = wf["observations"].get("grant_refused")
    if refused and refused.get("stop") and refused.get("head") == ctx["head"]:
        return False, "refused", "STOP: human grant %s" % refused["reason"]
    spec = wf["spec"]
    return False, "grant:" + plan["path"], (
        "NEXT: grant spec-first-planning run write_grant.py --root . --check-answers --spec %s "
        "--plan %s --answers <answers.json> and fix every REFUSED line; show the human the "
        "grant summary; after their explicit yes run write_grant.py --root . --spec %s --plan "
        "%s --answers <answers.json> --accepted-by <their name>" % (spec, plan["path"], spec,
                                                                 plan["path"]))


def granted_ctx(ctx, path, env):
    """Fill the results of the pre-grant steps from the grant's workflow block (R2), or
    return the STOP line when the grant cannot stand for them."""
    root = ctx["root"]
    p = env["predicate"]["payload"]
    block = p["workflow"]
    try:
        with open(os.path.join(root, block["plan"]["path"]), encoding="utf-8") as f:
            plan_env = json.load(f)
        ctx["plan"] = dict(block["plan"], payload=plan_env["predicate"]["payload"])
        ctx["rails"] = dict(block["rails"])
        ctx["grant"] = {"path": path, "block": block}
    except (OSError, ValueError, KeyError, TypeError):
        return "STOP: human grant unmapped the grant's plan cannot be read"
    problem = workflow_answer_problem(dict(p, branch_pattern=p.get("scope", {}).get(
        "branch_pattern")), block.get("work_branch"), block["plan"].get("run_branch"))
    if problem:
        return "STOP: human grant %s" % problem
    held = [json.dumps(r, sort_keys=True) for r in block.get("human_records") or []]
    for rec in ctx["wf"].get("human_records") or []:
        if rec.get("kind") in PRE_GRANT_KINDS and json.dumps(rec, sort_keys=True) not in held:
            return "STOP: workflow-tampered a %s record by %s is not in the grant" % (
                rec.get("kind"), rec.get("by"))
    # R3's grant check is structural; whether the grant still covers (revoked, expired,
    # stale, ci-config) is the push step's check-grant, per action class, so a lapse
    # after the PR is open never stops retarget or merge, which need no grant
    return None


def grant_gate(root, spec_rel, plan_rel, answers, ontology=None, write=True):
    """write_grant.py's workflow checks (R8): (None, block) when every pre-grant step passes
    and the answers would not block a later step, else (refusal, record). Runs every check
    fresh and read-only. record is True when next should show the refusal."""
    slug = slug_of(spec_rel)
    if os.path.exists(wf_path(root, slug)):
        wf = load(root, slug)
    else:   # --check-answers (write=False) keeps the new workflow in memory
        wf = new_workflow(root, spec_rel, "unattended", "feature-unattended", write=write)[0]
    if wf["spec"] != spec_rel:
        return "workflow %s is for %s, not %s" % (slug, wf["spec"], spec_rel), True
    bad = tamper_line(wf)
    if bad:
        return "workflow %s" % bad, True
    ctx = make_ctx(root, wf, readonly=True)
    ctx["fresh"] = True
    ctx["ontology"] = ontology
    try:
        with open(os.path.join(root, plan_rel), encoding="utf-8") as f:
            given = json.load(f)["predicate"]["payload"]
    except (OSError, ValueError, KeyError, TypeError):
        return "cannot read --plan %s" % plan_rel, True
    problem = workflow_answer_problem(answers, ctx["branch"], run_branch_of(given))
    if problem:
        return problem, False
    sid, evidence, line = evaluate(ctx, upto="grant")
    if sid:
        return "workflow step %s is not done: %s" % (sid, line), False
    plan = plan_of(ctx)
    if os.path.realpath(os.path.join(root, plan["path"])) != os.path.realpath(
            os.path.join(root, plan_rel)):
        return ("--plan %s is not this feature's plan %s (the newest plan of the current "
                "spec text)" % (plan_rel, plan["path"])), True
    block = {"slug": slug, "template": wf["template"], "grant_commit": ctx["head"],
             "work_branch": ctx["branch"],
             "plan": {"id": plan["id"], "path": plan["path"], "run_branch": plan["run_branch"]},
             "rails": rails_of(ctx), "human_records": wf["human_records"]}
    return None, block


def record_grant(root, slug, refusal=None, block=None, stop=False):
    """write_grant.py's writes to the workflow file: its last REFUSED line (R8: an
    observation; `stop` marks a refusal that is neither a workflow step nor an answer
    check, which next prints as STOP: human grant <reason>), or the identity the grant
    fixes."""
    if not os.path.isfile(wf_path(root, slug)):
        return                     # refused before any workflow existed: nothing to show
    wf = load(root, slug)
    if refusal:
        wf["observations"]["grant_refused"] = {"reason": refusal, "head": head_commit(root),
                                               "stop": bool(stop)}
    else:
        wf["observations"].pop("grant_refused", None)
        wf["identity"]["work_branch"] = block["work_branch"]
        wf["identity"]["plan_envelope"] = block["plan"]["id"]
    save(root, wf)


# ---------------------------------------------------------------- changes-tests (R3)

def changes_tests_of(text):
    """The sorted paths of every [changes-tests: ...] hint in a spec's text: backticks
    dropped, ./ and backslashes normalised. A hint that starts inside an inline code span
    is prose, not a hint."""
    lint = sibling_module("spec-first-planning", "spec_lint.py", "_wf_spec_lint")
    spans = [m.span() for m in re.finditer(r"`[^`\n]*`", text)]
    out = set()
    for m in lint.CHANGES_TESTS_RE.finditer(text):
        start = m.start() + len(m.group(0)) - len(m.group(0).lstrip())
        if any(a < start < b for a, b in spans):
            continue
        for item in m.group(1).split(","):
            path = item.strip().strip("`").strip().replace("\\", "/")
            if path:
                out.add(os.path.normpath(path).replace(os.sep, "/"))
    return sorted(out)


def changes_tests_at(root, commit, spec_rel):
    """The spec's hints as recorded at `commit` (the grant commit)."""
    p = git(root, "show", "%s:%s" % (commit, spec_rel), check=False)
    return changes_tests_of(p.stdout) if p.returncode == 0 else []


# ---------------------------------------------------------------- protected (R3)

OLD_TEST_RE = sibling_runs().TEST   # one test pattern for the old-tests run and this rule


def norm_where(entries):
    """[where:] entries through conductor's one parser (_where_paths: backticks, :symbol,
    globs cut to their folder), then ./ and backslashes normalised."""
    parse = sibling_module("factory-conductor", "conductor.py", "_wf_conductor")._where_paths
    out = []
    for w in entries:
        for path in parse(str(w).replace("\\", "/")):
            path = os.path.normpath(path).replace(os.sep, "/")
            if path != ".":
                out.append(path)
    return out


def where_names(path, where, skill_dir=None):
    """A [where:] entry names a file or a folder by whole path segments (`cli` names
    `cli/args.py`, never `client.py`); the plan's verification.skill folder is exempt."""
    ws = norm_where(where) + ([skill_dir.rstrip("/")] if skill_dir else [])
    return any(path == w or path.startswith(w + "/") for w in ws)


def appended(root, a, b, path):
    """True when the file at b is the file at a plus added text: the old bytes as a prefix
    when they end in a newline, else the old bytes plus LF or CRLF (a bare prefix would let
    `== 1` become `== 1.5`)."""
    try:                                 # a timeout is not "appended": the human looks
        old = subprocess.run(["git", "-C", root, "show", "%s:%s" % (a, path)],
                             capture_output=True, timeout=GIT_TIMEOUT,
                             stdin=subprocess.DEVNULL).stdout
        p = subprocess.run(["git", "-C", root, "show", "%s:%s" % (b, path)],
                           capture_output=True, timeout=GIT_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False
    if p.returncode != 0:
        return False
    new = p.stdout
    if old == b"" or old.endswith(b"\n"):
        return new.startswith(old)
    return new.startswith(old + b"\n") or new.startswith(old + b"\r\n")


def protected_changed(root, grant, head, old_files, allowed, where, skill_dir=None):
    """The sorted paths finish's protected rule stops on (R3), judged by
    `git diff --numstat -M <grant> <head>`: (1) an old test file or the posture baseline
    that loses or changes a line, or is deleted or renamed, unless [changes-tests:] names
    it; (2) any other file tracked at grant that does so, unless a task's [where:], the
    verify skill folder or [changes-tests:] names it. Pure additions pass; new files pass."""
    tracked = {p for p in git(root, "ls-tree", "-r", "--name-only", grant).stdout.split("\n")
               if p}
    strict = (set(old_files) | {BASELINE}) & tracked
    loose = tracked - strict
    out = []
    for line in git(root, "diff", "--numstat", "-M", grant, head).stdout.splitlines():
        add, dele, path = line.split("\t", 2)
        renamed = " => " in path
        src = (re.sub(r"\{(.*?) => .*?\}", r"\1", path).split(" => ")[0]
               if renamed else path)
        changed = dele != "0" or renamed
        if changed and not renamed and src in tracked and appended(root, grant, head, src):
            changed = False      # an append to a file with no final newline
        if not changed or src in allowed:
            continue
        if src in strict or (src in loose and not where_names(src, where, skill_dir)):
            out.append(src)
    at_head = set(git(root, "ls-tree", "-r", "--name-only", head).stdout.split("\n"))
    for p in tracked - at_head:
        if p not in allowed and p not in out and (p in strict or not where_names(
                p, where, skill_dir)):
            out.append(p)
    return sorted(set(out))


# ---------------------------------------------------------------- push (R3)

def grant_of(ctx):
    g = ctx.get("grant")
    if not g:
        raise Unready("grant")
    return g


def check_push(ctx):
    """The work branch's head is the grant commit, check-grant covers the plan for
    local_reversible, push_branch and open_pr, and origin's work branch is that head."""
    root = ctx["root"]
    block = grant_of(ctx)["block"]
    work, granted = block["work_branch"], block["grant_commit"]
    run = feature_run(ctx)
    if run is not None and ((run[1].get("finished") or {}).get("pr") or (
            ctx["wf"]["observations"].get("run_pr") or {}).get("run") == run[0]):
        # the run's PR exists on the pushed base: later moves of the work branch (a
        # deletion after the merge) are the merge step's to judge
        return True, "pr:" + run[0], None
    p = git(root, "rev-parse", "--verify", "-q", "refs/heads/%s^{commit}" % work, check=False)
    head = p.stdout.strip()
    if p.returncode != 0 or not head:
        return False, "no-work-branch", "STOP: human push no-work-branch %s" % work
    if head != granted:
        # a commit after the grant would become the run's base unseen by any reviewer
        return False, head, "STOP: human post-grant-commit %s %s" % (work, head[:12])
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    # once conductor init ran, a grant that lapses later is the conductor's to meet (its
    # gate asks), and must not stop retarget or merge, which need no grant
    started = run is not None and run[1].get("base_branch") == work
    for action in () if started else ("local_reversible", "push_branch", "open_pr"):
        rep = cc.check_grant(root, action, subject=block["plan"]["path"])
        if rep.get("status") != "COVERED":
            return False, "grant", "STOP: human push %s %s (%s)" % (
                str(rep.get("status")).lower(), rep.get("reason"), action)
    p = git(root, "ls-remote", "origin", "refs/heads/%s" % work, check=False)
    if p.returncode != 0:
        line = (p.stderr.strip().splitlines() or ["exit %d" % p.returncode])[-1]
        return False, "ls-remote", "STOP: human push ls-remote %s" % line
    remote = (p.stdout.split() or [""])[0]
    evidence = "%s:%s" % (head, remote)
    lost = rewritten_remote(ctx, work, remote)
    if remote == head and lost:
        return False, evidence, (
            "STOP: human push force-pushed origin %s no longer holds %s (a grant never covers "
            "--force; a human checks origin's history, then runs %s --by <name>)"
            % (work, lost[0][:12], wf_cmd(ctx, "clear-progress")))
    if remote == head:
        return True, evidence, None
    if remote and git(root, "merge-base", "--is-ancestor", remote, head,
                      check=False).returncode != 0:
        # origin has a commit the work branch lacks: a plain push is refused, and a grant
        # never covers --force
        return False, evidence, "STOP: human push remote-differs %s %s" % (work, remote[:12])
    return False, evidence, (
        "NEXT: push spec-first-planning git push origin %s (under push_branch: this branch "
        "only, to the same name, never --force), then run workflow.py next" % work)


def grant_epoch(ctx):
    """The grant's generatedAtTime as epoch seconds; 0 when it cannot be read (no bound)."""
    try:
        with open(ctx["grant"]["path"], encoding="utf-8") as f:
            m = re.search(r'"generatedAtTime":\s*"([0-9T:-]+)Z"', f.read())
        return int(datetime.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=datetime.timezone.utc).timestamp())
    except (OSError, KeyError, TypeError, AttributeError, ValueError):
        return 0


def origin_log(root, work):
    """[(sha, epoch)] of every value the clone's tracking ref for work logged."""
    r = git(root, "reflog", "show", "--date=unix", "--format=%H %gd",
            "refs/remotes/origin/%s" % work, "--", check=False)
    out = []
    for ln in r.stdout.splitlines() if r.returncode == 0 else []:
        m = re.match(r"^([0-9a-f]{40}) .*@\{([0-9]+)\}$", ln.strip())
        if m:
            out.append((m.group(1), int(m.group(2))))
    return out


def rewritten_remote(ctx, work, remote):
    """Commits origin's work branch held after the grant that its head no longer reaches
    (R17 c16: a force-push leaves origin equal to HEAD, so the equality alone cannot see
    it). The candidates are the origin values this check saw and the values the clone's
    tracking ref logged, each from the grant's time on (an amend before the grant, or an
    older branch of the same name, is not this run's force); a commit this clone never saw
    cannot be checked. A human's clear-progress accepts every candidate known when it runs."""
    root, obs = ctx["root"], ctx["wf"]["observations"]
    since = grant_epoch(ctx)
    seen = [e for e in obs.get("push_seen") or [] if isinstance(e, list) and len(e) == 2]
    if remote and remote not in [e[0] for e in seen]:
        seen.append([remote, int(time.time())])
        obs["push_seen"] = seen[-20:]
        remember(ctx, ctx["wf"])
    candidates = [c for c, t in seen + origin_log(root, work) if c and t >= since]
    cleared = set(obs.get("push_cleared") or [])
    if not remote:
        return []
    return [c for c in dict.fromkeys(candidates) if c != remote and c not in cleared
            and git(root, "merge-base", "--is-ancestor", c, remote, check=False).returncode != 0]


# ---------------------------------------------------------------- conductor (R3, R27)

def conductor_mod():
    return sibling_module("factory-conductor", "conductor.py", "_wf_conductor")


def run_states(root):
    """[(run_id, state dict, run dir)] of every run under root whose state.json reads,
    oldest first (run ids start with their UTC creation time)."""
    base = os.path.join(root, ".skill-contract", "runs")
    out = []
    for name in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        path = os.path.join(base, name, "state.json")
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            out.append((name, data, os.path.dirname(path)))
    return out


def same_path(root, a, b):
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    j = lambda p: os.path.realpath(p if os.path.isabs(p) else os.path.join(root, p))
    return j(a) == j(b)


def feature_run(ctx):
    """(run_id, state, dir) of this feature's conductor run: the id recorded at init, else
    the newest run of this plan (then recorded), else None. Never the
    newest run under the root, which can be another feature's (R27)."""
    if "run" in ctx:
        return ctx["run"]
    root, wf = ctx["root"], ctx["wf"]
    block = grant_of(ctx)["block"]
    runs = run_states(root)
    rid = wf["identity"].get("run_id")
    found = None
    if rid:
        found = next((r for r in runs if r[0] == rid), None)
        if found is None:
            raise Unready("run %s is recorded but its state.json does not read" % rid)
    else:
        # match on the plan only: a run of this plan on another base must reach the
        # wrong-base stop, not a second init that the existing run branch would refuse
        mine = [r for r in runs if same_path(root, r[1].get("plan_envelope"),
                                             block["plan"]["path"])]
        if mine:
            found = mine[-1]
            wf["identity"]["run_id"] = found[0]       # an observation (R2)
            wf["identity"]["run_branch"] = found[1].get("run_branch")
            remember(ctx, wf)
    ctx["run"] = found
    return found


def run_evidence(run):
    """Changes whenever the conductor records a step, so a long run is never no-progress."""
    rid, _data, d = run
    h = hashlib.sha256()
    for name in ("state.json", "autonomy-log.jsonl"):
        try:
            with open(os.path.join(d, name), "rb") as f:
                h.update(f.read())
        except OSError:
            pass
    return "%s:%s" % (rid, h.hexdigest()[:16])


def last_gate_event(run, actions=None):
    """The newest `gate` event of the run's autonomy log (optionally for these actions)."""
    found = None
    try:
        with open(os.path.join(run[2], "autonomy-log.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get("event") == "gate" and (
                        actions is None or ev.get("action") in actions):
                    found = ev
    except OSError:
        pass
    return found


def grant_after(ctx, when):
    """True when a grant generated after `when` covers the plan now (a renewed grant)."""
    root = ctx["root"]
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    rep = cc.check_grant(root, "local_reversible", subject=plan_of(ctx)["path"])
    if rep.get("status") != "COVERED" or not rep.get("path"):
        return False
    try:
        with open(rep["path"], encoding="utf-8") as f:
            made = json.load(f)["predicate"]["generatedAtTime"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return isinstance(when, str) and made > when


def check_conductor(ctx):
    root = ctx["root"]
    block = grant_of(ctx)["block"]
    plan = plan_of(ctx)
    run = feature_run(ctx)
    for rid, data, _d in run_states(root):
        if (run is None or rid != run[0]) and not data.get("finished") and not same_path(
                root, data.get("plan_envelope"), plan["path"]):
            # conductor's status, next and finish act on the newest run under the root
            other = str(data.get("run_branch") or rid)
            return False, "other:" + rid, "STOP: human other-run %s" % (
                other[len("factory/"):] if other.startswith("factory/") else other)
    if run is None:
        return False, "no-run", (
            "NEXT: conductor factory-conductor init --plan %s --root . from the work branch "
            "%s (HEAD at the grant commit), then run workflow.py next" % (
                plan["path"], block["work_branch"]))
    rid, data, _d = run
    if data.get("verification") is None:
        return False, "gate-off", "STOP: evidence-gate-off"
    if data.get("base_branch") != block["work_branch"]:
        return False, "base", "STOP: human wrong-base %s" % data.get("base_branch")
    if data.get("finished"):
        return True, "finished:" + rid, None
    stopped = data.get("stopped")
    evidence = run_evidence(run)
    if not stopped:
        return False, evidence, (
            "NEXT: conductor factory-conductor next: drive the run %s (conductor next, "
            "start, verify, review, evidence and merge per its SKILL.md loop until a STOP: "
            "line, then run workflow.py next); in a new session after a crash or re-entry, "
            "run conductor resume first, as its SKILL.md says, and follow its \"When "
            "nothing moves\" rule for tasks no subagent is working on" % rid)
    reason = stopped.get("reason") if isinstance(stopped, dict) else None
    if reason not in conductor_mod().STOP_REASONS:
        return False, "unknown", "STOP: unknown-stop %s" % reason
    if reason == "grant_ask":
        gate = last_gate_event(run) or {}
        if "reason=ci-config" in json.dumps(gate):
            return False, "ci-config", (
                "STOP: human ci-config (a task added a CI file; remedy: restart-run with a "
                "plan that leaves CI files to a separate human-merged PR)")
        if grant_after(ctx, stopped.get("at")):
            return False, evidence, "NEXT: conductor factory-conductor resume, then run workflow.py next"
        return False, "grant_ask", "STOP: human grant"
    if reason == "budget_unmetered":
        return False, evidence, (
            "NEXT: conductor factory-conductor usage: record each dispatch conductor status "
            "lists as STATUS: unmetered, then conductor resume, then run workflow.py next")
    line = no_commits_line(ctx, run)
    if line:
        return False, "no-commits", line
    return True, "stopped:%s:%s" % (rid, reason), None     # R27: routes to finish


def no_commits_tasks(data):
    """Tasks parked no-commits whose verify and review passed (R3): a check-only task."""
    out = []
    for tid in data.get("order") or []:
        t = (data.get("tasks") or {}).get(tid) or {}
        runs = t.get("verify_runs") or []
        if (t.get("status") == "parked" and t.get("park_reason") == "no-commits" and runs
                and all(r.get("ok") for r in runs)
                and (t.get("review") or {}).get("verdict") == "pass"):
            out.append(tid)
    return out


def pinned_steps(data, tid):
    """The task's verify steps from the run's pinned plan file, which must still hash to
    the run's plan_sha256 (the conductor's own rule), else Unready."""
    path = data.get("plan_envelope") or ""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise Unready("conductor no-commits cannot read the pinned plan: %s" % e)
    if hashlib.sha256(raw).hexdigest() != data.get("plan_sha256"):
        raise Unready("conductor no-commits the pinned plan changed since init")
    for t in json.loads(raw)["predicate"]["payload"]["tasks"]:
        if t.get("id") == tid:
            return t.get("verify") or []
    raise Unready("conductor no-commits the pinned plan has no task %s" % tid)


def no_commits_line(ctx, run):
    """None when every no-commits task's re-run passed at the run branch head, else the
    WAIT or STOP line. Each result is an observation keyed by run, task and head, written
    before the run starts, so an earlier run's or an earlier head's result is never used."""
    rid, data, _d = run
    tids = no_commits_tasks(data)
    if not tids:
        return None
    head = git(ctx["root"], "rev-parse", "--verify", "-q",
               "refs/heads/%s^{commit}" % data.get("run_branch")).stdout.strip()
    if not head:
        return "STOP: human conductor no-commits the run branch %s is missing" % data.get(
            "run_branch")
    obs = ctx["wf"]["observations"].setdefault("no_commits", {})
    for tid in tids:
        key = "%s/%s" % (rid, tid)
        entry = obs.get(key) or {}
        if entry.get("head") == head and entry.get("result") == "ok":
            continue
        if entry.get("head") == head and entry.get("result"):
            return ("STOP: human integration-incomplete %s no-commits %s (remedy: a new plan "
                    "through %s --by <name>)" % (tid, entry["result"], wf_cmd(ctx, "restart-run")))
        # the re-run executes the plan's commands: only under a live grant, like the
        # conductor's own verify (revoke-grant is the human's kill switch)
        cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
        rep = cc.check_grant(ctx["root"], "local_reversible", subject=plan_of(ctx)["path"])
        if rep.get("status") != "COVERED":
            gid = os.path.basename(grant_of(ctx)["path"])[:-len(".json")]
            return "STOP: human grant-lapsed (renew with write_grant.py --renew %s)" % gid
        if entry.get("head") != head:
            obs[key] = {"head": head, "result": None}
            remember(ctx, ctx["wf"])
        steps = pinned_steps(data, tid)
        out = {}
        line = detached_line(ctx, "conductor", ["no-commits", rid, tid, head],
                             ["job", "no-commits", ctx["root"], head, json.dumps(steps),
                              sibling("factory-conductor", "conductor.py")],
                             ["no-commits", tid, head[:12]], out)
        if line and not out.get("result"):
            return line                                   # WAIT, lost or timeout
        obs[key] = {"head": head, "result": out["result"],
                    "commands": [r["command"] for r in out.get("runs") or [] if r.get("ok")]}
        remember(ctx, ctx["wf"])
        if out["result"] != "ok":
            return ("STOP: human integration-incomplete %s no-commits %s (remedy: a new plan "
                    "through %s --by <name>)" % (tid, out["result"], wf_cmd(ctx, "restart-run")))
    return None


def run_of(ctx):
    run = feature_run(ctx)
    if run is None:
        raise Unready("conductor")
    return run


def run_events(run):
    """The run's autonomy-log events, oldest first (a torn or non-object line skipped)."""
    out = []
    try:
        with open(os.path.join(run[2], "autonomy-log.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict):
                    out.append(ev)
    except OSError:
        pass
    return out


def grant_covers(ctx, action):
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    return cc.check_grant(ctx["root"], action, subject=plan_of(ctx)["path"]).get(
        "status") == "COVERED"


RETRY = "fix the cause, then run factory-conductor finish --retry-remote"


def remote_line(ctx, run, step, action):
    """R3 finish line 9 for one remote step (`push` or `pr`): only events since its last
    success count, and an allowed gate clears an earlier ask or branch event."""
    events = run_events(run)
    since = 0
    for n, ev in enumerate(events):
        if ev.get("event") == step and ev.get("returncode") == 0:
            since = n + 1
    failures, refused, gate = 0, False, None
    for ev in events[since:]:
        kind = ev.get("event")
        if kind == step and ev.get("returncode") != 0:   # None (timeout, OSError) fails
            failures += 1
        elif kind == "push_refused" and step == "push":
            refused = True
        elif kind == "gate" and ev.get("action") == action:
            gate = None if ev.get("ok") else ev
    if refused:
        return "STOP: human push-refused (a human checks the run branch's new commits; %s)" % RETRY
    if gate is not None and "reason=branch" in str(gate.get("result")):
        return ("STOP: human wrong-checkout (check out the run branch %s, then run "
                "factory-conductor finish --retry-remote)" % run[1].get("run_branch"))
    if gate is not None and not grant_covers(ctx, action):
        return "STOP: human grant (%s; renew with write_grant.py --renew)" % action
    if failures >= 2:
        return "STOP: human %s (%s)" % (step, RETRY)
    return None


def check_finish(ctx):
    run = run_of(ctx)
    rid, data, _d = run
    fin = data.get("finished")
    if not fin:
        return False, run_evidence(run), (
            "NEXT: finish factory-conductor finish --root . (it integrates, pushes the run "
            "branch and opens the PR under the grant), then run workflow.py next")
    evidence = run_evidence(run)
    retry = ("NEXT: finish factory-conductor finish --retry-remote --root ., then run "
             "workflow.py next")
    integ = fin.get("integration") or {}
    if integ.get("skipped"):
        # the gate asked and nothing ran (R27): a live grant makes it the retry
        if grant_covers(ctx, "local_reversible"):
            return False, evidence, retry
        return False, "grant-lapsed", (
            "STOP: human grant-lapsed (renew with write_grant.py --renew <grant id>)")
    if integ.get("passed") is not True:
        return False, "red", "STOP: human integration_red"
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    try:
        same = cc.sha256_file(fin.get("envelope") or "") == fin.get("sha256")
    except OSError:
        same = False
    if not same:
        return False, "envelope", ("STOP: human finish check-envelope the run-result "
                                   "changed since finish recorded its sha256")
    report = cc.check_envelope(fin.get("envelope") or "", root=ctx["root"])
    if report["violations"] or report["stale"]:
        first = (report["violations"] or report["stale"])[0]
        return False, "envelope", "STOP: human finish check-envelope %s" % (
            str(first).split("\n")[0])
    rechecked = []
    nc = ctx["wf"]["observations"].get("no_commits") or {}
    for tid in data.get("order") or []:
        task = data["tasks"].get(tid) or {}
        entry = nc.get("%s/%s" % (run[0], tid)) or {}
        if (task.get("status") != "proven" and tid in no_commits_tasks(data)
                and entry.get("result") == "ok" and entry.get("head") == integ.get("head")):
            rechecked += entry.get("commands") or []      # R3: its re-run at this head passed
            continue
        if task.get("status") != "proven":
            reason = task.get("park_reason") or task.get("status")
            hint = (" (verify-maintain verification-skill-forge)"
                    if reason == "feature-unmapped" else "")
            return False, "incomplete", "STOP: human integration-incomplete %s %s%s" % (
                tid, reason, hint)
    ran = [x.get("command") for x in integ.get("runs") or [] if x.get("ok")] + rechecked
    for name, argv in [("rail-" + k, planned(v)) for k, v in sorted(rails_of(ctx).items())] + [
            ("audit", AUDIT_ARGV)]:
        if argv not in ran:
            # finish re-runs only proven tasks' commands: one that only a parked task
            # carried never ran at integration
            return False, "incomplete", "STOP: human integration-incomplete %s %s" % (
                name, show(argv))
    if not fin.get("pushed"):
        return False, evidence, remote_line(ctx, run, "push", "push_branch") or retry
    number, problem = run_pr(ctx, run)
    if problem:
        return False, "pr-view", "STOP: human pr-view %s" % problem
    if number is None:
        return False, evidence, remote_line(ctx, run, "pr", "open_pr") or retry
    root = ctx["root"]
    block = grant_of(ctx)["block"]
    grant, head = block["grant_commit"], integ.get("head")
    payload = plan_of(ctx).get("payload") or {}
    where = sorted({w for t in payload.get("tasks") or [] for w in norm_where([t.get("where")])
                    if t.get("where")})
    allowed = finish_changes_tests(ctx)
    rails = [rail for _k, rail in sorted(rails_of(ctx).items())]
    job = [grant, head, json.dumps(rails), json.dumps(allowed), json.dumps(where)]
    out = {}
    if finish_waivers(ctx["wf"])[0] or not rails:
        # R19: a verify-loop waiver waives the test-id checks; old test files are still
        # protected, read from the tree at grant_commit
        listing = git(root, "ls-tree", "-r", "--name-only", grant).stdout.split("\n")
        out = {"result": "ok", "old_files": sorted(p for p in listing if p and OLD_TEST_RE.search(p))}
        line = None
    else:
        line = detached_line(ctx, "finish", ["old-tests"] + job, ["job", "old-tests", root] + job,
                             ["old-tests", head[:12]], out)
    if line:
        if line.startswith("STOP: human finish tests-lost "):
            line += (" (remedy: a product fix through %s --by <name>, or, when the "
                     "behaviour change is intended, %s --by <name> <path>)"
                     % (wf_cmd(ctx, "restart-run"), wf_cmd(ctx, "changes-tests")))
        return False, "old-tests", line
    skill = (payload.get("verification") or {}).get("skill")
    changed = protected_changed(root, grant, head, out.get("old_files") or [], allowed,
                                [t.get("where") for t in payload.get("tasks") or []
                                 if t.get("where")],
                                os.path.dirname(skill) if skill and skill.endswith(".md")
                                else skill)
    if changed:
        return False, "protected", (
            "STOP: human protected-changed %s (remedy: %s --by <name> with a "
            "corrected [where:], or, for a test whose behaviour change is intended, "
            "%s --by <name> <path>)" % (",".join(changed), wf_cmd(ctx, "restart-run"),
                                         wf_cmd(ctx, "changes-tests")))
    waived_all, waived_units = finish_waivers(ctx["wf"])
    named = []
    if not waived_all:
        units, problem = uncovered_units(root, grant, head, sorted(rails_of(ctx)), named)
        if problem:
            return False, "rank", "STOP: human finish rank %s" % problem
        units = [u for u in units if u not in waived_units]
        if units:
            return False, "uncovered", "STOP: human uncovered %s" % units[0]
    if skill:
        problem = forge_lint_at(root, head, skill)
        if problem:
            return False, "lint", "STOP: human finish forge-lint %s" % problem
    touched = {p for p in git(root, "diff", "--name-only", grant, head).stdout.split("\n") if p}
    facts = {"head": head, "old_files_edited": sorted(touched & set(out.get("old_files") or [])),
             "named_not_run": sorted(named),
             "where_files_edited": sorted(p for p in touched if p not in (out.get("old_files") or [])
                                          and OLD_TEST_RE.search(p) is None and where_names(
                                              p, [t.get("where") for t in payload.get("tasks") or []
                                                  if t.get("where")]))}
    if ctx["wf"]["observations"].get("finish") != facts:
        ctx["wf"]["observations"]["finish"] = facts      # an observation for the PR section
        remember(ctx, ctx["wf"])
    return True, "finish:" + head, None


def finish_waivers(wf):
    """(all units waived, the set of waived unit ids): a verify-loop waiver waives the net
    and so this check for every unit; a safety-net waiver covers the units it names."""
    recs = [r for r in wf.get("human_records") or [] if r.get("kind") == "waive"]
    return (any(r.get("step") == "verify-loop" for r in recs),
            {u for r in recs if r.get("step") == "safety-net" for u in r.get("units") or []})


def uncovered_units(root, grant, head, stacks, named=None):
    """(sorted unit ids, problem): units outside rank_risk's `covered` at the head, in files
    that `git diff grant head` touches, that also exist at grant (a new unit is the
    evidence gate's to prove). rank_risk's covered means named by a test, not run."""
    touched = {p for p in git(root, "diff", "--name-only", grant, head).stdout.split("\n") if p}
    out = set()
    for stack in stacks:
        at_head, problem = rank_at(root, head, stack)
        if problem:
            return None, problem
        at_grant, problem = rank_at(root, grant, stack)
        if problem:
            return None, problem
        old = set(at_grant.get("covered") or []) | {
            u["id"] for k in ("ranked", "remainder", "not_netted") for u in at_grant.get(k) or []}
        out |= {u["id"] for k in ("ranked", "remainder", "not_netted")
                for u in at_head.get(k) or [] if u.get("path") in touched and u["id"] in old}
        if named is not None:      # in-scope units a test names, none traced (R3)
            named.extend(u for u in at_head.get("covered") or []
                         if str(u).split("::")[0] in touched and u not in named)
    return sorted(out), None


def forge_lint_at(root, head, skill):
    """None when forge.py lint passes on the verify skill in a clean clone of `head`, else
    the first FAIL line (forge counts a feature-map edit as success, so the skill is not
    frozen, but it must still lint at the integration head)."""
    forge = sibling("verification-skill-forge", "forge.py")
    clone = sibling_runs().clean_clone(root, head, "flint-" + head[:12])
    try:
        p = run_tool([sys.executable, forge, "lint", os.path.join(clone, skill)], clone)
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    if p is None:
        return "timeout"
    if p.returncode == 0:
        return None
    fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
    return (fails[0] if fails else "exit=%d" % p.returncode)[:200]


def finish_changes_tests(ctx):
    """The [changes-tests:] set for this run: the spec's hints as recorded at the grant
    commit, plus changes-tests records made after the grant (R27)."""
    wf, block = ctx["wf"], grant_of(ctx)["block"]
    paths = set(changes_tests_at(ctx["root"], block["grant_commit"], wf["spec"]))
    run = feature_run(ctx)
    for rec in wf.get("human_records") or []:
        if rec.get("kind") == "changes-tests" and rec.get("path") and (
                not rec.get("run") or (run is not None and rec["run"] == run[0])):
            paths.add(rec["path"])
    return sorted(paths)


# ---------------------------------------------------------------- retarget, merge (R3)

SECTION_MARKER = "<!-- workflow: how to run -->"
INLINE_TIMEOUTS_BEFORE_STOP = 3


class InlineTimeout(Exception):
    """An inline git or gh call timed out; args[0] is the WAIT or STOP line (R9)."""


def inline_timeout_s():
    try:
        return float(os.environ.get("WORKFLOW_INLINE_TIMEOUT_S", "30"))
    except ValueError:
        return 30.0


def inline(ctx, argv):
    """Run an inline git or gh call with R9's 30 s timeout. A timeout gives
    `WAIT: <step> <argv> pid=none` for up to three timeouts in a row of the same argv
    (counted in the observations, reset by a success of that argv), then
    `STOP: human <step> timeout <argv>`; it is raised as InlineTimeout."""
    key = " ".join(argv)
    counts = ctx["wf"]["observations"].setdefault("timeouts", {})
    try:
        p = subprocess.run(argv, cwd=ctx["root"], capture_output=True, text=True,
                           timeout=inline_timeout_s(), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        counts[key] = counts.get(key, 0) + 1
        remember(ctx, ctx["wf"])
        step = ctx.get("step") or "next"
        if counts[key] <= INLINE_TIMEOUTS_BEFORE_STOP:
            raise InlineTimeout("WAIT: %s %s pid=none" % (step, key))
        raise InlineTimeout("STOP: human %s timeout %s" % (step, key))
    if counts.pop(key, None) is not None:
        remember(ctx, ctx["wf"])
    return p


def gh_json(ctx, argv):
    """(parsed JSON, None) | (None, "none") when gh says no pull requests found (matched in
    its stderr text, which also carries hint: lines) | (None, <first stderr line that is not
    a hint>). A timeout raises InlineTimeout (R9)."""
    try:
        p = inline(ctx, ["gh"] + list(argv))
    except OSError as exc:
        return None, str(exc).splitlines()[0][:200] if str(exc) else "gh failed"
    if p.returncode != 0:
        if "no pull requests found" in p.stderr:
            return None, "none"
        lines = [l for l in p.stderr.splitlines() if l.strip() and not l.lstrip().startswith(
            ("hint:", "-"))]
        return None, (lines[0] if lines else "exit %d" % p.returncode)[:200]
    try:
        return json.loads(p.stdout), None
    except ValueError:
        return None, "unreadable gh output"


def run_pr(ctx, run):
    """(PR number or None, problem): the run's PR from its finished record, else from the
    stored observation, else (R3) an open PR from the run branch whose head is the
    integration head, found with gh pr view and then stored (a gh pr create that timed out
    after the host made the PR)."""
    fin = run[1].get("finished") or {}
    if fin.get("pr"):
        if isinstance(fin.get("pr_number"), int):
            return fin["pr_number"], None
        m = re.search(r"/pull/([1-9][0-9]*)\b", str(fin.get("pr")))
        if m:
            return int(m.group(1)), None
    obs = ctx["wf"]["observations"]
    if obs.get("run_pr", {}).get("run") == run[0]:
        return obs["run_pr"]["number"], None
    if not fin:
        return None, None
    data, problem = gh_json(ctx, ["pr", "view", str(run[1].get("run_branch")),
                                          "--json", "number,state,headRefOid"])
    if problem == "none":
        return None, None
    if problem:
        return None, problem
    head = (fin.get("integration") or {}).get("head")
    if data.get("state") == "OPEN" and head and data.get("headRefOid") == head:
        obs["run_pr"] = {"run": run[0], "number": data["number"]}
        remember(ctx, ctx["wf"])
        return data["number"], None
    return None, None


def pr_view(ctx):
    if "pr_view" not in ctx:
        run = run_of(ctx)
        number, problem = run_pr(ctx, run)
        if problem or number is None:
            ctx["pr_view"] = (None, problem or "no-pr")
        else:
            data, problem = gh_json(ctx, [
                "pr", "view", str(number), "--json",
                "number,state,baseRefName,body,headRefOid,mergeCommit"])
            ctx["pr_view"] = (data, "pr %d not found" % number if problem == "none" else problem)
    return ctx["pr_view"]


def pr_section(ctx):
    """The section workflow.py appends to the run PR's body (R3, S4): how to run the change
    and every human record, from durable state only, every list sorted, no clock."""
    wf = ctx["wf"]
    lines = [SECTION_MARKER, "## How to run this change", "", "```sh"]
    rails = sorted(rails_of(ctx).items())
    for stack, rail in rails:
        lines.append(shlex.join(rail))
    loop = sorted((" ".join(str(r.get("by")).split()), " ".join(str(r.get("reason")).split()))
                  for r in wf.get("human_records") or []
                  if r.get("kind") == "waive" and r.get("step") == "verify-loop")
    for by, reason in loop:
        lines.append("# verify-loop waived by %s: %s" % (by, reason))
    if not rails and not loop:
        lines.append("# no test command was recorded")
    lines += ["```", ""]
    if loop or not rails:
        lines += ["No test command was proven: the verify-loop step was waived, so old "
                  "behaviour was not protected.", ""]
    recs = sorted(wf.get("human_records") or [],
                  key=lambda r: (r.get("kind", ""), r.get("by", ""), json.dumps(r, sort_keys=True)))
    lines.append("### Human records")
    if recs:
        for r in recs:
            detail = {k: v for k, v in sorted(r.items()) if k not in ("kind", "by", "at")}
            lines.append("- %s by %s: %s" % (code_span(r.get("kind")), code_span(r.get("by")),
                                             code_span(json.dumps(detail, sort_keys=True))))
    else:
        lines.append("- none")
    facts = wf["observations"].get("finish") or {}
    for title, key in (("Old test files the run edited", "old_files_edited"),
                       ("Files a [where:] names that the run edited (the head's copy)",
                        "where_files_edited")):
        lines += ["", "### " + title]
        lines += ["- %s" % p for p in facts.get(key) or []] or ["- none"]
    lines += ["", "### Named, not run: units a test file names, but no tool traced whether a "
              "test runs them (rank_risk's covered)"]
    lines += ["- %s" % u for u in facts.get("named_not_run") or []] or ["- none"]
    allowed = finish_changes_tests(ctx)
    lines += ["", "### [changes-tests:] files (their old ids were not required to pass)"]
    lines += ["- %s" % p for p in allowed] or ["- none"]
    return "\n".join(lines) + "\n"


def code_span(text):
    """text as a Markdown code span, so a PR body never renders an @name as a mention."""
    text = str(text).replace("\n", " ")
    ticks = "`"
    while ticks in text:
        ticks += "`"
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return "%s%s%s%s%s" % (ticks, pad, text, pad, ticks)


def normalised(text):
    return "\n".join(l.rstrip() for l in (text or "").replace("\r\n", "\n").split("\n")).strip()


def section_present(body, section):
    """Byte for byte up to edge and line-end whitespace (how a host stores a body after
    gh pr edit is not checked offline)."""
    return normalised(section) in normalised(body)


def body_with_section(body, section):
    """The PR body cut at the marker, plus the section: a second retarget never appends a
    second section."""
    head = (body or "").split(SECTION_MARKER)[0].rstrip()
    return (head + "\n\n" if head else "") + section


def check_retarget(ctx):
    data, problem = pr_view(ctx)
    if problem:
        return False, "pr-view", "STOP: human pr-view %s" % problem
    if data.get("state") != "OPEN":
        return True, "pr:" + str(data.get("state")), None     # merge judges a closed PR
    section = pr_section(ctx)
    evidence = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
    if data.get("baseRefName") == ctx["default"] and section_present(data.get("body"), section):
        return True, evidence, None
    cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
    rep = cc.check_grant(ctx["root"], "open_pr", subject=plan_of(ctx)["path"])
    if rep.get("status") != "COVERED":
        return False, "grant", "STOP: human push %s %s (open_pr, retarget)" % (
            str(rep.get("status")).lower(), rep.get("reason"))
    d = os.path.join(ctx["root"], ".skill-contract", "workflow", ctx["wf"]["slug"])
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "pr-body.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(body_with_section(data.get("body"), section))
    return False, evidence, (
        "NEXT: retarget gh pr edit %d --base %s --body-file %s, then run workflow.py next "
        "(workflow.py summary --pr-section wrote the body file)"
        % (data["number"], ctx["default"], shlex.quote(path)))


def merge_verdict(ctx):
    """(done, line) for the run PR (R3 merge)."""
    data, problem = pr_view(ctx)
    if problem:
        return False, "STOP: human pr-view %s" % problem
    head = ((run_of(ctx)[1].get("finished") or {}).get("integration") or {}).get("head")
    state = data.get("state")
    if state == "MERGED":
        if data.get("baseRefName") != ctx["default"]:
            if remedy_merged(ctx, (data.get("mergeCommit") or {}).get("oid")):
                return True, None
            return False, ("STOP: human merged-off-default (remedy: open a PR from the work "
                           "branch to %s, and merge it once its head holds the run PR's merge "
                           "commit)" % ctx["default"])
        if data.get("headRefOid") != head:
            return False, ("STOP: human merge-head-changed (a push after integration shipped "
                           "commits nobody tested; unverified)")
        return True, None
    if state == "CLOSED":
        return False, "STOP: human pr-closed"
    if data.get("headRefOid") != head:
        return False, ("STOP: human head-moved (reset the run branch to the integration head "
                       "%s, or workflow.py restart-run)" % (head or "")[:12])
    return False, "STOP: human merge"


def is_ancestor(root, a, b):
    try:
        p = subprocess.run(["git", "-C", root, "merge-base", "--is-ancestor", a, b],
                           capture_output=True, timeout=GIT_TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0


def remedy_merged(ctx, merge_oid):
    """R3: a run PR merged into another branch (often the work branch, by squash, rebase or
    merge) is shipped once a PR from the work branch into the default branch is merged and
    its head holds that merge commit. Missing objects are fetched once from origin."""
    work = (grant_of(ctx)["block"] or {}).get("work_branch")
    if not merge_oid or not work:
        return False
    found, problem = gh_json(ctx, ["pr", "list", "--state", "merged", "--head", work,
                                           "--base", ctx["default"], "--json",
                                           "number,headRefOid,mergeCommit"])
    if problem or not isinstance(found, list):
        return False
    fetched = False
    for pr in found:
        head = pr.get("headRefOid") if isinstance(pr, dict) else None
        if not head:
            continue
        if not fetched and not (commit_known(ctx["root"], merge_oid)
                                and commit_known(ctx["root"], head)):
            try:
                inline(ctx, ["git", "fetch", "-q", "origin", work])
            except OSError:
                pass
            fetched = True
        if is_ancestor(ctx["root"], merge_oid, head):
            return True
    return False


def commit_known(root, oid):
    try:
        return subprocess.run(["git", "-C", root, "cat-file", "-e", oid + "^{commit}"],
                              capture_output=True, timeout=GIT_TIMEOUT,
                              stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def check_merge(ctx):
    done, line = merge_verdict(ctx)
    return done, "merge", line


def terminal_done(ctx, gpath, genv):
    """True when the run PR is merged into the default branch at the integration head:
    judged before the wrong-branch guard, so a human back on the default branch, or with
    the work and run branches deleted, gets DONE."""
    try:
        if granted_ctx(ctx, gpath, genv):
            return False
        if feature_run(ctx) is None:
            return False
        ctx["step"] = "merge"
        return merge_verdict(ctx)[0]
    except (Unready, Refused, OSError, KeyError, TypeError):
        return False
    finally:
        ctx.pop("pr_view", None)          # judged again, in order, by evaluate


CHECKS = {"work-branch": check_work_branch, "spec": check_spec, "lint": check_lint,
          "verify-loop": check_verify_loop, "safety-net": check_safety_net,
          "security-baseline": check_security_baseline, "plan": check_plan,
          "verify-skill": check_verify_skill, "gate-plan": check_gate_plan,
          "grant": check_grant, "push": check_push, "conductor": check_conductor,
          "finish": check_finish, "retarget": check_retarget, "merge": check_merge}


# ---------------------------------------------------------------- human records

PRE_GRANT_KINDS = ("waive", "attest", "approve-commands", "set-rail")
WAIVABLE = ("safety-net", "verify-loop", "security-baseline")


def waived(wf, step):
    return any(r.get("kind") == "waive" and r.get("step") == step
               for r in wf.get("human_records") or [])


def before_grant(root, wf, what):
    """R27: waive, attest, approve-commands and set-rail come before the grant."""
    if find_workflow_grant(root, wf["slug"])[0]:
        raise Refused("%s comes before the grant: the human's yes at the grant covers it. "
                      "After the grant, renew with write_grant.py --renew, or start again with "
                      "workflow.py restart-run" % what)


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def cmd_waive(a):
    wf = load(a.root, a.feature)
    by = human_name(a.by)
    if a.step not in WAIVABLE:
        raise Refused("only %s findings can be waived, never %s, because the other steps "
                      "are gates a waiver would remove" % (", ".join(WAIVABLE), a.step))
    units = [u.strip() for u in (a.units or "").split(",") if u.strip()]
    if a.step == "safety-net" and not units:
        raise Refused("a safety-net waiver needs --units <unit>,...: it names the units it "
                      "covers, so the rest are still netted")
    if a.step != "safety-net" and units:
        raise Refused("--units is for a safety-net waiver only")
    if not a.reason.strip():
        raise Refused("give --reason")
    before_grant(a.root, wf, "a waiver")
    rec = {"kind": "waive", "by": by, "step": a.step, "reason": a.reason.strip(), "at": now_utc()}
    if units:
        rec["units"] = sorted(set(units))
    wf["human_records"].append(rec)
    save(a.root, wf)
    print("WAIVE: %s by %s%s" % (a.step, by, " units " + ",".join(rec["units"]) if units else ""))
    return 0


def cmd_attest(a):
    wf = load(a.root, a.feature)
    by = human_name(a.by)
    ent = inserted_entry(a.step)
    if a.step not in [st["id"] for st in wf["steps"]] or not ent:
        raise Refused("%s is not an attested or human step of this workflow; a verified step "
                      "is done only by its checker" % a.step)
    before_grant(a.root, wf, "attest")
    if not a.note.strip():
        raise Refused("give --note")
    wf["human_records"].append({"kind": "attest", "by": by, "step": a.step,
                                "note": a.note.strip(), "at": now_utc()})
    save(a.root, wf)
    print("ATTEST: %s by %s (attested, not verified)" % (a.step, by))
    return 0


def cmd_clear_progress(a):
    wf = load(a.root, a.feature)
    by = human_name(a.by)
    gpath = find_workflow_grant(a.root, wf["slug"])[0]
    obs = wf["observations"]
    if ((obs.get("last") or {}).get("line") or "").startswith("STOP: human lint iteration-cap"):
        obs["iteration_cap"] = None                  # the human decided how to proceed
    work = wf["identity"].get("work_branch")
    if work:                                         # accept origin's history as it is now
        obs["push_cleared"] = list(dict.fromkeys(
            [e[0] for e in obs.get("push_seen") or [] if isinstance(e, list) and e]
            + [c for c, _ in origin_log(a.root, work)]))[-60:]
    obs["last"] = None
    rec = {"kind": "clear-progress", "by": by, "at": now_utc()}
    if gpath:
        rec["grant"] = os.path.basename(gpath)[:-len(".json")]
    wf["human_records"].append(rec)
    save(a.root, wf)
    print("CLEAR-PROGRESS: by %s" % by)
    return 0


def cmd_changes_tests(a):
    wf = load(a.root, a.feature)
    by = human_name(a.by)
    path = a.path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    if not path or path.startswith("/") or ".." in path.split("/"):
        raise Refused("give a path relative to the repository root")
    rec = {"kind": "changes-tests", "by": by, "path": path, "at": now_utc()}
    gpath, genv = find_workflow_grant(a.root, wf["slug"])
    if gpath:
        ctx = make_ctx(a.root, wf, readonly=True)
        granted_ctx(ctx, gpath, genv)
        run = feature_run(ctx)
        if run is not None:
            rec["run"] = run[0]       # R27: for the run it was made in only
    wf["human_records"].append(rec)
    save(a.root, wf)
    print("CHANGES-TESTS: %s by %s" % (path, by))
    return 0


def feature_grants(root, slug):
    """Every grant id whose workflow block names this feature."""
    folder = os.path.join(root, ".skill-contract", "envelopes")
    out = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not name.startswith("autonomy-grant"):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                block = json.load(f)["predicate"]["payload"].get("workflow") or {}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if block.get("slug") == slug:
            out.append(name[:-len(".json")])
    return out


def cmd_restart_run(a):
    """R27: a named human on the work branch, after this feature's run finished (or stopped
    with a failed no-commits re-run), reopens plan to finish. The earlier steps keep their
    own re-checks (no done flag is stored)."""
    root = a.root
    wf = load(root, a.feature)
    by = human_name(a.by)
    gpath, genv = find_workflow_grant(root, wf["slug"])
    if not gpath:
        raise Refused("there is no grant to restart from: run workflow.py next")
    ctx = make_ctx(root, wf, readonly=True)
    stop = granted_ctx(ctx, gpath, genv)
    if stop:
        raise Refused("the grant cannot stand for the earlier steps (%s)" % stop)
    block = ctx["grant"]["block"]
    if ctx["branch"] != block["work_branch"]:
        raise Refused("restart-run needs HEAD on the work branch %s (it is on %s)"
                      % (block["work_branch"], ctx["branch"] or "a detached HEAD"))
    run = feature_run(ctx)
    if run is None:
        raise Refused("this feature has no conductor run to restart")
    rid, data, _d = run
    nc = wf["observations"].get("no_commits") or {}
    failed = any(k.startswith(rid + "/") and v.get("result") not in (None, "ok")
                 for k, v in nc.items())
    if not data.get("finished") and not (data.get("stopped") and failed):
        raise Refused("run %s has not finished: the conductor acts on the newest run, and "
                      "two live runs would split it; end it with conductor finish first" % rid)
    wf["human_records"] = [r for r in wf["human_records"]
                           if not (r.get("kind") == "changes-tests" and r.get("run"))]
    wf["human_records"].append({"kind": "restart-run", "by": by, "run": rid,
                                "grants": feature_grants(root, wf["slug"]), "at": now_utc()})
    wf["identity"].update(run_id=None, run_branch=None, plan_envelope=None)
    for key in ("last", "run_pr", "finish"):
        wf["observations"].pop(key, None)
    save(root, wf)
    print("RESTART: run %s by %s; next: a new plan (retitle the spec), grant and run" % (rid, by))
    return 0


def cmd_summary(a):
    """R19: each step's state, then every human record. With --pr-section (R3): the PR body
    in --pr-body, cut at the marker, plus the section that retarget needs."""
    root = a.root
    wf = load(root, a.feature)
    ctx = make_ctx(root, wf, readonly=True)
    gpath, genv = find_workflow_grant(root, wf["slug"])
    after = None
    if gpath and not granted_ctx(ctx, gpath, genv):
        after = "grant"
    if a.pr_section and not a.pr_body:
        raise Refused("--pr-section needs --pr-body <file>, the conductor's PR body, so "
                      "that the section never replaces the run's own body")
    sid, _evidence, line = evaluate(ctx, after=after)
    if a.pr_section:                    # the step checks above filled ctx (rails, plan)
        with open(a.pr_body, encoding="utf-8") as f:
            sys.stdout.write(body_with_section(f.read(), pr_section(ctx)))
        return 0
    seen = False
    for step in wf["steps"]:
        name = step["id"]
        if name == sid:
            print("STEP: %s next %s" % (name, line))
            seen = True
        elif seen:
            print("STEP: %s pending" % name)
        else:
            how = [r.get("by") for r in wf["human_records"]
                   if r.get("kind") == "waive" and r.get("step") == name]
            print("STEP: %s done%s" % (name, " (waived by %s)" % ", ".join(how) if how else ""))
    for r in wf["human_records"]:
        detail = {k: v for k, v in sorted(r.items()) if k not in ("kind", "by")}
        print("RECORD: %s by %s: %s" % (r.get("kind"), r.get("by"),
                                         json.dumps(detail, sort_keys=True)))
    return 0


def human_name(by):
    if not by or not by.strip() or by.strip().lower().startswith("agent:"):
        raise Refused("--by must name a named human, never agent:<id>, because a human "
                      "record stands for a human's own decision (an agent that records its "
                      "own rail or approval can narrow what the run proves)")
    return by.strip()


def cmd_set_rail(a):
    wf = load(a.root, a.feature)
    by = human_name(a.by)
    before_grant(a.root, wf, "set-rail")
    argv = list(a.argv)
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        raise Refused("give the rail after --")
    if runner_of(argv) is None:
        raise Refused("set-rail accepts only %s (one runner module, one process, no shell); "
                      "got %s" % (RAIL_FORMS, " ".join(argv)))
    bad = rail_flag(runner_of(argv), argv)
    if bad:
        raise Refused("rail-flag %s: a flag that narrows what the rail proves is refused; "
                      "record the rail without it" % bad)
    if RUNNER_STACK[runner_of(argv)] != a.stack:
        raise Refused("a %s rail cannot serve the %s stack" % (runner_of(argv), a.stack))
    wf["human_records"].append({
        "kind": "set-rail", "by": by, "stack": a.stack, "argv": argv,
        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
    save(a.root, wf)
    print("SET-RAIL: %s %s by %s" % (a.stack, " ".join(argv), by))
    return 0


def plan_commands(payload):
    """[(task id, shown command)] for each distinct verify command, first task first: the
    CHECK_COMMAND: lines a human approves."""
    seen, out = set(), []
    for t in payload["tasks"]:
        for step in t.get("verify", []):
            cmd = show(step.get("command") or [])
            if cmd not in seen:
                seen.add(cmd)
                out.append((t["id"], cmd))
    return out


def cmd_approve_commands(a):
    wf = load(a.root, a.feature)
    by = human_name(a.by)
    before_grant(a.root, wf, "approve-commands")
    path, env = find_plan(a.root, wf["spec"])
    if path is None:
        raise Refused("no plan for the current spec text: run spec_to_tasks.py --envelope first")
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    cmds = plan_commands(env["predicate"]["payload"])
    try:
        checked = decision_checks(a.root, wf["spec"])
    except Missing as e:
        raise Refused("cannot read %s" % e) from e
    for tid, cmd in cmds + [tuple(c) for c in checked]:
        print("CHECK_COMMAND: %s %s" % (tid, cmd))
    wf["human_records"].append({
        "kind": "approve-commands", "by": by, "plan": os.path.relpath(path, a.root),
        "plan_sha256": digest, "commands": [c for _, c in cmds], "checked": checked,
        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
    save(a.root, wf)
    print("APPROVED: %d command(s) of %s by %s" % (len(cmds), os.path.relpath(path, a.root), by))
    return 0


def cmd_next(a):
    root = a.root
    wf = load(root, a.feature)
    foreign = unknown_fields(wf)        # before any path can save the file (R14)
    if foreign:
        return emit_stop("workflow-tampered unknown field %s" % ", ".join(foreign))
    ident = wf["identity"]
    ctx = make_ctx(root, wf)
    head = ctx["head"]

    gpath, genv = find_workflow_grant(root, wf["slug"])
    # the run branch is fixed by the grant's plan before conductor init creates it, so
    # the first next on it (before the conductor step records it) is not wrong-branch
    granted_run = ((genv or {}).get("predicate", {}).get("payload", {}).get("workflow", {})
                   .get("plan", {}).get("run_branch")) if gpath else None
    allowed = {b for b in (ident.get("work_branch"), ident.get("run_branch"), granted_run) if b}
    if allowed and ctx["branch"] not in allowed:
        try:
            done = bool(gpath) and terminal_done(ctx, gpath, genv)
        except InlineTimeout as e:
            return finish_line(root, wf, "merge", e.args[0], head, "timeout")
        if done:
            print("DONE")
            return 0
        return emit_stop("wrong-branch %s" % (ctx["branch"] or "HEAD"))

    bad = tamper_line(wf)
    if bad:
        return emit_stop(bad)
    stop = derive(wf)[1]
    if stop:
        return emit_stop(stop)
    bad = order_problem(wf["steps"], wf_waivers(wf))
    if bad:
        return emit_stop("workflow-invalid %s %s" % bad)
    after = None
    if gpath:
        stop = granted_ctx(ctx, gpath, genv)
        if stop:
            return finish_line(root, wf, "grant", stop, head, "grant")
        after = "grant"
    sid, evidence, line = evaluate(ctx, after=after)
    if sid is None:
        print("DONE")
        return 0
    return finish_line(root, wf, sid, line, head, evidence)


def make_ctx(root, wf, readonly=False):
    """The state every check reads. readonly: write nothing to the workflow file."""
    return {"root": root, "wf": wf, "branch": current_branch(root),
            "default": default_branch(root), "head": head_commit(root), "readonly": readonly}


# R4: only a step's registry checker says it is done. These fields, wherever the file
# holds them, are read by nothing.
IGNORED_STEP_FIELDS = ("done", "status", "evidence")


def tamper_line(wf):
    """None when the file's template and steps are what init wrote (no amendment is
    accepted in this build), else the STOP reason (R7)."""
    t = wf.get("template") or {}
    if t.get("name") not in TEMPLATES:
        return "workflow-tampered unknown template %r" % t.get("name")
    if t.get("version") != TEMPLATE_VERSION:
        return "template-changed %s %s" % (t.get("version"), TEMPLATE_VERSION)
    want = [{"id": s, "skill": k, "gate": True} for s, k in TEMPLATES[t["name"]]]
    steps = wf.get("steps")
    if isinstance(steps, list):         # R4: a done, status or evidence field is ignored
        steps = [{k: v for k, v in st.items() if k not in IGNORED_STEP_FIELDS}
                 if isinstance(st, dict) else st for st in steps]
    try:
        derived, _stop, refused = derive(wf)
    except Refused as e:
        return "workflow-invalid %s" % e
    if refused:
        return "workflow-refused %s" % refused
    want = derived
    if steps != want:
        return "workflow-tampered steps differ from %s" % t["name"]
    return None


def evaluate(ctx, upto=None, after=None):
    """Run each step's check in order until one is not done, or until the step `upto`
    (not run). Returns (step, evidence, line) for the first step that is not done, or
    (None, None, None). The one loop that next and write_grant.py share: a step is never
    skipped, so a later step can only read results an earlier step produced (Unready
    otherwise). Writes to the workflow file go through remember(), which a read-only
    evaluation (ctx["readonly"]) turns off."""
    wf = ctx["wf"]
    ident = wf["identity"]
    started = after is None
    for step in wf["steps"]:
        sid = step["id"]
        if not started:
            started = sid == after        # results up to `after` came from the grant (R2)
            continue
        if sid == upto:
            break
        check = CHECKS.get(sid)
        if check is None and inserted_entry(sid):
            skill, e = inserted_entry(sid)
            if any(r.get("kind") == "attest" and r.get("step") == sid
                   for r in wf["human_records"]):
                continue
            att = "%s --by <name> --note <text>" % wf_cmd(ctx, "attest " + sid)
            if e["class"] == "attested":
                return sid, "attest", ("NEXT: %s %s attested step (not verified): %s, then the "
                                       "user attests it: %s" % (sid, skill, e["hint"], att))
            return sid, "attest", "STOP: human %s %s, then attests it: %s" % (sid, e["hint"], att)
        if check is None:
            return sid, sid, "STOP: human %s unmapped no checker in this build" % sid
        ctx["step"] = sid
        try:
            ok, evidence, line = check(ctx)
        except InlineTimeout as e:
            ok, evidence, line = False, "timeout", e.args[0]
        except Missing as e:
            ok, evidence, line = False, "missing", "STOP: human %s checker-missing %s" % (sid, e)
        except Unready as e:
            ok, evidence = False, "unready"
            line = "STOP: human %s unmapped %s not evaluated" % (sid, e)
        except Exception as e:        # R2: one line always, never a traceback and no line
            ok, evidence = False, "crash"
            line = "STOP: human %s unmapped %s: %s" % (sid, type(e).__name__,
                                                       str(e).splitlines()[0][:120] if str(e) else "")
        if ok:
            if sid == "work-branch" and not ident.get("work_branch"):
                ident["work_branch"] = ctx["branch"]
                remember(ctx, wf)
            continue
        return sid, evidence, line
    return None, None, None


def finish_line(root, wf, sid, line, head, evidence):
    """Apply the no-progress rule, store the observation, print the line."""
    obs = wf["observations"]
    last = obs.get("last") or {}
    same = (last.get("line") == line and last.get("head") == head
            and last.get("evidence") == evidence)
    count = last.get("count", 0) + 1 if same else 1
    obs["last"] = {"line": line, "head": head, "evidence": evidence, "count": count}
    save(root, wf)
    # a live conductor run is bounded by the conductor's own check_stop (R2): a subagent can
    # work for many minutes without changing the run files
    waiting = (line.startswith("NEXT: gate-plan spec-first-planning show the human")
               or line.startswith("NEXT: conductor factory-conductor next"))
    if (line.startswith("NEXT:") and count >= REPEAT_LIMIT and sid not in NO_PROGRESS_EXEMPT
            and not waiting):
        return emit_stop(
            "human %s no-progress (remedy: the human fixes the cause, or, after a crash or "
            "re-entry that repeated a line with nothing wrong, runs workflow.py "
            "clear-progress --feature %s --root %s --by <name>)"
            % (sid, shlex.quote(wf["slug"]), shlex.quote(root)))
    if line.startswith("STOP:"):
        print(line)
        return 3
    print(line)
    return 0


def emit_stop(reason):
    print("STOP: " + reason)
    return 3


# ---------------------------------------------------------------- CLI

# R20: every sibling skill tool the unattended template runs, as (skill, file under its
# assets/). test_workflow.py fails when workflow.py names a sibling tool missing here.
DOCTOR_TOOLS = (
    ("spec-first-planning", "spec_lint.py"), ("spec-first-planning", "spec_to_tasks.py"),
    ("spec-first-planning", "contract_check.py"), ("spec-first-planning", "write_grant.py"),
    ("spec-first-planning", "workflow_runs.py"),
    ("verifier-installer", "detect_stack.py"),
    ("test-safety-net", "rank_risk.py"), ("test-safety-net", "stack_common.py"),
    ("test-safety-net", "stack_python.py"), ("test-safety-net", "stack_node.py"),
    ("security-posture-audit", "audit_posture.py"),
    ("verification-skill-forge", "forge.py"),
    ("factory-conductor", "conductor.py"),
)
DOCTOR_PROGRAMS = ("git", "gh")


def cmd_doctor(a):
    """DOCTOR: ok, or one DOCTOR: missing <skill|tool> line per gap (exit 1). Skills are
    found as next finds them: side by side with this skill, and security-posture-audit
    the way factory-conductor resolves {skill_dir:...}."""
    missing = []
    for skill in dict.fromkeys(k for k, _ in DOCTOR_TOOLS):
        if skill == "security-posture-audit":
            cc = sibling_module("spec-first-planning", "contract_check.py", "_wf_contract_check")
            d = cc.skill_index(cwd=a.root).get(skill)
        else:
            d = os.path.join(SKILLS_DIR, skill)
            d = d if os.path.isfile(os.path.join(d, "SKILL.md")) else None
        if not d:
            missing.append(skill)
            continue
        missing += ["%s/assets/%s" % (skill, rel) for k, rel in DOCTOR_TOOLS
                    if k == skill and not os.path.isfile(os.path.join(d, "assets", rel))]
    missing += [prog for prog in DOCTOR_PROGRAMS if not shutil.which(prog)]
    for m in missing:
        print("DOCTOR: missing %s" % m)
    if not missing:
        print("DOCTOR: ok")
    return 1 if missing else 0


def refuse_task_worktree(root):
    """R10: the workflow state lives in the main checkout. A factory-conductor task
    worktree (a linked worktree under <main>/.skill-contract/runs/) has none of it, so every
    command refuses it and names the checkout to use."""
    p = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute",
                        "--git-dir", "--git-common-dir"], capture_output=True, text=True,
                       timeout=GIT_TIMEOUT, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        return
    parts = p.stdout.split("\n")
    if len(parts) < 2 or os.path.realpath(parts[0]) == os.path.realpath(parts[1]):
        return                                   # the main checkout, not a linked worktree
    main_root = os.path.dirname(os.path.realpath(parts[1]))
    runs = os.path.join(main_root, ".skill-contract", "runs") + os.sep
    if (os.path.realpath(root) + os.sep).startswith(runs):
        raise Refused("%s is a factory-conductor task worktree, which holds no workflow "
                      "state; run workflow.py with --root %s (the main checkout)"
                      % (root, main_root))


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
    p.add_argument("action", choices=["skip", "insert", "stop"])
    p.add_argument("args", nargs="*")
    p.add_argument("--reason", required=True)
    p.add_argument("--feature", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("approve-commands")
    p.add_argument("--feature", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("set-rail")
    p.add_argument("--feature", required=True)
    p.add_argument("--stack", required=True, choices=["python", "node"])
    p.add_argument("--by", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("argv", nargs=argparse.REMAINDER)
    p = sub.add_parser("waive")
    p.add_argument("step")
    p.add_argument("--feature", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--units")
    p.add_argument("--root", required=True)
    p = sub.add_parser("attest")
    p.add_argument("step")
    p.add_argument("--feature", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--note", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("clear-progress")
    p.add_argument("--feature", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("changes-tests")
    p.add_argument("path")
    p.add_argument("--feature", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("restart-run")
    p.add_argument("--feature", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("graph")
    p.add_argument("--root", required=True)
    p.add_argument("--feature")
    p.add_argument("--format", choices=["text", "mermaid"], default="text")
    p = sub.add_parser("lean-export")
    p.add_argument("--file", required=True)
    p.add_argument("--root", required=True)
    p = sub.add_parser("coverage")
    p.add_argument("--root", required=True)
    p = sub.add_parser("doctor")
    p.add_argument("--root", required=True)
    p = sub.add_parser("summary")
    p.add_argument("--feature", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--pr-section", action="store_true")
    p.add_argument("--pr-body")
    a = ap.parse_args(argv)
    a.root = os.path.abspath(a.root)
    try:
        refuse_task_worktree(a.root)
        return {"init": cmd_init, "next": cmd_next, "amend": cmd_amend,
                "set-rail": cmd_set_rail, "approve-commands": cmd_approve_commands,
                "waive": cmd_waive, "attest": cmd_attest, "clear-progress": cmd_clear_progress,
                "changes-tests": cmd_changes_tests, "summary": cmd_summary,
                "restart-run": cmd_restart_run, "doctor": cmd_doctor,
                "graph": cmd_graph, "lean-export": cmd_lean_export,
                "coverage": cmd_coverage}[a.cmd](a)
    except Refused as e:
        print("workflow.py: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
