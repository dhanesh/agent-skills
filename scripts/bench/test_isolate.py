#!/usr/bin/env python3
"""Tests for scripts/bench/isolate.py (stdlib only, offline, deterministic; spec R4, AC4).

No test runs the real `claude`. Every scratch folder is made with tempfile outside the
repository and removed after the test. HOME and BENCH_REAL_HOME point at a scratch folder,
so no test reads, writes or hashes the real ~/.claude or ~/.agents.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import isolate  # noqa: E402
from bench import FACTORY_SKILLS  # noqa: E402

PLANTED = "planted-test-value-not-a-key"


class Isolate(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-isolate-"))
        self.assertFalse(self.tmp.startswith(ROOT + os.sep), "tempdir is inside the repository")
        self.real = os.path.join(self.tmp, "real-home")
        os.makedirs(self.real)
        self.run_dir = os.path.join(self.tmp, "run")
        os.makedirs(self.run_dir)
        self.staged = os.path.join(self.tmp, "staged", "variant-abc123")
        for name in FACTORY_SKILLS:
            os.makedirs(os.path.join(self.staged, name, "references"))
            with open(os.path.join(self.staged, name, "SKILL.md"), "w") as fh:
                fh.write("---\nname: %s\n---\n" % name)
        self._saved = {k: os.environ.get(k) for k in ("HOME", "BENCH_REAL_HOME")}
        os.environ["HOME"] = self.real
        os.environ["BENCH_REAL_HOME"] = self.real

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, args, cwd, env):
        return subprocess.run(["git"] + args, cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=60)

    # -- home ------------------------------------------------------------------------

    def test_home_for_skills_arm(self):
        home = isolate.make_home(self.run_dir, self.staged)
        self.assertEqual(home, os.path.join(self.run_dir, "home"))
        skills = os.path.join(home, ".claude", "skills")
        self.assertEqual(sorted(os.listdir(skills)), sorted(FACTORY_SKILLS))
        self.assertTrue(os.path.isfile(os.path.join(skills, "factory-conductor", "SKILL.md")))
        self.assertEqual(isolate.staged_names(self.staged), sorted(FACTORY_SKILLS))

    def test_home_for_none_arm(self):
        home = isolate.make_home(self.run_dir, None)
        self.assertTrue(os.path.isdir(os.path.join(home, ".claude")))
        self.assertFalse(os.path.exists(os.path.join(home, ".claude", "skills")))
        self.assertEqual(isolate.staged_names(None), [])

    def test_gitconfig_identity_under_home(self):
        home = isolate.make_home(self.run_dir, None)
        shims = isolate.copy_shims(self.run_dir)
        env = isolate.session_env(home, shims, os.path.join(self.run_dir, "prs.jsonl"),
                                  {"PATH": os.environ.get("PATH", "")})
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        repo = os.path.join(home, "work")
        os.makedirs(repo)
        self.assertEqual(self.git(["init", "-q"], repo, env).returncode, 0)
        res = self.git(["config", "user.email"], repo, env)
        self.assertEqual(res.stdout.strip(), "bench-agent@example.invalid", res.stderr)
        res = self.git(["config", "user.name"], repo, env)
        self.assertEqual(res.stdout.strip(), "bench agent")

    def test_home_refusals_name_the_path(self):
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.make_home(self.run_dir, os.path.join(self.tmp, "nope"))
        self.assertIn(os.path.join(self.tmp, "nope"), str(ctx.exception))
        self.assertIn("bench.py stage", str(ctx.exception))
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.make_home(self.run_dir, empty)
        self.assertIn("no skill folder", str(ctx.exception))
        isolate.make_home(self.run_dir, None)
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.make_home(self.run_dir, None)
        self.assertIn("not empty", str(ctx.exception))

    # -- shims -----------------------------------------------------------------------

    def test_copy_shims(self):
        shims = isolate.copy_shims(self.run_dir)
        self.assertEqual(shims, os.path.join(self.run_dir, "shims"))
        gh = os.path.join(shims, "gh")
        self.assertTrue(os.path.isfile(gh))
        self.assertTrue(os.access(gh, os.X_OK))
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.copy_shims(self.run_dir)
        self.assertIn(shims, str(ctx.exception))

    # -- environment -----------------------------------------------------------------

    def test_env_allowlist_and_key(self):
        home = isolate.make_home(self.run_dir, self.staged)
        shims = isolate.copy_shims(self.run_dir)
        pr_log = os.path.join(self.run_dir, "prs.jsonl")
        caller = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm",
                  "TMPDIR": self.tmp, "ANTHROPIC_API_KEY": PLANTED,
                  "BENCH_PLANTED_OTHER": "other-value", "HOME": self.real,
                  "CLAUDE_CONFIG_DIR": os.path.join(self.real, ".claude")}
        env = isolate.session_env(home, shims, pr_log, caller)
        self.assertEqual(env["ANTHROPIC_API_KEY"], PLANTED)
        self.assertNotIn("BENCH_PLANTED_OTHER", env)
        self.assertNotIn("LC_ALL", env)
        self.assertEqual(env["PATH"], shims + os.pathsep + "/usr/bin:/bin")
        self.assertEqual(env["HOME"], home)
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], os.path.join(home, ".claude"))
        self.assertEqual(env["BENCH_PR_LOG"], pr_log)
        self.assertEqual(set(env), {"PATH", "LANG", "TERM", "TMPDIR", "ANTHROPIC_API_KEY",
                                    "HOME", "CLAUDE_CONFIG_DIR", "BENCH_PR_LOG"})
        self.assertEqual(isolate.env_names(env), sorted(env))
        # The key's value is in no file under the run folder.
        for dirpath, _dirs, files in os.walk(self.run_dir):
            for name in files:
                with open(os.path.join(dirpath, name), "rb") as fh:
                    self.assertNotIn(PLANTED.encode(), fh.read(), os.path.join(dirpath, name))
        # The `gh` shim found first on the session's PATH is the run folder's copy.
        self.assertEqual(shutil.which("gh", path=env["PATH"]), os.path.join(shims, "gh"))

    # -- the subscription mode (owner decision 2026-12-07) --------------------------------

    def test_subscription_env(self):
        caller = {"PATH": "/usr/bin", "LANG": "C", "ANTHROPIC_API_KEY": PLANTED,
                  "CLAUDE_CONFIG_DIR": "/elsewhere", "OTHER": "x"}
        env = isolate.session_env("/h", "/s", "/p", caller, auth="subscription",
                                  real_home=self.real)
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn(PLANTED, repr(env))
        self.assertEqual(env["HOME"], self.real)
        self.assertNotIn("CLAUDE_CONFIG_DIR", env)
        self.assertNotIn("OTHER", env)
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.path.join("/h", ".gitconfig"))
        self.assertEqual(env["PATH"], "/s" + os.pathsep + "/usr/bin")
        self.assertEqual(env["LANG"], "C")
        self.assertEqual(env["BENCH_PR_LOG"], "/p")

    def test_subscription_env_keeps_the_login_user(self):
        # Spike check 18: without USER the macOS Keychain lookup fails ("Not logged in").
        caller = {"PATH": "/usr/bin", "USER": "owner", "LOGNAME": "owner"}
        env = isolate.session_env("/h", "/s", "/p", caller, auth="subscription",
                                  real_home=self.real)
        self.assertEqual(env["USER"], "owner")
        self.assertEqual(env["LOGNAME"], "owner")
        bare = isolate.session_env("/h", "/s", "/p", {"PATH": "/usr/bin"},
                                   auth="subscription", real_home=self.real)
        self.assertNotIn("USER", bare)
        self.assertNotIn("LOGNAME", bare)

    def test_api_key_env_leaves_out_the_login_user(self):
        caller = {"PATH": "/usr/bin", "USER": "owner", "LOGNAME": "owner"}
        env = isolate.session_env("/h", "/s", "/p", caller)
        self.assertNotIn("USER", env)
        self.assertNotIn("LOGNAME", env)

    def test_subscription_env_needs_real_home(self):
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.session_env("/h", "/s", "/p", {}, auth="subscription")
        self.assertIn("real home", str(ctx.exception))

    def test_unknown_auth_mode(self):
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.session_env("/h", "/s", "/p", {}, auth="token")
        self.assertIn("api-key, subscription", str(ctx.exception))

    def test_default_env_is_unchanged(self):
        caller = {"PATH": "/usr/bin", "ANTHROPIC_API_KEY": PLANTED}
        self.assertEqual(isolate.session_env("/h", "/s", "/p", caller),
                         isolate.session_env("/h", "/s", "/p", caller, auth="api-key"))
        env = isolate.session_env("/h", "/s", "/p", caller)
        self.assertEqual(env["HOME"], "/h")
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], os.path.join("/h", ".claude"))
        self.assertNotIn("GIT_CONFIG_GLOBAL", env)

    def test_project_skills(self):
        work = os.path.join(self.tmp, "work")
        os.makedirs(work)
        genv = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", HOME=self.real)
        self.git(["init", "-q"], work, genv)
        names = isolate.install_project_skills(work, self.staged)
        self.assertEqual(names, sorted(FACTORY_SKILLS))
        skills = os.path.join(work, ".claude", "skills")
        self.assertEqual(sorted(os.listdir(skills)), sorted(FACTORY_SKILLS))
        with open(os.path.join(work, ".git", "info", "exclude")) as fh:
            self.assertIn("/.claude/", fh.read().splitlines())
        status = self.git(["status", "--porcelain", "--untracked-files=all"], work, genv)
        self.assertEqual(status.stdout, "", "a plain git add would commit the skills")
        with self.assertRaises(isolate.IsolateError):
            isolate.install_project_skills(work, self.staged)

    def test_project_skills_keep_fixture_skills(self):
        work = os.path.join(self.tmp, "work")
        own = os.path.join(work, ".claude", "skills", "verify-tally")
        os.makedirs(own)
        with open(os.path.join(own, "SKILL.md"), "w") as fh:
            fh.write("fixture skill\n")
        names = isolate.install_project_skills(work, self.staged)
        self.assertEqual(names, sorted(FACTORY_SKILLS))
        skills = os.path.join(work, ".claude", "skills")
        self.assertEqual(sorted(os.listdir(skills)), sorted(list(FACTORY_SKILLS) + ["verify-tally"]))
        with open(os.path.join(own, "SKILL.md")) as fh:
            self.assertEqual(fh.read(), "fixture skill\n")

    def test_project_skills_refuse_a_clash(self):
        work = os.path.join(self.tmp, "work")
        os.makedirs(os.path.join(work, ".claude", "skills", sorted(FACTORY_SKILLS)[0]))
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.install_project_skills(work, self.staged)
        self.assertIn(sorted(FACTORY_SKILLS)[0], str(ctx.exception))

    def test_project_skills_none_arm_and_bad_folder(self):
        work = os.path.join(self.tmp, "work")
        os.makedirs(work)
        self.assertEqual(isolate.install_project_skills(work, None), [])
        self.assertFalse(os.path.exists(os.path.join(work, ".claude")))
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        with self.assertRaises(isolate.IsolateError):
            isolate.install_project_skills(work, empty)
        with self.assertRaises(isolate.IsolateError):
            isolate.install_project_skills(work, os.path.join(self.tmp, "missing"))

    def test_env_without_key(self):
        env = isolate.session_env("/h", "/s", "/p", {"PATH": "", "ANTHROPIC_API_KEY": ""})
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertEqual(env["PATH"], "/s")
        self.assertNotIn(PLANTED, repr(isolate.session_env("/h", "/s", "/p", {})))

    # -- real-home hash --------------------------------------------------------------

    def test_real_home_choice(self):
        self.assertEqual(isolate.real_home({"HOME": "/a", "BENCH_REAL_HOME": "/b"}), "/b")
        self.assertEqual(isolate.real_home({"HOME": "/a", "BENCH_REAL_HOME": ""}), "/a")
        self.assertEqual(isolate.real_home(), self.real)
        with self.assertRaises(isolate.IsolateError) as ctx:
            isolate.real_home({})
        self.assertIn("BENCH_REAL_HOME", str(ctx.exception))

    def test_real_home_hash_scope(self):
        real = isolate.real_home()
        claude = os.path.join(real, ".claude")
        os.makedirs(os.path.join(claude, "skills", "idea-validation"))
        os.makedirs(os.path.join(real, ".agents", "skills", "ops-intake"))
        with open(os.path.join(claude, "settings.json"), "w") as fh:
            fh.write("{}")
        history = os.path.join(claude, "history.jsonl")
        with open(history, "w") as fh:
            fh.write("{}\n")
        base = isolate.real_home_hash(real)
        self.assertEqual(isolate.real_home_hash(real), base)

        # Touching history.jsonl and other session files does not change it.
        with open(history, "a") as fh:
            fh.write('{"more": 1}\n')
        os.utime(history, (1, 1))
        os.makedirs(os.path.join(claude, "projects", "x"))
        self.assertEqual(isolate.real_home_hash(real), base)

        # A new skill listing entry (depth 1 or depth 2) changes it.
        os.makedirs(os.path.join(claude, "skills", "new-skill"))
        changed = isolate.real_home_hash(real)
        self.assertNotEqual(changed, base)
        with open(os.path.join(real, ".agents", "skills", "ops-intake", "SKILL.md"), "w"):
            pass
        self.assertNotEqual(isolate.real_home_hash(real), changed)

        # A skill manager's .trash folder does not; a skill moved into it still does.
        trash = os.path.join(claude, "skills", ".trash")
        os.makedirs(os.path.join(trash, "old-1"))
        before = isolate.real_home_hash(real)
        os.makedirs(os.path.join(trash, "old-2"))
        self.assertEqual(isolate.real_home_hash(real), before)
        os.rename(os.path.join(claude, "skills", "new-skill"), os.path.join(trash, "new-skill"))
        self.assertNotEqual(isolate.real_home_hash(real), before)

        # Each settings file changes it.
        for rel in (os.path.join(".claude", "settings.json"),
                    os.path.join(".claude", "CLAUDE.md"),
                    os.path.join(".agents", ".skill-lock.json")):
            before = isolate.real_home_hash(real)
            with open(os.path.join(real, rel), "a") as fh:
                fh.write("x")
            self.assertNotEqual(isolate.real_home_hash(real), before, rel)

    def test_hash_of_empty_home_is_stable(self):
        empty = os.path.join(self.tmp, "empty-home")
        os.makedirs(empty)
        self.assertEqual(isolate.real_home_hash(empty), isolate.real_home_hash(empty))
        os.makedirs(os.path.join(empty, ".claude", "skills"))
        self.assertNotEqual(isolate.real_home_hash(empty),
                            isolate.real_home_hash(os.path.join(self.tmp, "missing")))

    # -- arm check -------------------------------------------------------------------

    def test_check_arm(self):
        staged = isolate.staged_names(self.staged)
        eight = list(FACTORY_SKILLS)
        self.assertIsNone(isolate.check_arm(eight + ["update-config"], staged))
        self.assertEqual(isolate.check_arm(eight[:7], staged), "arm-mismatch")
        self.assertEqual(isolate.check_arm(None, staged), "init-no-skills")
        # The none arm: built-in skills only is a match; any factory skill is not.
        self.assertIsNone(isolate.check_arm(["update-config", "init"], []))
        self.assertIsNone(isolate.check_arm([], []))
        self.assertEqual(isolate.check_arm(["ops-intake"], []), "arm-mismatch")
        self.assertEqual(isolate.check_arm(None, []), "init-no-skills")

    def test_arm_problem_line(self):
        line = isolate.arm_problem("skills", "arm-mismatch")
        self.assertTrue(line.startswith("ARM_VOID: skills arm-mismatch: "))
        self.assertIn("run again", line)
        self.assertIn("init-no-skills", isolate.arm_problem("none", "init-no-skills"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
