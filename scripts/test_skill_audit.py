#!/usr/bin/env python3
"""Check docs/skill-graph/2026-12-02-audit.md against the skill directories (R15).

The findings table must hold exactly one row per skill directory (a top-level dir with a
SKILL.md, found on disk, never hard-coded), one verdict from the closed set, and a file
path in the detail of every non-ok row. With --final, no row may still be `open`.

Usage:  python3 scripts/test_skill_audit.py [--final]
Prints one ROW: line per table row and a final SKILL_AUDIT_RESULT: PASS | FAIL line.
Stdlib only, offline, deterministic. It writes only to a temporary directory.
"""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIT = os.path.join(ROOT, "docs", "skill-graph", "2026-12-02-audit.md")
VERDICTS = ("ok", "missing-call", "phantom-call", "diagram-drift", "readme-drift")
STATUSES = ("open", "fixed", "-")
START, END = "<!-- audit-table:start -->", "<!-- audit-table:end -->"
FILE_PATH = re.compile(r"[\w.-]+/[\w./<>-]*\.(?:md|py|json|sh)\b|\bREADME\.md\b|\bSKILL\.md\b")
FINAL = False


def skill_dirs(root):
    """Every top-level, non-hidden directory with a SKILL.md."""
    return sorted(d for d in os.listdir(root)
                  if not d.startswith(".") and os.path.isfile(os.path.join(root, d, "SKILL.md")))


def parse_table(text):
    """Return (rows, errors). A row is a dict with skill, verdict, detail, status."""
    errors = []
    if START not in text or END not in text:
        return [], ["the findings table markers are missing"]
    body = text.split(START, 1)[1].split(END, 1)[0]
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if len(lines) < 2 or not lines[0].lower().startswith("| skill |"):
        return [], ["the findings table has no '| skill |' header"]
    rows = []
    for ln in lines[2:]:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if not ln.startswith("|") or not ln.endswith("|") or len(cells) != 4:
            errors.append(f"row does not have exactly 4 cells: {ln[:80]}")
            continue
        rows.append(dict(zip(("skill", "verdict", "detail", "status"), cells)))
    return rows, errors


def check(rows, skills, final=False):
    """Return a list of failure messages; empty means the table is sound."""
    fails = []
    seen = {}
    for r in rows:
        seen[r["skill"]] = seen.get(r["skill"], 0) + 1
        if r["verdict"] not in VERDICTS:
            fails.append(f"{r['skill']}: verdict {r['verdict']!r} is not one of {VERDICTS}")
        if r["status"] not in STATUSES:
            fails.append(f"{r['skill']}: status {r['status']!r} is not one of {STATUSES}")
        if r["verdict"] == "ok":
            if r["status"] != "-":
                fails.append(f"{r['skill']}: an ok row has status '-', not {r['status']!r}")
        else:
            if r["status"] not in ("open", "fixed"):
                fails.append(f"{r['skill']}: a non-ok row has status open or fixed")
            if not FILE_PATH.search(r["detail"]):
                fails.append(f"{r['skill']}: the detail of a non-ok row names no file path")
            if final and r["status"] == "open":
                fails.append(f"{r['skill']}: still open (--final needs every non-ok row fixed)")
    for s in skills:
        if s not in seen:
            fails.append(f"{s}: skill directory has no row")
    for s, n in seen.items():
        if s not in skills:
            fails.append(f"{s}: row names no skill directory")
        if n > 1:
            fails.append(f"{s}: {n} rows, expected 1")
    return fails


def audit(path, root, final=False):
    with open(path, encoding="utf-8") as f:
        rows, errors = parse_table(f.read())
    return rows, errors + check(rows, skill_dirs(root), final)


class RealAudit(unittest.TestCase):
    def test_the_audit_table_matches_the_skill_directories(self):
        rows, fails = audit(AUDIT, ROOT, FINAL)
        for r in rows:
            print(f"ROW: {r['skill']} {r['verdict']} {r['status']}")
        self.assertGreater(len(skill_dirs(ROOT)), 0)
        self.assertEqual(fails, [], "\n" + "\n".join(fails))


class TheCheckCanFail(unittest.TestCase):
    """Scratch copies; independent of the real doc's statuses, so they hold under --final."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for s in ("alpha", "beta", "gamma"):
            os.makedirs(os.path.join(self.tmp.name, s))
            open(os.path.join(self.tmp.name, s, "SKILL.md"), "w").close()
        os.makedirs(os.path.join(self.tmp.name, ".hidden"))
        open(os.path.join(self.tmp.name, ".hidden", "SKILL.md"), "w").close()
        self.rows = [
            "| alpha | ok | fine | - |",
            "| beta | readme-drift | beta/README.md has no 1.0.1 entry | fixed |",
            "| gamma | missing-call | gamma/SKILL.md does not name beta | fixed |",
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def run_rows(self, rows, final=False):
        path = os.path.join(self.tmp.name, "audit.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join([START, "| skill | verdict | detail | status |",
                               "|---|---|---|---|", *rows, END, ""]))
        return audit(path, self.tmp.name, final)[1]

    def test_a_good_copy_passes_even_under_final(self):
        self.assertEqual(self.run_rows(self.rows, final=True), [])

    def test_a_dropped_row_fails(self):
        fails = self.run_rows(self.rows[:2])
        self.assertTrue(any("gamma: skill directory has no row" in f for f in fails), fails)

    def test_a_duplicate_and_an_extra_row_fail(self):
        fails = self.run_rows(self.rows + [self.rows[0], "| delta | ok | x | - |"])
        self.assertTrue(any("alpha: 2 rows" in f for f in fails), fails)
        self.assertTrue(any("delta: row names no skill" in f for f in fails), fails)

    def test_a_verdict_outside_the_closed_set_fails(self):
        fails = self.run_rows(["| alpha | fine | x | - |"] + self.rows[1:])
        self.assertTrue(any("is not one of" in f for f in fails), fails)

    def test_a_non_ok_row_without_a_file_path_fails(self):
        fails = self.run_rows(self.rows[:2] + ["| gamma | missing-call | no call | open |"])
        self.assertTrue(any("names no file path" in f for f in fails), fails)

    def test_a_stray_pipe_in_the_detail_fails(self):
        fails = self.run_rows(self.rows[:2] + ["| gamma | ok | a | b | - |"])
        self.assertTrue(any("exactly 4 cells" in f for f in fails), fails)

    def test_final_fails_an_open_row(self):
        rows = self.rows[:2] + ["| gamma | missing-call | gamma/SKILL.md x | open |"]
        self.assertEqual(self.run_rows(rows), [])
        self.assertTrue(any("still open" in f for f in self.run_rows(rows, final=True)))


if __name__ == "__main__":
    if "--final" in sys.argv:
        sys.argv.remove("--final")
        FINAL = True
    result = unittest.main(exit=False).result
    ok = result.wasSuccessful()
    print("SKILL_AUDIT_RESULT: " + ("PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)
