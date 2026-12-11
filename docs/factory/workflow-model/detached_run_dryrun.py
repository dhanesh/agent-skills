"""Design prototype (not shipped): a `next` that the shell tool kills still moves forward.

`next` starts each long run (rail, id listing, plant) as a detached process in its own
session that writes its capture when it ends, then waits at most WAIT_S. If the run has not
ended, `next` prints `WAIT: <step> <argv> pid=<n>` and exits 0; the next call reads the
capture, or waits again. Killing `next` (even its whole process group, as a shell tool's
timeout does) does not kill the run. R11's per-run timeout still bounds the run: the
runner kills it and records a timeout capture.
Run: python3 detached_run_dryrun.py  ->  DRY_RESULT: PASS
"""
import json, os, signal, subprocess, sys, tempfile, time

RUNNER = r'''
import json, subprocess, sys, time
cap, timeout, argv = sys.argv[1], float(sys.argv[2]), sys.argv[3:]
t = time.time()
try:
    p = subprocess.run(argv, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
    rec = {"argv": argv, "exit": p.returncode, "secs": round(time.time() - t, 2)}
except subprocess.TimeoutExpired:
    rec = {"argv": argv, "exit": None, "timeout": True, "secs": round(time.time() - t, 2)}
open(cap + ".tmp", "w").write(json.dumps(rec)); __import__("os").replace(cap + ".tmp", cap)
'''


def next_step(work, argv, wait_s, run_timeout):
    cap, pidf = os.path.join(work, "cap.json"), os.path.join(work, "run.pid")
    if os.path.exists(cap):
        rec = json.load(open(cap))
        return "TIMEOUT" if rec.get("timeout") else ("DONE exit=%s" % rec["exit"])
    if not os.path.exists(pidf):
        p = subprocess.Popen([sys.executable, "-c", RUNNER, cap, str(run_timeout), *argv],
                             start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        open(pidf, "w").write(str(p.pid))
    end = time.time() + wait_s
    while time.time() < end:
        if os.path.exists(cap):
            return next_step(work, argv, 0, run_timeout)
        time.sleep(0.05)
    return "WAIT pid=%s" % open(pidf).read()


def call_killed(work, argv, kill_after, run_timeout):
    """Run next_step in a child process group and SIGKILL the group, as a shell timeout does."""
    code = "import sys; sys.path.insert(0, %r); import detached_run_dryrun as D; print(D.next_step(%r, %r, 999, %r))" % (
        os.path.dirname(os.path.abspath(__file__)), work, argv, run_timeout)
    p = subprocess.Popen([sys.executable, "-c", code], start_new_session=True,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    time.sleep(kill_after)
    os.killpg(p.pid, signal.SIGKILL); p.wait()


if __name__ == "__main__":
    bad = 0
    def check(name, got, want):
        global bad
        ok = got.startswith(want); bad += not ok
        print("%-4s %-46s %s" % ("ok" if ok else "FAIL", name, got))

    w = tempfile.mkdtemp(); rail = [sys.executable, "-c", "import time; time.sleep(2)"]
    call_killed(w, rail, 0.5, 60)                                    # killed by the "shell"
    check("killed call: a later call waits", next_step(w, rail, 0.2, 60), "WAIT")
    time.sleep(2.2)
    check("killed call: the run still finished", next_step(w, rail, 0.2, 60), "DONE exit=0")

    w = tempfile.mkdtemp()
    check("fast run finishes inside one call", next_step(w, [sys.executable, "-c", "pass"], 5, 60), "DONE exit=0")

    w = tempfile.mkdtemp(); hang = [sys.executable, "-c", "import time; time.sleep(30)"]
    check("hung run: waits first", next_step(w, hang, 0.2, 1), "WAIT")
    time.sleep(1.8)
    check("hung run: R11 timeout recorded", next_step(w, hang, 0.2, 1), "TIMEOUT")
    print("DRY_RESULT:", "PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
