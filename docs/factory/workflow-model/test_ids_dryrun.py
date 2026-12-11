"""Design prototype (not shipped): the test-id invariant (spec R3 safety-net and finish).
One plant in one file says nothing about which tests ran. The rail's own listing does:
unittest `-v` prints `name (module.Class.name) ... ok`; node:test `--test-reporter=tap`
prints `ok N - name` with indented subtests, and a file whose tests never ran (it exited
at import, say) shows as one top-level result named after the file with no subtests.
Rules, judged as multisets of ids (Node 22's reporters do not name the file of a test):
  - finish: every id that passed at grant_commit passes at the integration head
    (else `STOP: human finish tests-lost <id>`): an appended class with the same name, or a
    renamed or deleted test, removes ids;
  - safety-net: each test file the net added or changed yields at least one passing id when
    the rail runs only that file (else `STOP: human safety-net not-collected <file>`);
  - any file-level node result with no subtests is `not-collected` at once."""
import os, re, subprocess, tempfile, shutil, collections

UT = re.compile(r"^(\w+) \(([\w.]+)\)(?: \.\.\.|\n)", re.M)
UT_RES = re.compile(r"^(\w+) \(([\w.]+)\)\s*(?:\n.*?)?\.\.\. (ok|FAIL|ERROR|skipped|expected failure|unexpected success)", re.M)
TAP = re.compile(r"^( *)(ok|not ok) \d+ - (.*?)(?: # (SKIP|TODO).*)?$", re.M)

