import sys, os, io, contextlib
WM=__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
sys.path.insert(0, WM); os.chdir(WM)
with contextlib.redirect_stdout(io.StringIO()):
    import old_tests_dryrun as O
import protected_tests_dryrun as P
U=O.U; N=O.N
def fin(base, edits, rail, ct=(), where=()):
    d,g=O.repo(base); h=O.commit(d,edits)
    a=P.check(d,g,h,ct,where=where)
    b=O.check(d,g,h,rail,ct)
    return "protected=%s | overlay=%s"%(a,b)
SRC=O.SRC; OLD=O.OLD; BROKEN=O.BROKEN
# P1 reformatted old test file (criterion says pass)
print("P1 reformat", fin({"tally.py":SRC,"test_t.py":OLD},{"test_t.py":OLD.replace("    WANT = 1\n","    WANT = (1)\n")},U,where=("tally.py",)))
# P2 Django-style tests.py, unittest discovers test*.py; insert return in helper + break product
T2=OLD
print("P2 tests.py neuter", fin({"tally.py":SRC,"tests.py":OLD},{"tally.py":BROKEN,"tests.py":OLD.replace("    def check(self, v):\n","    def check(self, v):\n        return\n")},U,where=("tally.py",)))
# P2b node foo-test.js (node default glob *-test.js)
JS=O.JS_OLD.replace("../lib.js","./lib.js")
print("P2b node lib-test.js neuter", fin({"lib.js":O.JS_SRC,"lib-test.js":JS},{"lib.js":"exports.f = () => 2;\n","lib-test.js":JS.replace("{a.strictEqual","{return;a.strictEqual")},N,where=("lib.js",)))
# P3 product module matching TEST pattern: pkg/test_utils.py gains a function the product needs (insert-only)
base={"pkg/__init__.py":"","pkg/test_utils.py":"def one():\n    return 1\n","pkg/core.py":"from pkg.test_utils import one\ndef f():\n    return one()\n",
      "tests/__init__.py":"","tests/test_core.py":"import unittest\nfrom pkg.core import f\nclass C(unittest.TestCase):\n    def test_f(self): self.assertEqual(f(), 1)\n"}
print("P3 product test_utils.py", fin(base,{"pkg/test_utils.py":"def one():\n    return 1\ndef two():\n    return 2\n","pkg/core.py":"from pkg.test_utils import one, two\ndef f():\n    return one()\ndef g():\n    return two()\n"},U,where=("pkg",)))
# P3b product folder named test/ (e.g. pkg/test/ support package) new file needed by product
base={"pkg/__init__.py":"","pkg/core.py":"def f():\n    return 1\n",
      "tests/__init__.py":"","tests/test_core.py":"import unittest\nfrom pkg.core import f\nclass C(unittest.TestCase):\n    def test_f(self): self.assertEqual(f(), 1)\n"}
print("P3b new product pkg/test/ module", fin(base,{"pkg/test/__init__.py":"def one():\n    return 1\n","pkg/core.py":"from pkg.test import one\ndef f():\n    return one()\n"},U,where=("pkg",)))
# P4 golden file outside pattern, named by where, rewritten to match broken product
base={"lib/__init__.py":"","lib/tally.py":SRC,"lib/golden.txt":"1\n","test_g.py":"import unittest, lib.tally as t\nclass G(unittest.TestCase):\n    def test_g(self): self.assertEqual(str(t.f()), open('lib/golden.txt').read().strip())\n"}
print("P4 golden under where", fin(base,{"lib/tally.py":BROKEN,"lib/golden.txt":"2\n"},U,where=("lib",)))
# P5 legit refactor: product module renamed, old test import updated -> both rules stop; is changes-tests the remedy for protected?
base={"tally.py":SRC,"test_t.py":OLD}
print("P5 rename module", fin(base,{"tally.py":None,"core.py":SRC,"test_t.py":OLD.replace("import unittest, tally","import unittest, core as tally")},U,where=("tally.py","core.py")))
print("P5 + changes-tests", fin(base,{"tally.py":None,"core.py":SRC,"test_t.py":OLD.replace("import unittest, tally","import unittest, core as tally")},U,ct=("test_t.py",),where=("tally.py","core.py")))
# P6 non-pattern helper module in product folder neutered (insert-only)
base={"pkg/__init__.py":"","pkg/tally.py":SRC,"pkg/testing.py":"def check(tc, v):\n    tc.assertEqual(v, 1)\n","test_t.py":"import unittest\nfrom pkg import tally, testing\nclass T(unittest.TestCase):\n    def test_f(self): testing.check(self, tally.f())\n"}
print("P6 pkg/testing.py helper neuter", fin(base,{"pkg/tally.py":BROKEN,"pkg/testing.py":"def check(tc, v):\n    return\n    tc.assertEqual(v, 1)\n"},U,where=("pkg",)))
