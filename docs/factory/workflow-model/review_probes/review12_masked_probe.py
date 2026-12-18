# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
import sys, importlib.util, subprocess, shlex
sys.path.insert(0, "<repo>/docs/factory/workflow-model")
spec = importlib.util.spec_from_file_location("m", "<repo>/docs/factory/workflow-model/masked_exit_dryrun.py")
src = open(spec.origin).read().split("bad = 0")[0]
ns = {}; exec(src, ns)
clone, rail = sys.argv[1], shlex.split(sys.argv[2])
r = subprocess.run(rail, cwd=clone, capture_output=True, text=True)
print("baseline exit", r.returncode, (r.stderr.strip().splitlines() or [''])[-3:])
print("planted reports failure:", ns["rail_reports_failure"](clone, rail))
