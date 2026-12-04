#!/usr/bin/env python3
"""Doc tests for the feedback fixes (2.12.0, R6): SKILL.md, README.md and
references/spec-format.md each describe the staleness check, the [checked: <argv>]
decision hint and the version-pin check, and say to run each decision's checked command
with forge.py gate-plan --time --cmd; SKILL.md and SKILL_VERSION carry the current version, and the
lint rules the docs describe behave as described. Stdlib-only, offline, deterministic:
nothing here reads installed skills, and nothing runs the CLI.

Run standalone:  python3 spec-first-planning/assets/test_fixes_docs.py
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
import spec_to_tasks  # noqa: E402

VERSION = "2.15.0"
DOCS = (("SKILL.md",), ("README.md",), ("references", "spec-format.md"))


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised and case-folded, so a rewrapped line still matches."""
    return " ".join(text.split()).lower()


class ThreeChecksInEachDoc(unittest.TestCase):
    def check_doc(self, parts):
        name = "/".join(parts)
        text = flat(read(*parts))
        # The staleness check: its STALE line, its override variable and the default branch.
        self.assertIn("staleness check", text, "%s does not name the staleness check" % name)
        self.assertIn("stale:", text, "%s does not show the STALE: line" % name)
        self.assertIn("spec_lint_skill_roots", text, "%s does not name SPEC_LINT_SKILL_ROOTS" % name)
        self.assertIn("origin/main", text, "%s does not name the default-branch ref" % name)
        # The checked hint.
        self.assertIn("[checked: <argv>]", text, "%s does not name the [checked: <argv>] hint" % name)
        # The version-pin check.
        self.assertTrue("version-pin" in text, "%s does not name the version-pin check" % name)
        self.assertIn("[where: ...]", text, "%s does not say pins go in a where list" % name)
        # Run each checked command with gate-plan --time --cmd.
        self.assertIn("gate-plan --time --cmd", text,
                      "%s does not say to run checked commands with gate-plan --time --cmd" % name)

    def test_skill_md(self):
        self.check_doc(DOCS[0])

    def test_readme(self):
        self.check_doc(DOCS[1])

    def test_spec_format(self):
        self.check_doc(DOCS[2])


class SkillMdDetails(unittest.TestCase):
    def setUp(self):
        self.text = read("SKILL.md")

    def test_cmd_step_is_a_must_with_the_exit_code(self):
        t = flat(self.text)
        self.assertIn("you must run every decision's checked command this way and record "
                      "its exit code", t)
        self.assertIn('"$forge_dir/assets/forge.py" gate-plan --time --cmd', t)

    def test_stale_fails_only_unattended_and_refuses_the_grant(self):
        t = flat(self.text)
        self.assertIn("under `--unattended` the line is a fail", t)
        self.assertIn("`write_grant.py` refuses the grant", t)

    def test_checked_rule_matches_the_owner_ruling(self):
        # As shipped (owner ruling, T3 repair): code-shaped names only, not Markdown.
        t = flat(self.text)
        self.assertIn("code-shaped name", t)
        self.assertIn("not markdown", t)


class SpecFormatDetails(unittest.TestCase):
    def setUp(self):
        self.text = read("references", "spec-format.md")
        self.flat = flat(self.text)

    def test_decision_grammar_names_the_hint(self):
        m = re.search(r"\*\*Decision bullets\*\*(.*?)\n\n", self.text, re.DOTALL)
        self.assertIsNotNone(m)
        self.assertIn("[checked: <argv>]", m.group(1))
        self.assertIn("(source: ...)", m.group(1))

    def test_rules_5g_and_5h(self):
        self.assertIn("**the checked rule (5g).**", self.flat)
        self.assertIn("**the version-pin rule (5h).**", self.flat)
        self.assertIn("git grep -w -f", self.flat)
        self.assertIn("plain words and bare `--flags` are skipped", self.flat)

    def test_staleness_section_and_output(self):
        self.assertRegex(self.text, r"(?m)^### The staleness check")
        self.assertIn("one `stale: ...` line per older installed skill outside `--unattended`",
                      self.flat)
        self.assertIn("installed_check.py", self.text)


class VersionPins(unittest.TestCase):
    def test_skill_md_carries_version(self):
        front = read("SKILL.md").split("\n---", 1)[0]
        self.assertRegex(front, r'(?m)^\s+version:\s*"%s"\s*$' % re.escape(VERSION))

    def test_skill_version_constant(self):
        self.assertEqual(spec_to_tasks.SKILL_VERSION, VERSION)

    def test_readme_has_an_entry(self):
        self.assertIn("**%s.**" % VERSION, read("README.md"))


class HintParsesAsDocumented(unittest.TestCase):
    """The hint form the docs show parses: it ends the decision, after its source."""

    def test_hint_after_source_parses(self):
        text = ("- D1: Where? -> In `demo_tool.py` (source: owner) "
                "[checked: {python} demo_tool.py --self-test]")
        spec = spec_lint.parse_spec("# Spec: demo\n\n## Decisions\n\n%s\n" % text)
        self.assertEqual(len(spec["decisions"]), 1)
        self.assertEqual(spec["decisions"][0]["checked"], "{python} demo_tool.py --self-test")


if __name__ == "__main__":
    unittest.main()
