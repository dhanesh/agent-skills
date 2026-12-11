exec(open("probe.py").read().split("# P1")[0])
for name, base, edits, rail, ct, want in O.CASES:
    if want!="ok": continue
    d,g=O.repo(base); h=O.commit(d,edits)
    w = tuple(k for k in base if not O.TEST.search(k)) if True else ()
    print("%-50s protected=%s"%(name, P.check(d,g,h,ct,where=w)))
# red at overlay: old setUpModule fails against new product
base={"tally.py":SRC,"test_m.py":"import unittest, tally\ndef setUpModule():\n    assert tally.f()==1\nclass M(unittest.TestCase):\n    def test_a(self): pass\n"}
print("red overlay", fin(base,{"tally.py":BROKEN},U,where=("tally.py",)))
