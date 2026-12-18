import subprocess, os
W = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
src = open(os.path.join(W, "old_tests_dryrun.py")).read()
M = {
 "M1 no where-exemption in old set": ("TEST.search(p) and p not in where}", "TEST.search(p)}"),
 "M2 new files folder-scoped (iter55)": ("if p and TEST.search(p)}\n", "if p and TEST.search(p) and os.path.dirname(p) in {os.path.dirname(q) for q in at_grant}}\n"),
 "M3 old set folder-scoped (iter55)": ("TEST.search(p) and p not in where}", "TEST.search(p) and os.path.dirname(p) in {os.path.dirname(c) for c in credited}}"),
 "M4 drop - set(where) on new files": ("at_head - at_grant - set(where)", "at_head - at_grant"),
 "M5 never keep named new files": ("        if p not in changes_tests:\n            os.remove", "        if True:\n            os.remove"),
}
mp = os.path.join(W, "old_tests_mut_tmp.py")
try:
    for name, (a, b) in M.items():
        assert src.count(a) == 1, name
        open(mp, "w").write(src.replace(a, b))
        out = subprocess.run(["python3", mp], cwd=W, capture_output=True, text=True).stdout
        fails = [l for l in out.splitlines() if l.startswith("FAIL")]
        print(name, "|", out.strip().splitlines()[-1], "|", [l[5:55].strip() for l in fails])
finally:
    if os.path.exists(mp): os.remove(mp)
