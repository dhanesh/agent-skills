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
# Contradiction checks (reviews 23 and 25). Clauses are the `;`-separated parts of criteria.
clauses = [c for line in crit.split("\n") for c in line.split(";")]
# 1. The no-progress rule is three identical lines; a clause that pairs "twice" with it
#    is stale (a positive one is wrong, an exemption one can never fail).
repeat = [c.strip()[:90] for c in clauses
          if "twice" in c and "no-progress" in c and "three times" not in c]
# 2. One command span with opposite verdicts across clauses.
POS = re.compile(r"\b(is accepted|passes|exits 0|gives COVERED|COVERED)\b")
NEG = re.compile(r"\b(is refused|exits 2|prints `REFUSED|REFUSED:)")
verdicts = {}
for c in clauses:
    spans = re.findall(r"`([^`]{6,})`", c)
    if not spans:
        continue
    v = "+" if POS.search(c) and not NEG.search(c) else "-" if NEG.search(c) and not POS.search(c) else None
    if v:
        verdicts.setdefault(spans[0], set()).add(v)
opposite = sorted(k for k, v in verdicts.items() if len(v) == 2)
# 3. Every `workflow.py <cmd> ... --by` command is in the shared human-record rule's list.
m = re.search(r"The commands ((?:`[a-z-]+`,? (?:and )?)+)share one human-record rule", s)
listed = set(re.findall(r"`([a-z-]+)`", m.group(1))) if m else set()
by_cmds = set(re.findall(r"`workflow\.py ([a-z][a-z-]*)[^`]*--by", s))
unlisted = sorted(by_cmds - listed)
for r in missing: print("MISSING:", r)
for r in stale: print("STALE:", r)
for c in repeat: print("REPEAT-COUNT:", c)
for k in opposite: print("OPPOSITE-VERDICTS:", k)
for k in unlisted: print("UNLISTED-HUMAN-RECORD:", k)
fail = missing or stale or repeat or opposite or unlisted or not m
if not m: print("NO-HUMAN-RECORD-RULE: the shared rule sentence was not found")
print("CRITERIA_GATE:", "PASS" if not fail else "FAIL",
      "(%d reasons, %d missing, %d stale, %d repeat, %d opposite, %d unlisted)"
      % (len(fwd), len(missing), len(stale), len(repeat), len(opposite), len(unlisted)))
sys.exit(1 if fail else 0)
