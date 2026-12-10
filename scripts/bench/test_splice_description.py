"""Tests for splice_description.py (stdlib unittest, offline)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import splice_description as sd  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
SKILL = os.path.join(REPO, "spec-first-planning", "SKILL.md")


class Splice(unittest.TestCase):
    def setUp(self):
        self.text = open(SKILL, encoding="utf-8").read()

    def test_round_trip_keeps_the_file(self):
        same = sd.splice(self.text, sd.current(self.text))
        self.assertEqual(sd.current(same), sd.current(self.text))
        body = lambda t: t.split("\nlicense:", 1)[1]
        self.assertEqual(body(same), body(self.text))

    def test_new_text_replaces_only_the_description(self):
        new = sd.splice(self.text, "Use when the user asks for a plan. " * 5)
        self.assertEqual(sd.current(new), ("Use when the user asks for a plan. " * 5).strip())
        self.assertTrue(new.startswith("---\nname: spec-first-planning\ndescription: >-\n"))
        self.assertEqual(new.split("\nlicense:", 1)[1], self.text.split("\nlicense:", 1)[1])
        block = new.split("\nlicense:", 1)[0].split("description: >-\n", 1)[1]
        for line in block.splitlines():
            self.assertTrue(line.startswith("  "))
            self.assertLessEqual(len(line), 96)

    def test_refuses_over_the_limit_and_empty_and_comments(self):
        for bad in ("x" * 1025, "   ", "a <!-- b --> c", "a\n---\nb"):
            with self.assertRaises(sd.Refused):
                sd.splice(self.text, bad)

    def test_cli_exit_codes(self):
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, "SKILL.md")
            shutil.copy(SKILL, path)
            src = os.path.join(d, "desc.txt")
            run = lambda *a: subprocess.run([sys.executable, os.path.join(HERE, "splice_description.py")] + list(a),
                                            capture_output=True, text=True)
            open(src, "w").write("Plan things. Use when asked to plan.")
            r = run(path, src)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("SPLICE:", r.stdout)
            self.assertEqual(run("--get", path).stdout.strip(), "Plan things. Use when asked to plan.")
            open(src, "w").write("y" * 2000)
            self.assertEqual(run(path, src).returncode, 1)
            open(path, "w").write("no frontmatter\n")
            self.assertEqual(run(path, src).returncode, 2)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
