import sys, io, contextlib
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
with contextlib.redirect_stdout(io.StringIO()):
    import id_harness_dryrun as H
PY = sys.argv[1] if len(sys.argv) > 1 else "python3"
U = [PY, "-m", "unittest", "discover"]
N = [sys.argv[2] if len(sys.argv) > 2 else "node", "--test"]
MIX = "class Mixin:\n    def test_m(self): pass\n"
T = "import unittest\nfrom testlib import Mixin\nclass T(Mixin, unittest.TestCase):\n    def test_a(self): pass\n"
DECO = "def deco(f):\n    def w(self): return f(self)\n    return w\n"
TD = "import unittest\nfrom helpers import deco\nclass T(unittest.TestCase):\n    @deco\n    def test_a(self): pass\n"
GEN = "import unittest\nclass T(unittest.TestCase): pass\nfor i in range(2):\n    def f(self, i=i): pass\n    setattr(T, 'test_%d' % i, f)\n"
MAIN = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n\nif __name__ == '__main__':\n    unittest.main()\n"
MAIN2 = MAIN.replace("\n\nif", "\n    def test_new(self): pass\n\nif")
LT = "import unittest\ndef load_tests(loader, tests, pattern):\n    s = unittest.TestSuite(); s.addTest(unittest.FunctionTestCase(lambda: None)); return s\n"
CR = "import unittest\r\nclass T(unittest.TestCase):\r\n    def test_a(self): pass\r\n"
SUB = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        for i in range(2):\n            with self.subTest(i=i): pass\n"
from unittest import mock
MP = "import unittest\nfrom unittest import mock\nclass T(unittest.TestCase):\n    @mock.patch('os.getcwd')\n    def test_a(self, m): pass\n"
cases = [
 ("mixin in testlib.py, task inserts a line above", {"test_t.py": T, "testlib.py": MIX}, {"test_t.py": T, "testlib.py": "import os\n" + MIX}),
 ("decorator w/o wraps in helpers.py, line inserted", {"test_t.py": TD, "helpers.py": DECO}, {"test_t.py": TD, "helpers.py": "import os\n" + DECO}),
 ("loop-generated, append", {"test_t.py": GEN}, {"test_t.py": GEN + "class U(unittest.TestCase):\n    def test_u(self): pass\n"}),
 ("load_tests FunctionTestCase, append", {"test_t.py": LT}, {"test_t.py": LT + "\n"}),
 ("CRLF append", {"test_t.py": CR}, {"test_t.py": CR + "    def test_b(self): pass\r\n"}),
 ("subTest append", {"test_t.py": SUB}, {"test_t.py": SUB + "    def test_b(self): pass\n"}),
 ("mock.patch append", {"test_t.py": MP}, {"test_t.py": MP + "    def test_b(self): pass\n"}),
 ("insert test before main guard (ids only)", {"test_t.py": MAIN}, {"test_t.py": MAIN2}),
]
for name, g, h in cases:
    print("%-48s %s" % (name, H.finish(H.tree(g), H.tree(h), U)))
NH = "const {test}=require('node:test');\nmodule.exports=(n)=>test(n,()=>{});\n"
NT = "const def=require('./lib/def.js');\ndef('a');\n"
ND = "const {describe,it}=require('node:test');\ndescribe('s',()=>{\n  it('a',()=>{});\n});\n"
ND2 = "const {describe,it}=require('node:test');\ndescribe('s',()=>{\n  it('a',()=>{});\n  it('b',()=>{});\n});\n"
ncases = [
 ("node test defined in helper lib/def.js, line inserted", {"a.test.js": NT, "lib/def.js": NH}, {"a.test.js": NT, "lib/def.js": "// x\n" + NH}),
 ("node it() added inside describe (ids only)", {"a.test.js": ND}, {"a.test.js": ND2}),
 ("node CRLF append", {"a.test.js": ND.replace("\n","\r\n")}, {"a.test.js": ND.replace("\n","\r\n") + "require('node:test').test('z',()=>{});\r\n"}),
]
for name, g, h in ncases:
    print("%-48s %s" % (name, H.finish(H.tree(g), H.tree(h), N)))
