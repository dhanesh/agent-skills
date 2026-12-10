"""Design prototype (not shipped, not run by the gate) of workflow.py's post-grant done-checks (spec R3/R27), run on real conductor states."""
import os, sys, json
A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "factory-conductor", "assets")
sys.path.insert(0, A)
import conductor as C, conductor_testkit as K

# Before finish, per factory-conductor SKILL.md "Ending the run": finish on any stop but these two.
BEFORE_FINISH = {"grant_ask": "STOP: human grant",
                 "budget_unmetered": "NEXT: conductor factory-conductor usage"}

def check(st, work_branch, pr=None):
    """Return the one line `next` prints from the conductor step onward."""
    if not st.verification:
        return "STOP: workflow-invalid conductor evidence_gate"
    if st.base_branch != work_branch:
        return "STOP: human wrong-base %s" % st.base_branch
    tasks = [st.tasks[t] for t in st.order]
    parked = [t for t in st.order if st.tasks[t]["status"] in ("parked", "blocked")]
    open_ = [t for t in st.order if st.tasks[t]["status"] not in C.FINAL]
    fin = st.finished
    if not fin:
        reason = (st.stopped or {}).get("reason")
        if not reason:
            return "NEXT: conductor factory-conductor (open: %s)" % (" ".join(open_) or "none")
        if reason not in C.STOP_REASONS:
            return "STOP: unknown-stop %s" % reason
        return BEFORE_FINISH.get(reason, "NEXT: finish factory-conductor")
    integ = fin.get("integration") or {}
    if not integ.get("passed"):
        return "STOP: human integration_red"
    stop = (st.stopped or {}).get("reason")
    if parked or open_ or (stop and stop != "no_ready_tasks"):
        return "STOP: human integration-incomplete %s" % (" ".join(parked + open_) or stop)
    if not (fin.get("pushed") and fin.get("pr")):
        return "NEXT: finish factory-conductor --retry-remote"
    if pr is None:
        return "NEXT: retarget gh pr edit --base <default>"
    if pr.get("baseRefName") != "main":
        return "NEXT: retarget gh pr edit --base main"
    if pr.get("state") != "MERGED":
        return "STOP: human merge"
    if pr.get("headRefOid") != integ.get("head"):
        return "STOP: human merge-head-changed"
    return "DONE"

def mk(statuses, finished=None, stopped=None, base="work", verification=True):
    root = K.repo()
    plan = K.payload({"T%d" % i: ([], [{"command": "true"}]) for i in range(len(statuses))})
    if verification:
        plan["verification"] = {"skill": ".claude/skills/verify-x"}
    st, _ = K.new_run(root, plan, base_branch=base)
    st.verification = plan.get("verification")
    for t, s in zip(st.order, statuses):
        st.tasks[t]["status"] = s
    st.finished, st.stopped = finished, stopped
    return st

H = "a" * 40
cases = [
  ("in flight", mk(["proven", "running"]), None, "NEXT: conductor"),
  ("all proven, stopped normal", mk(["proven", "proven"], stopped={"reason": "no_ready_tasks"}), None, "NEXT: finish factory-conductor"),
  ("parked, stopped", mk(["proven", "parked"], stopped={"reason": "no_ready_tasks"}), None, "NEXT: finish factory-conductor"),
  ("parked, not stopped", mk(["parked", "running"]), None, "NEXT: conductor"),
  ("grant ask", mk(["proven", "pending"], stopped={"reason": "grant_ask"}), None, "STOP: human grant"),
  ("unmetered", mk(["proven", "pending"], stopped={"reason": "budget_unmetered"}), None, "NEXT: conductor factory-conductor usage"),
  ("budget stop finished", mk(["proven", "parked"], stopped={"reason": "budget_dispatches"}, finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), None, "STOP: human integration-incomplete"),
  ("unknown stop", mk(["proven"], stopped={"reason": "cosmic_ray"}), None, "STOP: unknown-stop"),
  ("budget stop", mk(["proven", "pending"], stopped={"reason": "budget_dispatches"}), None, "NEXT: finish factory-conductor"),
  ("gate off", mk(["proven"], verification=False), None, "STOP: workflow-invalid"),
  ("wrong base", mk(["proven"], base="factory/old"), None, "STOP: human wrong-base"),
  ("integration red", mk(["proven"], finished={"integration": {"passed": False, "head": H}, "pushed": False, "pr": False}), None, "STOP: human integration_red"),
  ("finished before push", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": False, "pr": False}), None, "NEXT: finish factory-conductor --retry-remote"),
  ("finished with park", mk(["proven", "parked"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), None, "STOP: human integration-incomplete"),
  ("pr open, not retargeted", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "OPEN", "baseRefName": "work", "headRefOid": H}, "NEXT: retarget"),
  ("retargeted, open", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "OPEN", "baseRefName": "main", "headRefOid": H}, "STOP: human merge"),
  ("merged, head moved", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "MERGED", "baseRefName": "main", "headRefOid": "b" * 40}, "STOP: human merge-head-changed"),
  ("merged", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "MERGED", "baseRefName": "main", "headRefOid": H}, "DONE"),
]
bad = 0
for name, st, pr, want in cases:
    got = check(st, "work", pr)
    ok = got.startswith(want); bad += not ok
    print("%s %-28s %s" % ("ok  " if ok else "FAIL", name, got))
# every STOP_REASONS entry has a row
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
