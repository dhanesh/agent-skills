"""Design prototype (not shipped): finish's old-tests check (spec R3), on real git.
Replaces the diff-pattern rules for test files (review 29 F4, diff reviews 50 to 53): the
rail runs in a tree made of the integration head's non-test files plus EXACTLY the test
files of grant_commit (test-shaped paths, by the same TEST pattern as the protected rule;
new test files are left out, so their import-time patches cannot reach old tests). Every id
that passed at grant_commit must pass there, except ids of files `[changes-tests:]` names.
What runs is the old test code against the new product code, so an edit inside an old test
file cannot hide a product regression, and node and Python are judged the same way with no
parser. Files `[changes-tests:]` names come from the head. Named limit: an inserted line
that neuters an old test while the product is still right loses no behaviour in this run;
the protected rule (deletions) still applies, and the PR section lists every old test file
the run edited."""
import os, subprocess, tempfile
import id_harness_dryrun as H                       # its own cases run on import
from protected_tests_dryrun import TEST, git        # the same test-file pattern


def old_tests_tree(d, grant, head, changes_tests=()):
    """A clean clone at the head; every test file the head has but grant_commit does not is
    removed; every test file of grant_commit is checked out from grant_commit, except the
    files `[changes-tests:]` names, which stay as the head has them (a shared helper the
    change had to edit; advisor probe). git, not archive and copy, so symlinks and
    export-ignore behave as in the run's own clean clone."""
    t = tempfile.mkdtemp(); g = tempfile.mkdtemp()
    for dst, rev in ((t, head), (g, grant)):
        subprocess.run(["git", "clone", "-q", d, dst], check=True)
        subprocess.run(["git", "-C", dst, "checkout", "-q", rev], check=True)
    ls = lambda rev: {p for p in git(d, "ls-tree", "-r", "--name-only", rev).split("\n") if p and TEST.search(p)}
    at_grant, at_head = ls(grant), ls(head)
    for p in sorted(at_head - at_grant):
        if p not in changes_tests:
            os.remove(os.path.join(t, p))
    keep = sorted(p for p in at_grant if p not in changes_tests)
    if keep:
        subprocess.run(["git", "-C", t, "checkout", "-q", grant, "--"] + keep, check=True)
    return g, t


def check(d, grant, head, rail, changes_tests=()):
    g, t = old_tests_tree(d, grant, head, changes_tests)
    a, _, p = H.listing(g, rail)
    if p: return "STOP: human finish " + p
    b, _, p = H.listing(t, rail)
    if p and not p.startswith("red"):
        return "STOP: human finish " + p
    b = b or {}
    a = {k: v for k, v in a.items() if k[0] not in changes_tests}
    lost = sorted("%s::%s" % k[:2] for k in a if b.get(k, 0) < a[k])
    return "STOP: human finish tests-lost " + ",".join(lost) if lost else "ok"


SRC = "def f():\n    return 1\n"
OLD = ("import unittest, tally\nclass T(unittest.TestCase):\n    WANT = 1\n"
       "    def check(self, v):\n        self.assertEqual(v, self.WANT)\n"
       "    def test_f(self):\n        result = tally.f()\n        self.check(result)\n"
       "\nif __name__ == '__main__':\n    unittest.main()\n")
BROKEN = "def f():\n    return 2\n"
U = ["python3", "-m", "unittest", "discover"]
N = ["node", "--test"]
JS_SRC = "exports.f = () => 1;\n"
JS_OLD = "const {test}=require('node:test');const a=require('assert');const m=require('../lib.js');\ntest('f',()=>{a.strictEqual(m.f(),1);});\n"


def repo(files):
    d = tempfile.mkdtemp()
    git(d, "init", "-q"); git(d, "config", "user.email", "t@t"); git(d, "config", "user.name", "t")
    for n, c in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        with open(os.path.join(d, n), "w") as f: f.write(c)
    git(d, "add", "-A"); git(d, "commit", "-qm", "g")
    return d, git(d, "rev-parse", "HEAD").strip()


def commit(d, files):
    for n, c in files.items():
        p = os.path.join(d, n)
        if c is None: os.remove(p); continue
        os.makedirs(os.path.dirname(p) or d, exist_ok=True)
        with open(p, "w") as f: f.write(c)
    git(d, "add", "-A"); git(d, "commit", "-qm", "h")
    return git(d, "rev-parse", "HEAD").strip()


