#!/usr/bin/env python3
"""Tests for scripts/bench/bench.py stage, prepare and check (stdlib only, offline).

Every scratch folder is made with tempfile outside the repository and removed after the
test. HOME points at a temporary folder, so git reads no user configuration.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.join(HERE, "bench.py")
T1 = os.path.join(HERE, "tasks", "t1")
sys.path.insert(0, HERE)
import bench  # noqa: E402

ROOT = os.path.realpath(subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE,
                                       capture_output=True, text=True, check=True).stdout.strip())


class BenchCli(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-cli-"))
        self.assertFalse(bench.is_inside(self.tmp, ROOT), "tempdir is inside the repository")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.env = dict(os.environ, HOME=self.home, SPEC_LINT_SKILL_ROOTS=self.home,
                        GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_bench(self, *args):
        return subprocess.run([sys.executable, BENCH] + list(args), capture_output=True,
                              text=True, env=self.env, timeout=120)

    def git(self, cwd, *args):
        return subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True,
                              env=self.env, check=True).stdout.strip()

    # --- stage ---------------------------------------------------------------------------

    def test_stage_head(self):
        out = os.path.join(self.tmp, "stage")
        proc = self.run_bench("stage", "--variant", "a1b2c3", "HEAD", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        dest = os.path.join(out, "variant-a1b2c3")
        self.assertEqual(sorted(os.listdir(dest)), sorted(bench.FACTORY_SKILLS))
        for skill in bench.FACTORY_SKILLS:
            self.assertTrue(os.path.isfile(os.path.join(dest, skill, "SKILL.md")), skill)
        commit = self.git(ROOT, "rev-parse", "HEAD")
        lines = sorted("%s %s" % (s, self.git(ROOT, "rev-parse", "HEAD:" + s))
                       for s in bench.FACTORY_SKILLS)
        want = hashlib.sha256("\n".join(lines).encode()).hexdigest()
        self.assertEqual(proc.stdout.strip(),
                         "STAGE: HEAD %s %s tree=%s" % (commit, dest, want))

    def test_stage_random_variant_hides_ref(self):
        out = os.path.join(self.tmp, "stage")
        proc = self.run_bench("stage", "HEAD", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        names = os.listdir(out)
        self.assertEqual(len(names), 1)
        self.assertRegex(names[0], r"^variant-[0-9a-f]{6}$")
        self.assertRegex(proc.stdout, r"^STAGE: HEAD [0-9a-f]{40} \S+variant-[0-9a-f]{6} "
                                      r"tree=[0-9a-f]{64}\n$")

    def test_stage_bad_variant(self):
        proc = self.run_bench("stage", "--variant", "XYZ", "HEAD", os.path.join(self.tmp, "s"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("usage:", proc.stderr)

    def test_stage_unknown_ref(self):
        proc = self.run_bench("stage", "no-such-ref-xyz", os.path.join(self.tmp, "s"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("usage:", proc.stderr)
        self.assertIn("no-such-ref-xyz", proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "s")))

    def test_stage_missing_skill(self):
        # The first commit of the repository holds none of the eleven skills. A shallow
        # clone has no first commit: its root is the shallow boundary, which holds them all.
        if self.git(ROOT, "rev-parse", "--is-shallow-repository") == "true":
            self.skipTest("shallow clone: the first commit is not in this checkout")
        first = self.git(ROOT, "rev-list", "--max-parents=0", "HEAD").splitlines()[0]
        proc = self.run_bench("stage", first, os.path.join(self.tmp, "s"))
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("skill idea-validation is missing", proc.stderr)

    # --- prepare -------------------------------------------------------------------------

    def test_prepare_t1(self):
        work = os.path.join(self.tmp, "work")
        proc = self.run_bench("prepare", "t1", work)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "PREPARE: t1 %s" % work)
        self.assertEqual(sorted(n for n in os.listdir(work) if n != ".git"),
                         sorted(os.listdir(os.path.join(T1, "fixture"))))
        self.assertEqual(self.git(work, "rev-list", "--count", "HEAD"), "1")
        # git before 2.45 prints a UTC offset as +00:00 in %aI; newer git prints Z.
        line = self.git(work, "log", "-1", "--format=%an <%ae> %cn <%ce> %aI")
        self.assertEqual(re.sub(r"\+00:00$", "Z", line),
                         "bench <bench@example.invalid> bench <bench@example.invalid> "
                         "2026-01-01T00:00:00Z")
        self.assertEqual(self.git(work, "status", "--porcelain"), "")
        origin = work + ".origin.git"
        self.assertEqual(self.git(work, "remote", "get-url", "origin"), origin)
        self.assertEqual(self.git(origin, "rev-parse", "--is-bare-repository"), "true")
        self.assertEqual(self.git(origin, "rev-parse", "main"), self.git(work, "rev-parse", "HEAD"))
        self.assertEqual(bench.leak_check(T1, work), [])
        tracked = self.git(work, "ls-files").splitlines()
        for name in ("checks.py", "pr.json"):
            self.assertNotIn(name, tracked)

    def test_prepare_same_commit_twice(self):
        a, b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        self.assertEqual(self.run_bench("prepare", "t1", a).returncode, 0)
        self.assertEqual(self.run_bench("prepare", "t1", b).returncode, 0)
        self.assertEqual(self.git(a, "rev-parse", "HEAD"), self.git(b, "rev-parse", "HEAD"))

    def test_prepare_refuses_inside_repo(self):
        inside = os.path.join(HERE, "tasks", "t1", "no-such-workdir")
        proc = self.run_bench("prepare", "t1", inside)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(inside, proc.stderr)
        self.assertIn("inside the work tree", proc.stderr)
        self.assertFalse(os.path.exists(inside))

    def test_prepare_refuses_symlink_into_repo(self):
        link = os.path.join(self.tmp, "link")
        os.symlink(HERE, link)
        target = os.path.join(link, "no-such-workdir")
        proc = self.run_bench("prepare", "t1", target)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(target, proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(HERE, "no-such-workdir")))

    def test_prepare_refuses_non_empty(self):
        work = os.path.join(self.tmp, "full")
        os.makedirs(work)
        with open(os.path.join(work, "x.txt"), "w") as fh:
            fh.write("x")
        proc = self.run_bench("prepare", "t1", work)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(work, proc.stderr)
        self.assertIn("not an empty folder", proc.stderr)

    def test_prepare_unknown_task(self):
        proc = self.run_bench("prepare", "t99", os.path.join(self.tmp, "w"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("usage:", proc.stderr)
        self.assertIn("t99", proc.stderr)

    def test_leak_check_finds_hidden_file(self):
        work = os.path.join(self.tmp, "leaky")
        shutil.copytree(os.path.join(T1, "fixture"), work)
        shutil.copy(os.path.join(T1, "hidden", "checks.py"), os.path.join(work, "renamed.py"))
        shutil.copy(os.path.join(T1, "good", "pr.json"), os.path.join(work, "pr.json"))
        leaks = bench.leak_check(T1, work)
        self.assertEqual(len(leaks), 2, leaks)
        self.assertTrue(any("renamed.py" in l and "hidden/checks.py" in l for l in leaks))
        self.assertTrue(any(l.startswith("pr.json") for l in leaks))

    # --- check ---------------------------------------------------------------------------

    def test_check_good_passes(self):
        proc = self.run_bench("check", "t1", os.path.join(T1, "good"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"CHECKS_RESULT: (\d+)/\1 outcome")
        self.assertNotIn(" fail", proc.stdout)

    def test_check_bad_fails(self):
        proc = self.run_bench("check", "t1", os.path.join(T1, "bad"))
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"CHECK: \S+ outcome fail")

    def test_check_unknown_task(self):
        proc = self.run_bench("check", "../t1", os.path.join(T1, "good"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("usage:", proc.stderr)

    def test_unknown_command(self):
        proc = self.run_bench("frobnicate")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("usage:", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
