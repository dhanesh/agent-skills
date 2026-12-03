#!/usr/bin/env python3
"""Unit tests for spec_lint's version-pin rule (5h, --unattended, CLI only).

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_pins.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
import test_spec_lint  # noqa: E402  (FULL: a spec that is clean under --unattended)

SPEC_LINT = os.path.join(HERE, "spec_lint.py")
BASE_REQ = ("- R1: The export must include every row. [feature: export-download] "
            "[proof: the downloaded CSV lists every seeded row] [parallel-safe]")
assert BASE_REQ in test_spec_lint.FULL

SKILL_MD = """---
name: scratch
description: A scratch skill.
metadata:
  author: t
  version: "%s"
---

# Scratch
"""


def bump_req(where, target="1.3.0"):
    return BASE_REQ.replace(
        "The export must include every row.",
        "The export must include every row; scratch `SKILL.md` must carry %s and every "
        "pin of the old version must move with it. [where: %s]" % (target, where))


def spec_with(req):
    return test_spec_lint.FULL.replace(BASE_REQ, req)


class Repo:
    """A scratch git repository holding a scratch skill, a spec and a fake HOME."""

    def __init__(self, tmp, version="1.2.0"):
        self.repo = os.path.join(tmp, "repo")
        self.home = os.path.join(tmp, "home")
        os.makedirs(self.repo)
        os.makedirs(self.home)
        self.env = dict(os.environ, HOME=self.home, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                        SPEC_LINT_SKILL_ROOTS="")
        self.git("init", "-q")
        self.spec = os.path.join(self.repo, "docs", "spec.md")
        self.write("scratch/SKILL.md", SKILL_MD % version)
        self.write("scratch/assets/tool.py", "print('hello')\n")
        self.write("scratch/assets/test_tool.py", 'VERSION = "%s"\n' % version)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, env=self.env,
                       capture_output=True)

    def write(self, rel, text, track=True):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        if track:
            self.git("add", rel)
            self.git("commit", "-q", "--allow-empty", "-m", rel)

    def lint(self, text, *flags):
        self.write("docs/spec.md", text)
        return subprocess.run([sys.executable, SPEC_LINT, *flags, self.spec],
                              capture_output=True, text=True, env=self.env, cwd=self.repo)


def fails(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]


class PinRuleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_proof_fail_then_list_then_already_bumped(self):
        # 1. The test file pins the old version and is in no where list: FAIL.
        r = self.r.lint(spec_with(bump_req("scratch/SKILL.md")), "--unattended")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        got = fails(r)
        self.assertEqual(len(got), 1, got)
        self.assertIn("R1 bumps scratch/SKILL.md from 1.2.0 to 1.3.0", got[0])
        self.assertIn('pin "1.2.0"', got[0])
        self.assertIn("scratch/assets/test_tool.py", got[0])
        self.assertNotIn("tool.py,", got[0])
        self.assertIn("add each to R1's where list", got[0])
        self.assertIn("LINT_RESULT: FAIL (1 issue(s), mode=unattended)", r.stdout)
        # 2. Listed in the where list: PASS.
        r = self.r.lint(spec_with(bump_req(
            "scratch/SKILL.md, scratch/assets/test_tool.py")), "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LINT_RESULT: PASS", r.stdout)
        # 3. The skill already carries the new version: no finding, pins or not.
        self.r.write("scratch/SKILL.md", SKILL_MD % "1.3.0")
        self.r.write("scratch/assets/test_tool.py", 'VERSION = "1.3.0"\n')
        r = self.r.lint(spec_with(bump_req("scratch/SKILL.md")), "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fails(r), [])

    def test_names_each_file_including_untracked_and_single_quotes(self):
        self.r.write("scratch/references/notes.txt", "pinned at '1.2.0' here\n")
        self.r.write("scratch/assets/new_check.py", "V = '1.2.0'\n", track=False)
        self.r.write("other/assets/test_other.py", 'V = "1.2.0"\n')  # another skill
        self.r.write("scratch/assets/bare.py", "V = 1.2.0  # not quoted\n")
        self.r.write("scratch/assets/longer.py", 'V = "11.2.0"; W = "1.2.01"\n')
        r = self.r.lint(spec_with(bump_req("scratch/SKILL.md")), "--unattended")
        (got,) = fails(r)
        self.assertIn("3 file(s) under scratch/", got)
        self.assertIn("scratch/assets/new_check.py, scratch/assets/test_tool.py, "
                      "scratch/references/notes.txt;", got)
        for absent in ("other/", "bare.py", "longer.py"):
            self.assertNotIn(absent, got)

    def test_where_list_of_another_requirement_counts(self):
        req2 = ("- R2: The export must name its columns. "
                "[where: scratch/assets/test_tool.py]")
        text = spec_with(bump_req("scratch/SKILL.md") + "\n" + req2)
        text = text.replace("## Acceptance criteria\n",
                            "## Acceptance criteria\n- R2: columns named. "
                            "[cmd: {python} -m pytest -k cols]\n", 1)
        issues = spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec)
        self.assertEqual(issues, [])

    def test_older_or_equal_target_and_unparsable_give_nothing(self):
        for target in ("1.2.0", "1.1.9", "1.2"):
            text = spec_with(bump_req("scratch/SKILL.md", target))
            self.assertEqual(
                spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec), [],
                target)
        self.r.write("scratch/SKILL.md", SKILL_MD % "next")
        text = spec_with(bump_req("scratch/SKILL.md"))
        self.assertEqual(
            spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec), [])

    def test_numeric_compare(self):
        r = Repo(os.path.join(self._tmp.name, "n"), version="2.9.0")
        text = spec_with(bump_req("scratch/SKILL.md", "2.10.0"))
        r.write("docs/spec.md", text)
        (issue,) = spec_lint.version_pin_issues(spec_lint.parse_spec(text), r.spec)
        self.assertIn("from 2.9.0 to 2.10.0", issue)

    def test_no_bump_text_or_no_skill_md_in_where(self):
        no_text = BASE_REQ.replace("every row.", "every row. [where: scratch/SKILL.md]")
        no_md = bump_req("scratch/assets/tool.py")
        for req in (BASE_REQ, no_text, no_md):
            spec = spec_lint.parse_spec(spec_with(req))
            self.assertEqual(spec_lint.version_pin_issues(spec, self.r.spec), [], req)

    def test_attended_modes_and_text_api_run_no_pin_rule(self):
        text = spec_with(bump_req("scratch/SKILL.md"))
        for flags in ((), ("--converged",)):
            r = self.r.lint(text, *flags)
            self.assertEqual(fails(r), [], (flags, r.stdout))
        self.assertEqual(spec_lint.lint(text, "unattended"), [])

    def test_spec_outside_git_gives_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "spec.md")
            text = spec_with(bump_req("scratch/SKILL.md"))
            self.assertEqual(
                spec_lint.version_pin_issues(spec_lint.parse_spec(text), path), [])


class HelperTests(unittest.TestCase):
    def test_where_paths(self):
        self.assertEqual(spec_lint.where_paths(
            "x [where: a/SKILL.md, `./b/c.py` ,] y [where: d]"),
            ["a/SKILL.md", "b/c.py", "d"])


if __name__ == "__main__":
    unittest.main()
