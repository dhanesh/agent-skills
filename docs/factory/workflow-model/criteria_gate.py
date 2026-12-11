"""Design check (not shipped): STOP reasons and acceptance criteria must match both ways.
Forward: every STOP reason that R2, R3 or R27 names appears, as a whole token, in at least
one acceptance criterion, so a rule nobody can fail cannot be added unseen. Backward: every
STOP reason a criterion names is one some requirement names, so a stale criterion (a
removed rule) fails rather than counting as cover. A reason is the last kebab or snake
token of a backticked `STOP: ...` span, or a backticked bare token that a requirement uses
as a reason. Usage: criteria_gate.py <spec.md>."""
import re, sys

if len(sys.argv) != 2:
    sys.exit("usage: criteria_gate.py <spec.md>")
s = open(sys.argv[1]).read()
def section(t):
    m = re.search(r"^## %s\n(.*?)(?=^## )" % re.escape(t), s, re.M | re.S)
    return m.group(1) if m else ""
reqs, crit = section("Requirements"), section("Acceptance criteria")
STEPS = {"work-branch", "spec", "lint", "verify-loop", "safety-net", "security-baseline", "plan",
         "verify-skill", "gate-plan", "grant", "push", "conductor", "finish", "retarget", "merge", "human"}
TOK = r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*"

def reasons(text):
    out = set()
    for span in re.findall(r"`STOP: ([^`]*)`", text):
        toks = [t for t in re.findall(TOK, span) if t not in STEPS and t not in ("unit", "reason", "step", "invocation", "path", "id", "file")]
        if toks:
            out.add(toks[0])
    return out

req_body = "\n".join(l for l in reqs.split("\n") if re.match(r"- R\d+\b", l))
fwd = reasons(req_body)
all_req = reasons(reqs)
def named(tok, text):
    return re.search(r"(?<![a-z0-9_-])%s(?![a-z0-9_-])" % re.escape(tok), text) is not None
missing = sorted(r for r in fwd if not named(r, crit))
bare = set(re.findall(r"`(%s-%s)`" % (r"[a-z][a-z0-9]*", r"[a-z0-9]+(?:-[a-z0-9]+)*"), crit))
stale = sorted(r for r in (reasons(crit) | bare) if r not in all_req and not named(r, reqs))
for r in missing: print("MISSING:", r)
for r in stale: print("STALE:", r)
print("CRITERIA_GATE:", "PASS" if not (missing or stale) else "FAIL",
      "(%d reasons, %d missing, %d stale)" % (len(fwd), len(missing), len(stale)))
sys.exit(1 if missing or stale else 0)
