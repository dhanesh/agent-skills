exec(open("probe.py").read().split("cases=[")[0])
OLD="import unittest, tally\nclass T(unittest.TestCase):\n    def test_f(self):\n        result = tally.f()\n        self.assertEqual(result, 1)\n"
cases=[
 ("FS new test reuses a local var name of an old test", {"test_x.py":OLD}, {"test_x.py":OLD+"    def test_g(self):\n        result = tally.f()\n        self.assertTrue(result)\n"}, "ok"),
 ("FS new module-level test reuses local name", {"test_x.py":OLD}, {"test_x.py":OLD+"def test_h():\n    result = 2\n    assert result\n"}, "ok"),
 ("FS new test uses 'for i in' like an old test", {"test_x.py":"def test_a():\n    for i in range(3):\n        assert i < 3\n"}, {"test_x.py":"def test_a():\n    for i in range(3):\n        assert i < 3\ndef test_b():\n    for i in range(2):\n        assert i < 2\n"}, "ok"),
 ("FS new test method with 'with open(..) as f' like old", {"test_x.py":"def test_a():\n    with open(__file__) as f:\n        assert f.read()\n"}, {"test_x.py":"def test_a():\n    with open(__file__) as f:\n        assert f.read()\ndef test_b():\n    with open(__file__) as f:\n        assert f\n"}, "ok"),
 ("FP autouse fixture, separate import", {"test_x.py":"import tally\ndef test_a():\n    assert tally.f() == 1\n"}, {"test_x.py":"import tally\nimport pytest\ndef test_a():\n    assert tally.f() == 1\n@pytest.fixture(autouse=True)\ndef _stub(monkeypatch):\n    monkeypatch.setattr(tally, 'f', lambda: 1)\n"}, "STOP"),
]
for c in cases: run(*c)
