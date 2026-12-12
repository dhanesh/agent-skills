#!/usr/bin/env python3
"""The step contracts, the order check, the graph, the Lean export and the AI-DLC coverage
of workflow.py (workflow-file spec R23 to R26) — stdlib-only, offline, deterministic.

A broken built-in table (a template in the wrong order, a fact with two producers) is
tested by a subprocess that patches the table and then runs workflow.main, so the exit
code and the line are the CLI's own.

Run standalone:  python3 spec-first-planning/assets/test_workflow_graph.py
"""

import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import workflow as W  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
LEAN = os.path.join(REPO, "docs", "factory", "workflow-model", "FactoryPlan.lean")
README = os.path.join(REPO, "README.md")
LIFECYCLE = os.path.join(REPO, "docs", "research", "2026-12-11-agent-workflow-adherence",
                         "lifecycle_map.md")
ENV = dict(os.environ, SPEC_LINT_SKILL_ROOTS="", GIT_CONFIG_NOSYSTEM="1")


def template():
    return [{"id": x, "skill": k, "gate": True} for x, k in W.TEMPLATES["feature-unattended"]]


def repo():
    root = tempfile.mkdtemp()
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"],
                 ["config", "user.email", "t@x.invalid"],
                 ["commit", "-q", "--allow-empty", "-m", "base"]):
        subprocess.run(["git", "-C", root] + args, check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(HERE, "workflow.py"), "init", "--mode",
                    "unattended", "--template", "feature-unattended", "--spec", "docs/x.md",
                    "--root", root], check=True, capture_output=True, env=ENV)
    subprocess.run(["git", "-C", root, "switch", "-q", "-c", "factory/work"], check=True)
    return root


def patched(patch, *argv):
    """Run workflow.main(argv) after `patch` (Python source run with W bound)."""
    code = "\n".join([
        "import sys", "sys.path.insert(0, %r)" % HERE, "import workflow as W",
        textwrap.dedent(patch).strip(), "sys.exit(W.main(%r))" % (list(argv),)])
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=ENV)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


class OrderCheck(unittest.TestCase):
    """R23."""

    def test_the_template_and_the_lean_waived_runs_are_valid(self):
        for waivers in (set(), {"safety-net"}, {"verify-loop"}, {"security-baseline"}):
            with self.subTest(waivers=waivers):
                self.assertIsNone(W.order_problem(template(), waivers))

    def test_plan_before_verify_loop_stops_workflow_invalid_plan_testloop(self):
        root = repo()
        # the file was written from the real template, so re-init it under the patch
        code, out, err = patched("""
            t = list(W.TEMPLATES["feature-unattended"])
            i, j = [x for x, _ in t].index("verify-loop"), [x for x, _ in t].index("plan")
            t.insert(i, t.pop(j))
            W.TEMPLATES["feature-unattended"] = tuple(t)
            import json
            p = W.wf_path(%r, "x")
            wf = json.load(open(p))
            wf["steps"] = [{"id": a, "skill": k, "gate": True} for a, k in t]
            json.dump(wf, open(p, "w"))
        """ % root, "next", "--feature", "x", "--root", root)
        self.assertEqual((code, out), (3, "STOP: workflow-invalid plan testLoop"), err)

    def test_a_destroys_of_a_produced_fact_exits_2(self):
        root = repo()
        code, out, err = patched("""
            t = list(W.CONTRACT_TABLE)
            t[2] = t[2]._replace(destroys=("onWorkBranch",))
            W.CONTRACT_TABLE = tuple(t)
        """, "next", "--feature", "x", "--root", root)
        self.assertEqual(code, 2, out + err)
        self.assertIn("destroys onWorkBranch", err)

    def test_a_fact_with_two_producers_exits_2(self):
        root = repo()
        code, out, err = patched("""
            t = list(W.CONTRACT_TABLE)
            t[2] = t[2]._replace(provides=t[2].provides + ("onWorkBranch",))
            W.CONTRACT_TABLE = tuple(t)
        """, "next", "--feature", "x", "--root", root)
        self.assertEqual(code, 2, out + err)
        self.assertIn("two producers", err)

    def test_an_insert_that_breaks_the_order_exits_2(self):
        root = repo()
        p = subprocess.run([sys.executable, os.path.join(HERE, "workflow.py"), "amend",
                            "insert", "grant", "requirements-review", "--reason", "r",
                            "--feature", "x", "--root", root], capture_output=True, text=True,
                           env=ENV)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("breaks the step order: review-spec needs humanStart", p.stderr)

    def test_a_waiver_never_provides_the_waived_steps_facts(self):
        contracts, goal = W.effective_contracts(template(), {"safety-net"})
        provided = {f for c in contracts for f in c.provides}
        self.assertNotIn("regressionNet", provided)
        self.assertNotIn("regressionsCaught", provided)
        self.assertIn("netWaived", provided)
        self.assertEqual(goal, W.WAIVED_GOAL)

    def test_every_fact_has_one_kind(self):
        self.assertEqual(set(W.FACT_KINDS.values()), {"env", "assumed", "produced"})


