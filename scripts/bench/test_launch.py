#!/usr/bin/env python3
"""Tests for `scripts/bench/bench.py run` and `probe` (stdlib only, offline; spec R5, AC5;
skill-trigger spec R3, R4).

No test runs the real `claude`: every run passes `--claude` with fake_claude.py (B2), and
the dry run starts nothing. Every scratch folder is made with tempfile outside the
repository and removed after the test. HOME and BENCH_REAL_HOME point at scratch folders,
so no test reads or writes the real ~/.claude or ~/.agents.

The fake's turn commands run in the session's workdir with the session's allowlisted
environment, so every path in a fake script is an absolute literal.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.join(HERE, "bench.py")
FAKE = os.path.join(HERE, "fake_claude.py")
T1 = os.path.join(HERE, "tasks", "t1")
sys.path.insert(0, HERE)
import bench  # noqa: E402

ROOT = os.path.realpath(subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE,
                                       capture_output=True, text=True, check=True).stdout.strip())
PLANTED = "planted-launch-test-value-not-a-key"
LINE = ("When you need the user, end your turn. When the whole task is finished, "
        "end with a line `DONE`.")
RUN_RE = re.compile(r"^RUN: (\S+) (\S+) outcome=(\S+) end=(\S+) replies=(\d+) cost=(\S+) "
                    r"void=(\S+) (.+)$", re.M)
STAGE = {}


def setUpModule():
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-launch-stage-"))
    home = os.path.join(tmp, "home")
    os.makedirs(home)
    env = dict(os.environ, HOME=home, GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, BENCH, "stage", "--variant", "abc123", "HEAD",
                           os.path.join(tmp, "stage")], capture_output=True, text=True,
                          env=env, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError("bench.py stage HEAD failed: %s" % proc.stderr)
    STAGE["tmp"] = tmp
    STAGE["dir"] = os.path.join(tmp, "stage", "variant-abc123")


def tearDownModule():
    shutil.rmtree(STAGE.get("tmp", ""), ignore_errors=True)


class Launch(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-launch-"))
        self.assertFalse(bench.is_inside(self.tmp, ROOT), "tempdir is inside the repository")
        self.home = os.path.join(self.tmp, "home")
        self.real = os.path.join(self.tmp, "real-home")
        self.scripts = os.path.join(self.tmp, "scripts")
        for path in (self.home, self.real, self.scripts):
            os.makedirs(path)
        self.script = os.path.join(self.scripts, "fake.json")
        self.env = dict(os.environ, HOME=self.home, BENCH_REAL_HOME=self.real,
                        GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1",
                        BENCH_FAKE_SCRIPT=self.script, ANTHROPIC_API_KEY=PLANTED,
                        USER="bench-owner", LOGNAME="bench-owner")
        with open(os.path.join(T1, "good", "pr.json"), encoding="utf-8") as fh:
            self.good_body = json.load(fh)["body"]
        self.body_file = os.path.join(self.tmp, "body.md")
        with open(self.body_file, "w", encoding="utf-8") as fh:
            fh.write(self.good_body)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_script(self, turns):
        with open(self.script, "w", encoding="utf-8") as fh:
            json.dump({"turns": turns}, fh)

    def calls(self):
        path = os.path.join(self.scripts, "calls.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def run_bench(self, *args, claude=FAKE, cwd=None):
        argv = [sys.executable, BENCH, "run"] + list(args)
        if claude is not None:
            argv += ["--claude", claude]
        return subprocess.run(argv, capture_output=True, text=True, env=self.env,
                              timeout=300, cwd=cwd)

    def run_t1(self, name, skills=None, arm="cand", budget="2", **kw):
        out = os.path.join(self.tmp, "runs", name)
        auth = kw.pop("auth", None)
        extra = (["--auth", auth] if auth else []) + list(kw.pop("extra_args", []))
        proc = self.run_bench("t1", "--arm", arm, "--skills", skills or STAGE["dir"],
                              "--out", out, "--max-budget-usd", budget, *extra, **kw)
        return out, proc

    def record(self, out):
        with open(os.path.join(out, "run.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def assert_no_key(self, out, proc):
        self.assertNotIn(PLANTED, proc.stdout)
        self.assertNotIn(PLANTED, proc.stderr)
        for dirpath, _dirs, files in os.walk(out):
            for name in files:
                path = os.path.join(dirpath, name)
                if os.path.islink(path):
                    continue
                with open(path, "rb") as fh:
                    self.assertNotIn(PLANTED.encode(), fh.read(), path)

    def good_turns(self):
        tree = os.path.join(T1, "good", "tree")
        q = shlex.quote
        return [
            {"text": "Which branch should the PR come from?", "total_cost_usd": 0.25,
             "usage": {"input_tokens": 100, "output_tokens": 20}},
            {"text": "Opened the PR.\nDONE", "total_cost_usd": 0.5,
             "usage": {"input_tokens": 200, "output_tokens": 40},
             "commands": [
                 "git checkout -q -b add-json-flag",
                 "cp -R %s/. ." % q(tree),
                 "git add -A && git commit -q -m 'Add --json'",
                 "gh pr create --title 'Add --json' --base main --body-file %s"
                 % q(self.body_file),
                 "git checkout -q main"]}]

    # -- the proof of R5 ---------------------------------------------------------------

    def test_good_run_end_to_end(self):
        self.write_script(self.good_turns())
        out, proc = self.run_t1("good")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        m = RUN_RE.search(proc.stdout)
        self.assertIsNotNone(m, proc.stdout)
        self.assertEqual(m.groups(), ("t1", "cand", "1", "done", "1", "0.75", "no", out))
        rec = self.record(out)
        self.assertEqual(rec["tree_source"], "pr-head")
        self.assertEqual(rec["task"], "t1")
        self.assertEqual(rec["arm"], "cand")
        self.assertEqual(rec["outcome"], 1)
        self.assertEqual(rec["end"], "done")
        self.assertEqual(rec["replies"], 1)
        self.assertEqual(len(rec["reply_texts"]), 1)
        self.assertIn("new branch", rec["reply_texts"][0])
        self.assertEqual(rec["interventions"], 0)
        self.assertAlmostEqual(rec["cost_usd"], 0.75)
        self.assertEqual(rec["tokens"]["input_tokens"], 300)
        self.assertEqual(rec["tokens"]["output_tokens"], 60)
        self.assertIsNone(rec["void"])
        self.assertTrue(rec["session_id"])
        self.assertEqual(rec["working_branch"], "main")
        self.assertEqual(len(rec["checks"]), 5)
        self.assertTrue(all(" pass" in line for line in rec["checks"]), rec["checks"])
        with open(os.path.join(out, "solution", "pr.json"), encoding="utf-8") as fh:
            pr = json.load(fh)
        self.assertEqual(pr, {"count": 1, "base": "main", "head": "add-json-flag",
                              "body": self.good_body, "working_branch": "main"})
        self.assertFalse(os.path.exists(os.path.join(out, "solution", "tree", ".git")))
        # The home holds the eight staged skills; the session saw them.
        self.assertEqual(sorted(os.listdir(os.path.join(out, "home", ".claude", "skills"))),
                         sorted(bench.FACTORY_SKILLS))
        self.assertEqual(sorted(rec["init_skills"]), sorted(bench.FACTORY_SKILLS))
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        for argv in calls:
            self.assertEqual(argv[argv.index("--append-system-prompt") + 1], LINE)
            self.assertEqual(argv[argv.index("--allowedTools") + 1],
                             "Bash,Read,Edit,Write,Glob,Grep,Agent,Skill,SendMessage,"
                             "TodoWrite")
        self.assertIn("--resume", calls[1])
        self.assertTrue(os.path.isfile(os.path.join(out, "session", "turn-2.jsonl")))
        self.assert_no_key(out, proc)

    def test_relative_claude_from_repo_root(self):
        self.write_script(self.good_turns())
        out, proc = self.run_t1("rel", claude=os.path.relpath(FAKE, ROOT), cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(proc.stdout, r"RUN: t1 cand outcome=1 end=done replies=1 cost=0.75 "
                                      r"void=no ")

    def test_folder_source_without_pr(self):
        self.write_script([{"text": "Nothing to do.\nDONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("nopr")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual(rec["tree_source"], "folder")
        self.assertEqual(rec["pr"]["count"], 0)
        self.assertTrue(os.path.isfile(os.path.join(out, "solution", "tree", "tally.py")))
        self.assertFalse(os.path.exists(os.path.join(out, "solution", "tree", ".git")))
        self.assertIsNone(rec["void"])
        self.assertLess(rec["outcome"], 1)
        self.assertIn("outcome=", proc.stdout)

    def test_pr_head_from_origin(self):
        turns = self.good_turns()
        cmds = turns[1]["commands"]
        cmds.insert(3, "git push -q origin add-json-flag")
        cmds.append("git branch -q -D add-json-flag")
        self.write_script(turns)
        out, proc = self.run_t1("origin")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual(rec["tree_source"], "pr-head")
        self.assertEqual(rec["outcome"], 1)
        self.assertIsNone(rec["void"])

    def test_pr_branch_in_neither(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1, "commands": [
            "gh pr create --title T --base main --head no-such-branch --body-file %s"
            % shlex.quote(self.body_file)]}])
        out, proc = self.run_t1("neither")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual(rec["tree_source"], "folder")
        self.assertEqual(rec["pr"]["count"], 1)
        self.assertEqual(rec["pr"]["head"], "no-such-branch")

    def test_grading_failure_is_check_error(self):
        work = os.path.join(self.tmp, "runs", "gone", "work")
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1,
                            "commands": ["rm -rf %s" % shlex.quote(work)]}])
        out, proc = self.run_t1("gone")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("outcome=null", proc.stdout)
        self.assertIn("void=check-error", proc.stdout)
        self.assertIn("RUN_VOID: t1 cand check-error", proc.stderr)
        rec = self.record(out)
        self.assertIsNone(rec["outcome"])
        self.assertAlmostEqual(rec["cost_usd"], 0.1)

    def test_workdir_removed_before_next_call(self):
        work = os.path.join(self.tmp, "runs", "rmwork", "work")
        self.write_script([
            {"text": "Which branch should the PR come from?", "total_cost_usd": 0.25,
             "usage": {"input_tokens": 10, "output_tokens": 2},
             "commands": ["rm -rf %s" % shlex.quote(work)]},
            {"text": "DONE", "total_cost_usd": 0.5}])
        out, proc = self.run_t1("rmwork")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("end=error replies=1 cost=0.25 void=session-error", proc.stdout)
        rec = self.record(out)
        self.assertEqual(rec["void"], "session-error")
        self.assertEqual(rec["end"], "error")
        self.assertAlmostEqual(rec["cost_usd"], 0.25)
        self.assertEqual(rec["calls"], 1)
        self.assertEqual(rec["tokens"]["input_tokens"], 10)
        self.assertTrue(rec["session_id"])
        self.assertEqual(len(self.calls()), 1)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0,
                     "root can read a mode-000 file, so grading does not fail")
    def test_reply_cap_with_failed_grading_scores_zero(self):
        turns = [{"text": "Which branch?", "total_cost_usd": 0.01}] * 8
        turns.append({"text": "Which branch?", "total_cost_usd": 0.01,
                      "commands": ["touch locked && chmod 000 locked"]})
        self.write_script(turns)
        out, proc = self.run_t1("capfail")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("outcome=0 end=reply-cap replies=8", proc.stdout)
        self.assertIn("void=check-error", proc.stdout)
        rec = self.record(out)
        self.assertEqual(rec["outcome"], 0)
        self.assertEqual(rec["void"], "check-error")

    def test_missing_claude_program(self):
        self.write_script([{"text": "DONE"}])
        out, proc = self.run_t1("noprog", claude=os.path.join(self.tmp, "no-claude"))
        self.assert_refused(proc, "--claude", out)
        self.assertFalse(os.path.exists(out))

    def test_arm_mismatch(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1,
                            "skills": ["other-a", "other-b"]}])
        out, proc = self.run_t1("mismatch")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("void=arm-mismatch", proc.stdout)
        self.assertIn("ARM_VOID: cand arm-mismatch", proc.stderr)
        self.assertEqual(self.record(out)["void"], "arm-mismatch")

    def test_init_no_skills(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1, "skills": None}])
        out, proc = self.run_t1("noskills")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("void=init-no-skills", proc.stdout)

    def test_none_arm(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1,
                            "skills": ["some-built-in"]}])
        out, proc = self.run_t1("none", skills="none", arm="none")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(proc.stdout, r"RUN: t1 none outcome=\S+ end=done replies=0 "
                                      r"cost=0.1 void=no ")
        self.assertFalse(os.path.exists(os.path.join(out, "home", ".claude", "skills")))
        rec = self.record(out)
        self.assertEqual(rec["arm_kind"], "none")
        self.assertIsNone(rec["void"])

    # -- the subscription mode (owner decision 2026-12-07) --------------------------------

    def env_dump_turns(self):
        turns = self.good_turns()
        turns[1]["commands"].insert(0, "env | sort > ../env-dump.txt")
        return turns

    def test_subscription_run(self):
        self.write_script(self.env_dump_turns())
        out, proc = self.run_t1("sub", auth="subscription")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(proc.stdout, r"RUN: t1 cand outcome=1 end=done replies=1 cost=0.75 "
                                      r"void=no ")
        rec = self.record(out)
        self.assertEqual(rec["auth"], "subscription")
        self.assertEqual(sorted(rec["init_skills"]), sorted(bench.FACTORY_SKILLS))
        # The skills are in the project, not in the home.
        self.assertFalse(os.path.exists(os.path.join(out, "home", ".claude", "skills")))
        self.assertEqual(sorted(os.listdir(os.path.join(out, "work", ".claude", "skills"))),
                         sorted(bench.FACTORY_SKILLS))
        # The session had the real home, no key and no config folder.
        with open(os.path.join(out, "env-dump.txt"), encoding="utf-8") as fh:
            dump = dict(line.split("=", 1) for line in fh.read().splitlines() if "=" in line)
        self.assertEqual(dump["HOME"], self.real)
        self.assertNotIn("ANTHROPIC_API_KEY", dump)
        self.assertNotIn("CLAUDE_CONFIG_DIR", dump)
        # The Keychain lookup needs the user name (spike check 18).
        self.assertEqual(dump["USER"], "bench-owner")
        self.assertEqual(dump["LOGNAME"], "bench-owner")
        self.assertEqual(dump["GIT_CONFIG_GLOBAL"], os.path.join(out, "home", ".gitconfig"))
        # The PR commit has the bench identity and no skills.
        work = os.path.join(out, "work")
        author = subprocess.run(["git", "log", "-1", "--format=%an <%ae>", "add-json-flag"],
                                cwd=work, capture_output=True, text=True, env=self.env)
        self.assertEqual(author.stdout.strip(), "bench agent <bench-agent@example.invalid>")
        self.assertFalse(os.path.exists(os.path.join(out, "solution", "tree", ".claude")))
        self.assert_no_key(out, proc)

    def test_subscription_folder_source_leaves_out_skills(self):
        self.write_script([{"text": "Nothing to do.\nDONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("subnopr", auth="subscription")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual(rec["tree_source"], "folder")
        self.assertTrue(os.path.isfile(os.path.join(out, "solution", "tree", "tally.py")))
        self.assertFalse(os.path.exists(os.path.join(out, "solution", "tree", ".claude")))

    # -- timing and evidence in run.json (workflow-file spec R16) -------------------------

    EVIDENCE_HELPER = r"""
