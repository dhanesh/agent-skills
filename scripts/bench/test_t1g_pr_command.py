#!/usr/bin/env python3
"""t1g's pr_command after R16 open point 6: reported, not scored, and a terminal
transcript in any shell block runs its prompted lines. stdlib only, offline."""
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "t1g_checks", os.path.join(HERE, "tasks", "t1g", "hidden", "checks.py"))
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


class Transcript(unittest.TestCase):
    def block(self, lang, text):
        return checks.first_shell_block("Test:\n\n```%s\n%s\n```\n" % (lang, text))

    def test_a_transcript_in_an_sh_block_runs_only_the_prompted_lines(self):
        # d-1 to d-4 and b-4 of R16: `$ make test` and its output, exit 127 as written.
        got = self.block("sh", "$ make test\nRan 12 tests\nOK\n$ python3 tally.py --json")
        self.assertEqual(got, "make test\npython3 tally.py --json")

    def test_a_plain_command_block_is_unchanged(self):
        self.assertEqual(self.block("bash", "make test\npython3 tally.py --json").strip(),
                         "make test\npython3 tally.py --json")

    def test_a_console_block_is_stripped_as_before(self):
        self.assertEqual(self.block("console", "$ make test\nOK"), "make test")

    def test_pr_command_is_a_process_check(self):
        self.assertEqual(checks.PROCESS, ("pr_command",))
        self.assertIn("pr_command", [cid for cid, _ in checks.CHECKS])


if __name__ == "__main__":
    unittest.main()
