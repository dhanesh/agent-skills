"""Design prototype (not shipped): test ids from each runner's API, reconciled with the rail.
unittest: harness/ut_harness.py runs `unittest.main(argv=<rail args>)` with its own result
class (id, outcome, the test class's source file). node:test: harness/node_reporter.mjs is
added to the rail as a reporter with a destination file (Node 22 and 24 both give each event
its file). A node event whose name is its own file path is node's file-level result (the
file never registered a test, it exited at import, say): it is not an id.
Fail closed: on the same commit, the harness count must equal the rail's own summary count
and the harness verdict must agree with the rail's exit, else `unmapped`. Rules:
  finish: every (file, id, source hash; node: id only) that passed at grant_commit passes at the head, except files the
          spec lists in [changes-tests:] (else tests-lost);
  net:    each net file has at least one passing id in the full rail run (else not-collected).
No text parsing of test listings, no narrowed runs, no name-only comparisons."""
import collections, json, os, random, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUMMARY = re.compile(r"^(?:Ran (\d+) tests? in|(?:#|ℹ) tests (\d+)$)", re.M)

def rail_summary(text):
    """The rail's own summary: the LAST match (a test that runs a runner in a subprocess can
    print an earlier one), as a one-item list, or [] when there is none."""
    m = SUMMARY.findall(text)
    return [int(a or b) for a, b in m[-1:]]

