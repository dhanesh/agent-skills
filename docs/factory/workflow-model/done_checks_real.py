"""Design prototype (not shipped, not run by the gate): the post-grant done-checks of
done_checks_dryrun.py, judged on states made by the REAL conductor (start, verify, review,
merge, park, resume, finish) through factory-conductor's own finish test harness, not on
hand-set fields. Only `verification` is set in memory, because the harness plan has no
evidence gate and the gate check is covered by the hand-built cases."""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(HERE, "..", "..", "..", "factory-conductor", "assets")
sys.path[:0] = [A, HERE]
import conductor as C
from conductor_testkit import revoke
import test_conductor_finish as TF
from done_checks_dryrun import check

def judge(tc, pr=None):
    st = C.State.load(tc.st_path)
    st.verification = {"skill": "verify-x"}
    return check(st, st.base_branch, pr)

class Real(TF.FinishTests):
    def test_park_then_finish_is_incomplete(self):
        self.run_plan()
        self.assertTrue(judge(self).startswith("NEXT: finish factory-conductor"))
        self.finish()
        self.assertTrue(judge(self).startswith("STOP: human integration-incomplete T2"), judge(self))

    def test_grant_revoked_before_finish_is_lapsed_not_red(self):
        self.run_plan(stop=False)
        revoke(self.root)
        self.out(["resume", "--root", self.root])
        self.assertTrue(judge(self).startswith("STOP: human grant"), judge(self))
        self.finish()
        self.assertTrue(judge(self).startswith("STOP: human grant-lapsed"), judge(self))

    def test_pr_gate_ask_is_a_grant_stop(self):
        self.run_plan(policy={"read_only": "auto", "local_reversible": "grant", "push_branch": "grant"})
        self.finish()
        got = judge(self)
        # T2 is parked in this harness, so incomplete outranks the pending PR
        self.assertTrue(got.startswith("STOP: human integration-incomplete"), got)

for name in [n for n in dir(TF.FinishTests) if n.startswith("test_")]:
    setattr(Real, name, None)  # run only this file's tests

if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    print("DRY_RESULT:", "PASS" if r.wasSuccessful() else "FAIL")
