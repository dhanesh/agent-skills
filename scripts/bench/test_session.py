#!/usr/bin/env python3
"""Tests for scripts/bench/session.py (stdlib only, offline, deterministic; spec R3, AC3).

No test runs the real `claude`: every session drives fake_claude.py (B2). Every scratch
folder is made with tempfile outside the repository and removed after the test. HOME and
BENCH_REAL_HOME point at a scratch folder, and the session's environment comes from
isolate.session_env on a scratch home, so no test reads or writes the real ~/.claude or
~/.agents.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FAKE = os.path.join(HERE, "fake_claude.py")
sys.path.insert(0, HERE)
import isolate  # noqa: E402
import session  # noqa: E402

PLANTED = "planted-test-value-not-a-key"
KEY = isolate.KEY_VAR
LINE = ("When you need the user, end your turn. When the whole task is finished, "
        "end with a line `DONE`.")
TOOLS = ["Bash", "Read", "Edit", "Write", "Glob", "Grep", "Agent", "Skill", "SendMessage",
         "TodoWrite"]
USAGE = {"input_tokens": 100, "output_tokens": 20, "cache_creation_input_tokens": 5,
         "cache_read_input_tokens": 7}


class Session(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-session-"))
        self.assertFalse(self.tmp.startswith(ROOT + os.sep), "tempdir is inside the repository")
        self.real = os.path.join(self.tmp, "real-home")
        self.run_dir = os.path.join(self.tmp, "run")
        self.work = os.path.join(self.run_dir, "work")
        self.out = os.path.join(self.run_dir, "session")
        self.scripts = os.path.join(self.tmp, "scripts")
        for path in (self.real, self.work, self.out, self.scripts):
            os.makedirs(path)
        self._saved = {k: os.environ.get(k) for k in ("HOME", "BENCH_REAL_HOME", KEY)}
        os.environ["HOME"] = self.real
        os.environ["BENCH_REAL_HOME"] = self.real
        home = isolate.make_home(self.run_dir, None)
        shims = isolate.copy_shims(self.run_dir)
        environ = {"PATH": os.environ.get("PATH", ""), KEY: PLANTED, "OTHER": "x"}
        self.env = isolate.session_env(home, shims, os.path.join(self.run_dir, "prs.jsonl"),
                                       environ=environ)
        self.script = os.path.join(self.scripts, "session.json")
        self.env["BENCH_FAKE_SCRIPT"] = self.script
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"
        self.answers = os.path.join(self.tmp, "answers.json")
        with open(self.answers, "w", encoding="utf-8") as fh:
            json.dump({"rules": [{"match": "branch", "reply": "Use main."}]}, fh)

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_script(self, turns):
        with open(self.script, "w", encoding="utf-8") as fh:
            json.dump({"turns": turns}, fh)

    def drive(self, budget=2.0, turn_timeout=60, **kw):
        return session.drive_session(
            [sys.executable, FAKE], "Fix the tally bug.", workdir=self.work, out_dir=self.out,
            answers=self.answers, allowed_tools=TOOLS, model="some-model", budget=budget,
            env=self.env, turn_timeout=turn_timeout, session_id=kw.get("session_id"),
            max_calls=kw.get("max_calls"))

    def calls(self):
        path = os.path.join(self.scripts, "calls.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    @staticmethod
    def opt(argv, name):
        return argv[argv.index(name) + 1]

    # -- the proof of R3 ---------------------------------------------------------------

    def test_one_reply_then_done(self):
        self.write_script([
            {"text": "Which branch should I use?", "total_cost_usd": 0.25, "usage": USAGE},
            {"text": "All finished.\nDONE\n", "total_cost_usd": 0.5, "usage": USAGE}])
        res = self.drive(budget=2.0)
        self.assertEqual(res["end"], "done")
        self.assertIsNone(res["void"])
        self.assertEqual(res["replies"], 1)
        self.assertEqual(res["reply_texts"], ["Use main."])
        self.assertEqual(res["calls"], 2)
        self.assertAlmostEqual(res["cost_usd"], 0.75)
        self.assertEqual(res["tokens"], {k: 2 * v for k, v in USAGE.items()})
        self.assertEqual(res["init_skills"], [])
        self.assertTrue(res["init_has_skills"])
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        first, second = calls
        sid = res["session_id"]
        self.assertTrue(sid)
        self.assertEqual(first[:2], ["-p", "Fix the tally bug."])
        self.assertEqual(self.opt(first, "--session-id"), sid)
        self.assertNotIn("--resume", first)
        self.assertEqual(second[:2], ["-p", "Use main."])
        self.assertEqual(self.opt(second, "--resume"), sid)
        self.assertNotIn("--session-id", second)
        b1, b2 = float(self.opt(first, "--max-budget-usd")), \
            float(self.opt(second, "--max-budget-usd"))
        self.assertAlmostEqual(b1, 2.0)
        self.assertAlmostEqual(b1 - b2, 0.25)
        for argv in calls:
            self.assertEqual(self.opt(argv, "--append-system-prompt"), LINE)
            self.assertEqual(self.opt(argv, "--allowedTools"), ",".join(TOOLS))
            self.assertEqual(self.opt(argv, "--disallowedTools"),
                             "WebFetch,WebSearch,AskUserQuestion")
            self.assertEqual(self.opt(argv, "--model"), "some-model")
            self.assertEqual(self.opt(argv, "--setting-sources"), "project")
            for flag in ("--output-format", "--verbose", "--strict-mcp-config"):
                self.assertIn(flag, argv)
            mcp = self.opt(argv, "--mcp-config")
            self.assertTrue(os.path.isabs(mcp))
            with open(mcp, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh), {"mcpServers": {}})
        for n in (1, 2):
            path = os.path.join(self.out, "turn-%d.jsonl" % n)
            with open(path, encoding="utf-8") as fh:
                types = [json.loads(line)["type"] for line in fh if line.strip()]
            self.assertEqual(types, ["system", "assistant", "result"])
        self.assertFalse(os.path.exists(os.path.join(self.out, "turn-3.jsonl")))

    def test_given_session_id_is_used(self):
        self.write_script([{"text": "DONE"}])
        res = self.drive(session_id="sess-fixed")
        self.assertEqual(res["session_id"], "sess-fixed")
        self.assertEqual(self.opt(self.calls()[0], "--session-id"), "sess-fixed")

    def test_never_done_is_reply_cap(self):
        self.write_script([{"text": "Which branch?", "total_cost_usd": 0.01}] * 12)
        res = self.drive(budget=2.0)
        self.assertEqual(res["end"], "reply-cap")
        self.assertIsNone(res["void"])
        self.assertEqual(res["replies"], 8)
        self.assertEqual(res["calls"], 9)
        self.assertEqual(len(self.calls()), 9)

    def test_done_after_eighth_reply_is_done(self):
        self.write_script([{"text": "Which branch?"}] * 8 + [{"text": "ok\nDONE"}])
        res = self.drive()
        self.assertEqual(res["end"], "done")
        self.assertEqual(res["replies"], 8)

    def test_first_turn_costs_whole_budget(self):
        self.write_script([{"text": "Which branch?", "total_cost_usd": 1.0},
                           {"text": "DONE"}])
        res = self.drive(budget=1.0)
        self.assertEqual(res["end"], "budget")
        self.assertIsNone(res["void"])
        self.assertEqual(res["replies"], 0)
        self.assertEqual(len(self.calls()), 1)
        self.assertAlmostEqual(res["cost_usd"], 1.0)

    def test_less_than_five_cents_left_ends_with_budget(self):
        self.write_script([{"text": "Which branch?", "total_cost_usd": 0.97},
                           {"text": "DONE"}])
        res = self.drive(budget=1.0)
        self.assertEqual(res["end"], "budget")
        self.assertIsNone(res["void"])
        self.assertEqual(len(self.calls()), 1)

    def test_budget_subtype_is_budget_not_error(self):
        self.write_script([{"text": "Stopped.", "subtype": "error_max_budget_usd",
                            "is_error": True, "total_cost_usd": 0.4}])
        res = self.drive()
        self.assertEqual(res["end"], "budget")
        self.assertIsNone(res["void"])
        self.assertAlmostEqual(res["cost_usd"], 0.4)

    def test_budget_subtype_with_exit_1_is_budget(self):
        self.write_script([{"text": "Stopped.", "subtype": "error_max_budget_usd",
                            "is_error": True, "exit": 1}])
        res = self.drive()
        self.assertEqual(res["end"], "budget")
        self.assertIsNone(res["void"])

    def test_timeout(self):
        self.write_script([{"text": "slow", "no_result": True, "sleep": 10}])
        start = time.time()
        res = self.drive(turn_timeout=2)
        self.assertLess(time.time() - start, 9)
        self.assertEqual((res["end"], res["void"]), ("error", "turn-timeout"))

    def test_timeout_after_result_is_still_timeout(self):
        self.write_script([{"text": "DONE", "total_cost_usd": 0.3, "sleep": 10}])
        res = self.drive(turn_timeout=2)
        self.assertEqual((res["end"], res["void"]), ("error", "turn-timeout"))
        self.assertAlmostEqual(res["cost_usd"], 0.3)

    def test_exit_1_is_session_error(self):
        self.write_script([{"text": "crash", "exit": 1}])
        res = self.drive()
        self.assertEqual((res["end"], res["void"]), ("error", "session-error"))

    def test_is_error_result_is_session_error(self):
        self.write_script([{"text": "bad", "is_error": True}])
        res = self.drive()
        self.assertEqual((res["end"], res["void"]), ("error", "session-error"))

    def test_no_result(self):
        self.write_script([{"text": "nothing", "no_result": True}])
        res = self.drive()
        self.assertEqual((res["end"], res["void"]), ("error", "no-result"))

    def test_no_cost(self):
        self.write_script([{"text": "Which branch?", "total_cost_usd": 0.2},
                           {"text": "DONE", "total_cost_usd": None}])
        res = self.drive()
        self.assertEqual((res["end"], res["void"]), ("error", "no-cost"))
        self.assertIsNone(res["cost_usd"])
        self.assertEqual(len(self.calls()), 2)

    # -- init skills -------------------------------------------------------------------

    def test_init_with_no_skill_list(self):
        self.write_script([{"text": "DONE", "skills": None}])
        res = self.drive()
        self.assertIsNone(res["init_skills"])
        self.assertFalse(res["init_has_skills"])
        self.assertEqual(isolate.check_arm(res["init_skills"], []), "init-no-skills")

    def test_first_init_skill_list_wins(self):
        self.write_script([{"text": "Which branch?", "skills": ["a", "b"]},
                           {"text": "DONE", "skills": ["c"]}])
        res = self.drive()
        self.assertEqual(res["init_skills"], ["a", "b"])

    # -- inputs and the key ------------------------------------------------------------

    def test_bad_inputs_raise_before_any_call(self):
        self.write_script([{"text": "DONE"}])
        for budget in (0, -1, 10.01, 11):
            with self.assertRaises(session.SessionError):
                self.drive(budget=budget)
        with open(self.answers, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaises(session.SessionError):
            self.drive()
        self.assertEqual(self.calls(), [])

    def test_max_calls(self):
        self.write_script([{"text": "DONE"}])
        for bad in (0, -1, 1.5, True, "1"):
            with self.assertRaises(session.SessionError):
                self.drive(max_calls=bad)
        self.assertEqual(self.calls(), [])
        self.write_script([{"text": "Which shape?", "total_cost_usd": 0.1},
                           {"text": "DONE", "total_cost_usd": 0.1}])
        res = self.drive(max_calls=1)
        self.assertEqual((res["end"], res["void"], res["calls"], res["replies"]),
                         ("call-cap", None, 1, 0))
        self.assertEqual(len(self.calls()), 1)

    def test_cost_is_the_running_total_not_a_sum_of_totals(self):
        # Each resumed call reports the session's running total (0.5, 1.0, 1.5). Adding
        # those up gave 3.0 and ended the session at the 2.0 budget; the cost is 1.5.
        self.write_script([{"text": "Which shape?", "total_cost_usd": 0.5},
                           {"text": "Which order?", "total_cost_usd": 0.5},
                           {"text": "DONE", "total_cost_usd": 0.5}])
        res = self.drive(budget=2.0)
        self.assertEqual((res["end"], res["calls"]), ("done", 3))
        self.assertAlmostEqual(res["cost_usd"], 1.5)

    def test_running_cost(self):
        self.assertEqual(session.running_cost(0.0, 0.34), 0.34)
        self.assertEqual(session.running_cost(0.34, 0.86), 0.86)
        # A report below the cost so far is one call's own cost (a per-call CLI).
        self.assertAlmostEqual(session.running_cost(0.86, 0.1), 0.96)

    def test_budget_arg_rounds_down(self):
        self.assertEqual(session.budget_arg(2.0), "2")
        self.assertEqual(session.budget_arg(1.75), "1.75")
        self.assertEqual(session.budget_arg(0.123456), "0.1234")
        self.assertLessEqual(float(session.budget_arg(9.99999)), 9.99999)

    def test_key_never_in_a_file(self):
        self.write_script([{"text": "Which branch?", "commands": ["echo hi > made.txt"]},
                           {"text": "DONE"}])
        res = self.drive()
        self.assertEqual(res["end"], "done")
        self.assertTrue(os.path.exists(os.path.join(self.work, "made.txt")))
        self.assertNotIn(PLANTED, json.dumps(res))
        for folder, _, files in os.walk(self.tmp):
            for name in files:
                with open(os.path.join(folder, name), "rb") as fh:
                    self.assertNotIn(PLANTED.encode(), fh.read(), os.path.join(folder, name))

    def test_first_call_argv_for_dry_run(self):
        argv = session.call_argv("claude", "Fix it.", session_id="s", resume=False,
                                 mcp_config="/r/mcp-config.json", allowed_tools=TOOLS,
                                 model="m", call_budget=2.5)
        self.assertEqual(argv[:3], ["claude", "-p", "Fix it."])
        self.assertEqual(self.opt(argv, "--max-budget-usd"), "2.5")
        self.assertEqual(argv[-2:], ["--append-system-prompt", LINE])


if __name__ == "__main__":
    unittest.main(verbosity=1)
