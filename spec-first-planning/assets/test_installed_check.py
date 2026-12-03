#!/usr/bin/env python3
"""Unit tests for installed_check.py and spec_lint's installed-skill check.

Stdlib-only, offline, deterministic. Every test builds a scratch git repository in
a temporary directory and points HOME and SPEC_LINT_SKILL_ROOTS at temporary
directories, so it never reads the real ~/.agents or ~/.claude.

Run standalone:  cd spec-first-planning/assets && python3 test_installed_check.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import installed_check  # noqa: E402
import test_spec_lint  # noqa: E402  (FULL: a spec that is clean under --unattended)

SPEC_LINT = os.path.join(HERE, "spec_lint.py")
SPEC = test_spec_lint.FULL


def skill_md(name, version):
    v = "" if version is None else "  version: %s\n" % version
    return ("---\nname: %s\ndescription: test skill\nmetadata:\n  author: t\n%s---\n\n# %s\n"
            % (name, v, name))


def write_skill(root, dirname, name, version):
    d = os.path.join(root, dirname)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(skill_md(name, version))
    return d


class Scratch:
    """A scratch repo (with a spec), a fake HOME and an installed-skills directory."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.repo = os.path.join(tmp, "repo")
        self.home = os.path.join(tmp, "home")
        self.inst = os.path.join(tmp, "installed")
        for d in (self.repo, self.home, self.inst):
            os.makedirs(d)
        self.git_env = dict(os.environ, HOME=self.home, GIT_CONFIG_NOSYSTEM="1",
                            GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        self.git("init", "-q")
        self.git("checkout", "-q", "-b", "main")
        self.spec = os.path.join(self.repo, "docs", "spec.md")
        os.makedirs(os.path.dirname(self.spec))
        with open(self.spec, "w", encoding="utf-8") as f:
            f.write(SPEC)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, env=self.git_env,
                       capture_output=True)

    def commit_skill(self, version, name="demo-skill", dirname="demo-skill"):
        write_skill(self.repo, dirname, name, version)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "skill %s" % version)

    def env(self, roots=None):
        env = dict(os.environ, HOME=self.home)
        env.pop(installed_check.ENV_ROOTS, None)
        if roots is not None:
            env[installed_check.ENV_ROOTS] = roots
        return env

    def lint(self, *flags, roots=None):
        env = self.env(self.inst if roots is None else roots)
        return subprocess.run([sys.executable, SPEC_LINT, *flags, self.spec],
                              capture_output=True, text=True, env=env, cwd=self.repo)


class VersionTests(unittest.TestCase):
    def test_numeric_per_part(self):
        p = installed_check.parse_version
        self.assertEqual(installed_check.compare_versions(p("2.9.0"), p("2.10.0")), -1)
        self.assertEqual(installed_check.compare_versions(p("2.10.0"), p("2.9.0")), 1)
        self.assertEqual(installed_check.compare_versions(p("2.1"), p("2.1.0")), 0)

    def test_unparsable(self):
        for bad in (None, "", "2.x", "1.2.3-beta", "latest"):
            self.assertIsNone(installed_check.parse_version(bad), bad)


class LintSurfaceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.s = Scratch(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def stale_line(self, d, inst, ref, src):
        return ("STALE: demo-skill installed %s at %s is older than %s %s; reinstall it "
                "from the repository" % (inst, d, ref, src))

    # older x lint
    def test_older_prints_stale_and_exits_0(self):
        self.s.commit_skill("2.10.0")
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "2.9.0")
        r = self.s.lint()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(self.stale_line(d, "2.9.0", "main", "2.10.0"), r.stdout.splitlines())
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    # older x unattended, then the proof's reinstall
    def test_older_fails_unattended_and_passes_after_reinstall(self):
        self.s.commit_skill("2.10.0")
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "2.9.0")
        r = self.s.lint("--unattended")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("FAIL: " + self.stale_line(d, "2.9.0", "main", "2.10.0"),
                      r.stdout.splitlines())
        self.assertIn("LINT_RESULT: FAIL (1 issue(s)", r.stdout)
        write_skill(self.s.inst, "demo-skill", "demo-skill", "2.10.0")
        r = self.s.lint("--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LINT_RESULT: PASS", r.stdout)
        self.assertNotIn("STALE", r.stdout)

    # current x lint, current x unattended (equal and newer)
    def test_current_or_newer_prints_nothing(self):
        self.s.commit_skill("2.10.0")
        for v in ("2.10.0", "2.10", "2.11.0", "3.0.0"):
            write_skill(self.s.inst, "demo-skill", "demo-skill", v)
            for flags in ((), ("--unattended",)):
                r = self.s.lint(*flags)
                self.assertEqual(r.returncode, 0, (v, flags, r.stdout))
                self.assertNotIn("STALE", r.stdout)
                self.assertNotIn("NOTE", r.stdout)

    def test_same_output_as_check_off_when_current(self):
        self.s.commit_skill("2.10.0")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "2.10.0")
        for flags in ((), ("--unattended",)):
            self.assertEqual(self.s.lint(*flags).stdout, self.s.lint(*flags, roots="").stdout)

    # unknown x lint, unknown x unattended: no default-branch ref
    def test_no_ref_gives_one_note_and_no_finding(self):
        write_skill(self.s.repo, "demo-skill", "demo-skill", "2.10.0")
        self.s.git("add", "-A")
        self.s.git("commit", "-q", "-m", "x")
        self.s.git("branch", "-m", "main", "trunk")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "1.0.0")
        for flags in ((), ("--unattended",)):
            r = self.s.lint(*flags)
            self.assertEqual(r.returncode, 0, (flags, r.stdout))
            self.assertEqual(sum(ln.startswith("NOTE: ") for ln in r.stdout.splitlines()), 1,
                             r.stdout)
            self.assertNotIn("STALE", r.stdout)

    # unknown: a version that does not parse, on either side
    def test_unparsable_version_gives_note(self):
        self.s.commit_skill("2.10.0")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "dev")
        for flags in ((), ("--unattended",)):
            r = self.s.lint(*flags)
            self.assertEqual(r.returncode, 0, r.stdout)
            notes = [ln for ln in r.stdout.splitlines() if ln.startswith("NOTE: ")]
            self.assertEqual(len(notes), 1, r.stdout)
            self.assertIn("demo-skill", notes[0])
            self.assertNotIn("STALE", r.stdout)

    def test_missing_version_on_branch_gives_note(self):
        self.s.commit_skill(None)
        write_skill(self.s.inst, "demo-skill", "demo-skill", "1.0.0")
        r = self.s.lint("--unattended")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.count("NOTE: "), 1, r.stdout)

    def test_empty_roots_variable_skips_the_check(self):
        self.s.commit_skill("2.10.0")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "2.9.0")
        r = self.s.lint("--unattended", roots="")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("STALE", r.stdout)
        self.assertNotIn("NOTE", r.stdout)

    def test_origin_main_wins_over_main(self):
        self.s.commit_skill("2.0.0")
        self.s.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.s.commit_skill("3.0.0")  # local main moves ahead; origin/main stays 2.0.0
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "2.5.0")
        r = self.s.lint()
        self.assertNotIn("STALE", r.stdout)
        write_skill(self.s.inst, "demo-skill", "demo-skill", "1.0.0")
        r = self.s.lint()
        self.assertIn(self.stale_line(d, "1.0.0", "origin/main", "2.0.0"), r.stdout)

    def test_reads_the_branch_not_the_work_tree(self):
        self.s.commit_skill("2.0.0")
        write_skill(self.s.repo, "demo-skill", "demo-skill", "9.0.0")  # uncommitted
        write_skill(self.s.inst, "demo-skill", "demo-skill", "2.0.0")
        self.assertNotIn("STALE", self.s.lint().stdout)

    def test_matches_by_frontmatter_name(self):
        self.s.commit_skill("2.0.0", name="real-name", dirname="src-dir")
        d = write_skill(self.s.inst, "other-dir", "real-name", "1.0.0")
        write_skill(self.s.inst, "unrelated", "unrelated", "0.0.1")
        r = self.s.lint()
        self.assertIn("STALE: real-name installed 1.0.0 at %s" % d, r.stdout)
        self.assertEqual(r.stdout.count("STALE"), 1, r.stdout)

    def test_never_reads_a_root_inside_the_repository(self):
        self.s.commit_skill("2.0.0")
        inside = os.path.join(self.s.repo, ".claude", "skills")
        write_skill(inside, "demo-skill", "demo-skill", "1.0.0")
        r = self.s.lint(roots=inside)
        self.assertNotIn("STALE", r.stdout)

    def test_outside_a_git_repository_prints_nothing(self):
        spec = os.path.join(self.s.tmp, "spec.md")
        with open(spec, "w", encoding="utf-8") as f:
            f.write(SPEC)
        write_skill(self.s.inst, "demo-skill", "demo-skill", "0.1.0")
        r = subprocess.run([sys.executable, SPEC_LINT, "--unattended", spec], text=True,
                           capture_output=True, env=self.s.env(self.s.inst))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("STALE", r.stdout)
        self.assertNotIn("NOTE", r.stdout)

    def test_default_roots_are_user_and_plugin_only(self):
        """No SPEC_LINT_SKILL_ROOTS: HOME's user roots are read; the cwd's project roots
        are not (HOME is a temporary directory, never the real one)."""
        self.s.commit_skill("2.0.0")
        project = os.path.join(self.s.tmp, "elsewhere")
        write_skill(os.path.join(project, ".claude", "skills"), "demo-skill", "demo-skill",
                    "0.5.0")
        env = self.s.env()
        r = subprocess.run([sys.executable, SPEC_LINT, self.s.spec], text=True,
                           capture_output=True, env=env, cwd=project)
        self.assertNotIn("STALE", r.stdout)
        d = write_skill(os.path.join(self.s.home, ".agents", "skills"), "demo-skill",
                        "demo-skill", "1.0.0")
        r = subprocess.run([sys.executable, SPEC_LINT, self.s.spec], text=True,
                           capture_output=True, env=env, cwd=project)
        self.assertIn("STALE: demo-skill installed 1.0.0 at %s" % d, r.stdout)

    def test_check_api(self):
        self.s.commit_skill("2.10.0")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "2.9.0")
        out = installed_check.check(self.s.spec, env=self.s.env(self.s.inst))
        self.assertEqual(len(out["stale"]), 1)
        self.assertEqual(out["notes"], [])


if __name__ == "__main__":
    unittest.main()
