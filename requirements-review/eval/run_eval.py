#!/usr/bin/env python3
"""Outcome eval for requirements-review (docs/eval-standard.md).

The deliverable is a review report that a PM can take to the stakeholders. The
model writes it; this eval grades what ships: the scanner finds planted defects
and stays quiet on clean text, the report checker accepts a sound report and
rejects each known-bad one, and the report format in references/ names the same
sections the checker requires. Stdlib only, offline, no repo writes.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "assets", "req_review.py")
FIX = os.path.join(ROOT, "assets", "fixtures")
sys.path.insert(0, os.path.join(ROOT, "assets"))
import req_review  # noqa: E402

CLEAN = """# Export invoices as CSV

## Requirements

1. An accountant can export the invoices of one month as a CSV file from the invoices page.
2. The export of 10,000 invoices finishes in 5 seconds or less on the staging server.
3. Only users with the finance role can start an export; other users get error 403.
4. Each export writes an audit log entry with the user, the month and the time.

## Out of scope

PDF export.
"""

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("CHECK: %s — %s (%s)" % (name, "PASS" if ok else "FAIL", detail))


def run(*args):
    p = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, timeout=30)
    return p.returncode, p.stdout


def main():
    tmp = tempfile.mkdtemp(prefix="rr-eval-")
    try:
        prd = shutil.copy(os.path.join(FIX, "prd-referrals.md"), tmp)
        clean = os.path.join(tmp, "clean.md")
        with open(clean, "w", encoding="utf-8") as fh:
            fh.write(CLEAN)

        code, out = run("scan", prd)
        planted = ['vague "fast"', 'vague "easy"', 'open-ended "etc."', 'loophole "if needed"',
                   'weak-obligation "should"']
        missing = [p for p in planted if p not in out]
        check("scan finds the planted smells", code == 0 and not missing, "missing=%s" % missing)
        check("scan finds the TBD", 'TBD: 15 "TBD"' in out, "line 15")
        check("scan reports the absent privacy and failure-case coverage",
              "NFR: privacy not-mentioned" in out and "SWEEP: failure-cases not-mentioned" in out, "")

        code, out = run("scan", clean)
        smells = re.findall(r"(?m)^(?:SMELL|TBD):.*$", out)
        check("negative: scan stays quiet on clean requirements", code == 0 and not smells,
              "%d false hits %s" % (len(smells), smells[:3]))
        check("scan credits the covered categories on clean text",
              all("NFR: %s mentioned" % c in out for c in ("performance", "security", "operations")), "")

        code, out = run("check-report", os.path.join(FIX, "report-good.md"), "--source", prd)
        check("a sound report passes", code == 0 and "REPORT_RESULT: PASS" in out, out.strip().splitlines()[-1])

        for name, why in (("report-bad-quote.md", "does not occur in the source"),
                          ("report-bad-verdict.md", "claims a verdict"),
                          ("report-bad-sections.md", "missing section"),
                          ("report-bad-finding.md", "has no '- Kind:' line")):
            code, out = run("check-report", os.path.join(FIX, name), "--source", prd)
            check("negative: %s is rejected" % name, code == 1 and why in out, why)

        code, out = run("check-report", os.path.join(FIX, "report-good.md"), "--source", clean)
        check("negative: a report checked against the wrong source fails",
              code == 1 and "does not occur in the source" in out, "")

        fmt = open(os.path.join(ROOT, "references", "report-format.md"), encoding="utf-8").read()
        heads = re.findall(r"(?m)^## (.+)$", fmt.split("<!-- template:start -->")[1].split("<!-- template:end -->")[0])
        check("report-format template carries every section the checker requires",
              [h.strip() for h in heads] == req_review.REQUIRED_SECTIONS, "%s" % heads)
        kinds = set(re.findall(r"`([a-z-]+)`", fmt.split("## Kinds")[1].split("\n## ")[0]))
        check("report-format lists exactly the checker's kinds", kinds == req_review.KINDS,
              "diff=%s" % sorted(kinds ^ req_review.KINDS))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    n, k = len(results), sum(results)
    print("EVAL_RESULT: %s (%d/%d checks)" % ("PASS" if k == n else "FAIL", k, n))
    return 0 if k == n else 1


if __name__ == "__main__":
    sys.exit(main())
