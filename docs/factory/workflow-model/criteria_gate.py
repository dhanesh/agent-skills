"""Design check (not shipped): every STOP reason that R2, R3 or R27 names must appear in at
least one acceptance criterion, so a rule nobody can fail cannot be added unseen.
Usage: criteria_gate.py <spec.md>. Prints MISSING: lines and CRITERIA_GATE: PASS|FAIL."""
import re, sys

s = open(sys.argv[1]).read()
def section(title):
    m = re.search(r"^## %s\n(.*?)(?=^## )" % re.escape(title), s, re.M | re.S)
    return m.group(1) if m else ""
reqs, crit = section("Requirements"), section("Acceptance criteria")
body = "\n".join(l for l in reqs.split("\n") if re.match(r"- \*?\*?(R2|R3|R27)\b", l))
STEPS = {"work-branch", "spec", "lint", "verify-loop", "safety-net", "security-baseline", "plan",
         "verify-skill", "gate-plan", "grant", "push", "conductor", "finish", "retarget", "merge"}
reasons = set()
for m in re.finditer(r"STOP: human ([a-z][a-z0-9-]*)(?: ([a-z][a-z0-9-]*))?", body):
    a, b = m.group(1), m.group(2)
    reasons.add(b if a in STEPS and b and b not in ("unit",) else a)
reasons.discard("<step>")
missing = sorted(r for r in reasons if r not in crit)
for r in missing:
    print("MISSING:", r)
print("CRITERIA_GATE:", "PASS" if not missing else "FAIL", "(%d reasons, %d missing)" % (len(reasons), len(missing)))
sys.exit(1 if missing else 0)
