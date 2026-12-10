# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
import sys, runpy, io, contextlib
sys.path.insert(0, "<repo>/docs/factory/workflow-model")
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("<repo>/docs/factory/workflow-model/done_checks_dryrun.py")
mk, F, check = g["mk"], g["F"], g["check"]
st = mk(["proven"], finished=F(), events=[dict(event="push", returncode=None, stderr_tail="timed out after 300s") for _ in range(5)])
print("5 push timeouts      ->", check(st, "work"))
st = mk(["proven"], finished=F(), events=[dict(event="gate", action="push_branch", ok=False, result="GATE: ASK reason=branch") for _ in range(3)])
print("3 branch ASKs, live  ->", check(st, "work", grant_live=True))
print("3 branch ASKs, nolive->", check(st, "work", grant_live=False))
