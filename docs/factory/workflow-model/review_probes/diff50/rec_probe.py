import sys, io, contextlib, os, tempfile
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
with contextlib.redirect_stdout(io.StringIO()):
    import rail_accept_dryrun as R
PY = sys.argv[1]; NODE = sys.argv[2]
U = [PY, "-m", "unittest", "discover"]; N = [NODE, "--test"]
def tree(files):
    d = tempfile.mkdtemp(dir=os.path.realpath(tempfile.gettempdir()))
    for n, t in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        open(os.path.join(d, n), "w").write(t)
    return d
H = "import unittest\nclass T(unittest.TestCase):\n"
cases = [
 ("py only expectedFailure (fails)", {"test_x.py": H + "    @unittest.expectedFailure\n    def test_a(self): self.fail()\n"}, U),
 ("py only unexpectedSuccess", {"test_x.py": H + "    @unittest.expectedFailure\n    def test_a(self): pass\n"}, U),
 ("py only subTest failure", {"test_x.py": H + "    def test_a(self):\n        with self.subTest(i=1): self.fail()\n"}, U),
 ("py pass + setUpClass SkipTest", {"test_x.py": H + "    def test_a(self): pass\n", "test_s.py": R.SKIPCLS}, U),
 ("py only setUpClass SkipTest", {"test_s.py": R.SKIPCLS}, U),
 ("node only skip", {"a.test.js": "const {test}=require('node:test');test('x',{skip:true},()=>{});\n"}, N),
 ("node pass + file throws at import", {"a.test.js": R.JS_T, "b.test.js": "throw new Error('boom')\n"}, N),
 ("node only file throws at import", {"b.test.js": "throw new Error('boom')\n"}, N),
 ("node pass + todo fail", {"a.test.js": R.JS_T + "test('t',{todo:true},()=>{throw new Error()});\n"}, N),
]
for name, files, argv in cases:
    d = tree(files)
    try:
        if os.path.exists(os.path.join(d, "a.test.js")) or any(f.endswith(".js") for f in files):
            pass
        print("%-38s %s" % (name, R.check(d, argv)))
    except Exception as e:
        print("%-38s EXC %r" % (name, e))
