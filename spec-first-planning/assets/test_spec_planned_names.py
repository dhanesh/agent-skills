#!/usr/bin/env python3
"""Unit tests for spec_lint's planned-code note (--unattended, CLI only).

A decision with no [checked: <argv>] hint that cites, in backticks, a code-shaped name
whose search string no tracked code holds, and that the text of a requirement of the
same spec holds as a whole token, gets one advisory "NOTE: <decision id> cites ..."
line. The note is not a FAIL, and the lint result does not change.

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off. No test pins the skill's version:
the one test that needs it reads it from SKILL.md.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_planned_names.py
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
import test_spec_lint  # noqa: E402  (FULL: a spec that is clean under --unattended)

SPEC_LINT = os.path.join(HERE, "spec_lint.py")
SKILL_MD = os.path.join(os.path.dirname(HERE), "SKILL.md")
BASE_DECISION = "- D1: May the export add a dependency? -> no (source: sweep)\n"
BASE_R1 = ("- R1: The export must include every row. [feature: export-download] "
           "[proof: the downloaded CSV lists every seeded row] [parallel-safe]\n")
BASE_AC = "- R1: run `python3 -m pytest -k rows`, expect exit 0. [cmd: {python} -m pytest -k rows]\n"
BASE_RT1_REQS = "reqs: R1; confidence: 0.8"
for _part in (BASE_DECISION, BASE_R1, BASE_AC, BASE_RT1_REQS):
    assert _part in test_spec_lint.FULL, _part

TAIL = ("once one is built, the checked rule fails this decision: add a [checked: <argv>] "
        "that holds after the merge, or write the names without backticks")


def spec_with(decisions, r1="", r2=None, r3=None):
    """FULL with its decision list replaced by decisions, extra text r1 in R1, and an
    R2 and an R3 (each with an acceptance criterion and a required truth) when given."""
    text = test_spec_lint.FULL.replace(BASE_DECISION, "".join(d + "\n" for d in decisions))
    text = text.replace("every row.", "every row%s." % r1, 1)
    extra_r, extra_ac, reqs = "", "", ["R1"]
    for num, body in ((2, r2), (3, r3)):
        if body is None:
            continue
        extra_r += ("- R%d: The export must %s. [feature: export-download] "
                    "[proof: the downloaded CSV shows it] [parallel-safe]\n" % (num, body))
        extra_ac += ("- R%d: run `python3 -m pytest -k r%d`, expect exit 0. "
                     "[cmd: {python} -m pytest -k r%d]\n" % (num, num, num))
        reqs.append("R%d" % num)
    text = text.replace(BASE_R1, BASE_R1 + extra_r, 1)
    text = text.replace(BASE_AC, BASE_AC + extra_ac, 1)
    return text.replace(BASE_RT1_REQS, "reqs: %s; confidence: 0.8" % ", ".join(reqs), 1)


class Repo:
    """A scratch git repository with tracked code, a spec, a fake HOME."""

    def __init__(self, tmp):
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

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, env=self.env,
                       capture_output=True)

    def write(self, rel, text):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        self.git("add", rel)
        self.git("commit", "-q", "--allow-empty", "-m", rel)

    def lint(self, text, *flags):
        self.write("docs/spec.md", text)
        return subprocess.run([sys.executable, SPEC_LINT, *flags, self.spec],
                              capture_output=True, text=True, env=self.env, cwd=self.repo)


def lines(r, prefix):
    return [ln for ln in r.stdout.splitlines() if ln.startswith(prefix)]


def notes(r):
    return [ln for ln in lines(r, "NOTE: ") if " cites " in ln]


def result(r):
    (ln,) = lines(r, "LINT_RESULT: ")
    return ln


class PlannedNameTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name)
        self.r.write("src/app.py", "def built_name():\n    return 1\n")

    def tearDown(self):
        self._tmp.cleanup()

    def test_planned_name_gets_one_note_not_a_fail(self):
        d = "- D3: Which target? -> `ab-monitor` (source: owner)"
        text = spec_with([d], r1=" and add the ab-monitor target")
        r = self.r.lint(text, "--unattended")
        self.assertEqual(notes(r), ["NOTE: D3 cites `ab-monitor`, which no tracked code "
                                    "holds yet and R1 name; " + TAIL])
        self.assertEqual(lines(r, "FAIL: "), [])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(result(r).startswith("LINT_RESULT: PASS"))

    def test_names_in_decision_order_and_ids_in_number_order(self):
        # The first name only R3 names, so the order of first sight is R3, R2.
        d = ("- D2: Which targets? -> `ab-monitor-record` and then `ab-monitor` "
             "(source: owner)")
        text = spec_with([d], r2="add the `ab-monitor` target",
                         r3="add ab-monitor-record and ab-monitor")
        r = self.r.lint(text, "--unattended")
        self.assertEqual(notes(r), ["NOTE: D2 cites `ab-monitor-record`, `ab-monitor`, "
                                    "which no tracked code holds yet and R2, R3 name; "
                                    + TAIL])
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_name_in_tracked_code_gets_the_fail_not_the_note(self):
        d = "- D3: Which function? -> `built_name` and `planned_name` (source: owner)"
        text = spec_with([d], r1=" with built_name and planned_name")
        r = self.r.lint(text, "--unattended")
        (fail,) = lines(r, "FAIL: ")
        self.assertIn("`built_name`", fail)
        self.assertNotIn("planned_name", fail)
        self.assertEqual(notes(r), ["NOTE: D3 cites `planned_name`, which no tracked code "
                                    "holds yet and R1 name; " + TAIL])

    def test_only_built_names_give_no_note(self):
        d = "- D3: Which function? -> `built_name` (source: owner)"
        r = self.r.lint(spec_with([d], r1=" with built_name"), "--unattended")
        self.assertEqual(notes(r), [])
        self.assertEqual(len(lines(r, "FAIL: ")), 1)

    def test_name_no_requirement_names_gives_no_note(self):
        d = "- D3: Which target? -> `ab-monitor` (source: owner)"
        r = self.r.lint(spec_with([d]), "--unattended")
        self.assertEqual(notes(r), [])
        self.assertTrue(result(r).startswith("LINT_RESULT: PASS"))

    def test_part_of_a_longer_token_is_not_a_whole_token(self):
        d = "- D3: Which target? -> `ab-monitor` (source: owner)"
        for r1 in (" with ab-monitor-record", " with xab-monitor", " with ab-monitor_x",
                   " with ab-monitor2", " with ab-monitor.py", " with pkg.ab-monitor"):
            with self.subTest(r1=r1):
                r = self.r.lint(spec_with([d], r1=r1), "--unattended")
                self.assertEqual(notes(r), [])
        for r1 in (" with (ab-monitor)", " with `ab-monitor`", " at ab-monitor, then"):
            with self.subTest(r1=r1):
                r = self.r.lint(spec_with([d], r1=r1), "--unattended")
                self.assertEqual(len(notes(r)), 1, r.stdout)

    def test_checked_hint_gives_no_note(self):
        d = ("- D3: Which target? -> `ab-monitor` (source: owner) "
             "[checked: git grep -n ab-monitor -- Makefile]")
        r = self.r.lint(spec_with([d], r1=" and add the ab-monitor target"), "--unattended")
        self.assertEqual(notes(r), [])

    def test_source_citation_and_plain_words_give_no_note(self):
        d = "- D3: Which target? -> the ab-monitor target (source: `ab-monitor`)"
        r = self.r.lint(spec_with([d], r1=" and add the ab-monitor target"), "--unattended")
        self.assertEqual(notes(r), [])

    def test_lint_result_and_exit_unchanged_in_every_mode(self):
        d = "- D3: Which target? -> `ab-monitor` (source: owner)"
        planned = spec_with([d], r1=" and add the ab-monitor target")
        plain = planned.replace("`ab-monitor`", "ab-monitor")
        for flags in ((), ("--converged",), ("--unattended",)):
            with self.subTest(flags=flags):
                a, b = self.r.lint(planned, *flags), self.r.lint(plain, *flags)
                self.assertEqual(result(a), result(b))
                self.assertEqual(a.returncode, b.returncode)
                self.assertEqual(lines(a, "FAIL: "), lines(b, "FAIL: "))
                self.assertEqual(len(notes(a)), 1 if flags == ("--unattended",) else 0)

    def test_note_is_not_a_survey_line(self):
        d = "- D3: Which target? -> `ab-monitor` (source: owner)"
        self.r.write("docs/spec.md", spec_with([d], r1=" and add the ab-monitor target"))
        r = subprocess.run([sys.executable, SPEC_LINT, "--survey", "--unattended",
                            self.r.repo], capture_output=True, text=True, env=self.r.env)
        self.assertEqual(lines(r, "SURVEY: "), [])
        self.assertIn("SURVEY_RESULT: 1 spec(s), 0 with findings, 0 line(s)", r.stdout)

    def test_library_lint_without_path_or_notes_is_unchanged(self):
        d = "- D3: Which target? -> `ab-monitor` (source: owner)"
        text = spec_with([d], r1=" and add the ab-monitor target")
        self.assertEqual(spec_lint.lint(text, "unattended"), [])
        got = []
        self.assertEqual(spec_lint.lint(text, "unattended", notes=got), [])
        self.assertEqual(got, [])  # no path: no git command, no note


class DocTests(unittest.TestCase):
    def test_docstring_describes_the_note(self):
        doc = " ".join(spec_lint.__doc__.split())
        self.assertIn("The planned-code note (--unattended, CLI only)", doc)
        self.assertIn(" ".join(TAIL.split()), doc)

    def test_skill_version_is_read_from_skill_md(self):
        with open(SKILL_MD, encoding="utf-8") as f:
            m = re.search(r"^\s+version:\s*[\"']?([0-9]+(?:\.[0-9]+)+)", f.read(), re.M)
        self.assertIsNotNone(m, "SKILL.md carries no metadata.version")
        # The note's text carries no version, so a version bump never touches it.
        self.assertNotIn(m.group(1), TAIL)


if __name__ == "__main__":
    unittest.main()
