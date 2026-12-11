"""Design prototype (not shipped): verify-loop's rail check (spec R3), accept-not-detect.
The rail is accepted only when it is ONE runner module run as ONE process with no shell:
`python3 -m unittest ...` or `node --test ...` (pytest joins when a real capture exists).
The conductor runs argv with no shell (conductor.py Popen) and C6 refuses a shell or a
launcher, so nothing can mask the exit of an accepted rail. Anything else (make, npm test,
tox, a script, `unittest.main(exit=False)` scripts) gives `compound-rail`: the human records
a direct rail with `workflow.py set-rail`. For an accepted rail: exit 0, exactly one summary
line with a count above 0, and one planted failure must raise the count by one and give a
non-zero exit (a confirmation, not a search)."""
import os, re, subprocess, shutil, tempfile, glob
import id_harness_dryrun as H   # the runner-API records (its own cases run on import)

PY = ("python3", "python", "py")
SUMMARY = re.compile(r"^(?:Ran (\d+) tests? in|(?:#|ℹ) tests (\d+)$)", re.M)
PLANT_PY = "class ZzPlanted(__import__('unittest').TestCase):\n    def test_zz_planted(self):\n        self.fail('planted')\n"
PLANT_JS = "\nprocess.getBuiltinModule('node:test').test('zz planted', () => { throw new Error('planted'); });\n"

def runner(argv):
    # only the interpreter names that the plan comparison turns into `{python}` (C6 refuses
    # `python3.15` and absolute paths in plan commands), so an accepted rail can be planned
    if len(argv) >= 3 and argv[0] in ("python3", "python") and argv[1:3] == ["-m", "unittest"]:
        return "unittest"
    if len(argv) >= 2 and os.path.basename(argv[0]) == "node" and argv[1] == "--test":
        return "node"
    return None

SKIPPED = re.compile(r"(?:skipped=(\d+)|^(?:#|ℹ) (?:skipped|todo) (\d+)$)", re.M)  # node todo tests do not run

def counts(out):
    """The rail's summary: the LAST match only (a test that runs a runner in a subprocess
    prints an earlier one), as the id listing reads it."""
    return [int(a or b) for a, b in SUMMARY.findall(out)][-1:]

def ran(out):
    """Tests that ran: the summary count minus skipped ones (unittest and node both count them)."""
    return counts(out)[0] - sum(int(a or b) for a, b in SKIPPED.findall(out))

