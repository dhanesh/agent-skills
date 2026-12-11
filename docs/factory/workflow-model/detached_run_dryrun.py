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
TOOL_VERSION = "proto-1"  # part of the run key: a capture from another tool version is never read
RUNNER = r'''
import json, os, subprocess, sys, threading, time
cap, hb, timeout, argv = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[5:]  # argv[4]: run key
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
with open(cap + ".tmp", "w") as f:          # review 27 F5: a write error (ENOSPC) raises here,
    f.write(json.dumps(rec)); f.flush(); os.fsync(f.fileno())   # before any replace
os.replace(cap + ".tmp", cap)
stop.set()
'''


def paths(work, commit, argv):
    k = hashlib.sha256(json.dumps([TOOL_VERSION, commit, argv]).encode()).hexdigest()[:16]
    d = {n: os.path.join(work, "%s.%s" % (k, n)) for n in ("cap", "run", "hb", "lost", "seen")}
    d["key"] = "wfrun-" + k
    return d


def start(P, argv, run_timeout):
    try:
        fd = os.open(P["run"], os.O_CREAT | os.O_EXCL | os.O_WRONLY)   # the lock
    except FileExistsError:
        return False
    open(P["hb"], "w").close()                                          # fresh heartbeat
    p = subprocess.Popen([sys.executable, "-c", RUNNER, P["cap"], P["hb"], str(run_timeout), P["key"], *argv],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.write(fd, str(p.pid).encode()); os.close(fd)
    return True


def stop_old(P):
    """Review 27 F4: before a restart, kill the old runner's process group, but only when that
    pid's command line still carries this run's key (a reused pid is someone else)."""
    try:
        pid = int(open(P["run"]).read() or 0)
    except (OSError, ValueError):
        return
    r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
    if pid > 1 and P["key"] in r.stdout:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass


_BOOT = []


def boot_id():
    if _BOOT:
        return _BOOT[0]
    _BOOT.append(_read_boot_id())
    return _BOOT[0]


def _read_boot_id():
    """This boot's identity: macOS kern.bootsessionuuid, Linux boot_id, by absolute path
    so a call under cron's short PATH reads the same id (diff review 47 #1). The monotonic clock restarts
    at boot, so a stamp from another boot cannot be compared (diff review 45 #3)."""
    # kern.bootsessionuuid, not kern.boottime: a per-boot UUID the calendar clock cannot change
    # (diff review 46 #3); read once per `next` call, not on every poll
    try:  # Linux: read the file, no subprocess (/bin/cat is missing on NixOS; diff review 48 #2)
        with open("/proc/sys/kernel/random/boot_id") as f:
            v = f.read().strip()
            if v:
                return v
    except OSError:
        pass
    for cmd in (["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"],):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except OSError:
            pass
    return None


def stale(P, mtime):
    """Review 28 F2: never compare the heartbeat with the wall clock (a wake from sleep or an
    NTP step makes a live runner look dead). Record when, on the monotonic clock, this mtime
    was first seen; stale only when the same mtime is still there STALE_S later."""
    now, boot = time.monotonic(), boot_id()
    try:
        seen_mtime, seen_at, seen_boot = json.load(open(P["seen"]))
    except (OSError, ValueError):
        seen_mtime, seen_at, seen_boot = None, None, boot
    # an unknown id on either side is not a mismatch; the clock check still catches a reboot
    if seen_at is not None and ((seen_boot and boot and seen_boot != boot) or seen_at > now):
        return True                     # stamped in another boot: the runner died with it
    if seen_mtime != mtime or seen_at is None:
        json.dump([mtime, now, boot], open(P["seen"], "w"))
        return False
    return now - seen_at > STALE_S


def read_cap(P):
    """The capture, or None when it is empty, unreadable or lacks its fields (a lost run)."""
    try:
        rec = json.load(open(P["cap"]))
        return rec if "exit" in rec or rec.get("timeout") else None
    except (OSError, ValueError):
        return None


def next_step(work, commit, argv, wait_s, run_timeout):
    P = paths(work, commit, argv)
    end = time.time() + wait_s
    while True:
        if os.path.exists(P["cap"]):
            rec = read_cap(P)
            if rec is not None:
                return "TIMEOUT" if rec.get("timeout") else "DONE exit=%s" % rec["exit"]
            lost = True                                                 # a bad capture is a lost run
        elif not os.path.exists(P["run"]):
            start(P, argv, run_timeout); lost = False
        else:
            beat = P["hb"] if os.path.exists(P["hb"]) else P["run"]     # no heartbeat: the run file
            lost = stale(P, os.path.getmtime(beat))
        if lost:
            if os.path.exists(P["lost"]):
                return "STOP: human verify-loop run-lost"
            open(P["lost"], "w").close(); stop_old(P)
            for n in ("run", "cap", "hb", "seen"):
                if os.path.exists(P[n]):
                    os.remove(P[n])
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
    got = next_step(w, "c1", hang, STALE_S + 1.5, 60)                  # observe past the limit
    check("recycled pid: a fresh run replaces pid 1", str(got.startswith("WAIT pid=") and got != "WAIT pid=1"), "True")
    # 4b. an empty capture (a write lost to a full disk) is a lost run, not a crash
    w = tempfile.mkdtemp(); P = paths(w, "c1", rail); open(P["cap"], "w").close()
    check("empty capture: restarted, no crash", next_step(w, "c1", rail, 0.2, 60), "WAIT")
    # 4c. a run file with no heartbeat ages out instead of WAITing for ever
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang); open(P["run"], "w").write("999999"); os.utime(P["run"], (0, 0))
    got = next_step(w, "c1", hang, STALE_S + 1.5, 60)
    check("run file without heartbeat: restarted", str(got.startswith("WAIT pid=") and got != "WAIT pid=999999"), "True")
    # 4d. a paused runner restarted after a stale heartbeat is killed, not left racing
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang)
    next_step(w, "c1", hang, 0.3, 60); old = int(open(P["run"]).read()); os.killpg(old, signal.SIGSTOP)
    time.sleep(STALE_S + 0.5); next_step(w, "c1", hang, 0.3, 60); time.sleep(0.3)
    gone = subprocess.run(["ps", "-o", "stat=", "-p", str(old)], capture_output=True, text=True).stdout.strip()
    check("paused runner killed on restart", str(gone in ("", "Z", "Z+")), "True")
    # 4e. a clock step (heartbeat mtime an hour in the past) does not kill a live runner
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang)
    next_step(w, "c1", hang, 0.3, 60); first = open(P["run"]).read()
    os.utime(P["hb"], (time.time() - 3600, time.time() - 3600))
    next_step(w, "c1", hang, 0.1, 60); time.sleep(1.5); next_step(w, "c1", hang, 0.1, 60)
    check("clock step: live runner kept", str(open(P["run"]).read() == first and not os.path.exists(P["lost"])), "True")
    # 4f. a stamp from an earlier boot (monotonic clock restarted) is lost at once, not WAIT for ever
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang)
    open(P["run"], "w").write("999999"); open(P["hb"], "w").close()
    # a stamp 1 s old on the monotonic clock: only the boot id can mark it lost (diff review 46 #2)
    json.dump([os.path.getmtime(P["hb"]), time.monotonic() - 1, "an earlier boot"], open(P["seen"], "w"))
    got = next_step(w, "c1", hang, 0.5, 60)
    check("stamp from an earlier boot: restarted", str(got.startswith("WAIT pid=") and got != "WAIT pid=999999"), "True")
    # 4g. no boot id on either side, stamp ahead of the clock (a reboot): lost by the clock check
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang)
    open(P["run"], "w").write("999999"); open(P["hb"], "w").close()
    json.dump([os.path.getmtime(P["hb"]), time.monotonic() + 1000, None], open(P["seen"], "w"))
    got = next_step(w, "c1", hang, 0.5, 60)
    check("stamp ahead of the clock: restarted", str(got.startswith("WAIT pid=") and got != "WAIT pid=999999"), "True")
    # 4h. a stamp with an unknown boot id and a sane time is not a mismatch (cron PATH case)
    w = tempfile.mkdtemp(); P = paths(w, "c1", hang)
    next_step(w, "c1", hang, 0.3, 60); first = open(P["run"]).read()
    json.dump([os.path.getmtime(P["hb"]), time.monotonic(), None], open(P["seen"], "w"))
    next_step(w, "c1", hang, 0.1, 60)
    check("unknown boot id is not a new boot", str(open(P["run"]).read() == first), "True")
    os.killpg(int(first), signal.SIGKILL)   # the runner this row started
    # 4i. the boot id is readable under cron's short PATH (diff review 48 #1)
    code = ("import importlib.util as u; s = u.spec_from_file_location('m', %r); m = u.module_from_spec(s); "
            "s.loader.exec_module(m); print(m._read_boot_id())" % os.path.abspath(__file__))   # this very file
    r = subprocess.run([py, "-c", code], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    check("boot id under cron PATH", str(r.stdout.strip() not in ("", "None")), "True")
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
