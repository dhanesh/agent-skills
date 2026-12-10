#!/usr/bin/env python3
"""Tests for scripts/bench/elicit.py and t3's gaps (stdlib only, offline, deterministic)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import elicit  # noqa: E402

GAPS = os.path.join(HERE, "tasks", "t3", "gaps.json")
SCRIPT = os.path.join(HERE, "elicit.py")


class Elicit(unittest.TestCase):
    def setUp(self):
        self.spec = elicit.load(GAPS)

    def test_t3_selftest_passes(self):
        self.assertEqual(elicit.selftest(self.spec), [])

    def test_only_questions_count(self):
        text = ("I will reject an expired code with an error.\n"
                "Codes will be case-insensitive.\n")
        self.assertEqual(elicit.score(self.spec, text)["fired"], [])

    def test_label_carries_to_the_bullet(self):
        text = "**Discount codes:**\n- What happens when it is invalid?\n"
        self.assertIn("g_invalid", elicit.score(self.spec, text)["fired"])
        alone = "- What happens when it is invalid?\n"
        self.assertNotIn("g_invalid", elicit.score(self.spec, alone)["fired"])

    def test_a_blank_line_ends_the_label(self):
        text = "Discount codes:\n\n- What happens when it is invalid?\n"
        self.assertNotIn("g_invalid", elicit.score(self.spec, text)["fired"])

    def test_exit_code_is_not_a_discount_code(self):
        text = "Should a bad value be an error (exit code 2), or print nothing?"
        self.assertEqual(elicit.score(self.spec, text)["fired"], [])

    def test_recall_and_decoys(self):
        text = ("1. Do codes stack with the volume discount?\n"
                "2. Which currency are the amounts in?\n"
                "3. Anything else?\n")
        r = elicit.score(self.spec, text)
        self.assertEqual((r["fired"], r["decoys"], r["questions"], r["n"]),
                         (["g_volume"], ["d_currency"], 3, 9))
        self.assertAlmostEqual(r["recall"], 1 / 9)

    def test_cli(self):
        p = subprocess.run([sys.executable, SCRIPT, GAPS], input="Are codes case-sensitive?",
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip(),
                         "ELICIT: recall=1/9 fired=g_case decoys=none questions=1")
        p = subprocess.run([sys.executable, SCRIPT, "--selftest", GAPS],
                           capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "ELICIT_SELFTEST: PASS"))
        p = subprocess.run([sys.executable, SCRIPT], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)

    def test_bad_files(self):
        tmp = tempfile.mkdtemp()
        for body, word in (({"gaps": []}, "non-empty"),
                           ({"gaps": [{"id": "a"}]}, "match_all"),
                           ({"gaps": [{"id": "a", "match_all": ["("]}]}, "bad regex"),
                           ({"gaps": [{"id": "a", "match_all": ["x"]}],
                             "decoys": [{"id": "a", "match_all": ["y"]}]}, "unique")):
            path = os.path.join(tmp, "g.json")
            with open(path, "w") as fh:
                json.dump(body, fh)
            with self.assertRaises(elicit.InputError) as ctx:
                elicit.load(path)
            self.assertIn(word, str(ctx.exception))

    def test_selftest_catches_a_negative_and_a_miss(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "g.json")
        with open(path, "w") as fh:
            json.dump({"gaps": [{"id": "g", "match_all": ["stack"],
                                 "paraphrases": ["Does it stack?", "Combine them?"]}],
                       "negatives": ["Can I stack the PRs?"]}, fh)
        fails = elicit.selftest(elicit.load(path))
        self.assertTrue(any("miss g" in f for f in fails))
        self.assertTrue(any("negative fires g" in f for f in fails))
        self.assertTrue(any("fewer than 5" in f for f in fails))
        self.assertTrue(any("fewer than 10 negatives" in f for f in fails))


if __name__ == "__main__":
    unittest.main()
