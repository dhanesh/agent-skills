#!/usr/bin/env python3
"""Doc tests for the planned-code note, the test-each-rule step and the recipe note forms
(bench-and-briefs R7): SKILL.md, README.md, references/spec-format.md and
references/unattended.md describe them, and the README has an entry for the version that
SKILL.md carries. The version is read from SKILL.md, so a bump needs no edit here.
Stdlib-only, offline, deterministic.

Run standalone:  python3 spec-first-planning/assets/test_planned_names_docs.py
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spec_to_tasks  # noqa: E402

NOTE_TAIL = ("which no tracked code holds yet and <requirement ids> name; once one is "
             "built, the checked rule fails this decision: add a [checked: <argv>] that "
             "holds after the merge, or write the names without backticks")


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised and case-folded, so a rewrapped line still matches."""
    return " ".join(text.split()).lower()


def skill_version():
    front = read("SKILL.md").split("\n---", 1)[0]
    m = re.search(r'(?m)^\s+version:\s*"([^"]+)"\s*$', front)
    return m.group(1) if m else None


class PlannedCodeNote(unittest.TestCase):
    def test_every_doc_names_the_note(self):
        for parts in (("SKILL.md",), ("README.md",), ("references", "spec-format.md"),
                      ("references", "unattended.md")):
            with self.subTest(doc="/".join(parts)):
                text = flat(read(*parts))
                self.assertIn("planned-code note", text)
                self.assertIn("no tracked code holds yet", text)
                self.assertIn("never both", text)

    def test_the_note_line_is_quoted_whole(self):
        for parts in (("SKILL.md",), ("references", "spec-format.md"),
                      ("references", "unattended.md")):
            with self.subTest(doc="/".join(parts)):
                self.assertIn(flat("NOTE: <decision id> cites <names>, " + NOTE_TAIL),
                              flat(read(*parts)))

    def test_the_note_text_matches_the_lint(self):
        # The docs quote the template that spec_lint.py fills in.
        with open(os.path.join(HERE, "spec_lint.py"), encoding="utf-8") as f:
            src = flat(f.read())
        self.assertIn(flat('cites %s, which no tracked code holds yet and %s name; once one is "'),
                      src)

    def test_the_note_is_not_a_fail(self):
        for parts in (("SKILL.md",), ("references", "spec-format.md"),
                      ("references", "unattended.md")):
            with self.subTest(doc="/".join(parts)):
                text = flat(read(*parts))
                self.assertRegex(text, r"(never|not) a fail")
                self.assertIn("survey", text)


class TestEachRuleStep(unittest.TestCase):
    def test_unattended_tells_the_planner_to_test_each_rule(self):
        text = flat(read("references", "unattended.md"))
        self.assertIn("test each new output rule", text)
        self.assertIn("real line and the real mode that motivated it", text)
        self.assertIn("record the result in the `## iterations` section", text)

    def test_the_step_comes_before_the_grant(self):
        text = read("references", "unattended.md")
        step = text.find("Test each new output rule first")
        summary = text.find("## The grant summary")
        write = text.find("write_grant.py", summary)
        self.assertGreaterEqual(summary, 0)
        self.assertGreater(step, summary)
        self.assertGreater(write, step)
        self.assertIn("before the grant", flat(text[step:step + 300]))


class RecipeNoteForms(unittest.TestCase):
    def setUp(self):
        self.text = flat(read("references", "unattended.md"))

    def test_prose_form(self):
        self.assertIn("the prose form", self.text)
        self.assertIn('"carries version 1.8.1."', self.text)
        self.assertIn('"11.8.1" and "1.8.1.1" are not 1.8.1', self.text)

    def test_own_folder_form(self):
        self.assertIn("the own-folder form", self.text)
        self.assertIn("`.claude/skills/<skill>/features/`", self.text)
        self.assertIn("even when its text does not name the skill", self.text)

    def test_old_pin_only_wording_is_gone(self):
        self.assertNotIn("holds the old version in either pin form and names the skill",
                         self.text)


class Version(unittest.TestCase):
    def test_skill_md_and_skill_version_agree(self):
        v = skill_version()
        self.assertIsNotNone(v, "SKILL.md frontmatter has no metadata.version")
        self.assertEqual(spec_to_tasks.SKILL_VERSION, v)

    def test_readme_has_an_entry_for_the_version(self):
        readme = read("README.md")
        self.assertGreaterEqual(readme.find("**%s.**" % skill_version()), 0)
        # the release that added the note: history, not a pin of the current version
        entry = readme.find("**2.15.0.**")
        self.assertGreaterEqual(entry, 0)
        self.assertIn("planned-code note", flat(readme[entry:entry + 2000]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