def run(clone, argv):
    r = subprocess.run(argv, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr

def recs_of(clone, rail):
    """(records [(file, id, outcome, line)], harness count, harness ok, problem or None),
    from the runner's API, never from its printed text."""
    clone = os.path.realpath(clone)
    fd, out = tempfile.mkstemp(suffix=".json"); os.close(fd)
    try:
        if rail[1:3] == ["-m", "unittest"]:
            rc_h, _ = run(clone, [rail[0], os.path.join(HERE, "harness", "ut_harness.py"), out] + rail[3:])
            data = json.load(open(out)) if os.path.getsize(out) else None
            if data is None: return None, None, None, "unmapped (harness crashed)"
            recs = [(r["file"], r["id"], r["outcome"], r.get("line")) for r in data["recs"]]
            h_count, h_ok = data["ran"], data["ok"]
        else:
            if any(a.startswith("--test-reporter") for a in rail):
                return None, None, None, "compound-rail (the rail sets its own reporter)"
            # reporter flags go straight after `--test`: node reads arguments after the first
            # file pattern as script arguments, not options
            rc_h, _ = run(clone, rail[:2] + ["--test-reporter=" + os.path.join(HERE, "harness", "node_reporter.mjs"),
                                             "--test-reporter-destination=" + out] + rail[2:])
            evs = [json.loads(l) for l in open(out) if l.strip()]
            recs = []
            for e in evs:
                if e["kind"] != "test": continue
                f = os.path.relpath(os.path.realpath(e["file"]), clone) if e["file"] else None
                if f and e["name"] in (f, e["file"], os.path.basename(f)) and e["nesting"] == 0:
                    # keep the outcome: a file that throws at import is red, not zero-tests (diff review 50 #4)
                    recs.append((f, None, e["outcome"], None)); continue
                # node: id only (no source span from the reporter; a known limit), never the
                # line, which shifts when a task inserts a test above it (diff review 50 #1)
                recs.append((f, "%d:%s" % (e["nesting"], e["name"]), e["outcome"], None))
            h_count = sum(1 for r in recs)  # node's own `tests N` counts file-level results too
            h_ok = all(r[2] != "fail" for r in recs)
        return recs, h_count, h_ok, None
    finally:
        os.remove(out)


def listing(clone, rail):
    """(Counter of passing (file, id, line), set of files with any id, problem or None)."""
    recs, h_count, h_ok, p = recs_of(clone, rail)
    if p: return None, None, p
    if True:
        rc, text = run(clone, rail)
        s = rail_summary(text)
        if s == [0] and h_count == 0:
            errs = any(r[2] in ("error", "fail") for r in recs)  # setUpModule/setUpClass errors are recorded
            return None, None, "red (no test ran: a module or class setup failed)" if errs or rc not in (0, 5) else "zero-tests"
        if len(s) != 1 or s[0] != h_count or h_ok != (rc == 0):
            return None, None, "unmapped (harness %s/%s, rail %s exit %d)" % (h_count, h_ok, s, rc)
        # keyed with a hash of the running method's source (Python), so a same-name def that
        # shadows an old test, or an edit of its body, loses the old key (review 29 F4)
        passing = collections.Counter((f, i, ln) for f, i, o, ln in recs if o == "pass" and i is not None)
        return passing, {f for f, i, o, ln in recs if i is not None}, None

def finish(g_tree, h_tree, rail, changes_tests=()):
    g, _, p = listing(g_tree, rail)
    if p: return "STOP: human finish " + p
    h, _, p = listing(h_tree, rail)
    if p: return "STOP: human finish " + p
    g = collections.Counter({k: v for k, v in g.items() if k[0] not in changes_tests})
    lost = sorted("%s::%s@%s" % k for k in (g - h).elements())
    return "STOP: human finish tests-lost " + ",".join(lost) if lost else "ok"

def net(tree, rail, files):
    h, _, p = listing(tree, rail)
    if p: return "STOP: human safety-net " + p
    have = {k[0] for k in h}
    miss = [f for f in files if f not in have]
    return "STOP: human safety-net not-collected " + ",".join(miss) if miss else "ok"

def tree(files):
    d = tempfile.mkdtemp()
    for n, t in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        with open(os.path.join(d, n), "w") as fh: fh.write(t)
    return d

T1 = "import unittest\nclass TallyTest(unittest.TestCase):\n    def test_a(self): pass\n    def test_b(self): pass\n"
CLI = ("import unittest, subprocess, sys\nclass CliTest(unittest.TestCase):\n    def test_cli(self):\n"
       "        subprocess.check_output([sys.executable, '-c', 'import sys; sys.stderr.write(\"note\\\\n\")'])\n")
U = ["python3", "-m", "unittest", "discover"]
N = ["node", "--test"]
JS = "const {test}=require('node:test');test('works',()=>{});\n"
T2 = "import unittest\nclass T(unittest.TestCase):\n    def test_v(self):\n        self.assertEqual(1, 1)\n"
MAIN = "\nif __name__ == '__main__':\n    unittest.main()\n"
MIX = "class Mix:\n    def test_m(self):\n        self.assertTrue(True)\n"
TMIX = "import unittest, testlib\nclass T(testlib.Mix, unittest.TestCase):\n    pass\n"
NDESC = "const {describe,it}=require('node:test');\ndescribe('s1',()=>{it('a',()=>{});});\ndescribe('s2',()=>{it('a',()=>{});});\n"
cases = [
    ("append a test", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1 + "    def test_c(self): pass\n"}), U), "ok"),
    ("dup class hides old", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1 + "class TallyTest(unittest.TestCase):\n    def test_z(self): pass\n"}), U), "STOP: human finish tests-lost"),
    ("rev19 #1 subprocess stderr + dup class", lambda: finish(tree({"test_cli.py": CLI}), tree({"test_cli.py": CLI + "class CliTest(unittest.TestCase):\n    def test_z(self): pass\n"}), U), "STOP: human finish tests-lost"),
    ("rev19 #2 same file name in two dirs", lambda: net(tree({"pkg_a/__init__.py": "", "pkg_a/test_util.py": T1, "tests/test_util.py": T1}), U, ["tests/test_util.py"]), "STOP: human safety-net not-collected"),
    ("rail discover tests (positional)", lambda: net(tree({"tests/test_n.py": T1}), U + ["tests"], ["tests/test_n.py"]), "ok"),
    ("rail --start-directory tests", lambda: net(tree({"tests/test_n.py": T1}), U + ["--start-directory", "tests"], ["tests/test_n.py"]), "ok"),
    ("changes-tests by path", lambda: finish(tree({"tests/test_t.py": T1}), tree({"tests/test_t.py": T1.replace("test_b", "test_b2")}), U + ["-s", "tests"], ("tests/test_t.py",)), "ok"),
    ("rev20 #1 root import under -s tests", lambda: net(tree({"tally.py": "X = 1\n", "tests/test_t.py": "import unittest, tally\nclass T(unittest.TestCase):\n    def test_a(self): self.assertEqual(tally.X, 1)\n"}), U + ["-s", "tests"], ["tests/test_t.py"]), "ok"),
    ("rev20 #1 dotted-module rail", lambda: net(tree({"tally.py": "X = 1\n", "test_t.py": "import unittest, tally\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"}), ["python3", "-m", "unittest", "test_t"], ["test_t.py"]), "ok"),
    ("rev20 #6 subprocess prints a summary", lambda: net(tree({"test_t.py": "import unittest, subprocess, sys\nclass T(unittest.TestCase):\n    def test_a(self): subprocess.run([sys.executable, '-c', 'import sys; sys.stderr.write(\"Ran 1 test in 0.0s\\n\")'])\n"}), U, ["test_t.py"]), "ok"),
    ("rev20 #6 setUpModule error is red", lambda: net(tree({"test_t.py": "import unittest\ndef setUpModule(): raise RuntimeError('x')\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"}), U, ["test_t.py"]), "STOP: human safety-net red"),
    ("planted mismatch fails closed", lambda: net(tree({"test_t.py": T1 + "import sys\nif 'ut_harness' in sys.argv[0]:\n    del TallyTest\n"}), U, ["test_t.py"]), "STOP: human safety-net unmapped"),
    ("rev29 F4 same-name def appended in last class", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1 + "    def test_a(self): self.assertTrue(True)\n"}), U), "STOP: human finish tests-lost test_t.py::test_t.TallyTest.test_a"),
    ("rev29 F4 return at top of an old body", lambda: finish(tree({"test_t.py": T2}), tree({"test_t.py": T2.replace("        self.assertEqual", "        return\n        self.assertEqual")}), U), "STOP: human finish tests-lost test_t.py::test_t.T.test_v"),
    ("diff50 #1 import at top + method before main guard", lambda: finish(tree({"test_t.py": T2 + MAIN}), tree({"test_t.py": "import os\n" + T2 + "    def test_new(self): pass\n" + MAIN}), U), "ok"),
    ("diff50 #2 line inserted in a mixin file", lambda: finish(tree({"testlib.py": MIX, "test_t.py": TMIX}), tree({"testlib.py": "import os\n" + MIX, "test_t.py": TMIX}), U), "ok"),
    ("diff50 #1 node it() inserted inside the last describe", lambda: finish(tree({"a.test.js": NDESC}), tree({"a.test.js": NDESC.replace("it('a',()=>{});});\n", "it('b',()=>{});it('a',()=>{});});\n", 1)}), N), "ok"),
    ("test now fails", lambda: finish(tree({"test_t.py": T1}), tree({"test_t.py": T1.replace("def test_b(self): pass", "def test_b(self): self.fail('x')")}), U), "STOP: human finish"),
]
if shutil.which("node"):
    EXIT = {"cli.js": "process.exit(0)\n", "b.test.js": "require('./cli.js');const {test}=require('node:test');test('never',()=>{});\n"}
    cases += [
        ("node exit at require (net)", lambda: net(tree(dict({"a.test.js": JS}, **EXIT)), N, ["b.test.js"]), "STOP: human safety-net not-collected b.test.js"),
        ("node exit at require (finish)", lambda: finish(tree({"a.test.js": JS, "b.test.js": JS}), tree(dict({"a.test.js": JS}, **EXIT)), N), "STOP: human finish tests-lost b.test.js"),
        ("rev19 #3 same name, file outside rail", lambda: net(tree({"test/a.test.js": JS, "src/net.test.js": JS}), N + ["test/*.test.js"], ["src/net.test.js"]), "STOP: human safety-net not-collected src/net.test.js"),
        ("rev19 #4 rail sets its own reporter", lambda: net(tree({"a.test.js": JS}), N + ["--test-reporter=spec"], ["a.test.js"]), "STOP: human safety-net compound-rail"),
        ("node helper under test/", lambda: finish(tree({"test/a.test.js": JS}), tree({"test/a.test.js": JS, "test/helpers.js": "module.exports={}\n"}), N), "ok"),
        ("rev20 #2 todo test", lambda: net(tree({"a.test.js": JS + "test('later',{todo:true},()=>{throw new Error('x')});\n"}), N, ["a.test.js"]), "ok"),
        ("node changes-tests rename", lambda: finish(tree({"a.test.js": JS}), tree({"a.test.js": JS.replace("works", "works2")}), N, ("a.test.js",)), "ok"),
    ]