def run(clone, argv):
    r = subprocess.run(argv, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr

def plant_files(clone, kind):
    if kind == "unittest":
        pats = ["**/test*.py"]
    else:
        pats = ["**/*.test.js", "**/*.test.mjs", "**/*.test.cjs", "**/*_test.js", "**/*-test.js", "**/test.js", "test/**/*.js"]
    seen = []
    for p in pats:
        for f in sorted(glob.glob(os.path.join(clone, p), recursive=True)):
            if "node_modules" not in f and f not in seen:
                seen.append(f)
    return seen

def planted(path, text):
    if not path.endswith(".py"):
        return text + PLANT_JS
    g = re.search(r"^if __name__ == .__main__.:", text, re.M)
    return (text[:g.start()] + PLANT_PY + "\n" + text[g.start():]) if g else text + "\n\n" + PLANT_PY

# An accepted argv grammar, not a denylist (iteration 31's lesson; review 28 found
# --test-skip-pattern and --test-shard past a filter list). Anything else is `rail-flag`.
UT_DISCOVER_VALUE = {"-s", "--start-directory", "-p", "--pattern", "-t", "--top-level-directory"}
UT_PLAIN = {"-v", "--verbose", "-q", "--quiet", "-b", "--buffer", "--locals"}


def rail_flag(kind, argv):
    """The first token outside the grammar, or None.
    unittest: `-m unittest [plain flags] [discover [value options] | module ...]`;
    node: `node --test [path or glob ...]` with no flag after `--test`."""
    if kind == "node":
        return next((t for t in argv[2:] if t.startswith("-")), None)
    rest, i = argv[3:], 0
    while i < len(rest) and rest[i] in UT_PLAIN:
        i += 1
    if i < len(rest) and rest[i] == "discover":
        i += 1
        while i < len(rest):
            t = rest[i]
            if t in UT_PLAIN:
                i += 1
            elif t in UT_DISCOVER_VALUE and i + 1 < len(rest) and not rest[i + 1].startswith("-"):
                i += 2
            elif t.startswith("-"):
                return t
            else:
                i += 1          # positional start dir / pattern / top dir
        return None
    return next((t for t in rest[i:] if t.startswith("-") and t not in UT_PLAIN), None)

def check(clone, argv):
    kind = runner(argv)
    if not kind:
        return "STOP: human verify-loop compound-rail (record a direct rail: workflow.py set-rail -- <runner argv>)"
    bad = rail_flag(kind, argv)
    if bad:
        return "STOP: human verify-loop rail-flag %s (record the rail without it)" % bad
    rc0, out0 = run(clone, argv)
    base = counts(out0)
    if len(base) != 1:
        return "STOP: human verify-loop unmapped (%d summary lines)" % len(base)
    # the verdict comes from the runner's API, never from printed text (review 29 F2): a
    # `skipped=` from a setUpClass SkipTest, a setUpModule SkipTest or a subprocess's output
    # is not a test that did not run, and a subprocess's `FAILED (` is not a failure here
    recs, _, _, p = H.recs_of(clone, argv)
    if p:
        return "STOP: human verify-loop " + p
    ran_n = sum(1 for r in recs if r[1] is not None and r[2] in ("pass", "fail", "error", "xfail"))
    red = any(r[2] in ("fail", "error") for r in recs)
    if ran_n <= 0 and not red:
        return "STOP: human verify-loop zero-tests"
    if red or rc0 != 0:
        return "STOP: human verify-loop red"
    for path in plant_files(clone, kind):
        with open(path) as f: orig = f.read()
        with open(path, "w") as f: f.write(planted(path, orig))
        try:
            rc1, out1 = run(clone, argv)
        finally:
            with open(path, "w") as f: f.write(orig)
        if counts(out1) == [base[0] + 1]:
            return "ok" if rc1 != 0 else "STOP: human verify-loop masked-exit"
    return "STOP: human verify-loop plant-not-collected"

PY_T = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
SKIPCLS = "import unittest\nclass S(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): raise unittest.SkipTest('no db')\n    def test_s(self): pass\n"
def SUBOUT(text):
    code = "import sys; sys.stderr.write(%r)" % text
    return ("import unittest, subprocess, sys\nclass C(unittest.TestCase):\n    def test_c(self):\n"
            "        subprocess.run([sys.executable, '-c', %r])\n" % code)
JS_T = "const {test} = require('node:test');\ntest('x', () => {});\n"
MJS_T = "import {test} from 'node:test';\ntest('x', () => {});\n"
U = ["python3", "-m", "unittest"]
CASES = [
    ("diff50 #4 node file throws at import is red", {"a.test.js": "throw new Error('x');\n"}, ["node", "--test"], "STOP: human verify-loop red"),
    ("rev29 F2 setUpClass SkipTest beside a real test", {"test_a.py": PY_T, "test_s.py": SKIPCLS}, U + ["discover"], "ok"),
    ("rev29 F2 setUpModule SkipTest beside a real test", {"test_a.py": PY_T, "test_m.py": "import unittest\ndef setUpModule(): raise unittest.SkipTest('x')\n" + PY_T.replace("class T", "class M")}, U + ["discover"], "ok"),
    ("rev29 F2 subprocess prints FAILED (failures=1)", {"test_c.py": SUBOUT("FAILED (failures=1)\n")}, U + ["discover"], "ok"),
    ("rev29 F2 subprocess prints OK (skipped=1)", {"test_c.py": SUBOUT("OK (skipped=1)\n")}, U + ["discover"], "ok"),
    ("t1g flat discover", {"test_tally.py": PY_T}, U + ["discover"], "ok"),
    ("package discover", {"tests/__init__.py": "", "tests/test_x.py": PY_T}, U + ["discover"], "ok"),
    ("named module", {"test_tally.py": PY_T, "test_aaa.py": PY_T}, U + ["test_tally"], "ok"),
    ("make rail", {"test_tally.py": PY_T}, ["make", "test"], "STOP: human verify-loop compound-rail"),
    ("npm rail", {"a.test.js": JS_T}, ["npm", "test"], "STOP: human verify-loop compound-rail"),
    ("script rail", {"test_tally.py": PY_T}, ["python3", "test_tally.py"], "STOP: human verify-loop compound-rail"),
    ("sh -c rail", {"test_tally.py": PY_T}, ["sh", "-c", "python3 -m unittest || true"], "STOP: human verify-loop compound-rail"),
    ("no tests", {"x.py": ""}, U + ["discover"], "STOP: human verify-loop zero-tests"),
    ("all skipped", {"test_tally.py": PY_T.replace("def test_a", "@unittest.skip('s')\n    def test_a")}, U + ["discover"], "STOP: human verify-loop zero-tests"),
    ("unittest -k filter (rev28 F5)", {"test_tally.py": PY_T}, U + ["discover", "-k", "json"], "STOP: human verify-loop rail-flag -k"),
    ("unittest failfast (rev28 F5)", {"test_tally.py": PY_T}, U + ["discover", "-f"], "STOP: human verify-loop rail-flag -f"),
    ("node name pattern (rev28 F5)", {"a.test.js": JS_T}, ["node", "--test", "--test-name-pattern=json"], "STOP: human verify-loop rail-flag --test-name-pattern=json"),
    ("node skip pattern (rev28, grammar)", {"a.test.js": JS_T}, ["node", "--test", "--test-skip-pattern=x"], "STOP: human verify-loop rail-flag --test-skip-pattern=x"),
    ("node shard (rev28, grammar)", {"a.test.js": JS_T}, ["node", "--test", "--test-shard=1/2"], "STOP: human verify-loop rail-flag --test-shard=1/2"),
    ("unittest discover -s . -v accepted", {"test_tally.py": PY_T}, U + ["discover", "-s", ".", "-v"], "ok"),
    ("node reporter flag (grammar)", {"a.test.js": JS_T}, ["node", "--test", "--test-reporter=spec"], "STOP: human verify-loop rail-flag --test-reporter=spec"),
    ("discover -s -k: a value may not be a flag (diff44 #4)", {"test_tally.py": PY_T}, U + ["discover", "-s", "-k", "x"], "STOP: human verify-loop rail-flag -s"),
    ("versioned interpreter (rev22 #3)", {"test_tally.py": PY_T}, ["python3.15"] + U[1:] + ["discover"], "STOP: human verify-loop compound-rail"),
    ("subprocess prints a summary", {"test_tally.py": "import unittest, subprocess, sys\nclass T(unittest.TestCase):\n    def test_a(self): subprocess.run([sys.executable, '-c', 'import sys; sys.stderr.write(\"Ran 1 test in 0.0s\\n\")'])\n"}, U + ["discover"], "ok"),
    ("setUpModule error", {"test_tally.py": "import unittest\ndef setUpModule(): raise RuntimeError('x')\n" + PY_T.split("\n", 1)[1]}, U + ["discover"], "STOP: human verify-loop red"),
    ("red suite", {"test_tally.py": PY_T.replace("pass", "self.fail('x')")}, U + ["discover"], "STOP: human verify-loop red"),
]
if shutil.which("node"):
    CASES += [("node cjs", {"a.test.js": JS_T}, ["node", "--test"], "ok"),
              ("node esm .mjs", {"a.test.mjs": MJS_T}, ["node", "--test"], "ok"),
              ("node a_test.js", {"a_test.js": JS_T}, ["node", "--test"], "ok"),
              ("node all todo (rev21 #2)", {"a.test.js": "require('node:test')('x', {todo: true}, () => {});\n"}, ["node", "--test"], "STOP: human verify-loop zero-tests")]

bad = 0
for name, files, argv, want in CASES:
    d = tempfile.mkdtemp()
    for n, t in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        with open(os.path.join(d, n), "w") as f: f.write(t)
    got = check(d, argv); ok = got.startswith(want); bad += not ok
    print("%s %-20s %s" % ("ok  " if ok else "FAIL", name, got)); shutil.rmtree(d)
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
