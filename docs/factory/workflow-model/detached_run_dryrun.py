"""Design prototype (not shipped): a `next` that the shell tool kills still moves forward.

`next` starts each long run (rail, id listing, plant) as a detached process in its own
session, keyed by commit and argv, then waits at most WAIT_S. The runner writes its capture
when it ends and touches a heartbeat file every second while it runs. A run file made with
O_EXCL is the lock, so two racing `next` calls start one run (review 26 F5). Liveness is the
heartbeat's age, not the pid, because a pid is reused after a reboot (review 26 F2). A run
whose heartbeat is older than STALE_S with no capture is lost: `next` starts it once more,
and a second loss gives `STOP: human <step> run-lost`. R11's per-run timeout still bounds a
hung run, which records a timeout capture.
Run: python3 detached_run_dryrun.py  ->  DRY_RESULT: PASS
"""
import hashlib, json, os, signal, subprocess, sys, tempfile, threading, time

STALE_S = 3.0
RUNNER = r'''
import json, os, subprocess, sys, threading, time
cap, hb, timeout, argv = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4:]
stop = threading.Event()
def beat():
    while not stop.is_set():
        open(hb, "w").close(); os.utime(hb, None); stop.wait(1.0)
threading.Thread(target=beat, daemon=True).start()
t = time.time()
try:
    p = subprocess.run(argv, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    rec = {"argv": argv, "exit": p.returncode, "secs": round(time.time() - t, 2)}
except subprocess.TimeoutExpired:
    rec = {"argv": argv, "exit": None, "timeout": True}
open(cap + ".tmp", "w").write(json.dumps(rec)); os.replace(cap + ".tmp", cap)
stop.set()
'''


def paths(work, commit, argv):
    k = hashlib.sha256(json.dumps([commit, argv]).encode()).hexdigest()[:16]
    return {n: os.path.join(work, "%s.%s" % (k, n)) for n in ("cap", "run", "hb", "lost")}


def start(P, argv, run_timeout):
    try:
        fd = os.open(P["run"], os.O_CREAT | os.O_EXCL | os.O_WRONLY)   # the lock
    except FileExistsError:
        return False
    open(P["hb"], "w").close()                                          # fresh heartbeat
    p = subprocess.Popen([sys.executable, "-c", RUNNER, P["cap"], P["hb"], str(run_timeout), *argv],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.write(fd, str(p.pid).encode()); os.close(fd)
    return True


def next_step(work, commit, argv, wait_s, run_timeout):
    P = paths(work, commit, argv)
    end = time.time() + wait_s
    while True:
        if os.path.exists(P["cap"]):
            rec = json.load(open(P["cap"]))
            return "TIMEOUT" if rec.get("timeout") else "DONE exit=%s" % rec["exit"]
        if not os.path.exists(P["run"]):
            start(P, argv, run_timeout)
        elif os.path.exists(P["hb"]) and time.time() - os.path.getmtime(P["hb"]) > STALE_S:
            if os.path.exists(P["lost"]):
                return "STOP: human verify-loop run-lost"
            open(P["lost"], "w").close(); os.remove(P["run"])           # start it once more
            continue
        if time.time() >= end:
            return "WAIT pid=%s" % open(P["run"]).read()
        time.sleep(0.05)


if __name__ == "__main__":
    bad = 0
    def check(name, got, want):
        global bad
        ok = got.startswith(want); bad += not ok
        print("%-4s %-50s %s" % ("ok" if ok else "FAIL", name, got))
    py = sys.executable

    # 1. the shell kills `next` and its group; the run survives
    w = tempfile.mkdtemp(); rail = [py, "-c", "import time; time.sleep(2)"]
    code = "import sys; sys.path.insert(0, %r); import detached_run_dryrun as D; D.next_step(%r, 'c1', %r, 999, 60)" % (os.getcwd(), w, rail)
    p = subprocess.Popen([py, "-c", code], start_new_session=True); time.sleep(0.5); os.killpg(p.pid, signal.SIGKILL); p.wait()
    check("killed call: a later call waits", next_step(w, "c1", rail, 0.2, 60), "WAIT")
    time.sleep(2.2)
    check("killed call: the run still finished", next_step(w, "c1", rail, 0.2, 60), "DONE exit=0")
    # 2. a new commit is a new run, not the old capture
    check("new commit does not reuse the capture", next_step(w, "c2", rail, 0.2, 60), "WAIT")
    # 3. the runner dies (OOM, reboot): rerun once, then run-lost; never WAIT for ever
    w = tempfile.mkdtemp(); hang = [py, "-c", "import time; time.sleep(30)"]
    def kill_runner():
        P = paths(w, "c1", hang); pid = int(open(P["run"]).read()); os.killpg(pid, signal.SIGKILL)
    next_step(w, "c1", hang, 0.3, 60); kill_runner(); time.sleep(STALE_S + 0.5)
    check("dead runner: restarted once", next_step(w, "c1", hang, 0.3, 60), "WAIT")
    kill_runner(); time.sleep(STALE_S + 0.5)
    check("dead runner twice: run-lost", next_step(w, "c1", hang, 0.3, 60), "STOP: human verify-loop run-lost")
    # 4. a recycled pid (pid 1 is alive) does not keep a dead run waiting
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang)
    open(P["run"], "w").write("1"); open(P["hb"], "w").close(); os.utime(P["hb"], (0, 0))
    check("recycled pid: heartbeat age decides", next_step(w, "c1", hang, 0.3, 60), "WAIT pid=")
    check("  and it is a fresh run, not pid 1", str(next_step(w, "c1", hang, 0.1, 60) != "WAIT pid=1"), "True")
    # 5. two racing calls start one run
    w = tempfile.mkdtemp(); out = []
    ts = [threading.Thread(target=lambda: out.append(next_step(w, "c1", rail, 0.3, 60))) for _ in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    check("racing calls share one run", str(len(set(out)) == 1 and all(o.startswith("WAIT") for o in out)), "True")
    # 6. a hung run hits R11's timeout
    w = tempfile.mkdtemp()
    next_step(w, "c1", hang, 0.2, 1); time.sleep(1.8)
    check("hung run: R11 timeout recorded", next_step(w, "c1", hang, 0.2, 1), "TIMEOUT")
    print("DRY_RESULT:", "PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
