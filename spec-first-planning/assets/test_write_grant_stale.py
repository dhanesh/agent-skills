#!/usr/bin/env python3
"""Unit tests for write_grant.py's installed-skill check (R2) — stdlib-only, offline.

write_grant runs the unattended lint in process, so it refuses a grant with the STALE
line when an installed skill is older than the default branch, and grants as before when
the installed copy is current or the comparison is unknown. Cells: InstalledCopy.older,
.current and .unknown x grant, for the autonomy grant (build_grant and the CLI) and the
grant derived from a pipeline grant (--under-pipeline).

Every test builds a scratch git repository in a temporary directory and points HOME and
SPEC_LINT_SKILL_ROOTS at temporary directories, so it never reads the real ~/.agents or
~/.claude.

Run standalone:  cd spec-first-planning/assets && python3 test_write_grant_stale.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import contract_check  # noqa: E402
import installed_check  # noqa: E402
import spec_to_tasks  # noqa: E402
import write_grant  # noqa: E402
from test_installed_check import write_skill  # noqa: E402
from test_spec_lint import FULL  # noqa: E402
from test_write_grant import GOOD_ANSWERS, _in_one_day  # noqa: E402
import test_write_grant_pipeline as twp  # noqa: E402

_SCRIPT = os.path.join(HERE, "write_grant.py")
SKILL = "demo-skill"


def _git_env(home):
    return dict(os.environ, HOME=home, GIT_CONFIG_NOSYSTEM="1",
                GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def _git(repo, home, *args):
    subprocess.run(["git", "-C", repo, *args], check=True, env=_git_env(home),
                   capture_output=True)


def commit_skill_on_main(repo, home, version):
    """Commit <repo>/demo-skill/SKILL.md at version on a branch named main."""
    if not os.path.isdir(os.path.join(repo, ".git")):
        _git(repo, home, "init", "-q")
    _git(repo, home, "checkout", "-q", "-B", "main")
    write_skill(repo, SKILL, SKILL, version)
    _git(repo, home, "add", SKILL)
    _git(repo, home, "commit", "-q", "-m", "skill %s" % version)


def stale_line(d, inst, src):
    return ("STALE: %s installed %s at %s is older than main %s; reinstall it from the "
            "repository" % (SKILL, inst, d, src))


class IsolatedEnv(unittest.TestCase):
    """A temp dir holding a fake HOME and an installed-skills root; os.environ points
    HOME and SPEC_LINT_SKILL_ROOTS at them for the whole test."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.inst = os.path.join(self.tmp, "installed")
        os.makedirs(self.home)
        os.makedirs(self.inst)
        patcher = mock.patch.dict(os.environ, {"HOME": self.home,
                                               installed_check.ENV_ROOTS: self.inst})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def install(self, version):
        return write_skill(self.inst, SKILL, SKILL, version)


