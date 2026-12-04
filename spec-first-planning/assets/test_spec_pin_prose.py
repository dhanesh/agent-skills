#!/usr/bin/env python3
"""Unit tests for the prose and own-folder recipe pins of spec_lint's rule 5h (R3).

When a requirement bumps a skill's version, a tracked recipe (a file under a
`.claude/skills/*/features/` directory) prints one PIN-RECIPE line when it holds the
current version as a quoted pin, an escaped pin or in prose (the plain dotted version
with no digit or dot on either side), and either names the skill's directory or sits
under `.claude/skills/<skill>/features/` for that same name. A recipe line is never a
FAIL (INV1).

The tests read the scratch skill's version from its SKILL.md and build every version
string from it, so this file pins no version.

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_pin_prose.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
from test_spec_pins import Repo, bump_req, fails, spec_with  # noqa: E402

NAMED = ".claude/skills/x/features/scratch-tool.md"   # names the skill in its text
OWN = ".claude/skills/scratch/features/tool.md"        # the skill's own folder


def recipe_lines(result):
    return [ln for ln in result.stdout.splitlines() if ln.startswith("PIN-RECIPE:")]


class ProseRecipeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name)
        self.v = spec_lint.skill_md_version(
            os.path.join(self.r.repo, "scratch", "SKILL.md"))
        self.assertIsNotNone(self.v)
        parts = self.v.split(".")
        target = ".".join([parts[0], str(int(parts[1]) + 1)] + parts[2:])
        # The base Repo pins the version in test_tool.py; keep it out of the way.
        self.r.write("scratch/assets/test_tool.py", "VERSION = None\n")
        self.bump = spec_with(bump_req("scratch/SKILL.md", target))

    def tearDown(self):
        self._tmp.cleanup()

    def note(self, rel):
        return ('PIN-RECIPE: %s pins "%s" for scratch; recipes are owner edits: '
                "ask the owner to update it" % (rel, self.v))

    def lint(self):
        return self.r.lint(self.bump, "--unattended")

    def assertPass(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fails(r), [])
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_proof_prose_and_own_folder_two_lines_and_pass(self):
        # R3's proof: one recipe names the skill and says the version in prose; one
        # sits in the skill's own folder and does not name it; one says a longer
        # version (a digit in front) and gets no line.
        self.r.write(NAMED, "The scratch skill carries version %s today\n" % self.v)
        self.r.write(OWN, "This tool carries version %s today\n" % self.v)
        self.r.write(".claude/skills/x/features/longer.md",
                     "The scratch skill carries version 1%s today\n" % self.v)
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [self.note(OWN), self.note(NAMED)])

    def test_own_folder_quoted_and_escaped_forms(self):
        quoted = '%s: "%s"\n' % ("version", self.v)
        escaped = "grep -E 'version: \"%s\"'\n" % self.v.replace(".", "\\.")
        self.r.write(".claude/skills/scratch/features/a.md", quoted)
        self.r.write(".claude/skills/scratch/features/b.md", escaped)
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [
            self.note(".claude/skills/scratch/features/a.md"),
            self.note(".claude/skills/scratch/features/b.md")])

    def test_prose_needs_no_digit_or_dot_on_either_side(self):
        for i, text in enumerate(["version 1%s here" % self.v,      # digit before
                                  "version %s1 here" % self.v,      # digit after
                                  "version %s.1 here" % self.v,     # dot after
                                  "version 0.%s here" % self.v]):   # dot before
            self.r.write(".claude/skills/scratch/features/n%d.md" % i, text + "\n")
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [])

    def test_sentence_end_full_stop_counts_beside_longer_versions(self):
        # A full stop that ends a sentence still counts; a longer version does not.
        end = ".claude/skills/scratch/features/end.md"
        self.r.write(end, "This tool carries version %s.\n" % self.v)
        self.r.write(".claude/skills/scratch/features/lead.md",
                     "This tool carries version 1%s.\n" % self.v)
        self.r.write(".claude/skills/scratch/features/tail.md",
                     "This tool carries version %s.1\n" % self.v)
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [self.note(end)])

    def test_prose_on_word_and_quote_boundaries(self):
        for i, text in enumerate(["v%s" % self.v, "(%s)" % self.v, "`%s`" % self.v]):
            rel = ".claude/skills/scratch/features/w%d.md" % i
            self.r.write(rel, "scratch " + text + "\n")
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(len(recipe_lines(r)), 3)

    def test_other_skill_folder_without_name_gives_no_line(self):
        self.r.write(".claude/skills/other/features/tool.md",
                     "This tool carries version %s today\n" % self.v)
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [])

    def test_own_folder_without_version_gives_no_line(self):
        self.r.write(OWN, "This tool has no version in it\n")
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [])

    def test_one_line_per_recipe_with_every_form(self):
        self.r.write(OWN, 'scratch %s, "%s", "%s"\n'
                     % (self.v, self.v, self.v.replace(".", "\\.")))
        r = self.lint()
        self.assertPass(r)
        self.assertEqual(recipe_lines(r), [self.note(OWN)])

    def test_prose_in_a_skill_file_is_not_a_fail(self):
        # NA PinForm.prose x skillfile: prose in a skill file stays out of the FAIL rule.
        self.r.write("scratch/README.md", "This skill is at version %s\n" % self.v)
        r = self.lint()
        self.assertPass(r)

    def test_prose_regex_unit(self):
        rx = spec_lint.prose_regex(self.v)
        self.assertTrue(rx.search("at %s now" % self.v))
        self.assertFalse(rx.search("at 1%s now" % self.v))
        self.assertFalse(rx.search("at %s.4 now" % self.v))
        self.assertTrue(rx.search("at %s." % self.v))
        self.assertTrue(rx.search("at %s. Next" % self.v))
        self.assertFalse(rx.search("at %s now" % self.v.replace(".", "x")))


if __name__ == "__main__":
    unittest.main()
