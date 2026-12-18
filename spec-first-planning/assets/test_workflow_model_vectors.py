#!/usr/bin/env python3
"""Vectors that bind workflow.py to its Lean model (workflow-file spec R13) — stdlib-only,
offline, deterministic (fixed seed).

1. Amendment sequences. Every sequence of length 0 to 2, and a fixed-seed sample of 5,000
   sequences of length 3, over the feature-unattended template and its step ids, run
   through workflow.py's own rule (workflow.derive, in process) and through `Model` below:
   a Python copy of WorkflowModel.lean's `accepts`, `applyOne` and `derive`, whose
   acceptance rule adds R6's registry refusals and R23's fact-order refusal. The two must
   agree on every outcome: refused, or the derived step list and the stop flag. The copy
   shares only data with workflow.py (the template, the registry entries and the contract
   table), never its rule. A small sample also runs through the CLI (`amend`) to bind the
   in-process rule to the command.
2. Human records. waive, attest, approve-commands, set-rail, clear-progress, changes-tests
   and restart-run, each by a named human and by agent:x, before and after the grant,
   against a table of expected exit codes and first lines.

Run standalone:  python3 spec-first-planning/assets/test_workflow_model_vectors.py
"""

import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import workflow as W  # noqa: E402

TOOL = os.path.join(HERE, "workflow.py")
ENV = dict(os.environ, SPEC_LINT_SKILL_ROOTS="", GIT_CONFIG_NOSYSTEM="1")
TEMPLATE = "feature-unattended"
SEED, SAMPLE = 20261210, 5000


class Model:
    """WorkflowModel.lean over step ids, plus the R6 registry refusals and the R23 order
    refusal. Independent of workflow.accept: written from the Lean text and the spec."""

    def __init__(self, mode="unattended"):
        self.mode = mode
        self.template = [(sid, True) for sid, _k in W.TEMPLATES[TEMPLATE]]

    def contracts(self, ids):
        out = []
        for sid in ids:
            mine = [c for c in W.CONTRACT_TABLE if c.step == sid]
            if not mine:
                for e in W.REGISTRY.values():
                    if e.get("step") == sid:
                        mine = list(e["contracts"])
            out += mine
        return out

    def order_ok(self, ids):
        cs = self.contracts(ids)
        made = {}
        for c in cs:
            for f in c.provides:
                if f in made:
                    return False
                made[f] = c.step
        have = {f for f, k in W.FACT_KINDS.items() if k != "produced"}
        for c in cs:
            if not set(c.requires) <= have:
                return False
            have = (have - set(c.destroys)) | set(c.provides)
        return set(W.DELIVERY_GOAL) <= have

    def accepts(self, l, a):
        ids = [i for i, _g in l]
        if a["action"] == "stop":
            return True
        if a["action"] == "skip":                       # Lean: exists, and not a gate
            return a["step"] in ids and all(i != a["step"] or not g for i, g in l)
        e = W.REGISTRY.get(a["skill"])                   # R6 registry refusals
        if e is None or e["class"] in ("setup", "opaque") or e.get("gate"):
            return False
        n = e["step"]
        if n in W.RESERVED_STEP_IDS:
            return False
        if not (a["after"] in ids and n not in ids):     # Lean: anchor exists, id fresh
            return False
        if (self.mode == "unattended" and e["class"] == "human"
                and ids.index(a["after"]) >= ids.index("grant")):
            return False
        return self.order_ok([i for i, _g in self.apply(l, a)])

    def apply(self, l, a):
        if a["action"] == "skip":
            return [(i, g) for i, g in l if i != a["step"]]
        if a["action"] == "insert":
            out, done = [], False
            for i, g in l:
                out.append((i, g))
                if i == a["after"] and not done:
                    out.append((W.REGISTRY[a["skill"]]["step"], False))
                    done = True
            return out
        return l

    def derive(self, seq):
        l, stopped = list(self.template), False
        for a in seq:
            if not self.accepts(l, a):
                return ("refused",)
            l, stopped = self.apply(l, a), stopped or a["action"] == "stop"
        return ("ok", tuple(i for i, _ in l), stopped)


