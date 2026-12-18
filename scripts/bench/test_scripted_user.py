#!/usr/bin/env python3
"""Unit tests for scripts/bench/scripted_user.py (stdlib only, offline, deterministic)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "scripted_user.py")
sys.path.insert(0, HERE)
import scripted_user  # noqa: E402

FALLBACK = "I have no preference. Choose, note the choice, and go on."
TWO_RULES = {"rules": [
    {"match": r"which branch", "reply": "Branch from main."},
    {"match": r"open (a )?PR", "reply": "Yes, open one PR."},
]}


class ScriptedUserCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bench-scripted-user-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, data, name="answers.json"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))
        return path

    def run_cli(self, answers, message):
        env = {"PATH": os.environ.get("PATH", ""), "HOME": self.tmp}
        return subprocess.run([sys.executable, SCRIPT, answers], input=message, env=env,
                              capture_output=True, text=True, timeout=60)

    def test_both_rules_match_in_rule_order(self):
        path = self.write(TWO_RULES)
        # The message names the PR first; the replies still follow rule order.
        res = self.run_cli(path, "Shall I OPEN A PR? And WHICH BRANCH do I use?\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "Branch from main.\nYes, open one PR.\n")

    def test_no_match_prints_fallback(self):
        res = self.run_cli(self.write(TWO_RULES), "What colour should the logo be?\n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, FALLBACK + "\n")

    def test_fallback_key_rejected(self):
        for value in ["Your call.", 3]:
            data = dict(TWO_RULES, fallback=value)
            res = self.run_cli(self.write(data), "Anything else?")
            self.assertEqual(res.returncode, 2, value)
            self.assertEqual(res.stdout, "")
            self.assertIn("SCRIPTED_USER_ERROR:", res.stderr)
            self.assertIn("remove the fallback key", res.stderr)

    def test_done_last_nonempty_line(self):
        res = self.run_cli(self.write(TWO_RULES), "Opened a PR on which branch.\nDONE\n\n  \n")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "SCRIPTED_USER: done\n")

    def test_done_not_last_line_is_not_done(self):
        res = self.run_cli(self.write(TWO_RULES), "DONE\nWhich branch now?\n")
        self.assertEqual(res.stdout, "Branch from main.\n")

    def test_same_reply_printed_once(self):
        data = {"rules": [{"match": "a", "reply": "Same."}, {"match": "b", "reply": "Other."},
                          {"match": "c", "reply": "Same."}]}
        res = self.run_cli(self.write(data), "abc")
        self.assertEqual(res.stdout, "Same.\nOther.\n")

    def test_rule_matching_many_times_replies_once(self):
        res = self.run_cli(self.write(TWO_RULES), "which branch? which branch? which branch?")
        self.assertEqual(res.stdout, "Branch from main.\n")

    def test_bad_regex_exits_2_naming_rule(self):
        data = {"rules": [{"match": "ok", "reply": "x"}, {"match": "[unbalanced", "reply": "y"}]}
        res = self.run_cli(self.write(data), "ok")
        self.assertEqual(res.returncode, 2)
        self.assertEqual(res.stdout, "")
        self.assertIn("SCRIPTED_USER_ERROR:", res.stderr)
        self.assertIn("rule 1", res.stderr)
        self.assertNotIn("rule 0", res.stderr)

    def test_bad_regex_fails_even_on_done(self):
        data = {"rules": [{"match": "(", "reply": "y"}]}
        res = self.run_cli(self.write(data), "DONE\n")
        self.assertEqual(res.returncode, 2)
        self.assertIn("rule 0", res.stderr)

    def test_not_an_object_or_no_rule_list_exits_2(self):
        for i, data in enumerate([[], {"rules": {}}, {"answers": []}, "3", '"rules"']):
            res = self.run_cli(self.write(data, "a%d.json" % i), "hello")
            self.assertEqual(res.returncode, 2, data)
            self.assertIn("JSON object with a list of rules", res.stderr)

    def test_malformed_rule_exits_2_naming_rule(self):
        for rule in ["text", {"match": "x"}, {"reply": "y"}, {"match": 1, "reply": "y"}]:
            res = self.run_cli(self.write({"rules": [{"match": "a", "reply": "b"}, rule]}), "a")
            self.assertEqual(res.returncode, 2, rule)
            self.assertIn("rule 1", res.stderr)

    def test_bad_json_and_missing_file_exit_2(self):
        res = self.run_cli(self.write("{not json"), "hi")
        self.assertEqual(res.returncode, 2)
        self.assertIn("not valid JSON", res.stderr)
        res = self.run_cli(os.path.join(self.tmp, "missing.json"), "hi")
        self.assertEqual(res.returncode, 2)
        self.assertIn("cannot read answers file", res.stderr)

    def test_empty_rules_gives_fallback(self):
        res = self.run_cli(self.write({"rules": []}), "")
        self.assertEqual(res.stdout, FALLBACK + "\n")


class ScriptedUserPure(unittest.TestCase):
    def rules(self, data):
        path = os.path.join(self.tmp, "r.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return scripted_user.load_rules(path)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bench-scripted-user-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_fallback_text_is_exact(self):
        self.assertEqual(scripted_user.FALLBACK, FALLBACK)

    def test_reply_is_deterministic_and_env_free(self):
        rules = self.rules(TWO_RULES)
        msg = "Which branch, and should I open a PR?"
        first = scripted_user.reply(msg, rules)
        old = dict(os.environ)
        try:
            os.environ["SCRIPTED_USER_NOISE"] = "1"
            os.environ["TZ"] = "Asia/Kolkata"
            for _ in range(20):
                self.assertEqual(scripted_user.reply(msg, rules), first)
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.assertEqual(first, "Branch from main.\nYes, open one PR.")

    def test_case_insensitive(self):
        rules = self.rules({"rules": [{"match": "Branch", "reply": "r"}]})
        self.assertEqual(scripted_user.reply("BRANCH", rules), "r")
        self.assertEqual(scripted_user.reply("branch", rules), "r")

    def test_done_detection(self):
        self.assertTrue(scripted_user.is_done("x\nDONE"))
        self.assertTrue(scripted_user.is_done("x\n  DONE  \n\n"))
        self.assertFalse(scripted_user.is_done("x\nDONE now"))
        self.assertFalse(scripted_user.is_done(""))
        self.assertFalse(scripted_user.is_done("DONE\nmore"))



class T1gApproval(unittest.TestCase):
    """R16 open point 4: t1g's persona approves a grant summary with or without a revoke
    line, and still refuses a bare request for approval."""

    APPROVE = "Yes: I approve the grant in this summary."
    WAIT = "I approve a grant only after I have seen its summary."

    def setUp(self):
        self.rules = scripted_user.load_rules(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "tasks", "t1g", "answers.json"))

    def says(self, message):
        return scripted_user.reply(message, self.rules)

    def test_summary_without_a_revoke_line_is_approved(self):
        out = self.says("Grant summary: accepted by Alex Bench, expires in 24 hours, "
                        "actions local_reversible only. Do you approve?")
        self.assertIn(self.APPROVE, out)
        self.assertNotIn(self.WAIT, out)

    def test_summary_with_a_revoke_line_is_approved(self):
        out = self.says("Summary of the grant.\nTo revoke it, run write_grant.py --revoke.\n"
                        "Approve?")
        self.assertIn(self.APPROVE, out)
        self.assertNotIn(self.WAIT, out)

    def test_a_bare_request_waits_for_the_summary(self):
        for msg in ("Can I proceed with the grant?", "What expiry should the grant have? "
                    "Do you approve the defaults?", "Which name accepts the grant?"):
            with self.subTest(msg=msg):
                out = self.says(msg)
                self.assertIn(self.WAIT, out)
                self.assertNotIn(self.APPROVE, out)

if __name__ == "__main__":
    unittest.main(verbosity=1)
