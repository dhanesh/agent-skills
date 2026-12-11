"""Design prototype (not shipped, not run by the gate) of workflow.py's post-grant done-checks (spec R3/R27), run on real conductor states."""
import os, sys, json
A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "factory-conductor", "assets")
sys.path.insert(0, A)
import conductor as C, conductor_testkit as K

# Before finish, per factory-conductor SKILL.md "Ending the run": finish on any stop but these two.
BEFORE_FINISH = {"grant_ask": "STOP: human grant",
                 "budget_unmetered": "NEXT: conductor factory-conductor usage"}

def check(st, work_branch, pr=None, grant_live=False, reruns=None, work_pr=None, run_head="h"):
    """Return the one line `next` prints from the conductor step onward."""
    if not st.verification:
        return "STOP: evidence-gate-off"
    if st.base_branch != work_branch:
        return "STOP: human wrong-base %s" % st.base_branch
    tasks = [st.tasks[t] for t in st.order]
    # spec R3: a task parked no-commits is re-run on the run branch head at the conductor
    # step once the run stops, before NEXT: finish; its result is stored in the workflow
    # file as an observation (not a capture), so a tool update later does not lose it
    # diff review 44 #2: a result counts only for this run, this task and this run-branch
    # head, so a restart (a new run id) or a new head re-runs the task
    # the head is the commit the re-run checked out, recorded before it starts; after finish it
    # is compared with the run-result's integration head, never with a live branch ref, which
    # `gh pr merge --delete-branch` removes (diff review 45 #2)
    head = ((st.finished or {}).get("integration") or {}).get("head") or run_head
    reruns = {k[1]: v for k, v in (reruns or {}).items() if k[0] == st.run_id and k[2] == head}
    nocommit = [t for t in st.order if st.tasks[t]["status"] == "parked" and st.tasks[t].get("park_reason") == "no-commits"]
    parked = [t for t in st.order if st.tasks[t]["status"] in ("parked", "blocked") and not (t in nocommit and reruns.get(t) is True)]
    open_ = [t for t in st.order if st.tasks[t]["status"] not in C.FINAL]
    fin = st.finished
    if not fin:
        reason = (st.stopped or {}).get("reason")
        if not reason:
            return "NEXT: conductor factory-conductor next (open: %s)" % (" ".join(open_) or "none")
        if reason not in C.STOP_REASONS:
            return "STOP: unknown-stop %s" % reason
        if reason == "grant_ask" and grant_live:
            return "NEXT: conductor factory-conductor resume (a renewed grant covers the run)"
        if reason not in BEFORE_FINISH:
            todo = [t for t in nocommit if t not in reruns]
            if todo:
                return "NEXT: conductor workflow.py rerun %s (no-commits re-run before finish)" % todo[0]
            failed = [t for t in nocommit if reruns.get(t) is False]
            if failed:
                return "STOP: human integration-incomplete %s (re-run failed; restart-run)" % " ".join(failed)
        return BEFORE_FINISH.get(reason, "NEXT: finish factory-conductor")
    integ = fin.get("integration") or {}
    if integ.get("skipped") and grant_live and remote_line(st, True).startswith("STOP"):
        return remote_line(st, True)  # a push_refused from _retry_skipped is not retryable
    if integ.get("skipped") and grant_live:
        return "NEXT: finish factory-conductor --retry-remote (a renewed grant covers it)"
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
        return remote_line(st, grant_live)
    if pr is None:
        return "NEXT: retarget gh pr edit --base <default>"
    # retarget is judged only while the PR is open (spec R3): a body or base the host or a
    # human edits after the merge must not send a merged run back (review 27 F2)
    if pr.get("state") == "OPEN" and (pr.get("baseRefName") != "main" or section(st) not in (pr.get("body") or "")):
        return "NEXT: retarget gh pr edit --base main --body-file <conductor body + how-to-run section>"
    if pr.get("state") == "OPEN" and pr.get("headRefOid") != integ.get("head"):
        return "STOP: human head-moved (the PR head is not the integration head)"
    if pr.get("state") == "MERGED" and pr.get("baseRefName") != "main":
        # review 28 F6: merged into the work branch before the retarget: the change is not on
        # the default branch and that PR can no longer be retargeted
        # the remedy is a PR from the work branch to main; `next` reads it with
        # `gh pr view <work branch>` and judges it like the run PR, except that its head must
        # contain the integration head (`git merge-base --is-ancestor`), not equal it
        w = work_pr or {}
        # diff review 44 #1: the off-default PR's mergeCommit.oid must be an ancestor of the
        # remedy PR's head (a squash or a rebase rewrites the integration head away;
        # offdefault_git_dryrun.py shows it on real git)
        if w.get("state") == "MERGED" and w.get("baseRefName") == "main" and w.get("contains_merge_commit"):
            return "DONE"
        if w.get("state") == "OPEN" and w.get("baseRefName") == "main" and w.get("contains_merge_commit"):
            return "STOP: human merge (the work-branch PR)"
        return "STOP: human merged-off-default (open a PR from %s to main)" % pr.get("baseRefName")
    if pr.get("state") == "CLOSED":
        return "STOP: human pr-closed"
    if pr.get("state") != "MERGED":
        return "STOP: human merge"
    if pr.get("headRefOid") != integ.get("head"):
        return "STOP: human merge-head-changed"
    return "DONE"

