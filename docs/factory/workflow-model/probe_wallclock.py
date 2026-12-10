import os, sys
import os; R=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, R+"/docs/factory/workflow-model")
sys.path.insert(0, R+"/factory-conductor/assets")
import conductor as C, conductor_testkit as K
import done_checks_dryrun as D  # runs its own cases on import
root = K.repo()
plan = K.payload({"T0": ([], [{"command": "true"}]), "T1": ([], [{"command": "true"}])})
plan["verification"] = {"skill": ".claude/skills/verify-x"}
st, _ = K.new_run(root, plan, base_branch="work", budget={"wall_clock_min": 0})
st.verification = plan["verification"]
for t in st.order: st.tasks[t]["status"] = "proven"
st.save()
print("check_stop with every task proven:", C.check_stop(st))
H="a"*40
st.stopped = {"reason": C.check_stop(st)}
st.finished = {"integration": {"passed": True, "head": H}, "pushed": True, "pr": True}
print("workflow line (R27 as prototyped):", D.check(st, "work", None))
# integration skipped because the grant asked at finish
st.stopped = {"reason": "grant_ask"}
st.finished = {"integration": {"passed": False, "skipped": "GATE: ASK reason=expired", "head": H, "runs": []}, "pushed": False, "pr": False}
print("finish skipped by grant_ask ->", D.check(st, "work", None), "| conductor stop:", C._integration_stop(st.finished["integration"]))
# push asked (ci-config) after a green integration
st.stopped = {"reason": "no_ready_tasks"}
st.finished = {"integration": {"passed": True, "head": H}, "pushed": False, "pr": False}
print("push GATE: ASK ci-config ->", D.check(st, "work", None), "(same line after every retry)")