def tool_derive(seq, mode="unattended"):
    wf = {"template": {"name": TEMPLATE, "version": W.TEMPLATE_VERSION}, "mode": mode,
          "amendments": seq, "human_records": []}
    steps, stop, why = W.derive(wf)
    if why:
        return ("refused",)
    return ("ok", tuple(st["id"] for st in steps), stop is not None)


def alphabet():
    ids = [sid for sid, _k in W.TEMPLATES[TEMPLATE]]
    extra = [e["step"] for e in W.REGISTRY.values() if e.get("step")]
    out = [{"action": "skip", "step": x, "reason": "v"} for x in ids + extra + ["nope"]]
    for after in ids + extra + ["nowhere"]:
        for skill in sorted(W.REGISTRY) + ["no-such-skill"]:
            out.append({"action": "insert", "after": after, "skill": skill, "reason": "v"})
    out.append({"action": "stop", "reason": "v"})
    return out


class AmendmentVectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, cls.alpha = Model(), alphabet()

    def compare(self, seqs):
        diffs, accepted = [], 0
        for seq in seqs:
            want, got = self.model.derive(seq), tool_derive(list(seq))
            accepted += want[0] == "ok"
            if want != got:
                diffs.append((seq, want, got))
        return diffs, accepted

    def test_every_sequence_up_to_length_2(self):
        seqs = [()] + [(a,) for a in self.alpha] + list(itertools.product(self.alpha, repeat=2))
        diffs, accepted = self.compare(seqs)
        self.assertEqual(diffs[:3], [], "%d differences" % len(diffs))
        self.assertGreater(accepted, 100)                   # not vacuous: both outcomes
        self.assertGreater(len(seqs) - accepted, 100)

    def test_a_fixed_seed_sample_of_length_3(self):
        # Four in five draws come from the amendments the model accepts alone, so that
        # length-3 sequences reach the interactions (an insert, then its skip or a stop).
        rng = random.Random(SEED)
        alone = [a for a in self.alpha if self.model.derive((a,))[0] == "ok"]
        seqs = [tuple(rng.choice(alone if rng.random() < 0.8 else self.alpha)
                      for _ in range(3)) for _ in range(SAMPLE)]
        diffs, accepted = self.compare(seqs)
        self.assertEqual(diffs[:3], [], "%d differences" % len(diffs))
        self.assertGreater(accepted, 200)
        self.assertGreater(SAMPLE - accepted, 200)

    def test_the_model_refuses_what_the_lean_rule_refuses(self):
        m = Model()
        for a in ({"action": "skip", "step": "lint"},
                  {"action": "insert", "after": "spec", "skill": "test-safety-net"}):
            self.assertEqual(m.derive((a,)), ("refused",))

    def test_the_cli_agrees_on_a_sample(self):
        rng = random.Random(SEED + 1)
        seqs = [tuple(rng.choice(self.alpha) for _ in range(rng.randint(1, 2)))
                for _ in range(24)]
        seqs.append(({"action": "insert", "after": "spec", "skill": "requirements-review",
                      "reason": "v"}, {"action": "stop", "reason": "v"}))
        for seq in seqs:
            with self.subTest(seq=seq):
                root = tempfile.mkdtemp()
                for args in (["init", "-q", "-b", "main"],
                             ["commit", "-q", "--allow-empty", "-m", "b"]):
                    subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c",
                                    "user.email=t@x.invalid"] + args, check=True,
                                   capture_output=True)
                subprocess.run([sys.executable, TOOL, "init", "--mode", "unattended",
                                "--template", TEMPLATE, "--spec", "docs/x.md", "--root", root],
                               check=True, capture_output=True, env=ENV)
                refused = False
                for a in seq:
                    args = {"skip": [a.get("step")], "insert": [a.get("after"), a.get("skill")],
                            "stop": []}[a["action"]]
                    p = subprocess.run([sys.executable, TOOL, "amend", a["action"]] + args +
                                       ["--reason", "v", "--feature", "x", "--root", root],
                                       capture_output=True, text=True, env=ENV)
                    self.assertIn(p.returncode, (0, 2), p.stderr)
                    if p.returncode == 2:
                        refused = True
                        break
                want = Model().derive(seq)
                if refused:
                    self.assertEqual(want, ("refused",))
                else:
                    with open(W.wf_path(root, "x")) as f:
                        wf = json.load(f)
                    stopped = any(am["action"] == "stop" for am in wf["amendments"])
                    self.assertEqual(want, ("ok", tuple(st["id"] for st in wf["steps"]),
                                            stopped))


