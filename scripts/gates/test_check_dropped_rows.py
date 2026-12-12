#!/usr/bin/env python3
"""check_dropped_rows.py (workflow-file spec R17) — stdlib-only, offline."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "check_dropped_rows.py")

REGISTER = """# register

## demo (2 candidates)

| id | line | sentence | Jev level (conf, harm) | final | departure reason |
|---|---|---|---|---|---|
| c1 | 10 | You MUST wait for the user's explicit yes before running the tool. | MUST (1, 3) | MUST | |
| c2 | 12 | You MUST NOT push to the default branch, because it is shared. | MUST (1, 3) | MUST | |
| c3 | 14 | Say which depth you use. | plain (1, 1) | plain | |
{drops}
"""
FULL = """---
name: demo
---
You MUST wait for the user's explicit yes before running the tool.

You MUST NOT push to the default branch, because it is shared.
"""
LEAN = """---
name: demo
---
You MUST NOT push to the default branch, because it is shared.
"""


class DroppedRows(unittest.TestCase):
    def root(self, drops=""):
        r = tempfile.mkdtemp()
        os.makedirs(os.path.join(r, "docs", "rfc2119"))
        with open(os.path.join(r, "docs", "rfc2119", "2026-09-19-classification.md"), "w") as f:
            f.write(REGISTER.format(drops=drops))
        with open(os.path.join(r, "docs", "decisions.md"), "w") as f:
            f.write("# Decisions\n\n- 2026-12-12 18:25 IST, the owner accepts dropping c1.\n")
        os.makedirs(os.path.join(r, "demo"))
        with open(os.path.join(r, "demo", "test_demo.py"), "w") as f:
            f.write("class GrantNeedsYes: pass\n")
        body = os.path.join(r, "lean.md")
        with open(body, "w") as f:
            f.write(LEAN)
        return r, body

    def run_tool(self, root, body):
        p = subprocess.run([sys.executable, TOOL, "demo", "--body", body, "--root", root],
                           capture_output=True, text=True)
        return p.returncode, p.stdout

    def test_a_dropped_rule_with_no_line_fails(self):
        code, out = self.run_tool(*self.root())
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL: row c1 (MUST) is dropped by the lean body", out)
        self.assertNotIn("row c2", out)          # kept
        self.assertNotIn("row c3", out)          # plain rows are not rules

    def test_a_check_that_exists_passes(self):
        drops = ("\n### Dropped by the lean body\n\n"
                 "| c1 | check: demo/test_demo.py::GrantNeedsYes |\n")
        code, out = self.run_tool(*self.root(drops))
        self.assertEqual(code, 0, out)
        self.assertIn("DROPPED: c1 check demo/test_demo.py::GrantNeedsYes", out)
        self.assertIn("DROPS_RESULT: PASS (1 dropped)", out)

    def test_a_decision_that_exists_passes(self):
        drops = "\n### Dropped by the lean body\n\n| c1 | decision: 2026-12-12 18:25 IST |\n"
        code, out = self.run_tool(*self.root(drops))
        self.assertEqual(code, 0, out)

    def test_a_missing_check_or_decision_fails(self):
        for line in ("| c1 | check: demo/test_demo.py::NoSuchTest |",
                     "| c1 | check: demo/missing.py |",
                     "| c1 | decision: 2020-01-01 00:00 IST |"):
            with self.subTest(line=line):
                code, out = self.run_tool(*self.root(
                    "\n### Dropped by the lean body\n\n%s\n" % line))
                self.assertEqual(code, 1, out)

    def test_a_drop_line_for_a_kept_row_fails(self):
        drops = ("\n### Dropped by the lean body\n\n"
                 "| c1 | decision: 2026-12-12 18:25 IST |\n"
                 "| c2 | decision: 2026-12-12 18:25 IST |\n")
        code, out = self.run_tool(*self.root(drops))
        self.assertEqual(code, 1, out)
        self.assertIn("row c2 has a drop line, but the lean body keeps it", out)

    def test_the_full_body_drops_nothing(self):
        root, body = self.root()
        with open(body, "w") as f:
            f.write(FULL)
        code, out = self.run_tool(root, body)
        self.assertEqual((code, out.strip()), (0, "DROPS_RESULT: PASS (0 dropped)"))

    def test_the_drop_table_does_not_disturb_the_register_parser(self):
        sys.path.insert(0, HERE)
        import bcp14_registry as B
        root, _ = self.root("\n### Dropped by the lean body\n\n"
                            "| c1 | decision: 2026-12-12 18:25 IST |\n")
        rows = B.parse_register(os.path.join(root, B.REGISTER))["demo"]
        self.assertEqual([r["id"] for r in rows], ["c1", "c2", "c3"])


if __name__ == "__main__":
    unittest.main()