class TestAutonomyGrant(IsolatedEnv):
    """build_grant and the CLI on a scratch repo whose main holds demo-skill 2.10.0."""

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.root, "docs"))
        commit_skill_on_main(self.root, self.home, "2.10.0")
        self.spec = os.path.join(self.root, "docs", "spec.md")
        with open(self.spec, "w", encoding="utf-8") as f:
            f.write(FULL)
        path = spec_to_tasks.write_task_plan_envelope(spec_to_tasks.derive_plan(FULL),
                                                      self.spec, self.root)
        self.plan_rel = os.path.relpath(path, self.root).replace(os.sep, "/")
        self.answers = dict(GOOD_ANSWERS, expires_at=_in_one_day())

    def build(self):
        return write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel,
                                       self.answers, "Dana")

    def cli(self):
        ans = os.path.join(self.tmp, "answers.json")
        with open(ans, "w", encoding="utf-8") as f:
            json.dump(self.answers, f)
        return subprocess.run(
            [sys.executable, _SCRIPT, "--root", self.root, "--spec", "docs/spec.md",
             "--plan", self.plan_rel, "--answers", ans, "--accepted-by", "Dana"],
            capture_output=True, text=True, env=dict(os.environ), cwd=self.root)

    # InstalledCopy.older x grant
    def test_older_refused_with_stale_line(self):
        d = self.install("2.9.0")
        with self.assertRaises(write_grant.GrantRefused) as cm:
            self.build()
        self.assertIn(stale_line(d, "2.9.0", "2.10.0"), str(cm.exception).splitlines())

    # InstalledCopy.current x grant (equal, shorter-equal, newer)
    def test_current_or_newer_grants(self):
        for v in ("2.10.0", "2.10", "2.11.0"):
            self.install(v)
            st = self.build()
            self.assertEqual(st["predicateType"], contract_check.GRANT_KIND, v)

    # InstalledCopy.unknown x grant: a version that does not parse
    def test_unparsable_installed_version_grants(self):
        self.install("latest")
        self.build()

    # InstalledCopy.unknown x grant: no main or origin/main ref
    def test_no_default_branch_grants(self):
        self.install("1.0.0")
        _git(self.root, self.home, "branch", "-m", "main", "trunk")
        self.assertEqual(installed_check.default_ref(self.root), None)
        self.build()

    def test_empty_override_turns_the_check_off(self):
        self.install("1.0.0")
        with mock.patch.dict(os.environ, {installed_check.ENV_ROOTS: ""}):
            self.build()

    def test_tools_without_installed_check_grant(self):
        """A partial copy (no installed_check.py beside spec_lint.py) never crashes."""
        self.install("1.0.0")
        with mock.patch.dict(sys.modules, {"installed_check": None}):
            self.assertEqual(write_grant.stale_installed(self.spec), [])


class TestAutonomyGrantCli(IsolatedEnv):
    """The CLI on a ready repo (workflow_testkit: every pre-grant workflow step passes,
    spec R8) whose main also holds demo-skill 2.10.0."""

    def setUp(self):
        super().setUp()
        import workflow_testkit as K
        r = K.ready_repo(root=os.path.join(self.tmp, "repo"), slug="spec")
        self.root, self.plan_rel = r["root"], r["plan"]
        _git(self.root, self.home, "switch", "-q", "main")
        write_skill(self.root, SKILL, SKILL, "2.10.0")
        _git(self.root, self.home, "add", SKILL)
        _git(self.root, self.home, "commit", "-q", "-m", "skill 2.10.0")
        _git(self.root, self.home, "switch", "-q", r["work_branch"])
        self.answers = K.good_answers(r)

    cli = TestAutonomyGrant.cli

    # The proof: REFUSED naming the STALE skill, update the copy, then GRANT:
    def test_cli_refuses_then_grants_after_reinstall(self):
        d = self.install("2.9.0")
        r = self.cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("REFUSED: "), r.stdout)
        self.assertIn(stale_line(d, "2.9.0", "2.10.0"), r.stdout.splitlines())
        self.assertNotIn("GRANT: ", r.stdout)
        self.install("2.10.0")
        r = self.cli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.strip().splitlines()[-1].startswith("GRANT: "), r.stdout)
        self.assertNotIn("STALE", r.stdout)


class TestDerivedGrant(IsolatedEnv, twp.UnderPipelineBase):
    """--under-pipeline runs the same unattended lint, so it refuses a stale install too."""

    def setUp(self):
        IsolatedEnv.setUp(self)
        twp.UnderPipelineBase.setUp(self)
        commit_skill_on_main(self.root, self.home, "2.10.0")

    def tearDown(self):
        twp.UnderPipelineBase.tearDown(self)
        IsolatedEnv.tearDown(self)

    # InstalledCopy.older x grant
    def test_older_refused_with_fail_stale_line(self):
        d = self.install("2.9.0")
        rc, out, _ = self.derive(self.autopicked_plan())
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL: " + stale_line(d, "2.9.0", "2.10.0"), out.splitlines())
        self.assertNotIn("GRANT: ", out)

    # InstalledCopy.current x grant
    def test_current_grants(self):
        self.install("2.10.0")
        rc, out, _ = self.derive(self.autopicked_plan())
        self.assertEqual(rc, 0, out)
        self.derived_path(out)

    # InstalledCopy.unknown x grant
    def test_unparsable_grants(self):
        self.install("2.x")
        rc, out, _ = self.derive(self.autopicked_plan())
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
