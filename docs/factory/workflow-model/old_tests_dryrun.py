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


def old_test_files(d, grant, g, rail, where=()):
    """The old test files: every file the grant-time listing credits with an id (so
    `tests.py`, `lib-test.js` and `test-lib.js` count, which the name pattern misses), plus
    every test-pattern file tracked at grant_commit (helpers and data in any folder), except
    one that no listing credits and a task's `[where:]` names (a product module named
    `test_utils.py`; diff reviews 54 #1, #5 and 55 #2, #3). In workflow.py the listing is
    the grant-time capture, else a detached listing at grant_commit (R11), over every rail."""
    _, credited, p = H.listing(g, rail)
    credited = set(credited or ())
    tracked = [p for p in git(d, "ls-tree", "-r", "--name-only", grant).split("\n") if p]
    return credited | {p for p in tracked if TEST.search(p) and not product_named(p, where, credited)}


def product_named(path, where, credited):
    """An uncredited test-pattern file that a `[where:]` entry names exactly (a file, never
    a folder) and that sits under no `test`/`tests` folder: a product module such as
    `test_utils.py` (diff review 56 #3: `[where: tests]` must not exempt helpers)."""
    segs = path.split("/")[:-1]
    return path in where and path not in credited and not ({"test", "tests"} & set(segs))


def old_tests_tree(d, grant, head, rail, changes_tests=(), where=()):
    """A clean clone at the head; every test file the head has but grant_commit does not is
    removed; every test file of grant_commit is checked out from grant_commit, except the
    files `[changes-tests:]` names, which stay as the head has them (a shared helper the
    change had to edit; advisor probe). git, not archive and copy, so symlinks and
    export-ignore behave as in the run's own clean clone."""
    t = tempfile.mkdtemp(); g = tempfile.mkdtemp()
    for dst, rev in ((t, head), (g, grant)):
        subprocess.run(["git", "clone", "-q", d, dst], check=True)
        subprocess.run(["git", "-C", dst, "checkout", "-q", rev], check=True)
    at_grant = old_test_files(d, grant, g, rail, where)
    tracked_g = {p for p in git(d, "ls-tree", "-r", "--name-only", grant).split("\n") if p}
    # every NEW file that is test-shaped or that a head listing of the rail credits goes, in
    # any folder and with no `[changes-tests:]` exception (named limit: a new file with no
    # test of its own, outside the test pattern or named exactly by a [where:], that patches
    # the product at import is kept, because nothing tells it from product code): one process imports every test
    # file, so a new file's import-time patch reaches old tests (diff reviews 55 #1, 56 #1,
    # #2, #4); a new product module named like a test is kept only under product_named
    # the head listing runs in its own clone: run in the overlay tree, it leaves
    # __pycache__ behind, and a grant file checked out later with the same size in the
    # same second is then read from the head's stale bytecode (found in iteration 57)
    hl = tempfile.mkdtemp()
    subprocess.run(["git", "clone", "-q", d, hl], check=True)
    subprocess.run(["git", "-C", hl, "checkout", "-q", head], check=True)
    _, head_credited, _ = H.listing(hl, rail)
    head_credited = set(head_credited or ())
    at_head = {p for p in git(d, "ls-tree", "-r", "--name-only", head).split("\n")
               if p and (TEST.search(p) or p in head_credited)}
    for p in sorted(at_head - tracked_g):
        if not product_named(p, where, head_credited):
            os.remove(os.path.join(t, p))
    keep = sorted(p for p in at_grant if p not in changes_tests)
    if keep:
        subprocess.run(["git", "-C", t, "checkout", "-q", grant, "--"] + keep, check=True)
    return g, t


