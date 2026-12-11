"""Design prototype (not shipped): verify-loop's masked-exit check (spec R3), per invocation.
In a clean clone of HEAD, the rail is run once for a baseline: one summary line per runner
invocation (unittest `Ran N`, node:test `# tests N`). Then each test file in turn gets one
planted failure (inserted before a `__main__` guard), the rail runs, and the file is restored.
The invocation whose count rose by one is the one that ran that file; its exit is recorded.
Every invocation needs a collected plant (else plant-not-collected) and a non-zero exit with
it (else masked-exit). make's own `Error N (ignored)` line is masked-exit at once."""
import os, re, subprocess, shutil, tempfile, glob

SUMMARY = re.compile(r"^(?:Ran (\d+) tests? in|(?:#|ℹ) tests (\d+)$)", re.M)
PLANT_PY = "class ZzPlanted(__import__('unittest').TestCase):\n    def test_zz_planted(self):\n        self.fail('planted')\n"
PLANT_JS = "\nrequire('node:test')('zz planted', () => { throw new Error('planted'); });\n"

def counts(out):
    return [int(a or b) for a, b in SUMMARY.findall(out)]

def run(clone, rail):
    r = subprocess.run(rail, cwd=clone, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr

def planted(path, text):
    if path.endswith(".js"):
        return text + PLANT_JS
    g = re.search(r"^if __name__ == .__main__.:", text, re.M)
    return (text[:g.start()] + PLANT_PY + "\n" + text[g.start():]) if g else text + "\n\n" + PLANT_PY

RUNNER_CMD = re.compile(r"(?:-m unittest|node --test|-m pytest|\bpytest\b|\.py\b)")

def runner_commands(clone, rail):
    """The runner commands the rail will run: `make -n` for a make rail, else the rail."""
    if rail[:1] == ["make"]:
        r = subprocess.run(["make", "-n"] + rail[1:], cwd=clone, capture_output=True, text=True,
                           timeout=60, stdin=subprocess.DEVNULL)
        return [l for l in r.stdout.splitlines() if RUNNER_CMD.search(l)]
    return [" ".join(rail)]

def check(clone, rail):
    cmds = runner_commands(clone, rail)
    rc0, out0 = run(clone, rail)
    base = counts(out0)
    if not base:
        return "STOP: human verify-loop unknown-runner"
    if len(base) < len(cmds):
        # a runner command that printed no summary (it crashed, or its dir is missing) and
        # whose failure the rail hid: no plant can see it, so it is unmapped, never a pass
        return "STOP: human verify-loop unmapped (%d runner commands, %d summaries)" % (len(cmds), len(base))
    rcs = {}
    files = sorted(glob.glob(os.path.join(clone, "**", "test_*.py"), recursive=True)
                   + glob.glob(os.path.join(clone, "**", "*.test.js"), recursive=True))
    for path in files:
        if len(rcs) == len(base):
            break
        with open(path) as f: orig = f.read()
        with open(path, "w") as f: f.write(planted(path, orig))
        try:
            rc1, out1 = run(clone, rail)
        finally:
            with open(path, "w") as f: f.write(orig)
        now = counts(out1)
        # compare only the invocations that ran: make stops at the first failing command,
        # so a plant in invocation k leaves no summary line for the ones after it
        for k, (a, b) in enumerate(zip(base, now)):
            if b == a + 1 and k not in rcs and now[:k] == base[:k]:
                rcs[k] = rc1
    missing = [k for k in range(len(base)) if k not in rcs]
    if missing:
        return "STOP: human verify-loop plant-not-collected (invocation %s)" % ",".join(str(k + 1) for k in missing)
    masked = [k for k, rc in rcs.items() if rc == 0]
    return "STOP: human verify-loop masked-exit (invocation %s)" % ",".join(str(k + 1) for k in masked) if masked else "ok"

PY_T = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"

def fixture(files, makefile):
    d = tempfile.mkdtemp()
    for name, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, name)) or d, exist_ok=True)
        with open(os.path.join(d, name), "w") as f: f.write(text)
    with open(os.path.join(d, "Makefile"), "w") as f:
        f.write("test:\n" + "".join("\t%s\n" % l for l in makefile))
    return d

GUARD = "\nif __name__ == '__main__':\n    unittest.main()\n"
CASES = [
    ("pkg honest", {"tests/__init__.py": "", "tests/test_tally.py": PY_T}, ["python3 -m unittest discover"], "ok"),
    ("pkg masked", {"tests/__init__.py": "", "tests/test_tally.py": PY_T}, ["-python3 -m unittest discover"], "STOP: human verify-loop masked-exit"),
    ("pkg || true", {"tests/__init__.py": "", "tests/test_tally.py": PY_T}, ["python3 -m unittest discover || true"], "STOP: human verify-loop masked-exit"),
    ("flat honest (t1g)", {"test_tally.py": PY_T}, ["python3 -m unittest discover"], "ok"),
    ("flat named module", {"test_tally.py": PY_T}, ["python3 -m unittest test_tally"], "ok"),
    ("script rail + guard", {"test_tally.py": PY_T + GUARD}, ["python3 test_tally.py"], "ok"),
    ("helper sorts first", {"test_aaa_helper.py": PY_T, "test_tally.py": PY_T}, ["python3 -m unittest test_tally"], "ok"),
    ("two runs, second masked", {"test_a.py": PY_T, "test_b.py": PY_T}, ["python3 -m unittest test_a", "python3 -m unittest test_b || true"], "STOP: human verify-loop masked-exit (invocation 2)"),
    ("two runs, both honest", {"test_a.py": PY_T, "test_b.py": PY_T}, ["python3 -m unittest test_a", "python3 -m unittest test_b"], "ok"),
    ("second suite broken, make -", {"test_a.py": PY_T, "it/test_b.py": PY_T}, ["python3 -m unittest test_a", "-python3 -m unittest discover -s it"], "STOP: human verify-loop"),
    ("second crashes, || true", {"test_a.py": PY_T, "it/test_b.py": PY_T.replace("pass", "self.fail('x')")}, ["python3 -m unittest test_a", "python3 -m unittest discover -s it -t . || true"], "STOP: human verify-loop"),
    ("missing dir, make -", {"test_a.py": PY_T}, ["python3 -m unittest test_a", "-python3 -m unittest discover -s it"], "STOP: human verify-loop unmapped"),
    ("non-test ignored line", {"test_a.py": PY_T}, ["-rm -r build", "python3 -m unittest test_a"], "ok"),
]
if shutil.which("node"):
    CASES.append(("node:test honest", {"a.test.js": "require('node:test')('x', () => {});\n"}, ["node --test"], "ok"))
    CASES.append(("node:test masked", {"a.test.js": "require('node:test')('x', () => {});\n"}, ["node --test || true"], "STOP: human verify-loop masked-exit"))

bad = 0
for name, files, mk, want in CASES:
    d = fixture(files, mk)
    got = check(d, ["make", "test"]); ok = got.startswith(want); bad += not ok
    print("%s %-28s %s" % ("ok  " if ok else "FAIL", name, got)); shutil.rmtree(d)
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
