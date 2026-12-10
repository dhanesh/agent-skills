"""Unit tests for req_review.py (stdlib only, offline)."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "req_review.py")
FIX = os.path.join(HERE, "fixtures")


def run(*args):
    p = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


class Tmp:
    def __init__(self):
        self.dir = tempfile.mkdtemp()

    def file(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path


class ScanTest(unittest.TestCase):
    def test_fixture_smells_and_tbd(self):
        code, out, _ = run("scan", os.path.join(FIX, "prd-referrals.md"))
        self.assertEqual(code, 0)
        self.assertIn('SMELL: 16 vague "fast"', out)
        self.assertIn('SMELL: 18 loophole "if needed"', out)
        self.assertIn('TBD: 15 "TBD"', out)
        self.assertIn("NFR: privacy not-mentioned", out)
        self.assertIn("SWEEP: failure-cases not-mentioned", out)
        self.assertIn("SCAN_RESULT: 8 smells, 1 tbd, 5 of 7 nfr categories not mentioned", out)

    def test_code_fences_and_headings_are_skipped(self):
        t = Tmp()
        p = t.file("a.md", "# Easy setup\n\n```\nfast etc TBD\n```\n\nThe export runs in 2 seconds.\n")
        code, out, _ = run("scan", p)
        self.assertEqual(code, 0)
        self.assertNotIn("SMELL:", out)
        self.assertNotIn("TBD:", out)
        self.assertIn("NFR: performance mentioned lines=7", out)

    def test_word_boundaries(self):
        t = Tmp()
        p = t.file("a.md", "Breakfast orders mayonnaise to the customer.\n")
        _, out, _ = run("scan", p)
        self.assertNotIn("SMELL:", out)

    def test_comparative_with_a_number_is_measured(self):
        t = Tmp()
        _, out, _ = run("scan", t.file("a.md", "Export takes 5 seconds or less.\nSearch is faster.\n"))
        self.assertNotIn('SMELL: 1 ', out)
        self.assertIn('SMELL: 2 comparative "faster"', out)

    def test_smoke_test_misses(self):
        # found by the 2026-12-10 smoke test on a team-invites PRD
        t = Tmp()
        _, out, _ = run("scan", t.file("a.md", "Invites expire after a while.\n"
                                       "The invite flow must be secure.\n"
                                       "Billing team to confirm proration.\n"
                                       "Reduce support load.\n"))
        self.assertIn('SMELL: 1 vague "after a while"', out)
        self.assertIn('SMELL: 2 vague "secure"', out)
        self.assertIn('TBD: 3 "to confirm"', out)
        self.assertIn("NFR: performance not-mentioned", out)

    def test_empty_and_missing_input_exit_2(self):
        t = Tmp()
        self.assertEqual(run("scan", t.file("e.md", "  \n"))[0], 2)
        self.assertEqual(run("scan", os.path.join(t.dir, "none.md"))[0], 2)


class CheckReportTest(unittest.TestCase):
    src = os.path.join(FIX, "prd-referrals.md")

    def check(self, name):
        return run("check-report", os.path.join(FIX, name), "--source", self.src)

    def test_good_report_passes(self):
        code, out, _ = self.check("report-good.md")
        self.assertEqual(code, 0, out)
        self.assertIn("REPORT: findings=6 quotes=5", out)
        self.assertIn("REPORT_RESULT: PASS", out)

    def test_invented_quote_fails(self):
        code, out, _ = self.check("report-bad-quote.md")
        self.assertEqual(code, 1)
        self.assertIn("does not occur in the source", out)

    def test_verdict_claim_fails(self):
        code, out, _ = self.check("report-bad-verdict.md")
        self.assertEqual(code, 1)
        self.assertIn("claims a verdict", out)

    def test_missing_section_fails(self):
        code, out, _ = self.check("report-bad-sections.md")
        self.assertEqual(code, 1)
        self.assertIn("missing section '## What this review cannot tell you'", out)

    def test_incomplete_finding_fails(self):
        code, out, _ = self.check("report-bad-finding.md")
        self.assertEqual(code, 1)
        self.assertIn("has no '- Kind:' line", out)
        self.assertIn("unknown severity 'minor'", out)

    def test_quote_normalisation(self):
        good = open(os.path.join(FIX, "report-good.md"), encoding="utf-8").read()
        t = Tmp()
        r = t.file("r.md", good.replace('"The system should prevent abuse."',
                                         "“The   system should\nprevent abuse.”"))
        # a quote that wraps over two lines is not one field line; keep it on one line
        r = t.file("r.md", good.replace('"The system should prevent abuse."',
                                         "“The   system should prevent abuse.”"))
        code, out, _ = run("check-report", r, "--source", self.src)
        self.assertEqual(code, 0, out)

    def test_short_quote_fails(self):
        good = open(os.path.join(FIX, "report-good.md"), encoding="utf-8").read()
        t = Tmp()
        r = t.file("r.md", good.replace('"The system should prevent abuse."', '"abuse"'))
        code, out, _ = run("check-report", r, "--source", self.src)
        self.assertEqual(code, 1)
        self.assertIn("shorter than", out)

    def test_negated_verdict_is_allowed(self):
        good = open(os.path.join(FIX, "report-good.md"), encoding="utf-8").read()
        t = Tmp()
        r = t.file("r.md", good.replace("This review checks the text.",
                                         "This review cannot say whether the requirements are complete."))
        code, out, _ = run("check-report", r, "--source", self.src)
        self.assertEqual(code, 0, out)

    def test_questions_need_a_question(self):
        good = open(os.path.join(FIX, "report-good.md"), encoding="utf-8").read()
        t = Tmp()
        body = good.split("## Questions for stakeholders")[1].split("## Scenarios")[0]
        r = t.file("r.md", good.replace(body, "\n\n- Talk to finance.\n\n"))
        code, out, _ = run("check-report", r, "--source", self.src)
        self.assertEqual(code, 1)
        self.assertIn("no list item that asks a question", out)


if __name__ == "__main__":
    unittest.main()
