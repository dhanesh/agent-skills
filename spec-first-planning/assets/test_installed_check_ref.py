#!/usr/bin/env python3
"""Unit tests for installed_check.py's default-branch lookup (R4).

The default branch is the target of refs/remotes/origin/HEAD when it exists, then
origin/main, main, origin/master and master, in that order; each STALE line names
the ref that was used.

Stdlib-only, offline, deterministic. Every test builds scratch git repositories in a
temporary directory (a clone is made from a local path, never the network) and points
HOME and SPEC_LINT_SKILL_ROOTS at temporary directories, so it never reads the real
~/.agents or ~/.claude.

Run standalone:  cd spec-first-planning/assets && python3 test_installed_check_ref.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import installed_check  # noqa: E402
from test_installed_check import SPEC_LINT, Scratch, write_skill  # noqa: E402


def stale_line(d, inst, ref, src):
    return ("STALE: demo-skill installed %s at %s is older than %s %s; reinstall it "
            "from the repository" % (inst, d, ref, src))


def notes(stdout):
    return [ln for ln in stdout.splitlines() if ln.startswith("NOTE: ")]


class DefaultRefTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.s = Scratch(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def rename_branch(self, new):
        self.s.git("branch", "-m", "main", new)

    # proof, part 1: a repository whose only branch is master
    def test_master_only_repository_gives_no_note_and_names_master(self):
        self.s.commit_skill("2.0.0")
        self.rename_branch("master")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "2.0.0")
        for flags in ((), ("--unattended",)):
            r = self.s.lint(*flags)
            self.assertEqual(r.returncode, 0, (flags, r.stdout))
            self.assertEqual(notes(r.stdout), [], r.stdout)
            self.assertNotIn("STALE", r.stdout)
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "1.0.0")
        r = self.s.lint()
        self.assertEqual(notes(r.stdout), [], r.stdout)
        self.assertIn(stale_line(d, "1.0.0", "master", "2.0.0"), r.stdout.splitlines())
        self.assertEqual(installed_check.default_ref(self.s.repo), "master")

    # proof, part 2: a clone whose origin/HEAD names trunk
    def test_clone_with_origin_head_on_trunk_names_origin_trunk(self):
        self.s.commit_skill("2.0.0")
        self.rename_branch("trunk")
        self.s.git("branch", "main")  # a stale main that the lookup must not prefer
        self.s.commit_skill("3.0.0")  # trunk moves ahead of main
        clone = os.path.join(self.s.tmp, "clone")
        subprocess.run(["git", "clone", "-q", "--no-local", self.s.repo, clone], check=True,
                       env=self.s.git_env, capture_output=True)
        head = subprocess.run(["git", "-C", clone, "symbolic-ref", "refs/remotes/origin/HEAD"],
                              capture_output=True, text=True, env=self.s.git_env)
        self.assertEqual(head.stdout.strip(), "refs/remotes/origin/trunk", head.stderr)
        self.assertEqual(installed_check.default_ref(clone), "origin/trunk")
        spec = os.path.join(clone, "docs", "spec.md")
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "2.5.0")
        r = subprocess.run([sys.executable, SPEC_LINT, spec], capture_output=True, text=True,
                           env=self.s.env(self.s.inst), cwd=clone)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(notes(r.stdout), [], r.stdout)
        self.assertIn(stale_line(d, "2.5.0", "origin/trunk", "3.0.0"), r.stdout.splitlines())
        r = subprocess.run([sys.executable, SPEC_LINT, "--unattended", spec],
                           capture_output=True, text=True, env=self.s.env(self.s.inst),
                           cwd=clone)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("FAIL: " + stale_line(d, "2.5.0", "origin/trunk", "3.0.0"),
                      r.stdout.splitlines())

    def test_origin_head_wins_over_origin_main(self):
        self.s.commit_skill("2.0.0")
        self.s.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.s.commit_skill("3.0.0")
        self.s.git("update-ref", "refs/remotes/origin/trunk", "HEAD")
        self.s.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual(installed_check.default_ref(self.s.repo), "origin/trunk")
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "2.0.0")
        out = installed_check.check(self.s.spec, env=self.s.env(self.s.inst))
        self.assertEqual(out["stale"], [stale_line(d, "2.0.0", "origin/trunk", "3.0.0")])

    def test_dangling_origin_head_falls_back(self):
        self.s.commit_skill("2.0.0")
        self.s.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone")
        self.assertEqual(installed_check.default_ref(self.s.repo), "main")

    def test_fallback_order(self):
        self.s.commit_skill("1.0.0")
        self.rename_branch("other")
        self.assertIsNone(installed_check.default_ref(self.s.repo))
        steps = [("refs/heads/master", "master"),
                 ("refs/remotes/origin/master", "origin/master"),
                 ("refs/heads/main", "main"),
                 ("refs/remotes/origin/main", "origin/main")]
        for full, short in steps:
            self.s.git("update-ref", full, "HEAD")
            self.assertEqual(installed_check.default_ref(self.s.repo), short, full)

    def test_no_ref_note_names_every_ref_tried(self):
        self.s.commit_skill("2.0.0")
        self.rename_branch("other")
        write_skill(self.s.inst, "demo-skill", "demo-skill", "1.0.0")
        out = installed_check.check(self.s.spec, env=self.s.env(self.s.inst))
        self.assertEqual(out["stale"], [])
        self.assertEqual(len(out["notes"]), 1, out)
        for ref in ("origin/HEAD", "origin/main", "'main'", "origin/master", "'master'"):
            self.assertIn(ref, out["notes"][0])

    def test_main_repository_unchanged(self):
        """B2: a repository whose default branch is main still names main."""
        self.s.commit_skill("2.10.0")
        d = write_skill(self.s.inst, "demo-skill", "demo-skill", "2.9.0")
        out = installed_check.check(self.s.spec, env=self.s.env(self.s.inst))
        self.assertEqual(out, {"stale": [stale_line(d, "2.9.0", "main", "2.10.0")],
                               "notes": []})


if __name__ == "__main__":
    unittest.main()
