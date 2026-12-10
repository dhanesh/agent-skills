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

def judge(tc, pr=None, grant_live=False):
    st = C.State.load(tc.st_path)
    st.verification = {"skill": "verify-x"}
    return check(st, st.base_branch, pr, grant_live)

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

    def one_task_run(self, policy=None):
        self.root = TF.repo()
        pl = TF.plan_payload(); pl["tasks"] = pl["tasks"][:1]
        st, self.plan = TF.new_run(self.root, pl, policy=policy)
        self.st_path = st.state_path
        self.assertEqual(C.main(["start", "T1", "--root", self.root]), 0)
        TF.commit_in(C.State.load(self.st_path).tasks["T1"]["worktree"], "b.txt", "b\n")
        for argv in (["verify", "T1"], ["review", "T1", "--verdict", "pass"], ["merge", "T1"]):
            self.assertEqual(C.main(argv + ["--root", self.root]), 0)
        self.out(["next", "--root", self.root])

    def test_push_gate_ask_on_a_clean_run_is_a_grant_stop(self):
        self.one_task_run(policy={"read_only": "auto", "local_reversible": "grant"})
        self.finish()
        got = judge(self)
        self.assertTrue(got.startswith("STOP: human grant (push_branch"), got)

    def test_pr_gate_ask_on_a_clean_run_is_a_grant_stop(self):
        self.one_task_run(policy={"read_only": "auto", "local_reversible": "grant", "push_branch": "grant"})
        self.finish()
        got = judge(self)
        self.assertTrue(got.startswith("STOP: human grant (open_pr"), got)

    def test_clean_run_finishes_to_retarget(self):
        self.one_task_run()
        self.finish()
        got = judge(self)
        self.assertTrue(got.startswith("NEXT: retarget"), got)

    def test_renewed_grant_resumes_then_finishes(self):
        self.run_plan(stop=False)
        revoke(self.root)
        self.out(["resume", "--root", self.root])
        TF.write_grant(self.root, self.plan)
        got = judge(self, grant_live=True)
        self.assertTrue(got.startswith("NEXT: conductor factory-conductor resume"), got)
        self.out(["resume", "--root", self.root])
        self.out(["next", "--root", self.root])
        got = judge(self, grant_live=True)
        self.assertTrue(got.startswith("NEXT: finish factory-conductor"), got)

for name in [n for n in dir(TF.FinishTests) if n.startswith("test_")]:
    setattr(Real, name, None)  # run only this file's tests

if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=1).result
    print("DRY_RESULT:", "PASS" if r.wasSuccessful() else "FAIL")
