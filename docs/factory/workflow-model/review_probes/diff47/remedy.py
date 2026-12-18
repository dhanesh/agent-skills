import os, sys, tempfile, json, time
M = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))); sys.path.insert(0, M); import detached_run_dryrun as D
py=sys.executable; w=tempfile.mkdtemp(); hang=[py,"-c","import time; time.sleep(20)"]; P=D.paths(w,"c1",hang)
D.next_step(w,"c1",hang,0.2,60)
for i in range(2):  # two other-boot stamps -> run-lost
    json.dump([os.path.getmtime(P["hb"]), time.monotonic()-1, "other"], open(P["seen"],"w")); r=D.next_step(w,"c1",hang,0.2,60)
print("after 2 losses:", r)
D.stop_old(P)
for n in ("run","cap","hb","seen","lost"):  # clear-progress
    if os.path.exists(P[n]): os.remove(P[n])
r=D.next_step(w,"c1",hang,0.3,60); print("after clear-progress:", r)
time.sleep(1.2); print("again:", D.next_step(w,"c1",hang,0.3,60)); D.stop_old(P)