REFUSED_AGENT = "--by must name a named human"
TABLE = {
    # (command, before|after grant): (exit, first-line prefix) for a named human
    ("waive", "before"): (0, "WAIVE: safety-net by Dana"),
    ("waive", "after"): (2, "workflow.py: a waiver comes before the grant"),
    ("attest", "before"): (0, "ATTEST: review-spec by Dana (attested, not verified)"),
    ("attest", "after"): (2, "workflow.py: attest comes before the grant"),
    ("approve-commands", "before"): (0, "CHECK_COMMAND: T1 "),
    ("approve-commands", "after"): (2, "workflow.py: approve-commands comes before the grant"),
    ("set-rail", "before"): (0, "SET-RAIL: python python3 -m unittest discover by Dana"),
    ("set-rail", "after"): (2, "workflow.py: set-rail comes before the grant"),
    ("clear-progress", "before"): (0, "CLEAR-PROGRESS: by Dana"),
    ("clear-progress", "after"): (0, "CLEAR-PROGRESS: by Dana"),
    ("changes-tests", "before"): (0, "CHANGES-TESTS: test_tally.py by Dana"),
    ("changes-tests", "after"): (0, "CHANGES-TESTS: test_tally.py by Dana"),
    ("restart-run", "before"): (2, "workflow.py: there is no grant to restart from"),
    ("restart-run", "after"): (2, "workflow.py: this feature has no conductor run to restart"),
}
ARGS = {
    "waive": ["safety-net", "--units", "tally.py::g", "--reason", "r"],
    "attest": ["review-spec", "--note", "n"],
    "approve-commands": [],
    "set-rail": ["--stack", "python", "--", "python3", "-m", "unittest", "discover"],
    "clear-progress": [],
    "changes-tests": ["test_tally.py"],
    "restart-run": [],
}


def insert_review(r):
    root = r["root"]
    subprocess.run([sys.executable, TOOL, "amend", "insert", "spec", "requirements-review",
                    "--reason", "v", "--feature", "x", "--root", root], check=True,
                   capture_output=True, env=ENV)
    subprocess.run([sys.executable, TOOL, "attest", "review-spec", "--feature", "x", "--root",
                    root, "--by", "Dana", "--note", "read"], check=True, capture_output=True,
                   env=ENV)


class HumanRecordVectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import workflow_testkit as K
        cls.K = K

    def repo(self, phase):
        if phase == "before":
            r = self.K.ready_repo()
            subprocess.run([sys.executable, TOOL, "amend", "insert", "spec",
                            "requirements-review", "--reason", "v", "--feature", "x", "--root",
                            r["root"]], check=True, capture_output=True, env=ENV)
            return r
        return self.K.granted_repo(pre_grant=insert_review)

    def test_the_table(self):
        for phase in ("before", "after"):
            for cmd, args in ARGS.items():
                for who in ("Dana", "agent:x"):
                    with self.subTest(cmd=cmd, phase=phase, who=who):
                        r = self.repo(phase)
                        p = subprocess.run([sys.executable, TOOL, cmd, "--feature", "x",
                                            "--root", r["root"], "--by", who] + args,
                                           capture_output=True, text=True, env=ENV)
                        out = (p.stdout.strip().splitlines() or
                               p.stderr.strip().splitlines() or [""])[0]
                        if who.startswith("agent:"):
                            self.assertEqual(p.returncode, 2, out)
                            self.assertIn(REFUSED_AGENT, p.stderr)
                        else:
                            code, prefix = TABLE[(cmd, phase)]
                            self.assertEqual(p.returncode, code, out + p.stderr)
                            self.assertTrue(out.startswith(prefix), out)


if __name__ == "__main__":
    unittest.main()
