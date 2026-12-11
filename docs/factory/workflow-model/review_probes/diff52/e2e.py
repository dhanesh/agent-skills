import os, sys
P=__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))) + "/protected_tests_dryrun.py"
src=open(P).read(); src=src[:src.index('bad = 0')]
ns={'__file__':P,'__name__':'x'}; exec(compile(src,P,'exec'),ns)
def run(name, files0, files1):
    d=ns['tempfile'].mkdtemp(); g=ns['git']
    g(d,'init','-q'); g(d,'config','user.email','t@t'); g(d,'config','user.name','t')
    for p,t in files0.items():
        os.makedirs(os.path.dirname(os.path.join(d,p)) or d, exist_ok=True); open(os.path.join(d,p),'wb').write(t)
    g(d,'add','-A'); g(d,'commit','-qm','b'); gc=g(d,'rev-parse','HEAD').strip()
    for p,t in files1.items(): open(os.path.join(d,p),'wb').write(t)
    g(d,'add','-A'); g(d,'commit','-qm','c'); h=g(d,'rev-parse','HEAD').strip()
    try: r=ns['check'](d,gc,h)
    except Exception as e: r='CRASH %s: %s'%(type(e).__name__,e)
    print('%-45s %s'%(name,r))
L1=b"# -*- coding: latin-1 -*-\nimport unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual('\xe9', '\xe9')\n"
run('latin-1 test file, append new test', {'test_l.py':L1}, {'test_l.py':L1+b"    def test_b(self): pass\n"})
P314=b"import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        try:\n            int('x')\n        except ValueError, TypeError:\n            pass\n"
run('3.14 except-syntax file, append test (%s)'%sys.version.split()[0], {'test_p.py':P314}, {'test_p.py':P314+b"    def test_b(self): pass\n"})
FX=b"{{ jinja }}\n"
run('tests/fixtures/tpl.py data, append line', {'tests/fixtures/tpl.py':FX}, {'tests/fixtures/tpl.py':FX+b"{{ more }}\n"})
C=b"import pytest\n@pytest.fixture\ndef db():\n    return 1\n"
run('tests/conftest.py new fixture', {'tests/conftest.py':C}, {'tests/conftest.py':C+b"@pytest.fixture\ndef cache():\n    return 2\n"})
B=b"\xef\xbb\xbfimport unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 1)\n"
run('UTF-8 BOM test file, append test', {'test_b.py':B}, {'test_b.py':B+b"    def test_b(self): pass\n"})