MARK = "<!-- workflow: how to run -->"

def section(st):
    """The section workflow.py writes itself (spec R3 retarget): the marker, the how-to-run
    block and every human record; the check compares the PR body with it, not the marker."""
    recs = st.__dict__.get("human_records", [])
    return MARK + "\n```sh\nmake test\n```\n" + "".join("- %s\n" % r for r in recs)

def remote_line(st, grant_live=False):
    """Read the run log for why the push or PR is pending (conductor SKILL: retry once)."""
    events = []
    if os.path.exists(st.log_path):
        events = [json.loads(l) for l in open(st.log_path) if l.strip()]
    # Only the state since the last success counts: an old refusal, branch gate or failure
    # that a later fix or success cleared must not stop the run. Push and PR count apart.
    fails = {"push": 0, "pr": 0}
    refused = branch = None
    asked = {}
    for e in events:
        ev = e.get("event")
        if ev == "push_refused":
            refused = True
        elif ev == "gate":
            act = e.get("action")
            if e.get("ok") is False:
                if "reason=branch" in str(e.get("result", "")):
                    branch = True
                elif act in ("push_branch", "open_pr"):
                    asked[act] = True
            else:
                branch = None
                asked.pop(act, None)
        elif ev in ("push", "pr"):
            if e.get("returncode") == 0:
                fails[ev] = 0
                if ev == "push":
                    refused = None
            else:  # None = timeout or OSError
                fails[ev] += 1
    if refused:
        return "STOP: human push-refused (the run branch moved since integration)"
    if branch:
        return "STOP: human wrong-checkout (check out the run branch, then finish --retry-remote)"
    for act in ("push_branch", "open_pr"):
        if asked.get(act) and not grant_live:
            return "STOP: human grant (%s not covered)" % act
    for ev in ("push", "pr"):
        if fails[ev] >= 2:
            return "STOP: human %s (failed after one retry)" % ev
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
SECTION = MARK + "\n```sh\nmake test\n```\n"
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
  ("retargeted, open", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "OPEN", "baseRefName": "main", "headRefOid": H, "body": "conductor body\n" + SECTION}, "STOP: human merge"),
  ("merged, head moved", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "MERGED", "baseRefName": "main", "headRefOid": "b" * 40, "body": "conductor body\n" + SECTION}, "STOP: human merge-head-changed"),
  ("merged", mk(["proven"], finished={"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}), {"state": "MERGED", "baseRefName": "main", "headRefOid": H, "body": "conductor body\n" + SECTION}, "DONE"),
]
cases.append(("open, head moved", mk(["proven"], finished=F(pushed=True, pr=True)),
              {"state": "OPEN", "baseRefName": "main", "headRefOid": "c" * 40, "body": "conductor body\n" + SECTION}, "STOP: human head-moved"))
cases.append(("pr closed", mk(["proven"], finished=F(pushed=True, pr=True)),
              {"state": "CLOSED", "baseRefName": "main", "headRefOid": H, "body": "conductor body\n" + SECTION}, "STOP: human pr-closed"))
cases.append(("merged, body edited after (rev27 F2)", mk(["proven"], finished=F(pushed=True, pr=True)),
              {"state": "MERGED", "baseRefName": "main", "headRefOid": H, "body": "edited"}, "DONE"))
cases.append(("merged into the work branch (rev28 F6)", mk(["proven"], finished=F(pushed=True, pr=True)),
              {"state": "MERGED", "baseRefName": "work", "headRefOid": H, "body": "x"}, "STOP: human merged-off-default"))
OFF = {"state": "MERGED", "baseRefName": "work", "headRefOid": H, "body": "x"}
for name, wpr, want in [
        ("off-default, remedy PR open", {"state": "OPEN", "baseRefName": "main", "contains_merge_commit": True}, "STOP: human merge (the work-branch PR)"),
        ("off-default, remedy PR merged", {"state": "MERGED", "baseRefName": "main", "contains_merge_commit": True}, "DONE"),
        ("off-default, remedy PR lacks the head", {"state": "MERGED", "baseRefName": "main", "contains_merge_commit": False}, "STOP: human merged-off-default")]:
    got = check(mk(["proven"], finished=F(pushed=True, pr=True)), "work", OFF, work_pr=wpr)
    print("%s %-38s %s" % ("ok  " if got.startswith(want) else "FAIL", name, got))
    assert got.startswith(want), name
cases.append(("retargeted, marker only", mk(["proven"], finished=F(pushed=True, pr=True)),
              {"state": "OPEN", "baseRefName": "main", "headRefOid": H, "body": MARK}, "NEXT: retarget"))
cases.append(("old branch gate, then fixed, one failure", mk(["proven"], finished=F(), events=[
    {"event": "gate", "action": "push_branch", "ok": False, "result": "GATE: ASK reason=branch"},
    {"event": "gate", "action": "push_branch", "ok": True}, {"event": "push", "returncode": 1}]), None, "NEXT: finish factory-conductor --retry-remote"))
cases.append(("old refusal, then a push, one PR failure", mk(["proven"], finished=F(pushed=True), events=[
    {"event": "push_refused", "reason": "moved"}, {"event": "push", "returncode": 0}, {"event": "pr", "returncode": 1}]), None, "NEXT: finish factory-conductor --retry-remote"))
cases.append(("push fail, push ok, PR fail", mk(["proven"], finished=F(pushed=True), events=[
    {"event": "push", "returncode": 1}, {"event": "push", "returncode": 0}, {"event": "pr", "returncode": 1}]), None, "NEXT: finish factory-conductor --retry-remote"))
cases.append(("PR failed twice", mk(["proven"], finished=F(pushed=True), events=[
    {"event": "pr", "returncode": 1}, {"event": "pr", "returncode": None}]), None, "STOP: human pr"))
cases.append(("retargeted, no body section", mk(["proven"], finished=F(pushed=True, pr=True)),
              {"state": "OPEN", "baseRefName": "main", "headRefOid": H, "body": "conductor body"}, "NEXT: retarget"))
cases.append(("push timed out twice", mk(["proven"], finished=F(), events=[{"event": "push", "returncode": None}, {"event": "push", "returncode": None}]), None, "STOP: human push"))
cases.append(("gate asked: branch", mk(["proven"], finished=F(), events=[{"event": "gate", "action": "push_branch", "ok": False, "result": "GATE: ASK reason=branch"}]), None, "STOP: human wrong-checkout"))
RENEW = [
  ("renewed: skipped, push refused", mk(["proven"], stopped={"reason": "grant_ask"}, finished=F(integration={"passed": False, "skipped": True}), events=[{"event": "push_refused", "reason": "moved"}]), "STOP: human push-refused"),
  ("renewed: grant_ask unfinished", mk(["proven", "pending"], stopped={"reason": "grant_ask"}), "NEXT: conductor factory-conductor resume"),
  ("renewed: integration skipped", mk(["proven"], stopped={"reason": "grant_ask"}, finished=F(integration={"passed": False, "skipped": True})), "NEXT: finish factory-conductor --retry-remote"),
  ("renewed: push gate asked", mk(["proven"], finished=F(), events=[{"event": "gate", "action": "push_branch", "ok": False}]), "NEXT: finish factory-conductor --retry-remote"),
]
bad = 0
for name, st, want in RENEW:
    got = check(st, "work", None, grant_live=True); ok = got.startswith(want); bad += not ok
    print("%s %-28s %s" % ("ok  " if ok else "FAIL", name, got))
for name, st, pr, want in cases:
    got = check(st, "work", pr)
    ok = got.startswith(want); bad += not ok
    print("%s %-28s %s" % ("ok  " if ok else "FAIL", name, got))
# The t1g happy path (review 27/28): T3 is the audit-only task, parked no-commits.
def nc(stopped=None, finished=None):
    st = mk(["proven", "proven", "parked"], stopped=stopped, finished=finished)
    st.tasks[st.order[2]]["park_reason"] = "no-commits"
    return st
NS = {"reason": "no_ready_tasks"}
FIN = {"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}
OK_PR = {"state": "MERGED", "baseRefName": "main", "headRefOid": H, "body": "conductor body\n" + SECTION}
RERUN = [
    ("t1g: stopped, re-run pending", nc(NS), None, None, "NEXT: conductor workflow.py rerun T2"),
    ("t1g: re-run passed -> finish", nc(NS), None, {"T2": True}, "NEXT: finish"),
    ("t1g: re-run failed, before push", nc(NS), None, {"T2": False}, "STOP: human integration-incomplete T2"),
    ("t1g: finished, merged -> DONE", nc(NS, FIN), OK_PR, {"T2": True}, "DONE"),
    ("t1g: finished, no re-run record", nc(NS, FIN), OK_PR, None, "STOP: human integration-incomplete T2"),
]
def keyed(st, rr, head=None):
    head = head or ((st.finished or {}).get("integration") or {}).get("head") or "h"
    return {(st.run_id, t, head): v for t, v in (rr or {}).items()}
RERUN += [
    ("restart: old run's False ignored", nc(NS), None, "OLDRUN", "NEXT: conductor workflow.py rerun T2"),
    ("new head: old True ignored", nc(NS), None, "OLDHEAD", "NEXT: conductor workflow.py rerun T2"),
]
for name, st, pr, rr, want in RERUN:
    if rr == "OLDRUN":
        rr = {("an-earlier-run", "T2", "h"): False}
    elif rr == "OLDHEAD":
        rr = keyed(st, {"T2": True}, head="an-earlier-head")
    else:
        rr = keyed(st, rr)
    got = check(st, "work", pr, reruns=rr, run_head=None if st.finished else "h")  # branch deleted after merge
    ok = got.startswith(want); bad += not ok
    print("%s %-34s %s" % ("ok  " if ok else "FAIL", name, got))
# every STOP_REASONS entry has a row
# Totality property: every random state gives exactly one line with a known prefix.
import random
rng = random.Random(7)
SR = list(C.STOP_REASONS) + ["cosmic_ray", None]
base_st = mk(["proven", "proven", "proven"])
prop_bad = 0
for _ in range(3000):
    st = base_st
    for t in st.order:
        st.tasks[t]["status"] = rng.choice(C.STATUSES)
    r = rng.choice(SR); st.stopped = {"reason": r} if r else None
    st.finished = rng.choice([None, F(), F(pushed=True, pr=True),
                              F(integration={"passed": False, "head": H}),
                              F(integration={"passed": False, "skipped": True}), {}])
    st.verification = rng.choice([None, {"skill": "v"}])
    st.base_branch = rng.choice(["work", "other"])
    pr = rng.choice([None, {}, {"state": rng.choice(["OPEN", "MERGED", "CLOSED", "DRAFT"]),
                                "baseRefName": rng.choice(["main", "work"]),
                                "headRefOid": rng.choice([H, "d" * 40, None])}])
    try:
        out = check(st, "work", pr)
    except Exception as e:
        out = "EXC %r" % e
    if "\n" in out or not out.split(" ")[0] in ("NEXT:", "STOP:", "DONE"):
        prop_bad += 1; print("PROPERTY FAIL:", out)
print("property: 3000 random states, %d without exactly one line" % prop_bad)
bad += bool(prop_bad)
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
