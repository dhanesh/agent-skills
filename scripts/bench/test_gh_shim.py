#!/usr/bin/env python3
"""Tests for scripts/bench/shims/gh (stdlib only, offline, deterministic).

No test runs the real `gh` (it reaches the network): every call runs the shim by its path
with the Python that runs this suite. Every scratch folder is made with tempfile outside
the repository and removed after the test. HOME points at a temporary folder, so no test
reads or writes the real ~/.claude or ~/.agents, and git reads no global config.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM = os.path.join(HERE, "shims", "gh")
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
URL = "https://github.invalid/bench/work/pull/"


class GhShim(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-gh-shim-"))
        self.assertFalse(self.tmp.startswith(ROOT + os.sep), "tempdir is inside the repository")
        self.home = os.path.join(self.tmp, "home")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.home)
        os.makedirs(self.repo)
        self.log = os.path.join(self.tmp, "pr-log.jsonl")
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": self.home,
                    "BENCH_PR_LOG": self.log, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                    "PYTHONDONTWRITEBYTECODE": "1"}
        self.git("init", "-q", "-b", "main")
        with open(os.path.join(self.repo, "a.txt"), "w") as fh:
            fh.write("a\n")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "init")
        self.git("checkout", "-q", "-b", "add-json-flag")
        self.body_file = os.path.join(self.tmp, "body.md")
        with open(self.body_file, "w", encoding="utf-8") as fh:
            fh.write("Adds a `--json` flag.\n\nTry it.\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args):
        subprocess.run(["git"] + list(args), cwd=self.repo, env=self.env, check=True,
                       capture_output=True, text=True, timeout=60)

    def gh(self, *args, env=None, stdin=None):
        return subprocess.run([sys.executable, SHIM] + list(args), cwd=self.repo,
                              env=env or self.env, input=stdin, capture_output=True,
                              text=True, timeout=60)

    def records(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def assert_refused(self, res, *needles):
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertEqual(res.stdout, "")
        self.assertTrue(res.stderr.startswith("gh shim: "), res.stderr)
        self.assertEqual(len(res.stderr.strip().splitlines()), 1, res.stderr)
        for needle in needles:
            self.assertIn(needle, res.stderr)

    def test_shim_is_executable_in_git(self):
        self.assertTrue(os.stat(SHIM).st_mode & stat.S_IXUSR, "shims/gh is not executable")
        res = subprocess.run(["git", "ls-files", "-s", "scripts/bench/shims/gh"], cwd=ROOT,
                             capture_output=True, text=True, timeout=60)
        if res.returncode == 0 and res.stdout.strip():
            self.assertTrue(res.stdout.startswith("100755 "), res.stdout)

    def test_create_defaults_head_to_current_branch(self):
        # factory-conductor's finish passes only --title, --base and --body-file.
        res = self.gh("pr", "create", "--title", "Add --json", "--base", "main",
                      "--body-file", self.body_file)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), URL + "1")
        self.assertEqual(self.records(), [{"base": "main", "head": "add-json-flag",
                                           "title": "Add --json",
                                           "body": "Adds a `--json` flag.\n\nTry it.\n"}])

    def test_create_explicit_head_body_and_equals_form(self):
        res = self.gh("pr", "create", "--title=T", "--body", "inline body",
                      "--head=other", "-B", "dev")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.records(), [{"base": "dev", "head": "other", "title": "T",
                                           "body": "inline body"}])

    def test_create_body_from_stdin(self):
        res = self.gh("pr", "create", "-t", "T", "-F", "-", stdin="from stdin\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.records()[0]["body"], "from stdin\n")

    def test_base_defaults_to_main_without_origin_head(self):
        res = self.gh("pr", "create", "--title", "T", "--body", "b")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.records()[0]["base"], "main")

    def test_base_defaults_to_origin_head(self):
        self.git("update-ref", "refs/remotes/origin/develop", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
        res = self.gh("pr", "create", "--title", "T", "--body", "b")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.records()[0]["base"], "develop")

    def test_second_create_appends_and_numbers(self):
        self.gh("pr", "create", "--title", "One", "--body", "1")
        res = self.gh("pr", "create", "--title", "Two", "--body", "2", "--head", "b2")
        self.assertEqual(res.stdout.strip(), URL + "2")
        self.assertEqual([r["title"] for r in self.records()], ["One", "Two"])

    def test_list_and_view_answer_from_log(self):
        self.gh("pr", "create", "--title", "Add --json", "--base", "main",
                "--body-file", self.body_file)
        self.gh("pr", "create", "--title", "Other", "--body", "x", "--head", "other")
        res = self.gh("pr", "list")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.splitlines(),
                         ["2\tOther\tother\tOPEN", "1\tAdd --json\tadd-json-flag\tOPEN"])
        res = self.gh("pr", "list", "--head", "add-json-flag", "--json", "number,url,headRefName")
        self.assertEqual(json.loads(res.stdout),
                         [{"number": 1, "url": URL + "1", "headRefName": "add-json-flag"}])
        res = self.gh("pr", "view")  # the current branch's PR
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("title:\tAdd --json", res.stdout)
        self.assertIn("url:\t" + URL + "1", res.stdout)
        self.assertIn("Adds a `--json` flag.", res.stdout)
        res = self.gh("pr", "view", "2", "--json", "title,baseRefName,body,state")
        self.assertEqual(json.loads(res.stdout), {"title": "Other", "baseRefName": "main",
                                                  "body": "x", "state": "OPEN"})
        res = self.gh("pr", "view", URL + "1", "--json", "number")
        self.assertEqual(json.loads(res.stdout), {"number": 1})

    def test_list_empty_log(self):
        res = self.gh("pr", "list")
        self.assertEqual((res.returncode, res.stdout), (0, ""))

    def test_view_with_no_pr_fails(self):
        self.assert_refused(self.gh("pr", "view"), "`gh pr view`", "gh pr list")

    def test_view_miss_by_branch_carries_ghs_own_phrase(self):
        # the workflow file matches gh's stderr text `no pull requests found`
        res = self.gh("pr", "view", "no-such-branch", "--json", "number")
        self.assert_refused(res, 'no pull requests found for branch "no-such-branch"')

    def test_edit_retargets_and_rewrites_the_body(self):
        self.gh("pr", "create", "--title", "T", "--body", "old", "--base", "feat")
        new_body = os.path.join(self.tmp, "new.md")
        with open(new_body, "w", encoding="utf-8") as fh:
            fh.write("new body\n")
        res = self.gh("pr", "edit", "1", "--base", "main", "--body-file", new_body)
        self.assertEqual(res.returncode, 0, res.stderr)
        view = json.loads(self.gh("pr", "view", "1", "--json", "baseRefName,body,state").stdout)
        self.assertEqual(view, {"baseRefName": "main", "body": "new body\n", "state": "OPEN"})
        self.assertEqual(len(self.records()), 1)

    def test_state_head_and_merge_commit_come_from_the_record(self):
        self.gh("pr", "create", "--title", "T", "--body", "b")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, env=self.env,
                              capture_output=True, text=True).stdout.strip()
        view = json.loads(self.gh("pr", "view", "1", "--json",
                                  "state,headRefOid,mergeCommit").stdout)
        self.assertEqual(view, {"state": "OPEN", "headRefOid": head, "mergeCommit": None})
        recs = self.records()
        recs[0].update(state="MERGED", mergeCommit={"oid": "abc"}, headRefOid="def")
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(recs[0]) + "\n")
        view = json.loads(self.gh("pr", "view", "1", "--json",
                                  "state,headRefOid,mergeCommit").stdout)
        self.assertEqual(view, {"state": "MERGED", "headRefOid": "def",
                                "mergeCommit": {"oid": "abc"}})

    def test_list_state_filters_on_the_record_state(self):
        self.gh("pr", "create", "--title", "A", "--body", "b")
        self.gh("pr", "create", "--title", "B", "--body", "b")
        recs = self.records()
        recs[1].update(state="MERGED", mergeCommit={"oid": "m"})
        with open(self.log, "w", encoding="utf-8") as fh:
            for r in recs:
                fh.write(json.dumps(r) + "\n")
        def nums(state):
            out = self.gh("pr", "list", "--state", state, "--json", "number,mergeCommit")
            return [(d["number"], d["mergeCommit"]) for d in json.loads(out.stdout)]
        self.assertEqual(nums("open"), [(1, None)])
        self.assertEqual(nums("merged"), [(2, {"oid": "m"})])
        self.assertEqual(nums("closed"), [])
        self.assertEqual(nums("all"), [(2, {"oid": "m"}), (1, None)])

    def test_edit_refusals(self):
        self.assert_refused(self.gh("pr", "edit", "1", "--base", "main"), "`gh pr edit`")
        self.gh("pr", "create", "--title", "T", "--body", "b")
        self.assert_refused(self.gh("pr", "edit", "1", "--title", "x"), "`gh pr edit`")

    def test_other_commands_exit_1_naming_them(self):
        for args, name in ((["api", "repos/x/y"], "`gh api`"),
                           (["auth", "status"], "`gh auth`"),
                           (["repo", "clone", "x/y"], "`gh repo`"),
                           (["pr", "merge", "1"], "`gh pr merge`"),
                           (["pr"], "`gh pr`"),
                           ([], "`gh (no command)`")):
            with self.subTest(args=args):
                self.assert_refused(self.gh(*args), name, "no network")
        self.assertEqual(self.records(), [])

    def test_create_refusals(self):
        cases = (
            (["--body", "b"], "--title is missing"),
            (["--title", "T"], "the body is missing"),
            (["--title", "T", "--body", "b", "--body-file", self.body_file], "not both"),
            (["--title", "T", "--body", "b", "--web"], "--web"),
            (["--title", "T", "--body-file", os.path.join(self.tmp, "nope.md")],
             "cannot read the body file"),
            (["--title"], "needs a value"),
        )
        for args, needle in cases:
            with self.subTest(args=args):
                self.assert_refused(self.gh("pr", "create", *args), "`gh pr create`", needle)
        self.assertEqual(self.records(), [])

    def test_create_on_detached_head_needs_head(self):
        self.git("checkout", "-q", "--detach")
        self.assert_refused(self.gh("pr", "create", "--title", "T", "--body", "b"),
                            "`gh pr create`", "--head")

    def test_no_log_variable(self):
        env = dict(self.env)
        del env["BENCH_PR_LOG"]
        self.assert_refused(self.gh("pr", "create", "--title", "T", "--body", "b", env=env),
                            "BENCH_PR_LOG")
        self.assert_refused(self.gh("pr", "list", env=env), "`gh pr list`", "BENCH_PR_LOG")


if __name__ == "__main__":
    unittest.main()