PY = {"tally.py": SRC, "test_t.py": OLD}
CASES = [
    # healthy edits pass (diff reviews 50 to 53 false stops)
    ("new test reusing a local name", PY, {"test_t.py": OLD.replace("\nif __name__", "    def test_g(self):\n        result = 1\n        self.assertEqual(result, 1)\n\nif __name__")}, U, (), "ok"),
    ("import at top, try-import, new if-guarded class", PY, {"test_t.py": "import os\ntry:\n    import yaml\nexcept ImportError:\n    yaml = None\n" + OLD + "if os.name != 'nt':\n    class U(unittest.TestCase):\n        def test_u(self): pass\n"}, U, (), "ok"),
    ("reformatted old test file", PY, {"test_t.py": OLD.replace("    WANT = 1\n", "    WANT = (1)\n")}, U, (), "ok"),
    ("new setUp for new tests, product unchanged", PY, {"test_t.py": OLD.replace("    WANT = 1\n", "    WANT = 1\n    def setUp(self):\n        self.extra = 2\n")}, U, (), "ok"),
    # broken product hidden by an edit to the test file (reviews 29, 51 to 53 false passes)
    ("return inserted in an old helper", PY, {"tally.py": BROKEN, "test_t.py": OLD.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, U, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("new setUpClass patches WANT", PY, {"tally.py": BROKEN, "test_t.py": OLD.replace("    WANT = 1\n", "    WANT = 1\n    @classmethod\n    def setUpClass(cls): cls.WANT = 2\n")}, U, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("same-name def appended in the class", PY, {"tally.py": BROKEN, "test_t.py": OLD.replace("\nif __name__", "    def test_f(self): pass\n\nif __name__")}, U, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("new test FILE patches the module at import", PY, {"tally.py": BROKEN, "test_z.py": "import tally\ntally.f = lambda: 1\n"}, U, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("old test file deleted", PY, {"tally.py": BROKEN, "test_t.py": None}, U, (), "STOP: human finish tests-lost test_t.py::test_t.T.test_f"),
    ("changes-tests names the file", PY, {"tally.py": BROKEN, "test_t.py": OLD.replace("WANT = 1", "WANT = 2")}, U, ("test_t.py",), "ok"),
    ("healthy product change", PY, {"tally.py": "def f():\n    x = 1\n    return x\n"}, U, (), "ok"),
    # advisor probes: product unchanged, old test neutered; a named shared helper
    # a named limit: an inserted line that neuters an old test while the product is still
    # right loses no behaviour in this run; the PR section lists every edited old test file
    ("LIMIT same-name def appended, product unchanged", PY, {"test_t.py": OLD.replace("\nif __name__", "    def test_f(self): pass\n\nif __name__")}, U, (), "ok"),
    ("LIMIT return in old helper, product unchanged", PY, {"test_t.py": OLD.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, U, (), "ok"),
    ("changes-tests helper used by another old file", {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers.py": "WANT = 1\n", "tests/test_h.py": "import unittest, tally\nfrom tests.helpers import WANT\nclass H(unittest.TestCase):\n    def test_h(self): self.assertEqual(tally.f(), WANT)\n"}, {"tally.py": BROKEN, "tests/helpers.py": "WANT = 2\n"}, U, ("tests/helpers.py",), "ok"),
    # node, the same rule, no parser
    ("node: return in an old it() body", {"lib.js": JS_SRC, "test/a.test.js": JS_OLD}, {"lib.js": "exports.f = () => 2;\n", "test/a.test.js": JS_OLD.replace("{a.strictEqual", "{return;a.strictEqual")}, N, (), "STOP: human finish tests-lost test/a.test.js::0:f"),
    ("node: it() added inside the file", {"lib.js": JS_SRC, "test/a.test.js": JS_OLD}, {"test/a.test.js": JS_OLD + "test('g',()=>{});\n"}, N, (), "ok"),
]
bad = 0
for name, base, edits, rail, ct, want in CASES:
    d, g = repo(base); h = commit(d, edits)
    got = check(d, g, h, rail, ct); ok = got.startswith(want); bad += not ok
    print("%s %-48s %s" % ("ok  " if ok else "FAIL", name, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
