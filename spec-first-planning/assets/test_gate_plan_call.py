#!/usr/bin/env python3
"""Doc tests for the gate-plan call (2.10.0): the `## Unattended mode` section of SKILL.md
tells the planner to run verification-skill-forge's `forge.py gate-plan` on the plan
envelope before the grant summary, to fix every FAIL first, to pass `--time` for a plain
plan and report the slowest command, to write "not timed" for an intake or idea plan, and
to write the not-installed line when forge is missing. SKILL.md and SKILL_VERSION carry
the current version (2.12.0). Stdlib-only, offline, deterministic.

Run standalone:  python3 spec-first-planning/assets/test_gate_plan_call.py
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spec_to_tasks  # noqa: E402

VERSION = "2.12.0"
NOT_INSTALLED = "gate-plan not run: verification-skill-forge is not installed"


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised, so a rewrapped line still matches."""
    return " ".join(text.split())


def unattended(text):
    """The body of `## Unattended mode`, up to the next level-2 heading."""
    m = re.search(r"^## Unattended mode\s*$", text, re.MULTILINE)
    if not m:
        return None
    rest = text[m.end():]
    n = re.search(r"^## ", rest, re.MULTILINE)
    return rest[:n.start()] if n else rest


class GatePlanCall(unittest.TestCase):
    def setUp(self):
        self.text = read("SKILL.md")
        body = unattended(self.text)
        self.assertIsNotNone(body, "SKILL.md has no ## Unattended mode section")
        self.body = flat(body)

    def test_forge_located_like_skill_dir(self):
        self.assertIn("FORGE_DIR", self.body)
        self.assertIn('"$FORGE_DIR/assets/forge.py" gate-plan', self.body)
        self.assertIn("--root <repo>", self.body)

    def test_gate_plan_before_grant_summary(self):
        call = self.body.find("forge.py\" gate-plan")
        summary = self.body.find("show the grant summary")
        grant = self.body.find("write_grant.py")
        self.assertNotEqual(call, -1, "no gate-plan call in the unattended section")
        self.assertNotEqual(summary, -1)
        self.assertLess(call, grant, "gate-plan comes after write_grant.py")
        self.assertRegex(self.body, r"[Bb]efore you show the grant summary, run "
                                    r"verification-skill-forge's gate-plan")

    def test_fix_every_fail_first(self):
        self.assertRegex(self.body, r"MUST fix every `FAIL:` line")

    def test_time_for_plain_plan_and_slowest_reported(self):
        self.assertIn("--time", self.body)
        self.assertRegex(self.body, r"not from intake or an idea, pass `--time`")
        self.assertRegex(self.body, r"slowest `TIME:` line")
        self.assertRegex(self.body, r"in the grant summary")

    def test_not_timed_for_intake_and_idea(self):
        self.assertRegex(self.body, r"intake or idea plan, you MUST NOT pass `--time`")
        self.assertIn('"not timed"', self.body)

    def test_not_installed_line(self):
        self.assertIn('"%s"' % NOT_INSTALLED, self.body)

    def test_advisory_only(self):
        self.assertRegex(self.body, r"gate-plan approves nothing")

    def test_summary_lists_gate_plan_result(self):
        ref = flat(read("references", "unattended.md"))
        m = re.search(r"## The grant summary(.*?)## answers\.json", ref)
        self.assertIsNotNone(m)
        self.assertIn("gate-plan", m.group(1))


class Version(unittest.TestCase):
    def test_skill_md_version(self):
        front = read("SKILL.md").split("\n---", 1)[0]
        self.assertRegex(front, r'(?m)^\s+version:\s*"%s"\s*$' % re.escape(VERSION))

    def test_spec_to_tasks_version(self):
        self.assertEqual(spec_to_tasks.SKILL_VERSION, VERSION)


if __name__ == "__main__":
    unittest.main()
