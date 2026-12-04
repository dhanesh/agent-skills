#!/usr/bin/env python3
"""Unit tests for `spec_lint.py --survey [--converged|--unattended] <root>`.

Stdlib-only, offline, deterministic. Every test builds a scratch git repository in a
temporary directory, points HOME at a temporary directory and SPEC_LINT_SKILL_ROOTS at
an empty value or a temporary directory, so it never reads the real ~/.agents or
~/.claude.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_survey.py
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
PASSING = test_spec_lint.FULL
CMD = " [cmd: {python} -m pytest -k rows]"
assert CMD in PASSING
# Clean in light mode; one FAIL under --unattended (a criterion with no [cmd: ...]).
FAILING = PASSING.replace(CMD, "", 1)
SKILL_MD = os.path.join(os.path.dirname(HERE), "SKILL.md")
SKILL_NAME = os.path.basename(os.path.dirname(HERE))


def skill_text():
    with open(SKILL_MD, encoding="utf-8") as f:
        return f.read()


def skill_version(text):
    """The metadata.version of a SKILL.md, quoted or not."""
    m = re.search(r'^\s+version:\s*"?([0-9][0-9.]*)"?\s*$', text, re.M)
    assert m, "no metadata.version in %s" % SKILL_MD
    return m.group(1)


def older(version):
    """A version that compares lower than `version`: its last non-zero part minus one."""
    parts = [int(p) for p in version.split(".")]
    i = max(i for i, p in enumerate(parts) if p > 0)
    parts[i] -= 1
    return ".".join(str(p) for p in parts)


class Repo:
    """A scratch git repository on branch main, a fake HOME and an installed-skills dir."""

    def __init__(self, tmp):
        self.repo = os.path.join(tmp, "repo")
        self.home = os.path.join(tmp, "home")
        self.inst = os.path.join(tmp, "installed")
        for d in (self.repo, self.home, self.inst):
            os.makedirs(d)
        self.env = dict(os.environ, HOME=self.home, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                        SPEC_LINT_SKILL_ROOTS="")
        self.git("init", "-q")
        self.git("checkout", "-q", "-b", "main")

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
            self.git("commit", "-q", "-m", rel)

    def survey(self, *flags, root=None, roots=None):
        env = dict(self.env)
        if roots is not None:
            env["SPEC_LINT_SKILL_ROOTS"] = roots
        return subprocess.run([sys.executable, SPEC_LINT, *flags,
                               self.repo if root is None else root],
                              capture_output=True, text=True, env=env, cwd=self.home)


def survey_lines(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("SURVEY: ")]


def result_line(r):
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("SURVEY_RESULT: ")]
    return lines[-1] if lines else None


class SurveyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_one_passing_one_failing_unattended(self):
        self.r.write("docs/a-pass.md", PASSING)
        self.r.write("docs/b-fail.md", FAILING)
        res = self.r.survey("--survey", "--unattended")
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = survey_lines(res)
        self.assertEqual(len(lines), 1, res.stdout)
        self.assertTrue(lines[0].startswith("SURVEY: docs/b-fail.md: FAIL: "), lines[0])
        self.assertIn("[cmd: ...]", lines[0])
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s)")
        self.assertEqual(res.stdout.splitlines()[-1], result_line(res))

    def test_survey_line_matches_single_spec_fail_line(self):
        self.r.write("docs/b-fail.md", FAILING)
        res = self.r.survey("--survey", "--unattended")
        single = subprocess.run([sys.executable, SPEC_LINT, "--unattended",
                                 os.path.join(self.r.repo, "docs", "b-fail.md")],
                                capture_output=True, text=True, env=self.r.env)
        fails = [ln for ln in single.stdout.splitlines() if ln.startswith("FAIL: ")]
        self.assertEqual(survey_lines(res), ["SURVEY: docs/b-fail.md: %s" % f for f in fails])

    def test_mode_defaults_to_light(self):
        self.r.write("docs/b-fail.md", FAILING)
        res = self.r.survey("--survey")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(survey_lines(res), [])
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 1 spec(s), 0 with findings, 0 line(s)")

    def test_converged_mode_and_flag_order(self):
        broken = PASSING.replace("RT2 [SPECIFICATION_READY]", "RT2 [NOT_SATISFIED]")
        self.r.write("docs/spec.md", broken)
        light = self.r.survey("--survey")
        self.assertEqual(survey_lines(light), [])
        for flags in (("--survey", "--converged"), ("--converged", "--survey")):
            res = self.r.survey(*flags)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue(survey_lines(res), (flags, res.stdout))
            self.assertTrue(result_line(res).startswith("SURVEY_RESULT: 1 spec(s), 1 with"))

    def test_counts_every_fail_line_and_exits_0(self):
        bad = FAILING.replace("- R1: The export must include every row.",
                              "- R1: The export includes every row.")
        self.r.write("docs/bad.md", bad)
        res = self.r.survey("--survey", "--unattended")
        self.assertEqual(res.returncode, 0, res.stderr)
        n = len(survey_lines(res))
        self.assertGreaterEqual(n, 2, res.stdout)
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 1 spec(s), 1 with findings, %d line(s)" % n)

    def test_path_order(self):
        self.r.write("z/last.md", FAILING)
        self.r.write("a/first.md", FAILING)
        self.r.write("m/mid.markdown", FAILING)
        res = self.r.survey("--survey", "--unattended")
        paths = [ln.split(": ")[1] for ln in survey_lines(res)]
        self.assertEqual(paths, ["a/first.md", "m/mid.markdown", "z/last.md"])
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 3 spec(s), 3 with findings, 3 line(s)")

    def test_only_tracked_markdown_with_each_heading_once(self):
        self.r.write("docs/twice.md", FAILING + "\n" + FAILING)  # every heading twice
        self.r.write("docs/no-decisions.md", FAILING.replace("## Decisions", "## Choices"))
        self.r.write("docs/spec.txt", FAILING)  # not Markdown
        self.r.write("docs/untracked.md", FAILING, track=False)
        indented = FAILING.replace("## Decisions\n", "  ## Decisions\n")
        self.r.write("docs/indented.md", indented)  # not a whole-line heading
        res = self.r.survey("--survey", "--unattended")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(survey_lines(res), [])
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 0 spec(s), 0 with findings, 0 line(s)")

    def test_root_in_a_subdirectory_surveys_the_whole_repository(self):
        self.r.write("docs/b-fail.md", FAILING)
        self.r.write("other/keep.txt", "x\n")
        res = self.r.survey("--survey", "--unattended",
                            root=os.path.join(self.r.repo, "other"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual([ln.split(": ")[1] for ln in survey_lines(res)], ["docs/b-fail.md"])

    def test_stale_lines_are_listed(self):
        skill = "---\nname: demo-skill\ndescription: d\nmetadata:\n  version: %s\n---\n"
        self.r.write("demo-skill/SKILL.md", skill % "2.0.0")
        self.r.write("docs/spec.md", PASSING)
        inst = os.path.join(self.r.inst, "demo-skill")
        os.makedirs(inst)
        with open(os.path.join(inst, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(skill % "1.0.0")
        light = self.r.survey("--survey", roots=self.r.inst)
        self.assertEqual(light.returncode, 0, light.stderr)
        (line,) = survey_lines(light)
        self.assertTrue(line.startswith("SURVEY: docs/spec.md: STALE: demo-skill installed "),
                        line)
        self.assertEqual(result_line(light),
                         "SURVEY_RESULT: 1 spec(s), 1 with findings, 1 line(s)")
        unattended = self.r.survey("--survey", "--unattended", roots=self.r.inst)
        (line,) = survey_lines(unattended)
        self.assertTrue(line.startswith("SURVEY: docs/spec.md: FAIL: STALE: demo-skill "), line)
        self.assertEqual(unattended.returncode, 0)

    def _real_skill_with_older_copy(self):
        """Commit this skill's real SKILL.md and install a copy one step older."""
        text = skill_text()
        current = skill_version(text)
        self.r.write("%s/SKILL.md" % SKILL_NAME, text)
        inst = os.path.join(self.r.inst, SKILL_NAME)
        os.makedirs(inst)
        stale = text.replace(current, older(current))
        self.assertNotEqual(skill_version(stale), current)
        with open(os.path.join(inst, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write(stale)
        return current

    def test_stale_line_printed_once_for_two_specs(self):
        current = self._real_skill_with_older_copy()
        self.r.write("docs/a-spec.md", PASSING)
        self.r.write("docs/b-spec.md", PASSING)
        res = self.r.survey("--survey", roots=self.r.inst)
        self.assertEqual(res.returncode, 0, res.stderr)
        (line,) = survey_lines(res)
        self.assertTrue(line.startswith("SURVEY: docs/a-spec.md: STALE: %s installed %s "
                                        % (SKILL_NAME, older(current))), line)
        self.assertIn(current, line)
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s)")

    def test_unattended_fail_stale_line_printed_once_for_two_specs(self):
        current = self._real_skill_with_older_copy()
        self.r.write("docs/a-spec.md", PASSING)
        self.r.write("docs/b-spec.md", PASSING)
        res = self.r.survey("--survey", "--unattended", roots=self.r.inst)
        self.assertEqual(res.returncode, 0, res.stderr)
        (line,) = survey_lines(res)
        self.assertTrue(line.startswith("SURVEY: docs/a-spec.md: FAIL: STALE: %s installed %s "
                                        % (SKILL_NAME, older(current))), line)
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s)")

    def test_unattended_own_fail_lines_kept_beside_one_stale_line(self):
        self._real_skill_with_older_copy()
        self.r.write("docs/a-spec.md", PASSING)
        self.r.write("docs/b-spec.md", FAILING)
        res = self.r.survey("--survey", "--unattended", roots=self.r.inst)
        lines = survey_lines(res)
        self.assertEqual(len([ln for ln in lines if ": FAIL: STALE: " in ln]), 1, res.stdout)
        own = [ln for ln in lines if ln.startswith("SURVEY: docs/b-spec.md: FAIL: ")
               and ": FAIL: STALE: " not in ln]
        self.assertEqual(len(own), 1, res.stdout)
        self.assertIn("[cmd: ...]", own[0])
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 2 spec(s), 2 with findings, 2 line(s)")

    def test_fail_lines_of_every_spec_still_printed_beside_one_stale_line(self):
        self._real_skill_with_older_copy()
        self.r.write("docs/a-spec.md", PASSING)
        bad = PASSING.replace("- R1: The export must include every row.",
                              "- R1: The export includes every row.")
        self.assertNotEqual(bad, PASSING)
        self.r.write("docs/b-spec.md", bad)
        res = self.r.survey("--survey", roots=self.r.inst)
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = survey_lines(res)
        stale = [ln for ln in lines if ": STALE: " in ln]
        fails = [ln for ln in lines if ln.startswith("SURVEY: docs/b-spec.md: FAIL: ")]
        self.assertEqual(len(stale), 1, res.stdout)
        self.assertTrue(stale[0].startswith("SURVEY: docs/a-spec.md: STALE: "), stale[0])
        self.assertTrue(fails, res.stdout)
        self.assertEqual(len(lines), 1 + len(fails), res.stdout)
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 2 spec(s), 2 with findings, %d line(s)" % len(lines))

    def test_same_fail_line_in_two_specs_is_printed_for_each(self):
        self.r.write("docs/a-fail.md", FAILING)
        self.r.write("docs/b-fail.md", FAILING)
        res = self.r.survey("--survey", "--unattended")
        lines = survey_lines(res)
        self.assertEqual([ln.split(": ", 2)[2] for ln in lines][0],
                         [ln.split(": ", 2)[2] for ln in lines][1])
        self.assertEqual([ln.split(": ")[1] for ln in lines], ["docs/a-fail.md", "docs/b-fail.md"])
        self.assertEqual(result_line(res),
                         "SURVEY_RESULT: 2 spec(s), 2 with findings, 2 line(s)")

    def test_outside_git_exits_2(self):
        plain = os.path.join(self._tmp.name, "plain")
        os.makedirs(plain)
        res = self.r.survey("--survey", "--unattended", root=plain)
        self.assertEqual(res.returncode, 2)
        self.assertIn("not in a git repository", res.stderr)
        self.assertIsNone(result_line(res))

    def test_missing_root_exits_2(self):
        res = self.r.survey("--survey", root=os.path.join(self._tmp.name, "nope"))
        self.assertEqual(res.returncode, 2)
        self.assertIn("not in a git repository", res.stderr)

    def test_usage_errors_exit_2(self):
        for argv in (["--survey"], ["--survey", "--survey", self.r.repo],
                     ["--survey", "--unattended", "--converged", self.r.repo],
                     ["--survey", self.r.repo, self.r.repo]):
            res = subprocess.run([sys.executable, SPEC_LINT, *argv], capture_output=True,
                                 text=True, env=self.r.env)
            self.assertEqual(res.returncode, 2, argv)
            self.assertIn("usage:", res.stderr)


class SingleSpecUnchanged(unittest.TestCase):
    """B2: the single-spec CLI prints and exits as before."""

    def test_usage_lists_survey(self):
        self.assertIn("--survey", spec_lint.USAGE)
        self.assertIn("spec_lint.py [--converged|--unattended] <spec.md>", spec_lint.USAGE)

    def test_single_spec_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Repo(tmp)
            r.write("docs/spec.md", FAILING)
            path = os.path.join(r.repo, "docs", "spec.md")
            ok = subprocess.run([sys.executable, SPEC_LINT, path], capture_output=True,
                                text=True, env=r.env)
            self.assertEqual(ok.returncode, 0)
            self.assertTrue(ok.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS ("))
            bad = subprocess.run([sys.executable, SPEC_LINT, "--unattended", path],
                                 capture_output=True, text=True, env=r.env)
            self.assertEqual(bad.returncode, 1)
            self.assertTrue(bad.stdout.splitlines()[0].startswith("FAIL: "))
            self.assertEqual(bad.stdout.splitlines()[-1],
                             "LINT_RESULT: FAIL (1 issue(s), mode=unattended)")
            self.assertNotIn("SURVEY", ok.stdout + bad.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
