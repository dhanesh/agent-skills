# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
import sys, os, shutil, tempfile, subprocess
sys.path.insert(0, "<repo>/docs/factory/workflow-model")
import importlib.util
spec = importlib.util.spec_from_file_location("m", "<repo>/docs/factory/workflow-model/masked_exit_dryrun.py")
src = open(spec.origin).read().split("bad = 0")[0]
ns = {"__file__": spec.origin}; exec(src, ns)
FIX = "<repo>/scripts/bench/tasks/t1g/fixture"
def t1g(make, extra=None):
    d = tempfile.mkdtemp()
    shutil.copytree(FIX, d, dirs_exist_ok=True)
    open(os.path.join(d, "Makefile"), "w").write("test:\n\t%s\n" % make)
    for p, c in (extra or {}).items():
        os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True); open(os.path.join(d, p), "w").write(c)
    return d
for name, mk, extra in [
  ("t1g discover", "python3 -m unittest discover", None),
  ("t1g direct script", "python3 test_tally.py", None),
  ("t1g -v", "python3 -m unittest -v test_tally", None),
  ("t1g + uncollected helper dir", "python3 -m unittest discover -s tests -t .", {"tests/__init__.py": "", "tests/test_core.py": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n", "a_tools/test_helper.py": "x=1\n"}),
]:
    d = t1g(mk, extra)
    print(name, "->", ns["check"](d, ["make", "test"]))
    r = subprocess.run(["make","test"], cwd=d, capture_output=True, text=True); print("   honest rail exit", r.returncode, (r.stdout+r.stderr).strip().splitlines()[-1])
    shutil.rmtree(d)
