"""Design prototype (not shipped): verify-loop's masked-exit check (spec R3). In a clean clone
of HEAD, plant one failing test and run the rail; a rail that still exits 0 hides failures
from every later check (the conductor's verify treats rc == 0 as pass), so the step stops."""
import os, subprocess, sys, tempfile, shutil

def rail_reports_failure(clone, rail, plant_dir="tests"):
    os.makedirs(os.path.join(clone, plant_dir), exist_ok=True)
    p = os.path.join(clone, plant_dir, "test_zz_planted_failure.py")
    with open(p, "w") as f:
        f.write("import unittest\nclass P(unittest.TestCase):\n    def test_planted(self):\n        self.fail('planted')\n")
    try:
        r = subprocess.run(rail, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    finally:
        os.remove(p)
    return r.returncode != 0

def fixture(makefile):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "tests"))
    open(os.path.join(d, "tests", "__init__.py"), "w").close()
    with open(os.path.join(d, "tests", "test_ok.py"), "w") as f:
        f.write("import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n")
    with open(os.path.join(d, "Makefile"), "w") as f:
        f.write("test:\n\t%s\n" % makefile)
    return d

bad = 0
for name, mk, want in [("honest rail", "python3 -m unittest discover", True),
                       ("masked rail", "-python3 -m unittest discover", False),
                       ("|| true rail", "python3 -m unittest discover || true", False)]:
    d = fixture(mk)
    got = rail_reports_failure(d, ["make", "test"])
    line = "ok (rail reports failures)" if got else "STOP: human verify-loop masked-exit"
    ok = got == want; bad += not ok
    print("%s %-14s %s" % ("ok  " if ok else "FAIL", name, line))
    shutil.rmtree(d)
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
