#!/usr/bin/env python3
"""Unit tests for the pin forms of spec_lint's version-pin rule (5h, R2).

A pin of a bumped skill's current version is a quoted string that holds the version
plain ("1.0.0", '1.0.0') or with each dot written as \\. or \\\\. ("1\\.0\\.0",
'1\\\\.0\\\\.0'), as a regex pin in a test writes it. Each form fails like a plain pin
until the file is in a where list.

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_pin_forms.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
from test_spec_pins import Repo, bump_req, fails, spec_with  # noqa: E402

# Each form of a pin of 1.0.0, as a file under the skill writes it.
QUOTED = ['V = "1.0.0"\n', "V = '1.0.0'\n"]
ESCAPED = [
    'PIN = r"1\\.0\\.0"\n',                       # r"1\.0\.0", a raw string
    'PIN = "1\\.0\\.0"\n',                         # "1\.0\.0"
    "PIN = '1\\\\.0\\\\.0'\n",                     # '1\\.0\\.0'
    'PIN = "1\\\\.0\\\\.0"\n',                     # "1\\.0\\.0"
    'RE = r\'version:\\s*"1\\.0\\.0"\'\n',          # quotes inside a raw regex string
]
NOT_PINS = [
    "V = 1.0.0  # not quoted\n",
    'V = "11.0.0"; W = "1.0.01"\n',                # other versions
    'V = "1\\\\\\.0\\\\\\.0"\n',                   # three backslashes: not a form of R2
    'V = "1x0x0"; W = "1-0-0"\n',                  # a dot must be a dot
    'V = "1\\.0.0x"\n',                            # more text inside the quotes
]


class PinFormTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name, version="1.0.0")
        # The base Repo pins the version in test_tool.py; keep it out of the way.
        self.r.write("scratch/assets/test_tool.py", "VERSION = None\n")

    def tearDown(self):
        self._tmp.cleanup()

    def test_proof_escaped_fail_then_list_then_pass(self):
        # R2's proof: a test file pins the old version as "1\.0\.0".
        self.r.write("scratch/assets/test_pin.py", 'RE = r\'version:\\s*"1\\.0\\.0"\'\n')
        r = self.r.lint(spec_with(bump_req("scratch/SKILL.md", "1.1.0")), "--unattended")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        (got,) = fails(r)
        self.assertIn("R1 bumps scratch/SKILL.md from 1.0.0 to 1.1.0", got)
        self.assertIn("1 file(s) under scratch/", got)
        self.assertIn("scratch/assets/test_pin.py;", got)
        self.assertIn("add each to R1's where list", got)
        self.assertIn("LINT_RESULT: FAIL (1 issue(s), mode=unattended)", r.stdout)
        r = self.r.lint(spec_with(bump_req(
            "scratch/SKILL.md, scratch/assets/test_pin.py", "1.1.0")), "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(fails(r), [])
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_each_form_is_named_and_non_pins_are_not(self):
        pins = []
        for i, text in enumerate(QUOTED + ESCAPED):
            rel = "scratch/assets/pin_%d.py" % i
            self.r.write(rel, text)
            pins.append(rel)
        for i, text in enumerate(NOT_PINS):
            self.r.write("scratch/assets/plain_%d.py" % i, text)
        text = spec_with(bump_req("scratch/SKILL.md", "1.1.0"))
        self.r.write("docs/spec.md", text)
        (issue,) = spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec)
        self.assertIn("%d file(s) under scratch/" % len(pins), issue)
        self.assertIn(", ".join(sorted(pins)) + ";", issue)
        self.assertNotIn("plain_", issue)

    def test_pin_regex_forms(self):
        pin = spec_lint.pin_regex("2.12.0")
        for text in ('"2.12.0"', "'2.12.0'", '"2\\.12\\.0"', "'2\\\\.12\\\\.0'",
                     'r\'x:\\s*"2\\.12\\.0"\''):
            self.assertTrue(pin.search(text), text)
        for text in ("2.12.0", '"2.12.0\'', '"12.12.0"', '"2.12.00"', '"2\\\\\\.12.0"',
                     '"2x12x0"', '"2.120"'):
            self.assertFalse(pin.search(text), text)

    def test_no_pin_no_finding(self):
        # B2: a skill with no pin in any form gets no finding.
        text = spec_with(bump_req("scratch/SKILL.md", "1.1.0"))
        self.r.write("docs/spec.md", text)
        self.assertEqual(
            spec_lint.version_pin_issues(spec_lint.parse_spec(text), self.r.spec), [])


if __name__ == "__main__":
    unittest.main()