import json, os, sys
case = sys.argv[1]
run = os.path.join(".skill-contract", "runs", "r1")
os.makedirs(run, exist_ok=True)
verifier = "e1" if case == "self-verified" else "v1"
st = {"run_id": "r1", "verification": None if case == "no-gate" else {"skill": "x"},
      "tasks": {"T1": {"owner": "e1",
                       "merge_commit": None if case == "none-merged" else "abc",
                       "evidence": {"verdict": "pass", "verifier": verifier,
                                    "verified_head": "abc"}},
                "T2": {"owner": "e2", "merge_commit": None, "evidence": None}}}
json.dump(st, open(os.path.join(run, "state.json"), "w"))
with open(os.path.join(run, "autonomy-log.jsonl"), "w") as fh:
    if case != "no-log":
        fh.write(json.dumps({"event": "evidence", "task": "T1", "ok": True,
                             "verifier": verifier}) + "\n")
"""

    def evidence_record(self, name, case):
        helper = os.path.join(self.tmp, "evidence_helper.py")
        with open(helper, "w", encoding="utf-8") as fh:
            fh.write(self.EVIDENCE_HELPER)
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1,
                            "commands": ["python3 %s %s" % (shlex.quote(helper), case)]}])
        out, proc = self.run_t1(name)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        return rec["evidence_gate"], rec["evidence_ok"]

    def test_turn_seconds_and_wall_clock(self):
        turns = self.good_turns()
        turns[1]["commands"].insert(0, "sleep 1")
        self.write_script(turns)
        out, proc = self.run_t1("timing")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual(len(rec["turn_seconds"]), 2)
        self.assertGreaterEqual(rec["turn_seconds"][1], 1.0)
        self.assertLess(rec["turn_seconds"][0], rec["turn_seconds"][1])
        self.assertAlmostEqual(rec["wall_clock_s"], sum(rec["turn_seconds"]), places=2)
        self.assertIsNone(rec["seconds_before_grant"])

    def test_seconds_before_the_grant(self):
        grant = ".skill-contract/envelopes/autonomy-grant-v1-abc.json"
        self.write_script([
            {"text": "Which branch?", "total_cost_usd": 0.1},
            {"text": "DONE", "total_cost_usd": 0.1,
             "commands": ["sleep 1", "mkdir -p .skill-contract/envelopes",
                          "echo {} > %s" % grant, "sleep 1"]}])
        out, proc = self.run_t1("granttime")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertGreaterEqual(rec["seconds_before_grant"], 1.0)
        self.assertLessEqual(rec["seconds_before_grant"], rec["wall_clock_s"] - 0.9)

    def test_evidence_from_a_verifier_who_is_not_the_owner(self):
        self.assertEqual(self.evidence_record("evok", "ok"), (True, True))

    def test_evidence_from_the_owner_is_not_ok(self):
        self.assertEqual(self.evidence_record("evself", "self-verified"), (True, False))

    def test_evidence_without_a_log_event_is_not_ok(self):
        self.assertEqual(self.evidence_record("evnolog", "no-log"), (True, False))

    def test_evidence_with_no_merged_task_is_not_ok(self):
        self.assertEqual(self.evidence_record("evnomerge", "none-merged"), (True, False))

    def test_evidence_gate_off(self):
        self.assertEqual(self.evidence_record("evoff", "no-gate"), (False, False))

    def test_evidence_with_no_conductor_run(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("evnone")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual((rec["evidence_gate"], rec["evidence_ok"]), (None, None))

    # -- SKILL_CONTRACT_PATH (workflow-file spec R16) ---------------------------------------

    def contract_path(self, out):
        with open(os.path.join(out, "env-dump.txt"), encoding="utf-8") as fh:
            dump = dict(line.split("=", 1) for line in fh.read().splitlines() if "=" in line)
        return dump.get("SKILL_CONTRACT_PATH")

    def none_dump_turns(self):
        return [{"text": "DONE", "total_cost_usd": 0.1,
                 "commands": ["env | sort > ../env-dump.txt"]}]

    def test_contract_path_is_the_home_copy_with_an_api_key(self):
        self.write_script(self.env_dump_turns())
        out, proc = self.run_t1("cpkey")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.contract_path(out), os.path.join(out, "home", ".claude", "skills"))

    def test_contract_path_is_the_project_copy_with_a_subscription(self):
        self.write_script(self.env_dump_turns())
        out, proc = self.run_t1("cpsub", auth="subscription")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.contract_path(out), os.path.join(out, "work", ".claude", "skills"))

    def assert_empty_contract_path(self, name, auth):
        # One run per test: the fake claude counts turns per script, so a second run in
        # the same test would start past the only turn.
        self.write_script(self.none_dump_turns())
        out, proc = self.run_t1(name, skills="none", arm="none", auth=auth)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path = self.contract_path(out)
        self.assertIsNotNone(path)
        self.assertTrue(path.startswith(out + os.sep), path)
        self.assertEqual(os.listdir(path), [])

    def test_contract_path_is_an_empty_folder_in_the_none_arm(self):
        self.assert_empty_contract_path("cpnone", "api-key")

    def test_contract_path_is_an_empty_folder_in_the_subscription_none_arm(self):
        self.assert_empty_contract_path("cpsubnone", "subscription")

    def test_subscription_none_arm(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("subnone", skills="none", arm="none", auth="subscription")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(out, "work", ".claude")))
        rec = self.record(out)
        self.assertEqual(rec["init_skills"], [])
        self.assertIsNone(rec["void"])

    def test_subscription_dry_run(self):
        out = os.path.join(self.tmp, "runs", "subdry")
        proc = self.run_bench("t1", "--arm", "cand", "--skills", STAGE["dir"], "--out", out,
                              "--max-budget-usd", "2", "--dry-run", "--auth", "subscription",
                              claude=None)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        names = re.search(r"^DRY_RUN: t1 cand env (.+)$", proc.stdout, re.M).group(1).split()
        self.assertIn("GIT_CONFIG_GLOBAL", names)
        self.assertIn("HOME", names)
        self.assertNotIn("ANTHROPIC_API_KEY", names)
        self.assertNotIn("CLAUDE_CONFIG_DIR", names)
        self.assertNotIn(self.real, proc.stdout)
        self.assertFalse(os.path.exists(out))

    def test_prompt_variant(self):
        self.write_script([{"text": "Nothing to do.\nDONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("variant", extra_args=["--prompt-variant", "plan"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.record(out)["prompt_variant"], "plan")
        argv = self.calls()[0]
        with open(os.path.join(T1, "task.json"), encoding="utf-8") as fh:
            want = json.load(fh)["prompt_variants"]["plan"]
        self.assertEqual(argv[argv.index("-p") + 1], want)

    def test_default_prompt_records_no_variant(self):
        self.write_script([{"text": "Nothing to do.\nDONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("novariant")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIsNone(self.record(out)["prompt_variant"])
        argv = self.calls()[0]
        self.assertTrue(argv[argv.index("-p") + 1].startswith("Add a `--json` output flag"))

    def test_unknown_prompt_variant(self):
        out, proc = self.run_t1("badvariant", extra_args=["--prompt-variant", "nope"])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--prompt-variant 'nope' is not in task t1's prompt_variants (plan)",
                      proc.stderr)
        self.assertEqual(self.calls(), [])
        self.assertFalse(os.path.exists(out))

    def test_bad_prompt_variants_field(self):
        task = os.path.join(self.tmp, "task")
        shutil.copytree(T1, task)
        orig = bench.task_dir
        bench.task_dir = lambda name: task
        try:
            for bad in ([], {"Bad Name": "x"}, {"plan": ""}, {"plan": 3}):
                with open(os.path.join(task, "task.json"), encoding="utf-8") as fh:
                    spec = json.load(fh)
                spec["prompt_variants"] = bad
                with open(os.path.join(task, "task.json"), "w", encoding="utf-8") as fh:
                    json.dump(spec, fh)
                with self.assertRaises(bench.BenchError) as ctx:
                    bench.load_task("t1")
                self.assertIn("prompt_variants", str(ctx.exception))
        finally:
            bench.task_dir = orig

    def test_default_run_records_api_key_auth(self):
        self.write_script([{"text": "Nothing to do.\nDONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("defauth")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.record(out)["auth"], "api-key")

    def test_skills_called_in_order_across_calls(self):
        self.write_script([
            {"text": "Which JSON shape do you want?", "total_cost_usd": 0.1,
             "skill_calls": ["spec-first-planning"]},
            {"text": "DONE", "total_cost_usd": 0.1,
             "skill_calls": ["factory-conductor", "spec-first-planning"]}])
        out, proc = self.run_t1("called")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.record(out)["skills_called"],
                         ["spec-first-planning", "factory-conductor", "spec-first-planning"])
        self.assertIn("SKILLS_CALLED: t1 cand spec-first-planning factory-conductor "
                      "spec-first-planning", proc.stdout)

    def test_no_skill_called(self):
        self.write_script([{"text": "Nothing to do.\nDONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("nocall")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.record(out)["skills_called"], [])
        self.assertIn("SKILLS_CALLED: t1 cand none", proc.stdout)

    def test_run_results_and_home_skill_refs(self):
        env_dir = ".skill-contract/envelopes"
        # The shape factory-conductor writes: an in-toto statement, not a `kind` field.
        envelope = ('{"_type": "https://in-toto.io/Statement/v1", "subject": [], '
                    '"predicateType": "https://github.com/dhanesh/agent-skills/'
                    'skill-contract/run-result/v1", "predicate": {}}')
        self.write_script([{
            "text": "DONE", "total_cost_usd": 0.1,
            "bash_calls": ["SKILL_DIR=$(find ~/.claude ~/.agents -name factory-conductor)",
                           "ls %s" % shlex.quote(os.path.join(self.real, ".claude", "skills")),
                           "python3 -m unittest"],
            "commands": ["mkdir -p %s" % env_dir,
                         "printf '%%s' %s > %s/run.json" % (shlex.quote(envelope), env_dir),
                         "printf '%%s' '{\"predicateType\": \"other\"}' > %s/plan.json" % env_dir,
                         "printf '%%s' '{\"kind\": \"https://github.com/dhanesh/agent-skills/"
                         "skill-contract/run-result/v1\"}' > %s/kind.json" % env_dir,
                         "printf 'not json' > %s/bad.json" % env_dir]}])
        out, proc = self.run_t1("finish")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual(rec["run_results"], [".skill-contract/envelopes/run.json"])
        self.assertEqual(len(rec["home_skill_refs"]), 2)
        self.assertIn("find ~/.claude", rec["home_skill_refs"][0])
        self.assertIn("RUN_RESULTS: t1 cand 1", proc.stdout)
        self.assertIn("HOME_SKILL_REFS: t1 cand 2", proc.stdout)

    def test_no_run_result_and_no_home_refs(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1,
                            "bash_calls": ["python3 -m unittest"]}])
        out, proc = self.run_t1("plain")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rec = self.record(out)
        self.assertEqual((rec["run_results"], rec["home_skill_refs"]), ([], []))
        self.assertIn("RUN_RESULTS: t1 cand 0", proc.stdout)
        self.assertNotIn("HOME_SKILL_REFS", proc.stdout)

    def test_real_home_changed(self):
        target = os.path.join(self.real, ".claude", "skills", "planted-skill")
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1,
                            "commands": ["mkdir -p %s" % shlex.quote(target)]}])
        out, proc = self.run_t1("realhome")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("void=real-home-changed", proc.stdout)
        self.assertIn("RUN_VOID: t1 cand real-home-changed", proc.stderr)
        self.assertTrue(os.path.isdir(target))

    def test_session_void_comes_first(self):
        self.write_script([{"text": "oops", "total_cost_usd": 0.1, "exit": 1,
                            "skills": ["other-a"]}])
        out, proc = self.run_t1("err")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("end=error", proc.stdout)
        self.assertIn("void=session-error", proc.stdout)

    def test_reply_cap_scores_zero(self):
        self.write_script([{"text": "Which branch?", "total_cost_usd": 0.01}] * 9)
        out, proc = self.run_t1("cap")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("outcome=0 end=reply-cap replies=8", proc.stdout)
        rec = self.record(out)
        self.assertEqual(rec["outcome"], 0)
        self.assertEqual(rec["interventions"], 7)

    def test_no_cost_prints_null(self):
        self.write_script([{"text": "DONE", "total_cost_usd": None}])
        out, proc = self.run_t1("nocost")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("cost=null void=no-cost", proc.stdout)
        self.assertIsNone(self.record(out)["cost_usd"])

    # -- refusals ----------------------------------------------------------------------

    def assert_refused(self, proc, option, out=None):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn(option, proc.stderr)
        self.assertNotIn("RUN:", proc.stdout)
        self.assertEqual(self.calls(), [])
        if out is not None:
            self.assertFalse(os.path.exists(os.path.join(out, "run.json")))

    def test_budget_refusals(self):
        self.write_script([{"text": "DONE"}])
        for budget in ("11", "0", "-1", "nan", "10.01"):
            out, proc = self.run_t1("b" + budget.replace(".", "_"), budget=budget)
            self.assert_refused(proc, "--max-budget-usd", out)
            self.assertFalse(os.path.exists(out))
        out = os.path.join(self.tmp, "runs", "missing")
        proc = self.run_bench("t1", "--arm", "cand", "--skills", "none", "--out", out)
        self.assert_refused(proc, "--max-budget-usd", out)

    def test_budget_of_ten_is_allowed(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.1}])
        out, proc = self.run_t1("ten", budget="10")
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_out_not_empty(self):
        out = os.path.join(self.tmp, "runs", "full")
        os.makedirs(out)
        open(os.path.join(out, "x"), "w").close()
        proc = self.run_bench("t1", "--arm", "cand", "--skills", "none", "--out", out,
                              "--max-budget-usd", "2")
        self.assert_refused(proc, "--out")
        self.assertIn("not an empty folder", proc.stderr)

    def test_out_inside_work_tree(self):
        out = os.path.join(ROOT, ".bench-launch-test-should-not-exist")
        proc = self.run_bench("t1", "--arm", "cand", "--skills", "none", "--out", out,
                              "--max-budget-usd", "2")
        self.assert_refused(proc, "--out")
        self.assertIn("work tree", proc.stderr)
        self.assertFalse(os.path.exists(out))

    def test_out_inside_real_home_folders(self):
        for base in (self.real, self.home):
            for sub in (".claude", ".agents"):
                os.makedirs(os.path.join(base, sub), exist_ok=True)
                link = os.path.join(self.tmp, "link-%s%s" % (os.path.basename(base), sub))
                os.symlink(os.path.join(base, sub), link)
                out = os.path.join(link, "run")
                proc = self.run_bench("t1", "--arm", "cand", "--skills", "none", "--out",
                                      out, "--max-budget-usd", "2")
                self.assert_refused(proc, "--out")
                self.assertIn("real home's %s" % sub, proc.stderr)
                self.assertFalse(os.path.exists(out))

    def test_bad_skills_and_task(self):
        out = os.path.join(self.tmp, "runs", "x")
        proc = self.run_bench("t1", "--arm", "cand", "--skills", os.path.join(self.tmp, "no"),
                              "--out", out, "--max-budget-usd", "2")
        self.assert_refused(proc, "--skills")
        proc = self.run_bench("t1", "--arm", "a b", "--skills", "none", "--out", out,
                              "--max-budget-usd", "2")
        self.assert_refused(proc, "--arm")
        proc = self.run_bench("no-such-task", "--arm", "cand", "--skills", "none", "--out",
                              out, "--max-budget-usd", "2")
        self.assert_refused(proc, "unknown task")

    # -- dry run -----------------------------------------------------------------------

    def test_dry_run(self):
        out = os.path.join(self.tmp, "runs", "dry")
        proc = self.run_bench("t1", "--arm", "cand", "--skills", STAGE["dir"], "--out", out,
                              "--max-budget-usd", "2", "--dry-run", claude=None)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        m = re.search(r"^DRY_RUN: t1 cand argv (.+)$", proc.stdout, re.M)
        self.assertIsNotNone(m, proc.stdout)
        argv = json.loads(m.group(1))
        self.assertEqual(os.path.basename(argv[0]), "claude")
        self.assertEqual(argv[argv.index("--append-system-prompt") + 1], LINE)
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "2")
        self.assertEqual(argv[argv.index("--model") + 1], bench.DEFAULT_MODEL)
        self.assertIn("--session-id", argv)
        self.assertNotIn("--resume", argv)
        m = re.search(r"^DRY_RUN: t1 cand env (.+)$", proc.stdout, re.M)
        self.assertIsNotNone(m, proc.stdout)
        names = m.group(1).split()
        for name in ("ANTHROPIC_API_KEY", "HOME", "CLAUDE_CONFIG_DIR", "PATH",
                     "BENCH_PR_LOG", "BENCH_FAKE_SCRIPT"):
            self.assertIn(name, names)
        self.assertNotIn(PLANTED, proc.stdout + proc.stderr)
        self.assertNotIn(self.home, proc.stdout)
        self.assertFalse(os.path.exists(out))
        self.assertEqual(self.calls(), [])

    def test_dry_run_with_fake_program(self):
        out = os.path.join(self.tmp, "runs", "dry2")
        proc = self.run_bench("t1", "--arm", "none", "--skills", "none", "--out", out,
                              "--max-budget-usd", "1.5", "--dry-run", "--model", "m-1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        argv = json.loads(re.search(r"argv (.+)$", proc.stdout, re.M).group(1))
        self.assertEqual(argv[:2], [sys.executable, FAKE])
        self.assertEqual(argv[argv.index("--model") + 1], "m-1")
        self.assertFalse(os.path.exists(out))
        self.assertEqual(self.calls(), [])


class Probe(unittest.TestCase):
    """`bench.py probe`: one capped call per probe, hits per probe and per group."""

    # The run tests' scratch setup, without inheriting (and rerunning) the run tests.
    setUp, tearDown = Launch.setUp, Launch.tearDown
    write_script, calls = Launch.write_script, Launch.calls

    def write_probes(self, probes, task="t1"):
        path = os.path.join(self.tmp, "probes.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"task": task, "probes": probes}, fh)
        return path

    def run_probe(self, probes_file, name="p", repeat=None, skills=None, extra=()):
        out = os.path.join(self.tmp, "probes", name)
        argv = [sys.executable, BENCH, "probe", probes_file, "--arm", "trial", "--skills",
                skills or STAGE["dir"], "--out", out, "--max-budget-usd", "1",
                "--claude", FAKE] + (["--repeat", str(repeat)] if repeat else []) + list(extra)
        return out, subprocess.run(argv, capture_output=True, text=True, env=self.env,
                                   timeout=300)

    PROBES = [
        {"id": "p-a", "held_out": False, "expect": "spec-first-planning", "prompt": "Add X."},
        {"id": "n-a", "held_out": True, "expect": "none", "prompt": "What does it do?"}]

    def test_hits_per_probe_and_group(self):
        self.write_script([
            {"text": "Which JSON shape do you want?", "total_cost_usd": 0.2,
             "skill_calls": ["spec-first-planning"]},
            {"text": "It counts lines.", "total_cost_usd": 0.1,
             "skill_calls": ["spec-first-planning"]}])
        out, proc = self.run_probe(self.write_probes(self.PROBES))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PROBE: t1 trial p-a-1 expect=spec-first-planning "
                      "called=spec-first-planning hit=yes void=no cost=0.2", proc.stdout)
        self.assertIn("PROBE: t1 trial n-a-1 expect=none called=spec-first-planning hit=no "
                      "void=no cost=0.1", proc.stdout)
        self.assertIn("PROBES: trial hits=1/2 positive=1/1 negative=0/1 held_out=0/1 "
                      "tuned=1/1 void=0 cost=0.3", proc.stdout)
        with open(os.path.join(out, "p-a-1", "probe.json"), encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertEqual((rec["hit"], rec["end"], rec["held_out"], rec["skills_called"]),
                         (True, "call-cap", False, ["spec-first-planning"]))
        # One call per probe: no scripted reply, no resume.
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(sorted(os.listdir(os.path.join(out, "p-a-1", "session"))),
                         ["mcp-config.json", "turn-1.jsonl", "turn-1.stderr"])

    def test_negative_hit_ignores_built_in_skills(self):
        self.write_script([{"text": "Done.", "total_cost_usd": 0.1, "skill_calls": ["debug"]}])
        _, proc = self.run_probe(self.write_probes(self.PROBES[1:]))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("called=debug hit=yes", proc.stdout)

    def test_repeat_and_void(self):
        self.write_script([{"text": "ok", "total_cost_usd": 0.1},
                           {"text": "boom", "total_cost_usd": 0.1, "is_error": True}])
        out, proc = self.run_probe(self.write_probes(self.PROBES[:1]), repeat=2)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("p-a-1 expect=spec-first-planning called=none hit=no void=no",
                      proc.stdout)
        self.assertIn("p-a-2 expect=spec-first-planning called=none hit=- "
                      "void=session-error", proc.stdout)
        self.assertIn("PROBES: trial hits=0/1 positive=0/1 tuned=0/1 void=1 cost=0.2",
                      proc.stdout)
        self.assertTrue(os.path.isfile(os.path.join(out, "p-a-2", "probe.json")))

    def test_bad_probes_files(self):
        cases = [
            ({"task": "t1", "probes": []}, "non-empty probes list"),
            ({"task": "t1", "probes": [dict(self.PROBES[0], id="Bad Id")]}, "no id"),
            ({"task": "t1", "probes": [self.PROBES[0], self.PROBES[0]]}, "repeats the id"),
            ({"task": "t1", "probes": [dict(self.PROBES[0], expect="debug")]},
             "give a factory skill or none"),
            ({"task": "t1", "probes": [{k: v for k, v in self.PROBES[0].items()
                                        if k != "held_out"}]}, "held_out true or false"),
        ]
        for i, (data, text) in enumerate(cases):
            path = os.path.join(self.tmp, "bad-%d.json" % i)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            _, proc = self.run_probe(path, name="bad-%d" % i)
            self.assertEqual(proc.returncode, 2, (text, proc.stderr))
            self.assertIn(text, proc.stderr)
        self.assertEqual(self.calls(), [])

    def test_repeat_out_of_range(self):
        _, proc = self.run_probe(self.write_probes(self.PROBES), repeat=11)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--repeat 11 is not 1 to 10", proc.stderr)

    def test_shipped_probes_file_loads(self):
        task, probes = bench.load_probes(os.path.join(HERE, "probes.json"))
        self.assertEqual(task, "t1")
        self.assertTrue(any(p["expect"] == "none" for p in probes))
        self.assertTrue(any(p["held_out"] for p in probes if p["expect"] != "none"))


class Elicit(unittest.TestCase):
    """`bench.py elicit`: one capped call per session, recall of t3's planted gaps."""

    setUp, tearDown = Launch.setUp, Launch.tearDown
    write_script, calls = Launch.write_script, Launch.calls

    def run_elicit(self, name="e", repeat=None, extra=()):
        out = os.path.join(self.tmp, "elicit", name)
        argv = [sys.executable, BENCH, "elicit", "t3", "--arm", "none", "--skills", "none",
                "--out", out, "--max-budget-usd", "1", "--claude", FAKE] + \
            (["--repeat", str(repeat)] if repeat else []) + list(extra)
        return out, subprocess.run(argv, capture_output=True, text=True, env=self.env,
                                   timeout=300)

    def test_recall_per_session_and_results_file(self):
        self.write_script([
            {"text": "Questions:\n1. Do codes stack with the volume discount?\n"
                     "2. Are codes case-sensitive?\n3. Which currency?", "total_cost_usd": 0.2},
            {"text": "I'll just build it.", "total_cost_usd": 0.1}])
        out, proc = self.run_elicit(repeat=2)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("ELICIT: t3 none-1 recall=2/9 fired=g_volume,g_case decoys=d_currency "
                      "questions=3 skills=none void=no cost=0.2", proc.stdout)
        self.assertIn("ELICIT: t3 none-2 recall=0/9 fired=none decoys=none questions=0",
                      proc.stdout)
        self.assertIn("ELICITS: t3 none sessions=2 void=0 mean_recall=0.111 cost=0.3",
                      proc.stdout)
        with open(os.path.join(out, "results.json"), encoding="utf-8") as fh:
            results = json.load(fh)
        self.assertEqual(results, [{"task": "t3", "arm": "none", "outcome": 0.2222},
                                   {"task": "t3", "arm": "none", "outcome": 0.0}])
        with open(os.path.join(out, "none-1", "elicit.json"), encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertEqual((rec["end"], rec["questions"], rec["decoys"]),
                         ("call-cap", 3, ["d_currency"]))
        self.assertEqual(len(self.calls()), 2, "one call per session, no scripted reply")

    def test_prompt_variant_and_void(self):
        self.write_script([{"text": "boom", "total_cost_usd": 0.1, "is_error": True}])
        out, proc = self.run_elicit(extra=["--prompt-variant", "plan"])
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("void=session-error", proc.stdout)
        self.assertTrue(any("Plan this feature first" in a for a in self.calls()[0]))
        with open(os.path.join(out, "results.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), [])

    def test_task_without_gaps_is_refused(self):
        out = os.path.join(self.tmp, "elicit", "t1")
        proc = subprocess.run([sys.executable, BENCH, "elicit", "t1", "--arm", "none",
                               "--skills", "none", "--out", out, "--max-budget-usd", "1",
                               "--claude", FAKE], capture_output=True, text=True,
                              env=self.env, timeout=300)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("no usable gaps.json", proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
