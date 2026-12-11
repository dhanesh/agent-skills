import sys, os, re
P=__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))) + "/protected_tests_dryrun.py"
src=open(P).read().split("\nBASE = ")[0]
g={"__file__":P}; exec(compile(src,P,"exec"),g)
repo,commit,check,CLS=g["repo"],g["commit"],g["check"],g["CLS"]
def run(name, files_old, edits, expect):
    d,_=repo()
    base=commit(d, files_old)
    h=commit(d, edits)
    got=check(d,base,h,())
    print("%-6s %-55s %s" % ("WRONG" if (got=="ok")!=(expect=="ok") else "right", name, got))
IFB="import unittest\nimport sys\nif sys.platform != 'win32':\n    class U(unittest.TestCase):\n        def test_u(self):\n            self.assertTrue(1)\n"
T="import unittest, tally\nclass T(unittest.TestCase):\n    def test_f(self):\n        self.assertEqual(tally.f(), 1)\n"
star="from helpers import *\ndef test_a():\n    assert make() == 1\n"
cases=[
 # false stops (healthy)
 ("FS new test inside existing if block", {"test_x.py":IFB}, {"test_x.py":IFB+"        def test_v(self):\n            self.assertTrue(2)\n"}, "ok"),
 ("FS try/except optional import", {"test_x.py":T}, {"test_x.py":"try:\n    import yaml\nexcept ImportError:\n    yaml = None\n"+T}, "ok"),
 ("FS if-guarded new test class", {"test_x.py":T}, {"test_x.py":T+"if sys.platform != 'win32':\n    class W(unittest.TestCase):\n        def test_w(self): pass\n"}, "ok"),
 ("FS import of already-imported name (import os twice)", {"test_x.py":"import os\n"+T}, {"test_x.py":"import os\n"+T+"import os\ndef test_n(): assert os.sep\n"}, "ok"),
 ("FS new test calling tally re-imported in new def? (ok)", {"test_x.py":T}, {"test_x.py":T+"import json\ndef test_j():\n    assert json.dumps(1)\n"}, "ok"),
 ("FS 3.14 syntax in new test, run under 3.12", {"test_x.py":T}, {"test_x.py":T+"def test_e():\n    try:\n        pass\n    except ValueError, TypeError:\n        pass\n"}, "ok"),
 ("FS pytest.main guard call appended", {"test_x.py":T}, {"test_x.py":T+"if __name__ == '__main__':\n    unittest.main()\n"}, "ok"),
 ("FS new setUpModule", {"test_x.py":T}, {"test_x.py":T+"def setUpModule():\n    os.environ['X']='1'\n"}, "ok"),
 # false passes (broken)
 ("FP new setUp in old class overrides expectation", {"test_x.py":CLS.replace("    def setUp(self):\n        self.want = 1\n","")}, {"test_x.py":CLS.replace("    def setUp(self):\n        self.want = 1\n","").replace("    def check(self, v):","    def setUp(self):\n        self.WANT = 2\n        self.want = 2\n    def check(self, v):")}, "STOP"),
 ("FP new setUpModule patches tally.f", {"test_x.py":T}, {"test_x.py":T+"def setUpModule():\n    tally.f = lambda: 1\n"}, "STOP"),
 ("FP assign new name with patch .start()", {"test_x.py":T}, {"test_x.py":T+"from unittest import mock\n_p = mock.patch.object(tally, 'f', return_value=1).start()\n"}, "STOP"),
 ("FP assign new name = setattr(...)", {"test_x.py":CLS}, {"test_x.py":CLS.replace("\nif __name__","_ = setattr(T, 'check', lambda s, v: None)\n\nif __name__")}, "STOP"),
 ("FP new def shadows star-imported helper", {"test_x.py":star}, {"test_x.py":star+"def make():\n    return 1\n"}, "STOP"),
 ("FP new def shadows builtin used by old test", {"test_x.py":"def test_a():\n    assert len([1]) == 2\n"}, {"test_x.py":"def test_a():\n    assert len([1]) == 2\ndef len(x):\n    return 2\n"}, "STOP"),
 ("FP new setUpClass in old class mutates cls attr", {"test_x.py":CLS}, {"test_x.py":CLS.replace("    def check(self, v):","    @classmethod\n    def setUpClass(cls):\n        cls.WANT = 99\n    def check(self, v):")}, "STOP"),
 ("FP new __init__-free: new nested class pytest autouse fixture", {"test_x.py":"import tally\ndef test_a():\n    assert tally.f() == 1\n"}, {"test_x.py":"import tally, pytest\ndef test_a():\n    assert tally.f() == 1\n@pytest.fixture(autouse=True)\ndef _stub(monkeypatch):\n    monkeypatch.setattr(tally, 'f', lambda: 1)\n"}, "STOP"),
 ("FP walrus in new assignment rebinds old name", {"test_x.py":T}, {"test_x.py":T+"X = (tally := None)\n"}, "STOP"),
 ("FP new import with side effects", {"test_x.py":T}, {"test_x.py":"import stub_tally\n"+T}, "STOP"),
 ("FP new subclass of old class overriding test", {"test_x.py":T}, {"test_x.py":T+"class T2(T):\n    def test_f(self): pass\n"}, "ok"),
]
for c in cases: run(*c)
