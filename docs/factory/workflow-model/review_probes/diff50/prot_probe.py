import sys, io, contextlib, os
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
with contextlib.redirect_stdout(io.StringIO()):
    import protected_tests_dryrun as P
MAIN = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n\nif __name__ == '__main__':\n    unittest.main()\n"
ND = "const {describe,it}=require('node:test');\ndescribe('s',()=>{\n  it('a',()=>{});\n});\n"
cases = [
 ("import added at top of old test file", {"test_tally.py": "from tally import new_fn\n" + P.BASE + "def test_new():\n    assert new_fn()\n"}),
 ("test inserted before main guard", {"test_m.py": MAIN.replace("\n\nif", "\n    def test_new(self): pass\n\nif")}),
 ("node it() inserted in last describe", {"a.test.js": ND.replace("});\n});", "});\n  it('b',()=>{});\n});")}),
]
for name, edits in cases:
    d, _ = P.repo()
    P.commit(d, {"test_m.py": MAIN, "a.test.js": ND}); g = P.git(d, "rev-parse", "HEAD").strip()
    h = P.commit(d, edits)
    print("%-40s %s" % (name, P.check(d, g, h)))
