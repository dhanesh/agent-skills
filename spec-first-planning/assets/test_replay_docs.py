#!/usr/bin/env python3
"""Doc tests for the replay, pin and plan-field guardrails (2.13.0, R8): SKILL.md,
README.md, references/spec-format.md and references/unattended.md each describe
`--survey` and the replay rule, the escaped pin form, the PIN-RECIPE line, the
default-branch order, the `critical` list and the field registry, and say to give every
decision that claims something about existing code a `[checked: <argv>]` command, with or without
backticks. SKILL.md and SKILL_VERSION carry the current version, and the behaviour the docs describe
matches the code. Stdlib-only, offline, deterministic: nothing here reads installed
skills, and nothing runs the CLI.

Run standalone:  python3 spec-first-planning/assets/test_replay_docs.py
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import installed_check  # noqa: E402
import spec_lint  # noqa: E402
import spec_to_tasks  # noqa: E402

VERSION = "2.19.0"
DOCS = (("SKILL.md",), ("README.md",), ("references", "spec-format.md"),
        ("references", "unattended.md"))
REGISTRY_URL = ("https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/"
                "task-plan-fields.md")
BRANCH_ORDER = "`origin/main`, `main`, `origin/master` and `master`"
GATE_FIELDS = ("`verification`", "`tasks[].cells`", "`tasks[].min_tier`", "`tasks[].clauses`")


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised and case-folded, so a rewrapped line still matches."""
    return " ".join(text.split()).lower()


class EachDocNamesEachItem(unittest.TestCase):
    """The 4 x 7 matrix: every doc names every new item."""

    def check(self, parts):
        name = "/".join(parts)
        t = flat(read(*parts))
        # --survey and the replay rule of D2.
        self.assertIn("--survey", t, "%s does not name --survey" % name)
        self.assertIn("survey_result:", t, "%s does not show the SURVEY_RESULT: line" % name)
        self.assertIn("compares the survey on the base and on the head", t,
                      "%s does not state the replay rule (survey on base and head)" % name)
        self.assertIn("before a release of the planner", t,
                      "%s does not say when to run the survey" % name)
        # The escaped pin form.
        self.assertIn("escaped pin form", t, "%s does not name the escaped pin form" % name)
        self.assertIn("`\\.` or `\\\\.`", t, "%s does not show the escaped dot forms" % name)
        # The PIN-RECIPE line.
        self.assertIn("pin-recipe: <file> pins", t, "%s does not show the PIN-RECIPE line" % name)
        self.assertIn("recipes are owner edits", t, "%s does not say recipes are owner edits" % name)
        # The default-branch order, and no stale two-ref text.
        self.assertIn("origin/head", t, "%s does not name origin/HEAD" % name)
        self.assertIn(flat(BRANCH_ORDER), t, "%s does not give the default-branch order" % name)
        self.assertNotIn("`origin/main`, else `main`", t,
                         "%s still says the default branch is origin/main, else main" % name)
        # The critical list.
        self.assertIn("`critical`", t, "%s does not name the critical list" % name)
        for field in GATE_FIELDS:
            self.assertIn(field, t, "%s does not name gate field %s" % (name, field))
        # The field registry.
        self.assertIn(REGISTRY_URL, t, "%s does not link the field registry" % name)
        # Check every claim about code.
        self.assertIn("with or without backticks", t,
                      "%s does not say to check claims with or without backticks" % name)
        self.assertIn("`-- <file>`", t, "%s does not say to give the argv a pathspec" % name)

    def test_skill_md(self):
        self.check(DOCS[0])

    def test_readme(self):
        self.check(DOCS[1])

    def test_spec_format(self):
        self.check(DOCS[2])

    def test_unattended(self):
        self.check(DOCS[3])


class SkillMdDetails(unittest.TestCase):
    def test_checked_rule_is_a_must_with_its_reason(self):
        t = flat(read("SKILL.md"))
        self.assertIn("you must give every decision that claims something about existing code a "
                      "`[checked: <argv>]` command, with or without backticks, because", t)

    def test_recipes_are_not_edited(self):
        t = flat(read("SKILL.md"))
        self.assertIn("do not edit the recipe", t)


class SpecFormatDetails(unittest.TestCase):
    def setUp(self):
        self.text = read("references", "spec-format.md")

    def test_survey_section(self):
        self.assertRegex(self.text, r"(?m)^### The survey \(`--survey <root>`, 2\.13\.0\)")
        self.assertIn("SURVEY: <path>: <line>", self.text)

    def test_recipe_line_verbatim(self):
        self.assertIn('PIN-RECIPE: <file> pins "<old>" for <skill>; recipes are owner edits: '
                      "ask the owner to update it", self.text)

    def test_output_lists_pin_recipe(self):
        self.assertIn("one `pin-recipe: ...` line per recipe pin", flat(self.text))


class DocsMatchCode(unittest.TestCase):
    """What the docs say is what the code does."""

    def test_branch_order_matches_installed_check(self):
        self.assertEqual(installed_check.ORIGIN_HEAD, "refs/remotes/origin/HEAD")
        self.assertEqual(installed_check.REFS, ("origin/main", "main", "origin/master", "master"))

    def test_critical_fields_match(self):
        self.assertEqual(tuple("`%s`" % f for f in spec_to_tasks.CRITICAL_FIELDS), GATE_FIELDS)

    def test_survey_headings_match(self):
        self.assertEqual(spec_lint.SURVEY_HEADINGS,
                         ("## Requirements", "## Acceptance criteria", "## Required truths",
                          "## Decisions"))

    def test_escaped_pin_form_matches(self):
        pin = spec_lint.pin_regex("1.4.0")
        for text in ('"1.4.0"', '"1\\.4\\.0"', "'1\\\\.4\\\\.0'"):
            self.assertTrue(pin.search(text), text)
        self.assertFalse(pin.search('"11.4.0"'))


class VersionPins(unittest.TestCase):
    def test_skill_md_carries_version(self):
        front = read("SKILL.md").split("\n---", 1)[0]
        self.assertRegex(front, r'(?m)^\s+version:\s*"%s"\s*$' % re.escape(VERSION))

    def test_skill_version_constant(self):
        self.assertEqual(spec_to_tasks.SKILL_VERSION, VERSION)

    def test_readme_has_an_entry(self):
        self.assertIn("**%s.**" % VERSION, read("README.md"))


if __name__ == "__main__":
    unittest.main()
