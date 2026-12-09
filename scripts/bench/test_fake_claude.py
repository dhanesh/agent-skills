#!/usr/bin/env python3
"""Tests for scripts/bench/fake_claude.py (stdlib only, offline, deterministic).

No test runs the real `claude`. Every scratch folder is made with tempfile outside the
repository and removed after the test. HOME and SPEC_LINT_SKILL_ROOTS point at a temporary
folder, so no test reads or writes the real ~/.claude or ~/.agents.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = os.path.join(HERE, "fake_claude.py")
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))

# The argv of a first call, as the session driver (spec D3) builds it.
D3_FIRST = ["-p", "- fix the tally bug", "--session-id", "sess-123",
            "--output-format", "stream-json", "--verbose", "--strict-mcp-config",
            "--mcp-config", "mcp.json", "--setting-sources", "project",
            "--allowedTools", "Bash,Read,Edit", "--allowed-tools", "Write",
            "--disallowedTools", "WebFetch,WebSearch,AskUserQuestion",
            "--max-budget-usd", "2.5", "--model", "some-model",
            "--append-system-prompt",
            "When you need the user, end your turn. When the whole task is finished, "
            "end with a line `DONE`."]


class FakeClaude(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bench-fake-claude-"))
        self.assertFalse(self.tmp.startswith(ROOT + os.sep), "tempdir is inside the repository")
        self.home = os.path.join(self.tmp, "home")
        self.config = os.path.join(self.home, ".claude")
        self.scripts = os.path.join(self.tmp, "scripts")
        self.work = os.path.join(self.tmp, "work")
        for path in (self.home, self.scripts, self.work):
            os.makedirs(path)
        self.script = os.path.join(self.scripts, "session.json")
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": self.home,
                    "SPEC_LINT_SKILL_ROOTS": self.home, "CLAUDE_CONFIG_DIR": self.config,
                    "BENCH_FAKE_SCRIPT": self.script, "PYTHONDONTWRITEBYTECODE": "1"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_script(self, data):
        with open(self.script, "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))

    def make_skills(self, *names):
        for name in names:
            os.makedirs(os.path.join(self.config, "skills", name))

    def run_fake(self, *args, env=None):
        return subprocess.run([sys.executable, FAKE] + list(args), cwd=self.work,
                              env=env or self.env, capture_output=True, text=True, timeout=60)

    def events(self, res):
        return [json.loads(line) for line in res.stdout.splitlines() if line.strip()]

    def calls(self):
        path = os.path.join(self.scripts, "calls.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def assert_refused(self, res, *needles):
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertEqual(res.stdout, "")
        self.assertIn("FAKE_CLAUDE_ERROR:", res.stderr)
        for needle in needles:
            self.assertIn(needle, res.stderr)

    def test_two_turns_then_no_turn_left(self):
        self.make_skills("spec-first-planning", "factory-conductor")
        # A plain file under skills/ is not a skill folder.
        with open(os.path.join(self.config, "skills", "notes.txt"), "w") as fh:
            fh.write("x")
        self.write_script({"turns": [
            {"text": "Which branch?", "commands": ["echo made > made.txt"],
             "total_cost_usd": 0.25,
             "usage": {"input_tokens": 100, "output_tokens": 20,
                       "cache_creation_input_tokens": 5, "cache_read_input_tokens": 7}},
            {"text": "All done.\nDONE", "total_cost_usd": 0.5},
        ]})
        first = self.run_fake(*D3_FIRST)
        self.assertEqual(first.returncode, 0, first.stderr)
        init, assistant, result = self.events(first)
        self.assertEqual((init["type"], init["subtype"]), ("system", "init"))
        self.assertEqual(init["skills"], ["factory-conductor", "spec-first-planning"])
        self.assertEqual(init["session_id"], "sess-123")
        self.assertEqual(init["cwd"], self.work)
        self.assertEqual(init["model"], "some-model")
        self.assertEqual(assistant["type"], "assistant")
        self.assertEqual(assistant["message"]["content"][0]["text"], "Which branch?")
        self.assertEqual(result["type"], "result")
        self.assertEqual(result["subtype"], "success")
        self.assertFalse(result["is_error"])
        self.assertEqual(result["result"], "Which branch?")
        self.assertEqual(result["total_cost_usd"], 0.25)
        self.assertEqual(result["usage"]["input_tokens"], 100)
        self.assertEqual(result["usage"]["cache_read_input_tokens"], 7)
        # The command ran in the working folder, not the script's folder.
        with open(os.path.join(self.work, "made.txt")) as fh:
            self.assertEqual(fh.read().strip(), "made")
        self.assertFalse(os.path.exists(os.path.join(self.scripts, "made.txt")))

        second = self.run_fake("-p", "Use main.", "--resume", "sess-123",
                               "--output-format", "stream-json", "--verbose")
        self.assertEqual(second.returncode, 0, second.stderr)
        events = self.events(second)
        self.assertEqual(events[0]["session_id"], "sess-123")
        self.assertEqual(events[-1]["result"], "All done.\nDONE")
        # A resumed call reports the session's running total, as the real CLI does.
        self.assertEqual(events[-1]["total_cost_usd"], 0.75)

        calls = self.calls()
        self.assertEqual(calls, [D3_FIRST, ["-p", "Use main.", "--resume", "sess-123",
                                            "--output-format", "stream-json", "--verbose"]])

        third = self.run_fake("-p", "More?", "--resume", "sess-123")
        self.assert_refused(third, self.script, "no turn left", "add a turn")
        self.assertEqual(len(self.calls()), 2)

    def test_resume_without_print_flag_and_equals_form(self):
        self.write_script({"turns": [{"text": "ok"}]})
        res = self.run_fake("--resume=abc", "reply text")
        self.assertEqual(res.returncode, 0, res.stderr)
        events = self.events(res)
        self.assertEqual(events[0]["session_id"], "abc")
        self.assertEqual(events[-1]["total_cost_usd"], 0.0)
        self.assertEqual(set(events[-1]["usage"]), {
            "input_tokens", "output_tokens", "cache_creation_input_tokens",
            "cache_read_input_tokens"})

    def test_skills_missing_folder_listed_and_none(self):
        self.write_script({"turns": [{}, {"skills": ["a", "b"]}, {"skills": None}]})
        env = dict(self.env)
        del env["CLAUDE_CONFIG_DIR"]
        first = self.events(self.run_fake("-p", "x", env=env))
        self.assertEqual(first[0]["skills"], [])
        second = self.events(self.run_fake("-p", "x"))
        self.assertEqual(second[0]["skills"], ["a", "b"])
        third = self.events(self.run_fake("-p", "x"))
        self.assertNotIn("skills", third[0])

    def test_empty_config_folder_gives_empty_list(self):
        os.makedirs(self.config)
        self.write_script({"turns": [{}]})
        self.assertEqual(self.events(self.run_fake("-p", "x"))[0]["skills"], [])

    def test_no_cost_error_subtype_no_result_and_exit(self):
        self.write_script({"turns": [
            {"text": "t", "total_cost_usd": None},
            {"text": "budget", "subtype": "error_max_budget_usd", "is_error": True,
             "total_cost_usd": 1.0},
            {"text": "boom", "is_error": True},
            {"text": "gone", "no_result": True, "exit": 1},
        ]})
        result = self.events(self.run_fake("-p", "x"))[-1]
        self.assertEqual(result["type"], "result")
        self.assertNotIn("total_cost_usd", result)
        result = self.events(self.run_fake("-p", "x"))[-1]
        self.assertEqual((result["subtype"], result["is_error"]), ("error_max_budget_usd", True))
        result = self.events(self.run_fake("-p", "x"))[-1]
        self.assertEqual((result["subtype"], result["is_error"]),
                         ("error_during_execution", True))
        res = self.run_fake("-p", "x")
        self.assertEqual(res.returncode, 1)
        self.assertEqual([e["type"] for e in self.events(res)], ["system", "assistant"])

    def test_sleep_and_counter_advances_before_sleep(self):
        self.write_script({"turns": [{"text": "slow", "sleep": 30}, {"text": "next"}]})
        proc = subprocess.Popen([sys.executable, FAKE, "-p", "x"], cwd=self.work,
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True)
        try:
            # The events come before the sleep; the call is still sleeping after them.
            types = [json.loads(proc.stdout.readline())["type"] for _ in range(3)]
            self.assertEqual(types, ["system", "assistant", "result"])
            self.assertIsNone(proc.poll())
        finally:
            proc.kill()
            proc.communicate()
        # The killed call used up its turn: the next call plays turn 1.
        res = self.run_fake("-p", "y")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.events(res)[-1]["result"], "next")

    def test_short_sleep_runs(self):
        self.write_script({"turns": [{"text": "s", "sleep": 0.1, "exit": 3}]})
        res = self.run_fake("-p", "x")
        self.assertEqual(res.returncode, 3)
        self.assertEqual(self.events(res)[-1]["result"], "s")

    def test_command_output_stays_off_stdout(self):
        self.write_script({"turns": [{"commands": ["echo noise", "false"], "text": "t"}]})
        res = self.run_fake("-p", "x")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(len(self.events(res)), 3)
        self.assertIn("noise", res.stderr)
        self.assertIn("command exited", res.stderr)

    def test_refusals_name_the_script(self):
        env = dict(self.env)
        del env["BENCH_FAKE_SCRIPT"]
        self.assert_refused(self.run_fake("-p", "x", env=env), "BENCH_FAKE_SCRIPT is not set")
        self.assert_refused(self.run_fake("-p", "x"), self.script, "cannot read")
        cases = [
            ("{not json", "not valid JSON"),
            ({"turn": []}, "`turns` list"),
            ({"turns": ["x"]}, "not a JSON object"),
            ({"turns": [{"txt": "typo"}]}, "unknown key txt"),
            ({"turns": [{"exit": "1"}]}, "exit must be"),
            ({"turns": [{"total_cost_usd": "0.1"}]}, "total_cost_usd must be"),
            ({"turns": [{"skills": "a"}]}, "skills must be"),
            ({"turns": []}, "no turn left"),
        ]
        for data, needle in cases:
            self.write_script(data)
            self.assert_refused(self.run_fake("-p", "x"), self.script, needle)
        self.write_script({"turns": [{}]})
        with open(self.script + ".turn", "w") as fh:
            fh.write("abc")
        self.assert_refused(self.run_fake("-p", "x"), self.script, "delete it")
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