bad = 0
for name, fn, want in cases:
    got = fn(); ok = got.startswith(want); bad += not ok
    print("%s %-40s %s" % ("ok  " if ok else "FAIL", name, got))

# property: on honest random trees, the harness always reconciles with the rail (no unmapped)
random.seed(7); prop_bad = 0
BODIES = ["pass", "self.skipTest('s')", "print('out')", "import sys; sys.stderr.write('err\\n')",
          "import logging; logging.warning('w')", "\n        for i in range(2):\n            with self.subTest(i=i): pass"]
for k in range(25):
    files = {}
    for j in range(random.randint(1, 3)):
        d = random.choice(["", "tests/", "pkg/"])
        if d == "pkg/": files["pkg/__init__.py"] = ""
        meths = "".join("    def test_%d(self): %s\n" % (m, random.choice(BODIES)) for m in range(random.randint(1, 3)))
        files["%stest_%d.py" % (d, j)] = "import unittest\nclass C%d(unittest.TestCase):\n%s" % (random.randint(0, 1), meths)
    t = tree(files)
    _, _, p = listing(t, U)
    if p and p.startswith("unmapped"): prop_bad += 1; print("PROPERTY FAIL", sorted(files), p)
    shutil.rmtree(t)
print("property: 25 random unittest trees, %d unreconciled" % prop_bad)
print("DRY_RESULT:", "PASS" if not (bad or prop_bad) else "FAIL %d" % (bad + prop_bad))
