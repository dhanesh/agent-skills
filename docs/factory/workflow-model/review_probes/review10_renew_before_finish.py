# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
"""Grant revoked mid-run, human writes a new grant (as --renew would), then R19's remedy."""
import os, sys, unittest
W = "<repo>/docs/factory/workflow-model"
A = "<repo>/factory-conductor/assets"
sys.path[:0] = [A, W]
import conductor as C
from conductor_testkit import revoke, write_grant
import test_conductor_finish as TF
from done_checks_dryrun import check

def judge(tc):
    st = C.State.load(tc.st_path); st.verification = {"skill": "v"}
    return check(st, st.base_branch)

class R(TF.FinishTests):
    def test_renew_then_retry_remote(self):
        self.run_plan(stop=False)
        revoke(self.root)
        print("\nresume:", self.out(["resume", "--root", self.root])[1].strip().splitlines()[-2:])
        print("line after revoke:", judge(self))
        write_grant(self.root, self.plan)          # the renewed grant, same plan
        print("line after renewal (no resume):", judge(self))
        rc, out, err = self.finish(extra=["--retry-remote"]) if False else self.out(["finish", "--root", self.root, "--retry-remote"], err=True)
        print("R19 remedy finish --retry-remote: rc=%s err=%r" % (rc, err.strip()))
        rc, out = self.out(["resume", "--root", self.root])
        print("conductor resume: rc=%s %s" % (rc, out.strip().splitlines()[-2:]))
        print("line after resume:", judge(self))
for n in [n for n in dir(TF.FinishTests) if n.startswith("test_")]:
    setattr(R, n, None)
unittest.main(exit=False, verbosity=0)
