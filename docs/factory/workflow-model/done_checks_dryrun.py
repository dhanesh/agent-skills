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
        return "STOP: evidence-gate-off"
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
    if integ.get("skipped"):
        # the gate asked and nothing ran: not red (conductor _integration_stop -> grant_ask)
        return "STOP: human grant-lapsed (renew the grant, then finish --retry-remote)"
    if not integ.get("passed"):
        return "STOP: human integration_red"
    # incomplete is judged from task statuses only: a wall-clock stop after the last
    # merge (check_stop tests the clock before no_ready_tasks) is not a defect
    if parked or open_:
        return "STOP: human integration-incomplete %s" % " ".join(parked + open_)
    if not (fin.get("pushed") and fin.get("pr")):
        return remote_line(st)
    if pr is None:
        return "NEXT: retarget gh pr edit --base <default>"
    if pr.get("baseRefName") != "main":
        return "NEXT: retarget gh pr edit --base main"
    if pr.get("state") != "MERGED":
        return "STOP: human merge"
    if pr.get("headRefOid") != integ.get("head"):
        return "STOP: human merge-head-changed"
    return "DONE"

def remote_line(st):
    """Read the run log for why the push or PR is pending (conductor SKILL: retry once)."""
    events = []
    if os.path.exists(st.log_path):
        events = [json.loads(l) for l in open(st.log_path) if l.strip()]
    fails = 0
    for e in events:
        ev = e.get("event")
        if ev == "push_refused":
            return "STOP: human push-refused (the run branch moved since integration)"
        if ev == "gate" and e.get("ok") is False and e.get("action") in ("push_branch", "open_pr"):
            return "STOP: human grant (%s not covered)" % e["action"]
        if ev in ("push", "pr") and e.get("returncode") not in (0, None):
            fails += 1
    if fails >= 2:
        return "STOP: human push (the remote step failed after one retry)"
    return "NEXT: finish factory-conductor --retry-remote"

def mk(statuses, finished=None, stopped=None, base="work", verification=True, events=None):
    root = K.repo()
    plan = K.payload({"T%d" % i: ([], [{"command": "true"}]) for i in range(len(statuses))})
    if verification:
        plan["verification"] = {"skill": ".claude/skills/verify-x"}
    st, _ = K.new_run(root, plan, base_branch=base)
    st.verification = plan.get("verification")
    for t, s in zip(st.order, statuses):
        st.tasks[t]["status"] = s
    st.finished, st.stopped = finished, stopped
    for e in events or []:
        st.log(e.pop("event"), **e)
    return st

H = "a" * 40
F = lambda **k: dict({"integration": {"passed": True, "head": H}, "pushed": False, "pr": False}, **k)
cases = [
  ("wall clock after last merge", mk(["proven", "proven"], stopped={"reason": "budget_wall_clock"}, finished=F(pushed=True, pr=True)), None, "NEXT: retarget"),
  ("integration skipped (grant)", mk(["proven"], stopped={"reason": "grant_ask"}, finished=F(integration={"passed": False, "skipped": True})), None, "STOP: human grant-lapsed"),
  ("push failed once", mk(["proven"], finished=F(), events=[{"event": "push", "returncode": 1}]), None, "NEXT: finish factory-conductor --retry-remote"),
  ("push failed after retry", mk(["proven"], finished=F(), events=[{"event": "push", "returncode": 1}, {"event": "push", "returncode": 1}]), None, "STOP: human push"),
  ("push refused", mk(["proven"], finished=F(), events=[{"event": "push_refused", "reason": "moved"}]), None, "STOP: human push-refused"),
  ("push gate asked", mk(["proven"], finished=F(), events=[{"event": "gate", "action": "push_branch", "ok": False}]), None, "STOP: human grant"),
  ("in flight", mk(["proven", "running"]), None, "NEXT: conductor"),
  ("all proven, stopped normal", mk(["proven", "proven"], stopped={"reason": "no_ready_tasks"}), None, "NEXT: finish factory-conductor"),
  ("parked, stopped", mk(["proven", "parked"], stopped={"reason": "no_ready_tasks"}), None, "NEXT: finish factory-conductor"),
  ("parked, not stopped", mk(["parked", "running"]), None, "NEXT: conductor"),
  ("grant ask", mk(["proven", "pending"], stopped={"reason": "grant_ask"}), None, "STOP: human grant"),
  ("unmetered", mk(["proven", "pending"], stopped={"reason": "budget_unmetered"}), None, "NEXT: conductor factory-conductor usage"),
  ("budget stop finished", mk(["proven", "parked"], stopped={"reason": "budget_dispatches"}, finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), None, "STOP: human integration-incomplete"),
  ("unknown stop", mk(["proven"], stopped={"reason": "cosmic_ray"}), None, "STOP: unknown-stop"),
  ("budget stop", mk(["proven", "pending"], stopped={"reason": "budget_dispatches"}), None, "NEXT: finish factory-conductor"),
  ("gate off", mk(["proven"], verification=False), None, "STOP: evidence-gate-off"),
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
