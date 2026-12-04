#!/usr/bin/env python3
"""Unit tests for the recipe pins of spec_lint's version-pin rule (5h, R3).

A recipe is a tracked file under a `.claude/skills/*/features/` directory. Recipes are
owner edits, so when a requirement bumps a skill's version, a recipe that holds the
current version in either pin form of R2 and contains the skill's directory name prints
one PIN-RECIPE line, and the lint still passes (INV1: a recipe pin never fails).

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_pin_recipes.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
from test_spec_pins import Repo, bump_req, fails, spec_with  # noqa: E402

RECIPE = ".claude/skills/x/features/scratch-tool.md"
NOTE = ('PIN-RECIPE: %s pins "1.0.0" for scratch; recipes are owner edits: '
        "ask the owner to update it")
QUOTED = 'The scratch skill carries `version: "1.0.0"`.\n'
ESCAPED = 'Check: grep -E \'version: "1\\.0\\.0"\' scratch/SKILL.md\n'


def recipe_lines(result):
    return [ln for ln in result.stdout.splitlines() if ln.startswith("PIN-RECIPE:")]


class RecipePinTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name, version="1.0.0")
        # The base Repo pins the version in test_tool.py; keep it out of the way.
        self.r.write("scratch/assets/test_tool.py", "VERSION = None\n")
        self.bump = spec_with(bump_req("scratch/SKILL.md", "1.1.0"))

    def tearDown(self):
        self._tmp.cleanup()

    def lint(self, text=None, *flags):
        return self.r.lint(self.bump if text is None else text, *(flags or ("--unattended",)))

    def test_proof_one_recipe_line_and_pass(self):
        # R3's proof: a scratch recipe pins the old version and names the skill.
        self.r.write(RECIPE, QUOTED)
        r = self.lint()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(recipe_lines(r), [NOTE % RECIPE])
        self.assertEqual(fails(r), [])
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_escaped_form_is_a_recipe_pin(self):
        self.r.write(RECIPE, ESCAPED)
        r = self.lint()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(recipe_lines(r), [NOTE % RECIPE])

    def test_recipe_without_skill_name_gives_no_line(self):
        self.r.write(RECIPE, 'Some other tool carries "1.0.0".\n')
        r = self.lint()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(recipe_lines(r), [])

    def test_no_pin_or_not_a_recipe_gives_no_line(self):
        # Neither a pin nor the prose form: a longer dotted version (R3).
        self.r.write(RECIPE, "The scratch skill carries version 1.0.0.1 (not quoted).\n")
        self.r.write(".claude/skills/x/notes.md", QUOTED)          # not under features/
        self.r.write("docs/features/scratch.md", QUOTED)           # not under .claude/skills
        self.r.write(".claude/skills/x/features/other.md", QUOTED, track=False)  # untracked
        r = self.lint()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(recipe_lines(r), [])

    def test_each_recipe_named_once_in_path_order(self):
        second = ".claude/skills/y/features/deep/a.md"
        self.r.write(RECIPE, QUOTED + ESCAPED)
        self.r.write(second, QUOTED)
        r = self.lint()
        self.assertEqual(recipe_lines(r), [NOTE % RECIPE, NOTE % second])

    def test_no_bump_gives_no_line(self):
        self.r.write(RECIPE, QUOTED)
        # Target not newer than the current version: no bump, no line.
        r = self.lint(spec_with(bump_req("scratch/SKILL.md", "1.0.0")))
        self.assertEqual(recipe_lines(r), [])
        # A spec with no bump at all.
        r = self.lint(spec_with(bump_req("scratch/SKILL.md", "1.1.0")).replace(
            "scratch `SKILL.md` must carry 1.1.0", "scratch must stay as it is"))
        self.assertEqual(recipe_lines(r), [])

    def test_attended_modes_print_no_line(self):
        self.r.write(RECIPE, QUOTED)
        for flags in ((), ("--converged",)):
            r = self.r.lint(self.bump, *flags)
            self.assertEqual(recipe_lines(r), [], flags)

    def test_recipe_inside_bumped_skill_never_fails(self):
        # INV1: a skill that lives under .claude/skills/ has its recipes under its own
        # directory; they print PIN-RECIPE and are not a FAIL of the pin rule.
        with open(os.path.join(self.r.repo, "scratch/SKILL.md"), encoding="utf-8") as f:
            self.r.write(".claude/skills/scratch/SKILL.md", f.read())
        recipe = ".claude/skills/scratch/features/tool.md"
        self.r.write(recipe, QUOTED)
        r = self.lint(spec_with(bump_req(".claude/skills/scratch/SKILL.md", "1.1.0")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fails(r), [])
        self.assertEqual(recipe_lines(r), [NOTE % recipe])

    def test_skill_file_pin_still_fails_beside_recipe(self):
        # R2 is unchanged: a pin in a skill file fails; the recipe still only notes.
        self.r.write(RECIPE, QUOTED)
        self.r.write("scratch/assets/test_pin.py", 'V = "1.0.0"\n')
        r = self.lint()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        (got,) = fails(r)
        self.assertIn("scratch/assets/test_pin.py;", got)
        self.assertNotIn("features", got)
        self.assertEqual(recipe_lines(r), [NOTE % RECIPE])
        self.assertIn("LINT_RESULT: FAIL (1 issue(s), mode=unattended)", r.stdout)

    def test_survey_does_not_count_recipe_lines(self):
        self.r.write(RECIPE, QUOTED)
        self.r.write("docs/spec.md", self.bump)
        out = subprocess.run(
            [sys.executable, os.path.join(HERE, "spec_lint.py"), "--survey",
             "--unattended", self.r.repo], capture_output=True, text=True, env=self.r.env)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("SURVEY_RESULT: 1 spec(s), 0 with findings, 0 line(s)", out.stdout)

    def test_function_outside_git_is_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "spec.md")
            self.assertEqual(spec_lint.recipe_pin_notes(spec_lint.parse_spec(self.bump), p),
                             [])


if __name__ == "__main__":
    unittest.main()
