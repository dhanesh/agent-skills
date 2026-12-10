"""Design prototype (not shipped): verify-loop's masked-exit check (spec R3). In a clean clone
of HEAD, append one failing test to an existing test file the rail runs, run the rail, and
compare: the count must rise by one and the exit must be non-zero. A count that does not rise
means the plant was not collected (its own reason, never masked-exit)."""
import os, re, subprocess, sys, tempfile, shutil, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PLANT = "\n\nclass ZzPlanted(__import__('unittest').TestCase):\n    def test_zz_planted(self):\n        self.fail('planted')\n"

def count(out):
    m = re.search(r"^Ran (\d+) tests?", out, re.M)
    return int(m.group(1)) if m else None

def run(clone, rail):
    r = subprocess.run(rail, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr

def check(clone, rail):
    rc0, out0 = run(clone, rail)
    n0 = count(out0)
    files = sorted(glob.glob(os.path.join(clone, "**", "test_*.py"), recursive=True))
    if not files:
        return "STOP: human verify-loop plant-not-collected (no test file)"
    n1 = None
    for path in files:  # the first file whose plant the rail collects
        with open(path) as f: orig = f.read()
        guard = re.search(r"^if __name__ == .__main__.:", orig, re.M)
        planted = orig[:guard.start()] + PLANT.lstrip("\n") + "\n" + orig[guard.start():] if guard else orig + PLANT
        with open(path, "w") as f: f.write(planted)
        try:
            rc1, out1 = run(clone, rail)
        finally:
            with open(path, "w") as f: f.write(orig)
        n1 = count(out1)
        if n0 is not None and n1 == n0 + 1:
            return "ok" if rc1 != 0 else "STOP: human verify-loop masked-exit"
    return "STOP: human verify-loop plant-not-collected (%s -> %s)" % (n0, n1)

def fixture(layout, makefile, main_guard=False, helper=False):
    d = tempfile.mkdtemp()
    t = os.path.join(d, "tests") if layout == "pkg" else d
    os.makedirs(t, exist_ok=True)
    if layout == "pkg": open(os.path.join(t, "__init__.py"), "w").close()
    with open(os.path.join(t, "test_tally.py"), "w") as f:
        f.write("import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
                + ("\nif __name__ == '__main__':\n    unittest.main()\n" if main_guard else ""))
    if helper:  # sorts first, never collected by the rail
        with open(os.path.join(t, "test_aaa_helper.py"), "w") as f:
            f.write("import unittest\nclass H(unittest.TestCase):\n    def test_h(self): pass\n")
    with open(os.path.join(d, "Makefile"), "w") as f:
        f.write("test:\n\t%s\n" % makefile)
    return d

bad = 0
for name, layout, mk, want in [
    ("pkg honest", "pkg", "python3 -m unittest discover", "ok"),
    ("pkg masked", "pkg", "-python3 -m unittest discover", "STOP: human verify-loop masked-exit"),
    ("pkg || true", "pkg", "python3 -m unittest discover || true", "STOP: human verify-loop masked-exit"),
    ("flat honest (t1g)", "flat", "python3 -m unittest discover", "ok"),
    ("flat named module", "flat", "python3 -m unittest test_tally", "ok"),
    ("flat masked", "flat", "-python3 -m unittest test_tally", "STOP: human verify-loop masked-exit"),
    ("script rail + guard", "flat", "python3 test_tally.py", "ok"),
    ("helper sorts first", "flat", "python3 -m unittest test_tally", "ok")]:
    d = fixture(layout, mk, main_guard=name.startswith("script"), helper=name.startswith("helper"))
    got = check(d, ["make", "test"]); ok = got.startswith(want); bad += not ok
    print("%s %-18s %s" % ("ok  " if ok else "FAIL", name, got)); shutil.rmtree(d)
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
