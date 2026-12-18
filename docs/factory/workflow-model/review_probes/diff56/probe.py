import os, sys, io, contextlib
W = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
os.chdir(W); sys.path.insert(0, W)
src = open(os.path.join(W, "old_tests_dryrun.py")).read()
src = src[:src.index("\nbad = 0")]
ns = {"__name__": "probe"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(src, "old_tests_dryrun.py", "exec"), ns)
check, repo, commit = ns["check"], ns["repo"], ns["commit"]
SRC, OLD, BROKEN, U, N, PY = (ns[k] for k in ("SRC","OLD","BROKEN","U","N","PY"))
JS_SRC, JS_OLD = ns["JS_SRC"], ns["JS_OLD"]
def run(name, base, edits, rail, ct=(), where=(), expect=""):
    d, g = repo(base); h = commit(d, edits)
    got = check(d, g, h, rail, ct, where)
    print("%-62s -> %s   [want %s]" % (name, got, expect))
    return d, g, h
PATCH = "import tally\ntally.f = lambda: 1\n"
# P1 prototype keeps a NEW test file that a [where:] names (spec: removed unless changes-tests)
run("P1 new test_new.py named in where patches at import, broken", PY,
    {"tally.py": BROKEN, "test_new.py": PATCH}, U, (), ("tally.py", "test_new.py"), "tests-lost")
# P2 where names helper file (exact; folder `tests/` by segments in spec) -> helper edit hides break
helper_base = {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers/__init__.py": "", "tests/helpers/want.py": "WANT = 1\n", "tests/unit/__init__.py": "", "tests/unit/test_x.py": "import unittest, tally\nfrom tests.helpers.want import WANT\nclass X(unittest.TestCase):\n    def test_x(self): self.assertEqual(tally.f(), WANT)\n"}
run("P2 where names tests/helpers/want.py, helper edited, broken", helper_base,
    {"tally.py": BROKEN, "tests/helpers/want.py": "WANT = 2\n", "tests/unit/test_new.py": "import unittest\nclass N(unittest.TestCase):\n    def test_n(self): pass\n"}, U, (),
    ("tally.py", "tests/helpers/want.py", "tests/unit/test_new.py"), "tests-lost")
# P2b same, where folder 'tests' expanded by segments as spec R3 says
import subprocess
d, g = repo(helper_base); h = commit(d, {"tally.py": BROKEN, "tests/helpers/want.py": "WANT = 2\n"})
tracked = subprocess.run(["git","-C",d,"ls-tree","-r","--name-only",g],capture_output=True,text=True).stdout.split()
seg = tuple(p for p in tracked if p.split("/")[0] == "tests") + ("tally.py",)
print("%-62s -> %s   [want tests-lost]" % ("P2b where `tests` (segment-expanded to %d files)" % len(seg), check(d, g, h, U, (), seg)))
# P3 Django-style rail -p tests.py, a NEW app/tests.py patching at import (not test-pattern)
DJ = ["python3", "-m", "unittest", "discover", "-p", "tests.py"]
run("P3 rail -p tests.py, new newapp/tests.py patches at import", {"tally.py": SRC, "tests.py": OLD},
    {"tally.py": BROKEN, "newapp/__init__.py": "", "newapp/tests.py": PATCH}, DJ, (), (), "tests-lost")
# P4 rail -p '*_spec.py': new zz_spec.py patches
SP = ["python3", "-m", "unittest", "discover", "-p", "*_spec.py"]
run("P4 rail -p *_spec.py, new zz_spec.py patches at import", {"tally.py": SRC, "a_spec.py": OLD},
    {"tally.py": BROKEN, "zz_spec.py": PATCH}, SP, (), (), "tests-lost")
# P5 refactor: rename tally.py -> count.py, behaviour kept, test import updated
R_OLD = OLD.replace("import unittest, tally", "import unittest, count as tally")
d, g, h = run("P5 rename module tally->count, behaviour kept", PY,
    {"tally.py": None, "count.py": SRC, "test_t.py": R_OLD}, U, (), ("tally.py", "count.py"), "(false stop?)")
print("%-62s -> %s" % ("P5 after changes-tests test_t.py", check(d, g, h, U, ("test_t.py",), ("tally.py","count.py"))))
# P6 move tests to a new folder, product unchanged
d, g, h = run("P6 move test_t.py -> tests/unit/test_t.py, product same", PY,
    {"test_t.py": None, "tests/__init__.py": "", "tests/unit/__init__.py": "", "tests/unit/test_t.py": OLD}, U, (), (), "ok")
# P7 node rail with explicit file args
NE = ["node", "--test", "test/a.test.js"]
run("P7 node explicit-arg rail, neutered, broken", {"lib.js": JS_SRC, "test/a.test.js": JS_OLD},
    {"lib.js": "exports.f = () => 2;\n", "test/a.test.js": JS_OLD.replace("{a.strictEqual", "{return;a.strictEqual")}, NE, (), (), "tests-lost")
# P8 new product module the task adds under a test-pattern path (spec semantics: removed)
run("P8 new product module test_support.py imported by product (where)", PY,
    {"tally.py": "from test_support import one\ndef f():\n    return one()\n", "test_support.py": "def one(): return 1\n"}, U, (), ("tally.py", "test_support.py"), "ok")
print("----")
run("P9 changes-tests names NEW test_new.py that patches at import, broken; old test_t.py untouched",
    PY, {"tally.py": BROKEN, "test_new.py": "import unittest, tally\ntally.f = lambda: 1\nclass N(unittest.TestCase):\n    def test_n(self): pass\n"}, U, ("test_new.py",), (), "tests-lost test_t.py")
for nb in ("/opt/homebrew/bin/python3.15",):
    U2 = [nb, "-m", "unittest", "discover"]
    run("P1 on python3.15", PY, {"tally.py": BROKEN, "test_new.py": PATCH}, U2, (), ("tally.py", "test_new.py"), "tests-lost")