class Graph(unittest.TestCase):
    """R24."""

    def setUp(self):
        self.pairs = W.step_contracts(template())
        self.waves = W.graph_waves(self.pairs)
        self.wave = {s: n for n, w in enumerate(self.waves) for s in w}

    def test_work_branch_and_spec_share_the_first_wave(self):
        self.assertEqual(set(self.waves[0]), {"work-branch", "spec"})

    def test_security_baseline_comes_after_work_branch(self):
        self.assertGreater(self.wave["security-baseline"], self.wave["work-branch"])

    def test_plan_and_safety_net_share_a_wave(self):
        self.assertEqual(self.wave["plan"], self.wave["safety-net"])

    def test_every_step_that_needs_the_human_comes_before_the_grant(self):
        human = [sid for sid, cs in self.pairs if sid != "grant"
                 and any("humanStart" in c.requires for c in cs)]
        self.assertTrue(human)
        for sid in human:
            self.assertLess(self.wave[sid], self.wave["grant"], sid)

    def test_the_cli_prints_edges_and_waves(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "workflow.py"), "graph",
                            "--root", REPO], capture_output=True, text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("WAVE: 1 work-branch spec", p.stdout.splitlines())
        self.assertIn("EDGE: spec -> grant humanStart", p.stdout.splitlines())

    def test_a_planted_cycle_exits_2_with_the_cycle(self):
        code, out, err = patched("""
            t = list(W.CONTRACT_TABLE)
            t[0] = t[0]._replace(requires=("specLinted",))
            t[2] = t[2]._replace(requires=t[2].requires + ("onWorkBranch",))
            W.CONTRACT_TABLE = tuple(t)
        """, "graph", "--root", REPO)
        self.assertEqual(code, 2, out + err)
        self.assertIn("cycle", err)
        self.assertIn("work-branch", err)


class LeanExport(unittest.TestCase):
    """R25."""

    @unittest.skipUnless(os.path.isfile(LEAN), "no FactoryPlan.lean outside the repository")
    def test_the_export_equals_the_committed_lean_block(self):
        with open(LEAN, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(W.lean_splice(text), text,
                         "run workflow.py lean-export --file %s --root ." % LEAN)

    @unittest.skipUnless(os.path.isfile(LEAN), "no FactoryPlan.lean outside the repository")
    def test_a_changed_step_fails_the_comparison(self):
        with open(LEAN, encoding="utf-8") as f:
            text = f.read()
        old = W.CONTRACT_TABLE
        try:
            t = list(old)
            t[1] = t[1]._replace(provides=("specWritten", "specLinted"))
            W.CONTRACT_TABLE = tuple(t)
            self.assertNotEqual(W.lean_splice(text), text)
        finally:
            W.CONTRACT_TABLE = old

    @unittest.skipUnless(os.path.isfile(LEAN), "no FactoryPlan.lean outside the repository")
    def test_the_counterfactual_contracts_stay_outside_the_markers(self):
        with open(LEAN, encoding="utf-8") as f:
            text = f.read()
        block = text.split(W.LEAN_BEGIN)[1].split(W.LEAN_END)[0]
        for name in ("sVerifyLoopCI", "sPlanNoSuite", "sVerifySkillOld", "templateI5",
                     "templateI6"):
            self.assertNotIn(name, block)
            self.assertIn("def %s" % name, text)

    def test_the_valid_template_has_no_unused_fact(self):
        self.assertEqual(W.unused_facts(template()), [])

    def test_a_fact_nothing_needs_is_reported(self):
        old = W.CONTRACT_TABLE
        try:
            t = list(old)
            W.FACT_KINDS["extraFact"] = "produced"
            t[0] = t[0]._replace(provides=t[0].provides + ("extraFact",))
            W.CONTRACT_TABLE = tuple(t)
            self.assertEqual(W.unused_facts(template()), ["UNUSED: work-branch extraFact"])
        finally:
            W.CONTRACT_TABLE = old
            W.FACT_KINDS.pop("extraFact", None)


class Coverage(unittest.TestCase):
    """R26."""

    def test_every_always_stage_names_steps_or_gap(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "workflow.py"), "coverage",
                            "--root", REPO], capture_output=True, text=True, env=ENV)
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = p.stdout.splitlines()
        self.assertEqual(len(lines), len(W.AIDLC_ALWAYS))
        for (sid, name), line in zip(W.AIDLC_ALWAYS, lines):
            self.assertTrue(line.startswith("COVERAGE: %s %s: " % (sid, name)), line)
            self.assertTrue(line.split(": ", 2)[2].strip(), line)

    def test_an_unknown_aidlc_tag_fails(self):
        bad = dict(W.STEP_TAGS, plan=("Design / plan", ("9.9",)))
        self.assertEqual(W.tag_problems(bad), ["step plan: aidlc '9.9' is not an AI-DLC stage id"])
        self.assertEqual(W.tag_problems(), [])
        code, out, err = patched("""
            W.STEP_TAGS["plan"] = ("Design / plan", ("9.9",))
        """, "coverage", "--root", REPO)
        self.assertEqual(code, 2, out + err)

    def test_every_registry_step_has_tags(self):
        steps = {x for x, _ in W.TEMPLATES["feature-unattended"]}
        steps |= {e["step"] for e in W.REGISTRY.values() if e.get("step")}
        self.assertEqual(sorted(steps - set(W.STEP_TAGS)), [])

    @unittest.skipUnless(os.path.isfile(README) and os.path.isfile(LIFECYCLE),
                         "the vocabularies' sources are in the repository only")
    def test_the_vocabularies_match_their_sources(self):
        with open(README, encoding="utf-8") as f:
            readme = f.read()
        table = readme.split("### Which skills cover which stage")[1].split("\n### ")[0]
        stages = [r.split("|")[1].strip() for r in table.splitlines()
                  if r.startswith("|") and not r.startswith("|---")][1:]
        self.assertEqual(tuple(stages), W.REPO_STAGES)
        with open(LIFECYCLE, encoding="utf-8") as f:
            rows = re.findall(r"^\| (\d\.\d) ([^|]+?) \| (ALWAYS|CONDITIONAL) \|", f.read(), re.M)
        self.assertEqual(tuple(r[0] for r in rows), W.AIDLC_STAGES)
        self.assertEqual(tuple((r[0], r[1]) for r in rows if r[2] == "ALWAYS"), W.AIDLC_ALWAYS)


if __name__ == "__main__":
    unittest.main()