def check(d, grant, head, rail, changes_tests=(), where=()):
    g, t = old_tests_tree(d, grant, head, rail, changes_tests, where)
    a, _, p = H.listing(g, rail)
    if p: return "STOP: human finish " + p
    b, _, p = H.listing(t, rail)
    if p and not p.startswith("red"):   # a red overlay is judged id by id below: an old
        return "STOP: human finish " + p  # setUpModule that fails loses its ids (tests-lost)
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
    ("diff54 #1 tests.py (Django style) neutered, product broken", {"tally.py": SRC, "tests.py": OLD}, {"tally.py": BROKEN, "tests.py": OLD.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, ["python3", "-m", "unittest", "discover", "-p", "tests.py"], (), "STOP: human finish tests-lost tests.py::tests.T.test_f"),
    ("diff54 #1 node lib-test.js neutered, product broken", {"lib.js": JS_SRC, "lib-test.js": JS_OLD.replace("../lib.js", "./lib.js")}, {"lib.js": "exports.f = () => 2;\n", "lib-test.js": JS_OLD.replace("../lib.js", "./lib.js").replace("{a.strictEqual", "{return;a.strictEqual")}, N, (), "STOP: human finish tests-lost lib-test.js::0:f"),
    ("diff55 #3 product test_utils.py named in where, changed and used", {"tally.py": "from test_utils import u\ndef f():\n    return u()\n", "test_utils.py": "def u(): return 1\n", "test_t.py": OLD}, {"test_utils.py": "def u(): return 1\ndef v(): return 1\n", "tally.py": "from test_utils import v\ndef f():\n    return v()\n"}, U, (), "ok", ("test_utils.py", "tally.py")),
    ("diff55 #1 new patching test file in a new folder", {"tally.py": SRC, "tests/__init__.py": "", "tests/unit/__init__.py": "", "tests/unit/test_x.py": OLD}, {"tally.py": BROKEN, "tests/zz/__init__.py": "", "tests/zz/test_patch.py": "import tally\ntally.f = lambda: 1\n"}, U, (), "STOP: human finish tests-lost"),
    ("diff55 #2 sibling helper edited to hide a break", {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers/__init__.py": "", "tests/helpers/want.py": "WANT = 1\n", "tests/unit/__init__.py": "", "tests/unit/test_x.py": "import unittest, tally\nfrom tests.helpers.want import WANT\nclass X(unittest.TestCase):\n    def test_x(self): self.assertEqual(tally.f(), WANT)\n"}, {"tally.py": BROKEN, "tests/helpers/want.py": "WANT = 2\n"}, U, (), "STOP: human finish tests-lost"),
    ("diff54 #6 changes-tests file loses an id", PY, {"tally.py": BROKEN, "test_t.py": OLD.replace("def test_f", "def test_f2")}, U, ("test_t.py",), "ok"),
    ("diff54 #6 new named helper the old test needs is kept", {"tally.py": SRC, "test_t.py": OLD.replace("import unittest, tally", "import unittest, tally\ntry:\n    import test_helper\nexcept ImportError:\n    test_helper = None")}, {"test_helper.py": "X = 1\n", "test_t.py": OLD.replace("import unittest, tally", "import unittest, tally, test_helper").replace("def test_f", "def test_g")}, U, ("test_helper.py", "test_t.py"), "ok"),
    ("diff54 #6 old setUpModule fails on new code", {"tally.py": SRC, "test_m.py": "import unittest, tally\ndef setUpModule():\n    assert tally.f() == 1\nclass M(unittest.TestCase):\n    def test_a(self): pass\n"}, {"tally.py": BROKEN}, U, (), "STOP: human finish tests-lost test_m.py::test_m.M.test_a"),
    ("diff56 #1 changes-tests names a new patching file", PY, {"tally.py": BROKEN, "test_new.py": "import tally\ntally.f = lambda: 1\n"}, U, ("test_new.py",), "STOP: human finish tests-lost"),
    ("diff56 #2 where names a new patching test file", PY, {"tally.py": BROKEN, "test_new.py": "import unittest, tally\ntally.f = lambda: 1\nclass N(unittest.TestCase):\n    def test_n(self): pass\n"}, U, (), "STOP: human finish tests-lost", ("tally.py", "test_new.py")),
    ("diff56 #3 where names folder tests, helper edited", {"tally.py": SRC, "tests/__init__.py": "", "tests/helpers.py": "WANT = 1\n", "tests/test_x.py": "import unittest, tally\nfrom tests.helpers import WANT\nclass X(unittest.TestCase):\n    def test_x(self): self.assertEqual(tally.f(), WANT)\n"}, {"tally.py": BROKEN, "tests/helpers.py": "WANT = 2\n"}, U, (), "STOP: human finish tests-lost", ("tests", "tests/helpers.py")),
    ("diff56 #4 new file the rail collects by -p *_spec.py", {"tally.py": SRC, "a_spec.py": OLD}, {"tally.py": BROKEN, "zz_spec.py": "import unittest, tally\ntally.f = lambda: 1\nclass N(unittest.TestCase):\n    def test_n(self): pass\n"}, ["python3", "-m", "unittest", "discover", "-p", "*_spec.py"], (), "STOP: human finish tests-lost"),
    ("node: it() added inside the file", {"lib.js": JS_SRC, "test/a.test.js": JS_OLD}, {"test/a.test.js": JS_OLD + "test('g',()=>{});\n"}, N, (), "ok"),
]
bad = 0
for name, base, edits, rail, ct, want, *wh in CASES:
    d, g = repo(base); h = commit(d, edits)
    got = check(d, g, h, rail, ct, tuple(wh[0]) if wh else ()); ok = got.startswith(want); bad += not ok
    print("%s %-48s %s" % ("ok  " if ok else "FAIL", name, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
