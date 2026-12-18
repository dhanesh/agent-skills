"""SUPERSEDED (iteration 34): history only. rail_accept_dryrun.py and id_harness_dryrun.py hold
the current verify-loop rules (last summary line, harness count). Kept so earlier iteration lines
stay traceable; do not review against it.

Design prototype (not shipped, not run by the gate) of workflow.py's verify-loop summary
table (spec R3), run on real runner output captured in runner_outputs/.
Each row says whether its count already excludes skipped tests."""
import os, re, sys

# (runner, count pattern, count includes skipped?, skipped pattern, failure pattern)
ROWS = [
    ("unittest", r"^Ran (\d+) tests? in", True, r"skipped=(\d+)", r"^FAILED \("),
    ("pytest", r"^=*\s*(?:\d+ \w+, )*(\d+) passed[^\n]* in [\d.]+s\b", False, None, r"^=*\s*(?:\d+ \w+, )*[1-9]\d* (?:failed|errors?)\b"),
    ("node:test", r"^(?:#|ℹ) pass (\d+)$", False, None, r"^(?:#|ℹ) fail ([1-9]\d*)$"),
]

def judge(text, code):
    if code not in (0,):
        if re.search(r"NO TESTS RAN|^Ran 0 tests", text, re.M):
            return "STOP: human verify-loop zero-tests (test folders with no __init__.py?)"
        return "STOP: human verify-loop red (exit %s)" % code
    # every row's failure pattern, not only the first matching row's: a rail can run two
    # runners (unittest, then `-node --test`), and the second one's failures count too
    for name, cnt, incl, skp, fail in ROWS:
        if re.search(fail, text, re.M):
            return "STOP: human verify-loop red (%s reports a failure with exit 0)" % name
    seen = []
    for name, cnt, incl, skp, fail in ROWS:
        m = re.search(cnt, text, re.M)
        if not m:
            continue
        n = int(m.group(1))
        if incl and skp:
            k = re.search(skp, text)
            n -= int(k.group(1)) if k else 0
        if n < 1:  # every runner that ran must count at least one test
            return "STOP: human verify-loop zero-tests (%s)" % name
        seen.append("%s %d" % (name, n))
    return "PASS " + ", ".join(seen) if seen else "STOP: human verify-loop unknown-runner"

def load(f):
    lines = open(f, encoding="utf-8").read().splitlines()
    return "\n".join(lines[:-1]), int(lines[-1].split("=")[1])

O = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runner_outputs")
WANT = {"unittest_ok.txt": "PASS unittest 1", "unittest_skip.txt": "STOP: human verify-loop zero-tests",
        "unittest_fail.txt": "STOP: human verify-loop red", "unittest_zero.txt": "STOP: human verify-loop zero-tests",
        "node_test.txt": "PASS node:test 1", "node24_test.txt": "PASS node:test 1"}
# a rail that hides its exit code (`-python3 -m unittest` in make): real fail output, exit 0
SYN = {"unittest_then_node_zero": (load(os.path.join(O, "unittest_ok.txt"))[0] + "\n# pass 0\n# fail 0", 0, "STOP: human verify-loop zero-tests"),
       "unittest_then_node_fail": (load(os.path.join(O, "unittest_ok.txt"))[0] + "\n# pass 0\n# fail 1", 0, "STOP: human verify-loop red"),
       "pytest_error_exit0": ("1 passed, 1 error in 0.01s", 0, "STOP: human verify-loop red"),
       "node_fail_exit0": ("# pass 1\n# fail 1\n# skipped 0", 0, "STOP: human verify-loop red"),"pytest_q": ("1 passed, 1 skipped in 0.01s", 0, "PASS pytest 1"),
       "pytest_banner": ("===== 2 passed in 0.03s =====", 0, "PASS pytest 2"),
       "pytest_fail_exit0": ("1 failed, 2 passed in 0.05s", 0, "STOP: human verify-loop red"),"unittest_fail_exit0": (load(os.path.join(O, "unittest_fail.txt"))[0], 0, "STOP: human verify-loop red"),
       "vitest_like": ("Tests  3 passed (3)", 0, "STOP: human verify-loop unknown-runner")}
bad = 0
for f, want in sorted(WANT.items()):
    got = judge(*load(os.path.join(O, f))); ok = got.startswith(want); bad += not ok
    print("%s %-22s %s" % ("ok  " if ok else "FAIL", f, got))
for n, (t, c, want) in SYN.items():
    got = judge(t, c); ok = got.startswith(want); bad += not ok
    print("%s %-22s %s" % ("ok  " if ok else "FAIL", n, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
