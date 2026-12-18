import sys, os, time, tempfile
sys.dont_write_bytecode = True
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
import detached_run_dryrun as D
hang = [sys.executable, "-c", "import time; time.sleep(30)"]
def case_4e():
    w = tempfile.mkdtemp(); P = D.paths(w, "c1", hang)
    D.next_step(w, "c1", hang, 0.3, 60); first = open(P["run"]).read()
    os.utime(P["hb"], (time.time() - 3600, time.time() - 3600))
    D.next_step(w, "c1", hang, 0.1, 60); time.sleep(1.5); D.next_step(w, "c1", hang, 0.1, 60)
    return open(P["run"]).read() == first and not os.path.exists(P["lost"])
print("new rule 4e:", case_4e())
D.stale = lambda P, m: time.time() - m > D.STALE_S
print("wall-clock mutant 4e:", case_4e())
