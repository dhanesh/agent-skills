import subprocess, os
WM=__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
src=open(os.path.join(WM,"old_tests_dryrun.py")).read()
M=[("no-remove-new", "            os.remove(os.path.join(t, p))", "            pass"),
   ("no-checkout-grant", "    if keep:\n", "    if False:\n"),
   ("no-ct-id-exempt", "    a = {k: v for k, v in a.items() if k[0] not in changes_tests}", "    pass"),
   ("ct-from-grant", "    keep = sorted(p for p in at_grant if p not in changes_tests)", "    keep = sorted(at_grant)"),
   ("ct-not-kept-new", "        if p not in changes_tests:\n", "        if True:\n"),
   ("red-stops", "    if p and not p.startswith(\"red\"):", "    if p:"),
   ("red-ok", "    b = b or {}", "    b = b or {k: 9 for k in a}"),
   ("names-only", "if b.get(k, 0) < a[k]", "if k not in b"),
   ("grant-listing-from-overlay", "    a, _, p = H.listing(g, rail)", "    a, _, p = H.listing(t, rail)"),
]
for name, old, new in M:
    assert src.count(old)==1, name
    p=os.path.join(WM,"_mut_old_tests.py")
    open(p,"w").write(src.replace(old,new))
    try:
        r=subprocess.run(["python3","_mut_old_tests.py"],cwd=WM,capture_output=True,text=True,timeout=600)
        res=[l for l in r.stdout.splitlines() if l.startswith("DRY_RESULT")]
        print(name, res[-1] if res else r.stderr[-300:])
    finally:
        os.remove(p)
