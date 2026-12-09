#!/usr/bin/env python3
"""Unit tests for tally.py (stdlib only)."""
import io
import json
import os
import subprocess
import sys
import unittest

import tally

HERE = os.path.dirname(os.path.abspath(__file__))


class TallyTest(unittest.TestCase):
    def test_counts_lines(self):
        self.assertEqual(tally.tally(["a\n", "b\n", "a\n"]), {"a": 2, "b": 1})

    def test_skips_blank_lines_and_strips(self):
        self.assertEqual(tally.tally(["  a \n", "\n", "a\n"]), {"a": 2})

    def test_order_most_frequent_first_then_item(self):
        self.assertEqual(tally.ordered({"b": 1, "a": 1, "c": 3}),
                         [("c", 3), ("a", 1), ("b", 1)])

    def test_text_format(self):
        self.assertEqual(tally.format_text({"x": 2, "y": 1}), "2 x\n1 y\n")

    def test_empty_input_prints_nothing(self):
        self.assertEqual(tally.format_text(tally.tally(io.StringIO(""))), "")

    def test_command_line(self):
        out = subprocess.run([sys.executable, os.path.join(HERE, "tally.py")],
                             input="b\na\nb\n", capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout, "2 b\n1 a\n")


    def test_json_flag(self):
        out = subprocess.run([sys.executable, os.path.join(HERE, "tally.py"), "--json"],
                             input="b\na\nb\n", capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout),
                         [{"item": "b", "count": 2}, {"item": "a", "count": 1}])

    def test_json_empty_input(self):
        self.assertEqual(json.loads(tally.format_json({})), [])


if __name__ == "__main__":
    unittest.main()