def ids(clone, rail, only=None):
    if rail[1:3] == ["-m", "unittest"]:
        # -b buffers stdout/stderr per test, so a test that logs keeps its `... ok` on its own line
        if only is None:
            argv = rail + ["-v", "-b"]
        else:  # the rail's own discovery, narrowed to the one file, so ids match the full run
            d, base = os.path.split(only)
            start = rail[rail.index("-s") + 1] if "-s" in rail else "."
            argv = rail[:3] + ["discover", "-s", start, "-p", base, "-v", "-b"] + (["-t", rail[rail.index("-t") + 1]] if "-t" in rail else [])
        out = subprocess.run(argv, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        res = collections.Counter(); bad = []
        for name, full, st in UT_RES.findall(out.stdout + out.stderr):
            (res.update([full]) if st == "ok" else None)
        return res, bad
    argv = rail[:2] + ["--test-reporter=tap"] + (rail[2:] if only is None else [only])
    out = subprocess.run(argv, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL).stdout
    res = collections.Counter(); bad = []; stack = []
    lines = TAP.findall(out)
    for i, (ind, st, name, skip) in enumerate(lines):
        depth = len(ind) // 4
        has_sub = i > 0 and len(lines[i - 1][0]) // 4 > depth
        if depth == 0 and not has_sub and os.path.isfile(os.path.join(clone, name)):
            # node runs every file under test/ as a test file; flag only a file that holds a
            # node:test call (a helper with none is not a test file)
            with open(os.path.join(clone, name)) as fh:
                if "node:test" in fh.read():
                    bad.append(name)
            continue
        if st == "ok" and not skip and not has_sub:  # TAP prints children first
            res.update([name])
    return res, bad

def finish(clone_g, clone_h, rail, changes_tests=()):
    """`changes_tests`: modules (unittest) or names whose ids the human approved to change."""
    g, _ = ids(clone_g, rail); h, bad = ids(clone_h, rail)
    g = collections.Counter({k: v for k, v in g.items() if not any(k.startswith(m + ".") or k == m for m in changes_tests)})
    if bad: return "STOP: human finish not-collected %s" % ",".join(bad)
    lost = sorted((g - h).elements())
    return "STOP: human finish tests-lost %s" % ",".join(lost) if lost else "ok"

def net(clone, rail, files):
    """Each net file's own ids (the runner given only that file) must be non-empty and must
    all appear in the full rail run: a file the rail never discovers (no `__init__.py`, a
    name outside the pattern) runs alone but not in the rail, which is what verify uses."""
    full, bad = ids(clone, rail)
    for f in files:
        own, b = ids(clone, rail, only=f)
        if b or bad or not own or own - full:
            return "STOP: human safety-net not-collected %s" % f
    return "ok"

def tree(files):
    d = tempfile.mkdtemp()
    for n, t in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        with open(os.path.join(d, n), "w") as fh: fh.write(t)
    return d

T1 = "import unittest\nclass TallyTest(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): pass\n"
U = ["python3", "-m", "unittest", "discover"]
N = ["node", "--test"]
JS = "const {test}=require('node:test');test('x',()=>{});\n"
LOG = "import unittest, logging\nclass L(unittest.TestCase):\n    def test_f(self):\n        logging.warning('fallback')\n"
cases = [
    ("finish: test logs to stderr, dup class (rev18 #2)", lambda: finish(tree({"test_t.py": T1, "test_l.py": LOG}), tree({"test_t.py": T1 + "class TallyTest(unittest.TestCase):\n    def test_z(self): pass\n", "test_l.py": LOG}), U), "STOP: human finish tests-lost"),
    ("finish: code starts logging (rev18 #3)", lambda: finish(tree({"test_l.py": LOG.replace("logging.warning('fallback')", "pass")}), tree({"test_l.py": LOG}), U), "ok"),
    ("finish: approved test change", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1.replace("test_b", "test_b2")}), U, changes_tests=("test_t",)), "ok"),
    ("net: discover -s tests rail (rev18 #5)", lambda: net(tree({"tests/test_t.py": T1, "tests/test_net.py": T1}), U + ["-s", "tests"], ["tests/test_net.py"]), "ok"),
    ("finish: append a test", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1 + "    def test_c(self): pass\n"}), U), "ok"),
    ("finish: duplicate class hides old (rev17 #4)", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1 + "class TallyTest(unittest.TestCase):\n    def test_z(self): pass\n"}), U), "STOP: human finish tests-lost"),
    ("finish: test now fails", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1.replace("def test_b(self): pass", "def test_b(self): self.fail('x')")}), U), "STOP: human finish tests-lost"),
    ("net: file outside discovery (rev17 #1)", lambda: net(tree({"test_t.py": T1, "tests/test_net.py": T1}), U, ["tests/test_net.py"]), "STOP: human safety-net not-collected"),
    ("net: collected file", lambda: net(tree({"test_t.py": T1, "test_net.py": T1}), U, ["test_net.py"]), "ok"),
]
if shutil.which("node"):
    EXIT = {"cli.js": "process.exit(0)\n", "b.test.js": "require('./cli.js');const {test}=require('node:test');test('never',()=>{});\n"}
    cases += [
        ("node: exit at require (rev17 #2)", lambda: finish(tree({"a.test.js": JS}), tree(dict({"a.test.js": JS}, **EXIT)), N), "STOP: human finish not-collected"),
        ("node: net exit at require", lambda: net(tree(dict({"a.test.js": JS}, **EXIT)), N, ["b.test.js"]), "STOP: human safety-net not-collected"),
        ("node: helper under test/ (rev18 #4)", lambda: finish(tree({"test/a.test.js": JS}), tree({"test/a.test.js": JS, "test/helpers.js": "module.exports={h:1}\n"}), N), "ok"),
        ("node: leaf before describe (rev18 #13)", lambda: finish(tree({"a.test.js": "const {test,describe,it}=require('node:test');test('reads input',()=>{});describe('g',()=>{it('i',()=>{})});\n"}), tree({"a.test.js": "const {test,describe,it}=require('node:test');test('reads input',()=>{});describe('g',()=>{it('i',()=>{})});\n"}), N), "ok"),
        ("node: honest add", lambda: finish(tree({"a.test.js": JS}), tree({"a.test.js": JS, "c.test.js": JS.replace("'x'", "'y'")}), N), "ok"),
    ]
bad = 0
for name, fn, want in cases:
    got = fn(); ok = got.startswith(want); bad += not ok
    print("%s %-44s %s" % ("ok  " if ok else "FAIL", name, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
