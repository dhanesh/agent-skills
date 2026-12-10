# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
import os, sys, unittest
W = "<repo>/docs/factory/workflow-model"
sys.path[:0] = ["<repo>/factory-conductor/assets", W]
import conductor as C
from conductor_testkit import write_grant
import done_checks_real as DR
class R(DR.Real):
    def test_push_ask_then_renew(self):
        self.one_task_run(policy={"read_only": "auto", "local_reversible": "grant"})
        self.finish()
        print("\nafter finish, push asked:", DR.judge(self))
        write_grant(self.root, self.plan)   # renewed grant covering push and PR
        print("after renewal, before any retry:", DR.judge(self))
        rc, out = self.finish(extra=["--retry-remote"])
        print("finish --retry-remote rc=%s" % rc, [l for l in out.splitlines() if l.startswith(("GATE","PR","REMOTE","NEXT"))])
        print("after retry:", DR.judge(self))
for n in [n for n in dir(DR.Real) if n.startswith("test_")]:
    setattr(R, n, None)
unittest.main(exit=False, verbosity=0)
