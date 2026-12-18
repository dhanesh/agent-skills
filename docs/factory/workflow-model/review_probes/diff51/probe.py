import sys
P=__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))) + "/id_harness_dryrun.py"
src=open(P).read(); src=src[:src.index("cases = [")]
g={"__file__":P,"__name__":"m"}; exec(compile(src,P,"exec"),g)
finish=g["finish"]; tree=g["tree"]
PY=sys.argv[1] if len(sys.argv)>1 else "python3"
U=[PY,"-m","unittest","discover"]
NOWRAP="def deco(f):\n    def wrapper(self):\n        return f(self)\n    return wrapper\n"
NOWRAP2="def deco(f):\n    def wrapper(self):\n        print('timing', file=__import__('sys').stderr)\n        return f(self)\n    return wrapper\n"
DT="import unittest\nfrom helpers import deco\nimport tally\nclass T(unittest.TestCase):\n    @deco\n    def test_a(self):\n        self.assertEqual(tally.f(), 1)\n"
TALLY="def f(): return 1\n"
HELPER_T=("import unittest\nimport tally\nclass T(unittest.TestCase):\n    def check(self, v):\n        self.assertEqual(tally.f(), v)\n"
          "    def test_a(self):\n        self.check(1)\n")
SETUP_T=("import unittest\nimport tally\nclass T(unittest.TestCase):\n    def setUp(self):\n        self.want = 1\n"
          "    def test_a(self):\n        self.assertEqual(tally.f(), self.want)\n")
ATTR_T=("import unittest\nimport tally\nclass T(unittest.TestCase):\n    WANT = 1\n"
          "    def test_a(self):\n        self.assertEqual(tally.f(), self.WANT)\n")
LOOP_T=("import unittest\nimport tally\nclass T(unittest.TestCase):\n    pass\nfor n in (1,):\n"
        "    def t(self, n=n):\n        self.assertEqual(tally.f(), n)\n    setattr(T, 'test_%d' % n, t)\n")
LAMBDA_T="import unittest, tally\nclass T(unittest.TestCase):\n    test_a = lambda self: self.assertEqual(tally.f(), 1)\n"
EXEC_T="import unittest, tally\nclass T(unittest.TestCase): pass\nexec(\"def test_a(self):\\n    assert tally.f() == 1\\n\")\nT.test_a = test_a\n"
LAST="import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n"
cases=[
 ("nowrap: healthy edit of shared wrapper (FALSE STOP?)", {"helpers.py":NOWRAP,"tally.py":TALLY,"test_t.py":DT}, {"helpers.py":NOWRAP2,"tally.py":TALLY,"test_t.py":DT}),
 ("nowrap: return at top of old body (FALSE PASS?)", {"helpers.py":NOWRAP,"tally.py":TALLY,"test_t.py":DT}, {"helpers.py":NOWRAP,"tally.py":"def f(): return 2\n","test_t.py":DT.replace("        self.assertEqual","        return\n        self.assertEqual")}),
 ("nowrap: same-name def appended (FALSE PASS?)", {"helpers.py":NOWRAP,"tally.py":TALLY,"test_t.py":DT}, {"helpers.py":NOWRAP,"tally.py":"def f(): return 2\n","test_t.py":DT+"    @deco\n    def test_a(self):\n        pass\n"}),
 ("helper: return at top of old helper (FALSE PASS?)", {"tally.py":TALLY,"test_t.py":HELPER_T}, {"tally.py":"def f(): return 2\n","test_t.py":HELPER_T.replace("    def check(self, v):\n","    def check(self, v):\n        return\n")}),
 ("helper: same-name helper appended (FALSE PASS?)", {"tally.py":TALLY,"test_t.py":HELPER_T}, {"tally.py":"def f(): return 2\n","test_t.py":HELPER_T+"    def check(self, v):\n        pass\n"}),
 ("setUp: line inserted (FALSE PASS?)", {"tally.py":TALLY,"test_t.py":SETUP_T}, {"tally.py":"def f(): return 2\n","test_t.py":SETUP_T.replace("        self.want = 1\n","        self.want = 1\n        self.want = 2\n")}),
 ("class attr shadowed by appended line (FALSE PASS?)", {"tally.py":TALLY,"test_t.py":ATTR_T}, {"tally.py":"def f(): return 2\n","test_t.py":ATTR_T+"    WANT = 2\n"}),
 ("loop param: value changed (insert-only)", {"tally.py":TALLY,"test_t.py":LOOP_T}, {"tally.py":"def f(): return 2\n","test_t.py":LOOP_T.replace("for n in (1,):\n","N = (1,)\nfor n in (1,):\n")}),
 ("lambda test, healthy import at top", {"tally.py":TALLY,"test_t.py":LAMBDA_T}, {"tally.py":TALLY,"test_t.py":"import os\n"+LAMBDA_T}),
 ("exec test, healthy", {"tally.py":TALLY,"test_t.py":EXEC_T}, {"tally.py":TALLY,"test_t.py":"import os\n"+EXEC_T}),
 ("trailing body-indent comment appended after last method", {"test_t.py":LAST}, {"test_t.py":LAST+"        # TODO more\n    def test_new(self):\n        pass\n"}),
 ("blank+comment col4 then new test", {"test_t.py":LAST}, {"test_t.py":LAST+"\n    # new tests\n    def test_new(self):\n        pass\n"}),
]
for name,g0,h0 in cases:
    print("%-55s %s" % (name, finish(tree(g0), tree(h0), [PY,"-m","unittest","discover"])))
