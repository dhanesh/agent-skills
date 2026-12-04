#!/usr/bin/env python3
"""Unit tests for the scope of spec_lint's version-pin rule (R2 of the pins-and-monitor
spec).

A file under a bumped skill that pins the current version passes only when the bumping
requirement's own [where: ...] list names it. When only another requirement's where list
names it, the rule fails with the same text as a file in no where list ("add each to
R<n>'s where list"), because the bumping task moves the version and must move the pin.

The tests pin no version string: the scratch skill takes the version that
spec-first-planning's own SKILL.md holds now, and the bump target is one minor version
past it.

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_pin_scope.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
from test_spec_pins import Repo, bump_req, fails, spec_with  # noqa: E402

# The version spec-first-planning carries now, read from its SKILL.md.
CURRENT = spec_lint.skill_md_version(os.path.join(os.path.dirname(HERE), "SKILL.md"))
assert spec_lint._dotted(CURRENT), "spec-first-planning/SKILL.md has no metadata.version"
_parts = list(spec_lint._dotted(CURRENT)) + [0, 0]
TARGET = "%d.%d.0" % (_parts[0], _parts[1] + 1)

PIN_FILE = "scratch/assets/test_pin.py"


def plain_pin(version):
    return 'VERSION = "%s"\n' % version


def escaped_pin(version):
    return 'RE = r\'version:\\s*"%s"\'\n' % version.replace(".", "\\.")


def two_req_spec(r1_where, r2_where):
    """A spec where R1 bumps the scratch skill to TARGET and R2 is a second requirement
    with its own where list; R2 is traced to RT1 and has an acceptance criterion."""
    text = spec_with(bump_req(r1_where, TARGET))
    r2 = ("- R2: The export must name every column. [where: %s] [feature: export-download] "
          "[proof: the downloaded CSV header lists every column] [parallel-safe]" % r2_where)
    text = text.replace("\n\n## Acceptance criteria\n", "\n%s\n\n## Acceptance criteria\n" % r2, 1)
    r1_ac = "- R1: run `python3 -m pytest -k rows`, expect exit 0. [cmd: {python} -m pytest -k rows]"
    assert r1_ac in text
    text = text.replace(r1_ac, r1_ac + "\n- R2: run `python3 -m pytest -k cols`, expect exit 0. "
                        "[cmd: {python} -m pytest -k cols]", 1)
    return text.replace("reqs: R1; confidence: 0.8", "reqs: R1, R2; confidence: 0.8", 1)


class PinScopeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name, version=CURRENT)
        # The base Repo pins the version in test_tool.py; keep it out of the way.
        self.r.write("scratch/assets/test_tool.py", "VERSION = None\n")

    def tearDown(self):
        self._tmp.cleanup()

    def test_versions_come_from_skill_md(self):
        self.assertTrue(spec_lint._newer(spec_lint._dotted(TARGET), spec_lint._dotted(CURRENT)))

    def test_base_two_req_spec_is_clean(self):
        # No pin anywhere: the two-requirement spec passes, so a later FAIL is the pin's.
        r = self.r.lint(two_req_spec("scratch/SKILL.md", "scratch/assets/tool.py"),
                        "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def _proof(self, pin_text):
        # R2's proof: R1 bumps the skill and R2's where list names the pinned file: FAIL.
        self.r.write(PIN_FILE, pin_text)
        r = self.r.lint(two_req_spec("scratch/SKILL.md", PIN_FILE), "--unattended")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        (got,) = fails(r)
        self.assertIn("R1 bumps scratch/SKILL.md from %s to %s" % (CURRENT, TARGET), got)
        self.assertIn("1 file(s) under scratch/", got)
        self.assertIn(PIN_FILE + ";", got)
        self.assertIn("add each to R1's where list", got)
        self.assertNotIn("R2's where list", got)
        self.assertIn("LINT_RESULT: FAIL (1 issue(s), mode=unattended)", r.stdout)
        # Move the file into R1's where list: PASS.
        r = self.r.lint(two_req_spec("scratch/SKILL.md, " + PIN_FILE, "scratch/assets/tool.py"),
                        "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fails(r), [])
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_proof_quoted_pin_in_other_where_list(self):
        self._proof(plain_pin(CURRENT))

    def test_proof_escaped_pin_in_other_where_list(self):
        self._proof(escaped_pin(CURRENT))

    def test_listed_in_both_where_lists_passes(self):
        self.r.write(PIN_FILE, plain_pin(CURRENT))
        r = self.r.lint(two_req_spec("scratch/SKILL.md, " + PIN_FILE, PIN_FILE),
                        "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_in_no_where_list_still_fails_with_same_text(self):
        self.r.write(PIN_FILE, escaped_pin(CURRENT))
        text = two_req_spec("scratch/SKILL.md", "scratch/assets/tool.py")
        self.r.write("docs/spec.md", text)
        (issue,) = spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec)
        self.assertIn("are in no requirement's [where: ...] list: %s;" % PIN_FILE, issue)
        self.assertIn("add each to R1's where list", issue)

    def test_no_bump_no_finding(self):
        # B1: a spec that bumps no version gets no finding, whoever lists the pin.
        self.r.write(PIN_FILE, plain_pin(CURRENT))
        text = two_req_spec("scratch/SKILL.md", PIN_FILE).replace(
            "scratch `SKILL.md` must carry %s" % TARGET, "scratch `SKILL.md` must carry %s" % CURRENT)
        self.r.write("docs/spec.md", text)
        self.assertEqual(
            spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec), [])


if __name__ == "__main__":
    unittest.main()
