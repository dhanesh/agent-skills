import sys, subprocess, os
WM = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
src = open(WM + "/old_tests_dryrun.py").read()
M = {
 "M1 credited only": ("    return credited | {p for p in tracked if TEST.search(p) and os.path.dirname(p) in dirs}", "    return credited"),
 "M2 credited + all TEST (I54 set)": ("and os.path.dirname(p) in dirs}\n", "}\n"),
 "M3 TEST-in-dirs only, no credited": ("    return credited | {p", "    return {p"),
 "M4 red overlay stops": ('    if p and not p.startswith("red"):', "    if p:"),
 "M5 remove new TEST files anywhere": ("if p and TEST.search(p) and os.path.dirname(p) in {os.path.dirname(q) for q in at_grant}}", "if p and TEST.search(p)}"),
 "M6 changes-tests not kept from head": ("    keep = sorted(p for p in at_grant if p not in changes_tests)", "    keep = sorted(at_grant)"),
 "M7 changes-tests ids not exempt": ("    a = {k: v for k, v in a.items() if k[0] not in changes_tests}", "    pass"),
}
for name, (a, b) in M.items():
    assert src.count(a) == 1, name
    p = WM + "/old_tests_mut_tmp.py"
    open(p, "w").write(src.replace(a, b))
    out = subprocess.run([sys.executable, p], cwd=WM, capture_output=True, text=True).stdout
    os.remove(p)
    fails = [l[5:55].strip() for l in out.splitlines() if l.startswith("FAIL")]
    print(name, "->", out.strip().splitlines()[-1], fails)
