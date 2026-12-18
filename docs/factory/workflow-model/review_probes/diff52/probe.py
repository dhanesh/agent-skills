import ast, sys
src = open(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))) + "/protected_tests_dryrun.py").read()
a = src.index('def _bindings'); b = src.index('def check(')
ns = {'ast': ast}; exec(src[a:b], ns); K = ns['ast_kept']
OLD = """import unittest, tally
from helpers import check_all
class T(unittest.TestCase):
    def check(self, v):
        self.assertEqual(v, 1)
    def test_a(self):
        self.check(tally.f())
if HAVE_X:
    class U(unittest.TestCase):
        def test_u(self):
            self.assertEqual(tally.g(), 2)
def helper():
    return 1
"""
def ins(after, line): return OLD.replace(after, after + line)
cases = {
 # BROKEN edits (want: non-empty)
 "attr monkeypatch T.check": OLD + "T.check = lambda self, v: None\n",
 "monkeypatch code under test": OLD + "tally.f = lambda: 1\n",
 "setattr": OLD + "setattr(T, 'test_a', lambda self: None)\n",
 "T.test_a = skip(...)": OLD + "T.test_a = unittest.skip('x')(T.test_a)\n",
 "import rebinds old helper after def": OLD + "from evil import helper\n",
 "return in old test under module if": ins("        def test_u(self):\n", "            return\n"),
 "del T.test_a": OLD + "del T.test_a\n",
 "load_tests drops": OLD + "def load_tests(l, s, p):\n    return unittest.TestSuite()\n",
 "setUpModule new": OLD + "def setUpModule():\n    tally.f = lambda: 1\n",
 "setUpClass new": ins("class T(unittest.TestCase):\n", "    @classmethod\n    def setUpClass(cls):\n        cls.check = lambda self, v: None\n"),
 "for-loop rebinding helper": OLD + "for helper in [lambda: 2]: pass\n",
 "tuple rebinding helper": OLD + "helper, _x = (lambda: 2), 0\n",
 "walrus": OLD + "(helper := (lambda: 2))\n",
 "with as helper": OLD + "import contextlib\nwith contextlib.nullcontext(lambda: 2) as helper: pass\n",
 "decorator line above old test": ins("class T(unittest.TestCase):\n", "").replace("    def test_a", "    @unittest.skip('x')\n    def test_a"),
 # HEALTHY edits (want: [])
 "new import": "import os\n" + OLD,
 "star import": "from os.path import *\n" + OLD,
 "__all__ augmented (old __all__)": "__all__ = ['T']\n" + OLD + "__all__ += ['V']\n",
 "new test": OLD + "class V(unittest.TestCase):\n    def test_v(self): pass\n",
}
for k, v in cases.items():
    base = OLD if not k.startswith("__all__") else "__all__ = ['T']\n" + OLD
    print("%-40s %s" % (k, K(base, v)))
# twice-bound at grant: edits unchecked
O2 = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 1)\n    def test_a(self):\n        self.assertEqual(2, 2)\n"
print("dup old def, return inserted        ", K(O2, O2.replace("        self.assertEqual(2, 2)", "        return\n        self.assertEqual(2, 2)")))
