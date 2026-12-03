#!/usr/bin/env python3
"""Doc tests for gate-plan (1.2.0, spec docs/factory/2026-12-03-forge-gate-plan-spec.md,
R5): SKILL.md, README.md and references/gate-plan.md name gate-plan, each finding line,
`--time`, `--cap`, the three limits (where is a prediction; head anchors are invisible;
timing is a lower bound) and that it approves nothing; SKILL.md carries version 1.4.0 (bumped by the --cmd docs, feedback-fixes R7);
and the BCP 14 register check passes for this skill when the repo's gate is present.
Stdlib-only, offline, deterministic.

Run standalone:  python3 verification-skill-forge/assets/test_gate_plan_docs.py
"""

import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REPO = os.path.dirname(SKILL)
sys.path.insert(0, HERE)
import gate_plan  # noqa: E402

VERSION = "1.4.0"
FINDINGS = (
    "FAIL: <task> declares <feature>, which has no feature file",
    "FAIL: <task> will have to prove <feature> (its where touches <anchor>); "
    "declare it or narrow where",
    "WARN: <task> has no where; touched features cannot be predicted",
    "TIME: <task>",
    "FAIL: <task> <command> did not finish inside <cap> s",
    "WARN: <task> <command> took <s> s, over 80% of the <cap> s cap",
    "WARN: <task> <command> not timed: it uses a {skill_dir} placeholder",
    "breaks the skill-contract command rule (C6)",
    "GATE_PLAN: PASS (<n> findings)",
    "GATE_PLAN: FAIL (<n> findings)",
)
LIMITS = (
    "where is a prediction",
    "head anchors are invisible",
    "timing is a lower bound",
)


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised and case-folded, so a rewrapped line still matches."""
    return " ".join(text.split()).lower()


def section(text, heading_re):
    """The body of the first heading matching heading_re, up to the next heading of the
    same or a higher level. A heading inside a ``` fence is example text, not a heading."""
    m = re.search(heading_re, text, re.MULTILINE)
    if not m:
        return None
    level = len(m.group(1))
    out, fenced = [], False
    for line in text[m.end():].split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,%d} " % level, line):
            break
        out.append(line)
    return "\n".join(out)


class ReferenceDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("references", "gate-plan.md")
        self.flat = flat(self.text)

    def test_names_the_command(self):
        self.assertIn("forge.py gate-plan", self.text)
        for flag in ("--root", "--base", "--time", "--cap"):
            self.assertIn(flag, self.text, "the reference does not name %s" % flag)

    def test_each_finding(self):
        for line in FINDINGS:
            self.assertIn(flat(line), self.flat, "the reference does not show %r" % line)

    def test_exit_codes(self):
        for code in ("exit 0", "exit 1", "exit 2"):
            self.assertIn(code, self.flat, "the reference does not name %r" % code)

    def test_default_cap_matches_code(self):
        self.assertIn("%g s" % gate_plan.DEFAULT_CAP, self.text)
        self.assertIn("VERIFY_TIMEOUT", self.text)

    def test_envelope_checks(self):
        self.assertIn("predicateType", self.text)
        self.assertIn("subject digest", self.flat)

    def test_time_refuses_intake_and_idea(self):
        self.assertIn("intake", self.flat)
        self.assertIn("idea", self.flat)
        self.assertIn("temporary clone", self.flat)

    def test_limits(self):
        for limit in LIMITS:
            self.assertIn(limit, self.flat, "the reference does not state %r" % limit)

    def test_approves_nothing(self):
        self.assertIn("approves nothing", self.flat)
        self.assertIn("blocks nothing", self.flat)


class SkillDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("SKILL.md")
        self.gate = section(self.text, r"^(##) Gate a plan before a run")

    def test_version(self):
        self.assertRegex(self.text, r'(?m)^  version: "%s"$' % re.escape(VERSION))

    def test_section(self):
        self.assertIsNotNone(self.gate, "SKILL.md has no '## Gate a plan before a run'")
        body = flat(self.gate)
        self.assertIn("forge gate-plan", body)
        for word in ("--time", "--cap", "fail:", "warn:", "gate_plan: pass", "approves nothing", "blocks nothing",
                     "intake", "idea", "factory-conductor", "lower bound"):
            self.assertIn(word.lower(), body, "the gate-plan section does not name %r" % word)
        self.assertIn("references/gate-plan.md", self.gate)

    def test_no_skill_relative_helper(self):
        self.assertNotRegex(self.gate or "", r"python3? assets/")


class ReadmeDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("README.md")

    def test_history(self):
        self.assertRegex(self.text, r"(?m)^- \*\*%s\.\*\*" % re.escape(VERSION))

    def test_names_gate_plan(self):
        self.assertIn("gate-plan", self.text)
        self.assertIn("approves nothing", flat(self.text))

    def test_layout(self):
        for name in ("assets/gate_plan.py", "test_gate_plan.py", "test_gate_plan_time.py",
                     "test_gate_plan_parity.py", "test_gate_plan_c6_parity.py",
                     "test_gate_plan_eval.py", "test_gate_plan_docs.py",
                     "references/gate-plan.md"):
            self.assertIn(name, self.text, "the README layout does not name %s" % name)
            # Every file the layout names exists.
            base = name if "/" in name else os.path.join("assets", name)
            self.assertTrue(os.path.isfile(os.path.join(SKILL, base)), base)


class Bcp14Register(unittest.TestCase):
    def test_register_passes_for_this_skill(self):
        script = os.path.join(REPO, "scripts", "gates", "bcp14_registry.py")
        if not os.path.isfile(script):
            self.skipTest("scripts/gates/bcp14_registry.py is not here (an installed skill)")
        r = subprocess.run([sys.executable, "-I", script, "--root", REPO],
                           capture_output=True, text=True, timeout=60)
        mine = [ln for ln in r.stdout.splitlines()
                if ln.startswith("FAIL:") and "verification-skill-forge" in ln]
        self.assertEqual(mine, [], "\n".join(mine))
        self.assertIn("BCP14_RESULT:", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
