import sys, os
WM = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
SC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, WM); os.chdir(WM)
import io, contextlib
def load(path):
    src = open(path).read().split("\nPY = {")[0]
    ns = {"__name__": "x"}
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(src, path, "exec"), ns)
    return ns
NEW = load(WM + "/old_tests_dryrun.py"); OLD = load(SC + "/old54.py")
SRC, BROKEN = "def f():\n    return 1\n", "def f():\n    return 2\n"
U = ["python3", "-m", "unittest", "discover"]; N = ["node", "--test"]
UT = ("import unittest, tally\nfrom tests.helpers.want import WANT\nclass T(unittest.TestCase):\n"
      "    def test_f(self): self.assertEqual(tally.f(), WANT)\n")
GOLD = ("import unittest, tally, os\nclass T(unittest.TestCase):\n    def test_f(self):\n"
        "        w = int(open(os.path.join(os.path.dirname(__file__), '..', 'data', 'golden.txt')).read())\n"
        "        self.assertEqual(tally.f(), w)\n")
OLDT = "import unittest, tally\nclass T(unittest.TestCase):\n    def test_f(self): self.assertEqual(tally.f(), 1)\n"
JS_SRC = "exports.f = () => 1;\n"
JS_T = "const {test}=require('node:test');const a=require('assert');const m=require('../../lib.js');const W=require('../helpers/want.js');\ntest('f',()=>{a.strictEqual(m.f(),W);});\n"
P = [
 ("P1 helper in sibling folder tests/helpers edited, product broken",
  {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers/__init__.py": "", "tests/helpers/want.py": "WANT = 1\n", "tests/unit/__init__.py": "", "tests/unit/test_x.py": UT},
  {"tally.py": BROKEN, "tests/helpers/want.py": "WANT = 2\n"}, U, (), "tests-lost"),
 ("P2 golden data in tests/data edited, product broken",
  {"tally.py": SRC, "tests/__init__.py": "", "tests/data/golden.txt": "1\n", "tests/unit/__init__.py": "", "tests/unit/test_x.py": GOLD},
  {"tally.py": BROKEN, "tests/data/golden.txt": "2\n"}, U, (), "tests-lost"),
 ("P3 new test file in NEW folder patches product at import",
  {"tally.py": SRC, "tests/__init__.py": "", "tests/unit/__init__.py": "", "tests/unit/test_x.py": OLDT},
  {"tally.py": BROKEN, "tests/zz/__init__.py": "", "tests/zz/test_patch.py": "import tally\ntally.f = lambda: 1\n"}, U, (), "tests-lost"),
 ("P3b new root test file patches product, old tests under tests/unit",
  {"tally.py": SRC, "tests/__init__.py": "", "tests/unit/__init__.py": "", "tests/unit/test_x.py": OLDT},
  {"tally.py": BROKEN, "test_patch.py": "import tally\ntally.f = lambda: 1\n"}, U, (), "tests-lost"),
 ("P4 node helper in test/helpers edited, product broken",
  {"lib.js": JS_SRC, "test/helpers/want.js": "module.exports = 1;\n", "test/unit/a.test.js": JS_T},
  {"lib.js": "exports.f = () => 2;\n", "test/helpers/want.js": "module.exports = 2;\n"}, N, (), "tests-lost"),
 ("P5 Python old test imports removed name (intended API change)",
  {"tally.py": SRC + "def g():\n    return 0\n", "test_t.py": "import unittest\nfrom tally import f, g\nclass T(unittest.TestCase):\n    def test_f(self): self.assertEqual(f(), 1)\n", "test_u.py": "import unittest\nclass U(unittest.TestCase):\n    def test_u(self): pass\n"},
  {"tally.py": SRC, "test_t.py": "import unittest\nfrom tally import f\nclass T(unittest.TestCase):\n    def test_f(self): self.assertEqual(f(), 1)\n"}, U, (), "tests-lost"),
 ("P6 node old test requires removed export at import",
  {"lib.js": JS_SRC + "exports.g = () => 0;\n", "test/a.test.js": "const {test}=require('node:test');const a=require('assert');const m=require('../lib.js');if(!m.g) throw new Error('no g');\ntest('f',()=>{a.strictEqual(m.f(),1);});\n", "test/b.test.js": "const {test}=require('node:test');test('b',()=>{});\n"},
  {"lib.js": JS_SRC}, N, (), "tests-lost"),
]
for name, base, edits, rail, ct, want in P:
    for tag, M in (("it54", OLD), ("it55", NEW)):
        d, g = M["repo"](base); h = M["commit"](d, edits)
        args = (d, g, h, rail, ct)
        try: got = M["check"](*args)
        except Exception as e: got = "EXC %r" % e
        print("%-5s %-62s want~%-11s got %s" % (tag, name, want, got))
# root credited set
d, g = NEW["repo"]({"tally.py": SRC, "test_t.py": OLDT, "test_utils.py": "def u():\n    return 1\n", "pkg/__init__.py": "", "pkg/test_pkg.py": OLDT, "pkg/test_utils.py": "def v(): return 1\n"})
import tempfile, subprocess
c = tempfile.mkdtemp(); subprocess.run(["git","clone","-q",d,c]); 
print("P7 old set with root+pkg credited:", sorted(NEW["old_test_files"](d, g, c, U)))
