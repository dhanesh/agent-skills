"""Detached runs and the rail job for workflow.py (spec R3, R9, R11).

Every command `next` runs that executes repo code runs here, in a detached process in its
own session, so a shell tool that kills `next` does not kill the run. The run is keyed by
the tool version, the commit and the argv; the run file, made with O_EXCL, is the lock, so
two racing `next` calls share one run. Liveness is the heartbeat's mtime on the monotonic
clock, never the pid (a pid is reused after a reboot) and never the wall clock (a wake from
sleep or a clock step must not kill a live run). A lost run is started once more; a second
loss is `run-lost`.

The rail job (`workflow_runs.py job rail <root> <commit> <argv json>`) clones the commit
under <root>/.skill-contract/clones/, runs the rail, lists test ids from the runner's own
API (workflow_harness/), reconciles them with the rail's summary, and plants one failure
to confirm the shape. It prints one JSON line: {"result": "ok"} or {"result": <reason>}.

Standard library only; Python 3.10 or newer. Prototypes: docs/factory/workflow-model/
detached_run_dryrun.py, rail_accept_dryrun.py and id_harness_dryrun.py."""
import collections
import glob
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(HERE, "workflow_harness")
TOOL_VERSION = "workflow-runs-1"
STALE_S = 10.0
RUN_TIMEOUT = 600          # R11: one command
JOB_TIMEOUT = 3 * RUN_TIMEOUT + 120

RUNNER = r'''
import json, os, subprocess, sys, threading, time
cap, hb, timeout, cwd, argv = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[5], sys.argv[6:]
stop = threading.Event()
def beat():
    while not stop.is_set():
        open(hb, "w").close(); os.utime(hb, None); stop.wait(1.0)
threading.Thread(target=beat, daemon=True).start()
t = time.time()
try:
    p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                       stdin=subprocess.DEVNULL)
    rec = {"argv": argv, "exit": p.returncode, "stdout": p.stdout[-20000:],
           "stderr": p.stderr[-20000:], "secs": round(time.time() - t, 2)}
except subprocess.TimeoutExpired:
    rec = {"argv": argv, "exit": None, "timeout": True}
with open(cap + ".tmp", "w") as f:
    f.write(json.dumps(rec)); f.flush(); os.fsync(f.fileno())
os.replace(cap + ".tmp", cap)
stop.set()
'''


# ---------------------------------------------------------------- detached runs (R9)

def run_paths(workdir, key_parts):
    k = hashlib.sha256(json.dumps([TOOL_VERSION] + list(key_parts)).encode()).hexdigest()[:16]
    d = {n: os.path.join(workdir, "%s.%s" % (k, n)) for n in ("cap", "run", "hb", "lost", "seen")}
    d["key"] = "wfrun-" + k
    return d


def _start(P, argv, cwd, timeout):
    try:
        fd = os.open(P["run"], os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    open(P["hb"], "w").close()
    p = subprocess.Popen([sys.executable, "-c", RUNNER, P["cap"], P["hb"], str(timeout),
                          P["key"], cwd, *argv],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.write(fd, str(p.pid).encode())
    os.close(fd)
    return True


def _stop_old(P):
    """Kill the old runner's process group, but only when that pid's command line still
    carries this run's key (a reused pid is someone else)."""
    try:
        with open(P["run"]) as f:
            pid = int(f.read() or 0)
    except (OSError, ValueError):
        return
    try:                                 # no answer: never kill what may not be ours
        r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True,
                           text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return
    if pid > 1 and P["key"] in r.stdout:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass


_BOOT = []


def boot_id():
    """Read once per process."""
    if not _BOOT:
        _BOOT.append(_read_boot_id())
    return _BOOT[0]


def _read_boot_id():
    """This boot's identity: Linux boot_id read as a file, macOS kern.bootsessionuuid by the
    absolute path /usr/sbin/sysctl, so a call under cron's short PATH reads the same id."""
    try:
        with open("/proc/sys/kernel/random/boot_id") as f:
            v = f.read().strip()
            if v:
                return v
    except OSError:
        pass
    try:
        r = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"],
                           capture_output=True, text=True, timeout=10,
                           stdin=subprocess.DEVNULL)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _stale(P, mtime):
    """Stale only when the same heartbeat mtime is still there STALE_S of monotonic time after
    it was first seen; a stamp from another boot, or ahead of the clock, is stale at once; an
    unknown boot id on either side is not a mismatch."""
    now, boot = time.monotonic(), boot_id()
    try:
        with open(P["seen"]) as f:
            seen_mtime, seen_at, seen_boot = json.load(f)
    except (OSError, ValueError, TypeError):
        seen_mtime, seen_at, seen_boot = None, None, boot
    if seen_at is not None and ((seen_boot and boot and seen_boot != boot) or seen_at > now):
        return True
    if seen_mtime != mtime or seen_at is None:
        with open(P["seen"], "w") as f:
            json.dump([mtime, now, boot], f)
        return False
    return now - seen_at > STALE_S


def _read_cap(P):
    try:
        with open(P["cap"]) as f:
            rec = json.load(f)
        return rec if "exit" in rec or rec.get("timeout") else None
    except (OSError, ValueError):
        return None


def poll(workdir, key_parts, argv, cwd, wait_s, timeout):
    """Start the run if needed, wait at most wait_s, and return one of
    ("done", capture), ("timeout", capture), ("wait", pid) or ("lost", None)."""
    os.makedirs(workdir, exist_ok=True)
    P = run_paths(workdir, key_parts)
    end = time.monotonic() + wait_s
    while True:
        if os.path.exists(P["cap"]):
            rec = _read_cap(P)
            if rec is not None:
                return ("timeout" if rec.get("timeout") else "done"), rec
            lost = True                      # an empty or unreadable capture is a lost run
        elif not os.path.exists(P["run"]):
            _start(P, argv, cwd, timeout)
            lost = False
        else:
            beat = P["hb"] if os.path.exists(P["hb"]) else P["run"]
            try:
                lost = _stale(P, os.path.getmtime(beat))
            except OSError:
                lost = False                 # the runner is replacing its files right now
        if lost:
            if os.path.exists(P["lost"]):
                return "lost", None
            open(P["lost"], "w").close()
            _stop_old(P)
            for n in ("run", "cap", "hb", "seen"):
                if os.path.exists(P[n]):
                    os.remove(P[n])
            continue
        if time.monotonic() >= end:
            try:
                with open(P["run"]) as f:
                    return "wait", f.read().strip() or "none"
            except OSError:
                return "wait", "none"
        time.sleep(0.05)


def forget(workdir, key_parts):
    """Remove a run's files (clear-progress, after the human found why it died)."""
    P = run_paths(workdir, key_parts)
    for n in ("run", "cap", "hb", "seen", "lost"):
        if os.path.exists(P[n]):
            os.remove(P[n])


# ---------------------------------------------------------------- the rail job

SUMMARY = re.compile(r"^(?:Ran (\d+) tests? in|(?:#|ℹ) tests (\d+)$)", re.M)
PLANT_PY = ("class ZzWorkflowPlanted(__import__('unittest').TestCase):\n"
            "    def test_zz_workflow_planted(self):\n        self.fail('planted')\n")
PLANT_JS = ("\nprocess.getBuiltinModule('node:test').test('zz workflow planted', () => "
            "{ throw new Error('planted'); });\n")
NODE_PATTERNS = ["**/*.test.js", "**/*.test.mjs", "**/*.test.cjs", "**/*_test.js",
                 "**/*-test.js", "**/test.js", "test/**/*.js"]


def rail_summary(text):
    """The rail's own summary count: the LAST match (a test that runs a runner in a
    subprocess prints an earlier one), as a one-item list, or []."""
    return [int(a or b) for a, b in SUMMARY.findall(text)[-1:]]


def _run(cwd, argv):
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=RUN_TIMEOUT,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, ""
    return r.returncode, r.stdout + r.stderr


def kind_of(rail):
    return "unittest" if rail[1:3] == ["-m", "unittest"] else "node"


def records(clone, rail):
    """(records [(file, id, outcome)], harness count, harness ok, problem or None), from the
    runner's API, never from its printed text."""
    clone = os.path.realpath(clone)
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        if kind_of(rail) == "unittest":
            rc, _ = _run(clone, [rail[0], os.path.join(HARNESS, "ut_harness.py"), out] + rail[3:])
            if rc is None:
                return None, None, None, "timeout"
            if not os.path.getsize(out):
                return None, None, None, "unmapped harness crashed"
            with open(out) as f:
                data = json.load(f)
            recs = [(r["file"], r["id"], r["outcome"]) for r in data["recs"]]
            return recs, data["ran"], data["ok"], None
        if any(a.startswith("--test-reporter") for a in rail):
            return None, None, None, "rail-flag --test-reporter"
        # reporter flags go straight after `--test`: node reads arguments after the first
        # file pattern as script arguments, not options
        rc, _ = _run(clone, rail[:2] + [
            "--test-reporter=" + os.path.join(HARNESS, "node_reporter.mjs"),
            "--test-reporter-destination=" + out] + rail[2:])
        if rc is None:
            return None, None, None, "timeout"
        recs = []
        with open(out) as f:
            events = [json.loads(line) for line in f if line.strip()]
        for e in events:
            if e.get("kind") != "test":
                continue
            f_ = os.path.relpath(os.path.realpath(e["file"]), clone) if e.get("file") else None
            if f_ and e["name"] in (f_, e["file"], os.path.basename(f_)) and e["nesting"] == 0:
                # node's file-level result for a file that registered no test: not an id, but
                # its outcome counts (a file that throws at import is red)
                recs.append((f_, None, e["outcome"]))
                continue
            recs.append((f_, "%d:%s" % (e["nesting"], e["name"]), e["outcome"]))
        return recs, len(recs), all(r[2] != "fail" for r in recs), None
    finally:
        os.remove(out)


def listing(clone, rail):
    """(Counter of passing (file, id), problem or None), reconciled with the rail's own run
    on the same tree: count and verdict must agree, else `unmapped`."""
    recs, h_count, h_ok, problem = records(clone, rail)
    if problem:
        return None, problem
    rc, text = _run(clone, rail)
    if rc is None:
        return None, "timeout"
    s = rail_summary(text)
    ran = sum(1 for f, i, o in recs if i is not None and o in ("pass", "fail", "error", "xfail"))
    red = any(o in ("fail", "error") for f, i, o in recs)
    if ran == 0 and not red:
        return None, "zero-tests"
    if red and ran == 0:
        return None, "red"
    if len(s) != 1 or s[0] != h_count or h_ok != (rc == 0):
        return None, "unmapped harness %s/%s rail %s exit %s" % (h_count, h_ok, s, rc)
    if red or rc != 0:
        return None, "red"
    return collections.Counter((f, i) for f, i, o in recs if o == "pass" and i is not None), None


def plant_candidates(clone, kind):
    pats = ["**/test*.py"] if kind == "unittest" else NODE_PATTERNS
    seen = []
    for p in pats:
        for f in sorted(glob.glob(os.path.join(clone, p), recursive=True)):
            rel = os.path.relpath(f, clone)
            if "node_modules" not in rel.split(os.sep) and rel not in seen:
                seen.append(rel)
    return seen


def planted(path, text):
    # Before a `__main__` guard, as the spec says. Under discover a class after the guard is
    # collected too, so no rail run can tell the two apart (an equivalent mutant); the rule
    # keeps the planted file valid when the guard is the file's last statement.
    if not path.endswith(".py"):
        return text + PLANT_JS
    g = re.search(r"^if __name__ == .__main__.:", text, re.M)
    if g:
        return text[:g.start()] + PLANT_PY + "\n" + text[g.start():]
    return text + "\n\n" + PLANT_PY


def rail_check(clone, rail):
    """"ok" or the verify-loop reason, for an accepted rail in a clean tree."""
    passing, problem = listing(clone, rail)
    if problem:
        return problem
    rc0, out0 = _run(clone, rail)
    if rc0 is None:
        return "timeout"
    base = rail_summary(out0)
    if len(base) != 1:
        return "unmapped no summary line"
    credited = {f for f, i in passing}
    target = next((f for f in plant_candidates(clone, kind_of(rail)) if f in credited), None)
    if target is None:
        return "plant-not-collected"
    path = os.path.join(clone, target)
    with open(path) as f:
        orig = f.read()
    with open(path, "w") as f:
        f.write(planted(path, orig))
    try:
        rc1, out1 = _run(clone, rail)
    finally:
        with open(path, "w") as f:
            f.write(orig)
    if rc1 is None:
        return "timeout"
    if rail_summary(out1) != [base[0] + 1]:
        return "plant-not-collected"
    return "ok" if rc1 != 0 else "masked-exit"


def clean_clone(root, commit, name):
    """A clean clone of the commit under <root>/.skill-contract/clones/, where the conductor
    also clones, so a node project resolves its node_modules from the root."""
    base = os.path.join(root, ".skill-contract", "clones")
    os.makedirs(base, exist_ok=True)
    dest = os.path.join(base, name)
    if os.path.exists(dest):
        shutil.rmtree(dest)
    subprocess.run(["git", "clone", "-q", "--no-checkout", root, dest], check=True,
                   capture_output=True, stdin=subprocess.DEVNULL)
    subprocess.run(["git", "-C", dest, "checkout", "-q", "--detach", commit], check=True,
                   capture_output=True, stdin=subprocess.DEVNULL)
    return dest


def job_rail(root, commit, rail):
    name = "rail-" + hashlib.sha256(json.dumps([commit, rail]).encode()).hexdigest()[:12]
    clone = clean_clone(root, commit, name)
    try:
        return rail_check(clone, rail)
    finally:
        shutil.rmtree(clone, ignore_errors=True)


def job_listing(root, commit, rail):
    """The files that hold at least one passing id in the full rail run at the commit."""
    name = "list-" + hashlib.sha256(json.dumps([commit, rail]).encode()).hexdigest()[:12]
    clone = clean_clone(root, commit, name)
    try:
        passing, problem = listing(clone, rail)
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    if problem:
        return {"result": problem}
    return {"result": "ok", "files": sorted({f for f, i in passing})}


# ---------------------------------------------------------------- finish old-tests (R3)

# Test-shaped paths, as finish's protected rule names them (protected_tests_dryrun.py).
TEST = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*_test\.(py|go|js)|[^/]*\.test\.(js|mjs|cjs|ts)"
                  r"|tests?/.*)$")


def ids(clone, rail):
    """(Counter of passing (file, id), files credited with an id, problem or None), reconciled
    with the rail's own run like listing(), but a red run is judged id by id: its passing ids
    are returned and problem is None, except "red" when no id ran (a module setup failed),
    so a caller can count every id as lost."""
    recs, h_count, h_ok, problem = records(clone, rail)
    if problem:
        return None, None, problem
    rc, text = _run(clone, rail)
    if rc is None:
        return None, None, "timeout"
    s = rail_summary(text)
    ran = sum(1 for f, i, o in recs if i is not None and o in ("pass", "fail", "error", "xfail"))
    red = any(o in ("fail", "error") for f, i, o in recs)
    if ran == 0 and not red:
        return None, None, "zero-tests"
    if len(s) != 1 or s[0] != h_count or h_ok != (rc == 0):
        return None, None, "unmapped harness %s/%s rail %s exit %s" % (h_count, h_ok, s, rc)
    passing = collections.Counter((f, i) for f, i, o in recs if o == "pass" and i is not None)
    credited = {f for f, i, o in recs if i is not None}
    if red and not passing:
        return passing, credited, "red"
    return passing, credited, None


def product_named(path, where, credited):
    """An uncredited test-pattern file that a [where:] entry names exactly (a file, never a
    folder) and that sits under no test/tests folder: a product module such as
    test_utils.py, which is not an old test file."""
    return (path in where and path not in credited
            and not ({"test", "tests"} & set(path.split("/")[:-1])))


def tracked_at(root, commit):
    p = subprocess.run(["git", "-C", root, "ls-tree", "-r", "--name-only", commit],
                       capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
    return {x for x in p.stdout.split("\n") if x}


def old_tests(root, grant, head, rails, changes_tests, where):
    """finish's old-tests run (R3). A clean clone of the head; every file the head has and
    grant_commit lacks that is test-shaped or that a head listing credits is removed (unless
    product_named), and every old test file is checked out from grant_commit, except the
    files [changes-tests:] names. Every id that passed at grant_commit must pass there.
    Returns {"result": "ok" | "tests-lost <file::id>,..." | <problem>, "old_files": [...]}.
    The old test files: every file a grant listing of any rail credits with an id, plus every
    test-shaped file tracked at grant_commit, except product_named ones. The head listing
    runs in its own clone: run in the overlay tree it would leave bytecode caches that a
    same-size grant file checked out in the same second is then read from."""
    key = hashlib.sha256(json.dumps([grant, head, rails, changes_tests, where]).encode()
                         ).hexdigest()[:12]
    clones = []

    def clone(tag, commit):
        clones.append(clean_clone(root, commit, "ot-%s-%s" % (tag, key)))
        return clones[-1]

    try:
        g = clone("g", grant)
        before, credited = [], set()
        for rail in rails:
            passing, files, problem = ids(g, rail)
            if problem:
                return {"result": problem}
            recs, _, ok, _ = records(g, rail)
            if not ok:
                return {"result": "red at grant_commit"}
            before.append(passing)
            credited |= files
        tracked_g = tracked_at(root, grant)
        old = sorted(p for p in tracked_g | credited if p in tracked_g and (
            p in credited or (TEST.search(p) and not product_named(p, where, credited))))
        hl = clone("h", head)
        head_credited = set()
        for rail in rails:
            recs, _, _, _ = records(hl, rail)
            head_credited |= {f for f, i, o in recs or [] if i is not None and f}
        t = clone("t", head)
        for p in sorted(tracked_at(root, head) - tracked_g):
            if (TEST.search(p) or p in head_credited) and not product_named(
                    p, where, head_credited):
                os.remove(os.path.join(t, p))
        keep = [p for p in old if p not in changes_tests]
        if keep:
            subprocess.run(["git", "-C", t, "checkout", "-q", grant, "--"] + keep, check=True,
                           capture_output=True, stdin=subprocess.DEVNULL)
        lost = []
        for rail, base in zip(rails, before):
            after, _, problem = ids(t, rail)
            if problem == "red":
                after = collections.Counter()   # an old module setup failed: its ids are lost
            elif problem:
                return {"result": problem, "old_files": old}
            base = collections.Counter({k: v for k, v in base.items()
                                        if k[0] not in changes_tests})
            lost += sorted("%s::%s" % k for k in (base - after).elements())
        return {"result": "tests-lost " + ",".join(lost) if lost else "ok", "old_files": old}
    finally:
        for c in clones:
            shutil.rmtree(c, ignore_errors=True)


def job_old_tests(root, grant, head, rails, changes_tests, where):
    return old_tests(root, grant, head, rails, changes_tests, where)


GATE_CAP = 600          # factory-conductor's VERIFY_TIMEOUT
GATE_WARNS = (re.compile(r"WARN: \S+ .+ took [\d.]+ s, over 80% of the [\d.]+ s cap"),
              re.compile(r"WARN: \S+ .+ not timed: it uses a \{skill_dir\} placeholder"))
GATE_SUMMARY = re.compile(r"GATE_PLAN: (PASS|FAIL)(?: \((\d+) findings\))?")
GATE_TIME = re.compile(r"TIME: (\S+) ([\d.]+)s .*")


def gate_plan_verdict(stdout, rc):
    """pass, fail (the agent fixes the plan or the map), over-cap <task> or unmapped ...
    from gate-plan --time output. A command's exit is not judged: gate-plan clones outside
    the repository, and verify-loop already proved the rail green."""
    lines = stdout.splitlines()
    last = next((l for l in reversed(lines) if l.startswith("GATE_PLAN: ")), None)
    m = GATE_SUMMARY.fullmatch(last) if last else None
    if rc not in (0, 1) or not m:
        return "unmapped gate-plan exit=%d" % rc
    verdict, count = m.group(1), m.group(2)
    if (verdict == "PASS") != (rc == 0):
        return "unmapped gate-plan exit=%d" % rc
    findings = [l for l in lines if l.startswith(("WARN: ", "FAIL: "))]
    if count is not None and int(count) != len(findings):
        return "unmapped gate-plan findings %d/%s" % (len(findings), count)
    for l in lines:
        t = GATE_TIME.fullmatch(l)
        if t and (l.endswith("(stopped at the cap)") or float(t.group(2)) > GATE_CAP):
            return "over-cap %s" % t.group(1)
    fails = [l for l in findings if l.startswith("FAIL: ")]
    for l in fails:
        if " did not finish inside " in l:
            return "over-cap %s" % l.split()[1]
    for l in findings:
        if l.startswith("WARN: ") and not any(r.fullmatch(l) for r in GATE_WARNS):
            return "unmapped %s" % l[:120]
    if verdict == "FAIL" and not fails:
        return "unmapped gate-plan FAIL with no FAIL line"
    if verdict == "PASS" and fails:
        return "unmapped gate-plan PASS with a FAIL line"
    return "fail" if fails else "pass"


_CHECKED_TIME_RE = re.compile(r"^TIME: - [0-9.]+s .* \(exit (-?[0-9]+)\)")


def run_checked(root, forge, checked):
    """R17 c32: each decision's [checked: <argv>] command, one gate-plan --time --cmd call
    each (its clone, cap and command rule). gate-plan prints a command's exit but does not
    judge it; here a non-zero exit, or no exit at all (a timeout or a refused command),
    fails the decision. ([CHECKED: lines], first failing [id, argv, why] or None)."""
    lines, bad = [], None
    for did, raw in checked:
        q = subprocess.run([sys.executable, forge, "gate-plan", "--root", root, "--time",
                            "--cmd", raw], cwd=root, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=JOB_TIMEOUT)
        codes = [m.group(1) for m in map(_CHECKED_TIME_RE.match, q.stdout.splitlines()) if m]
        why = ("exit %s" % codes[0]) if len(codes) == 1 else (
            "no exit (gate-plan exit %d)" % q.returncode)
        lines.append("CHECKED: %s %s %s" % (did, why, raw))
        if bad is None and why != "exit 0":
            bad = [did, raw, ("exited %s" % codes[0]) if len(codes) == 1
                   else "gave no exit code (gate-plan exit %d)" % q.returncode]
    return lines, bad


def with_checked(doc, root, forge, checked):
    """Run the checked commands after a passing gate-plan; a failing one fails the step."""
    if doc.get("verdict") != "pass" or not checked:
        return doc
    lines, bad = run_checked(root, forge, checked)
    doc["stdout"] = (doc["stdout"] + "\n".join(lines) + "\n")[-12000:]
    if bad:
        doc["verdict"], doc["checked_fail"] = "fail", bad
    return doc


def job_gate_plan(root, forge, plan, checked=()):
    p = subprocess.run([sys.executable, forge, "gate-plan", plan, "--root", root, "--time"],
                       cwd=root, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       timeout=JOB_TIMEOUT)
    verdict = gate_plan_verdict(p.stdout, p.returncode)
    doc = {"result": "ok" if verdict in ("pass", "fail") else verdict, "verdict": verdict,
           "stdout": p.stdout[-12000:]}
    return with_checked(doc, root, forge, checked)


def job_gate_plan_intake(root, forge, plan, cmds, checked=()):
    """The static gate-plan on the plan, then --time --cmd on each approved command
    (gate-plan refuses --time on an intake or idea plan). Both verdicts must pass."""
    p = subprocess.run([sys.executable, forge, "gate-plan", plan, "--root", root], cwd=root,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       timeout=JOB_TIMEOUT)
    verdict = gate_plan_verdict(p.stdout, p.returncode)
    stdout = p.stdout
    if verdict == "pass" and cmds:
        argv = [sys.executable, forge, "gate-plan", "--root", root, "--time"]
        for c in cmds:
            argv += ["--cmd", c]
        q = subprocess.run(argv, cwd=root, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=JOB_TIMEOUT)
        verdict = gate_plan_verdict(q.stdout, q.returncode)
        stdout += q.stdout
    return with_checked({"result": "ok" if verdict in ("pass", "fail") else verdict,
                         "verdict": verdict, "stdout": stdout[-12000:]}, root, forge, checked)


def job_no_commits(root, head, steps, conductor_path):
    """R3: re-run a task parked no-commits: its pinned verify steps, through the conductor's
    own step runner (so its no-tests and skill-shadow rules hold), in a clean clone of the
    run branch head. "ok" when every step passes."""
    spec = importlib.util.spec_from_file_location("_wf_runs_conductor", conductor_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    name = "nc-" + hashlib.sha256(json.dumps([head, steps]).encode()).hexdigest()[:12]
    clone = clean_clone(root, head, name)
    try:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            runs = mod._run_steps("no-commits", steps, clone, quiet=True)
    finally:
        shutil.rmtree(clone, ignore_errors=True)
    out = [{"command": step.get("command"), "ok": bool(r.get("ok"))}
           for step, r in zip(steps, runs)]
    bad = [r for r in out if not r["ok"]]
    if len(runs) != len(steps) or not steps:
        return {"result": "failed no steps ran", "runs": out}
    if bad:
        return {"result": "failed " + " ".join(str(a) for a in bad[0]["command"])[:200],
                "runs": out}
    return {"result": "ok", "runs": out}


def main(argv):
    if len(argv) == 6 and argv[0] == "job" and argv[1] == "no-commits":
        print(json.dumps(job_no_commits(argv[2], argv[3], json.loads(argv[4]), argv[5])))
        return 0
    if len(argv) == 5 and argv[0] == "job" and argv[1] == "rail":
        print(json.dumps({"result": job_rail(argv[2], argv[3], json.loads(argv[4]))}))
        return 0
    if len(argv) == 7 and argv[0] == "job" and argv[1] == "gate-plan-intake":
        print(json.dumps(job_gate_plan_intake(argv[2], argv[3], argv[4], json.loads(argv[5]),
                                              json.loads(argv[6]))))
        return 0
    if len(argv) == 6 and argv[0] == "job" and argv[1] == "gate-plan":
        print(json.dumps(job_gate_plan(argv[2], argv[3], argv[4], json.loads(argv[5]))))
        return 0
    if len(argv) == 5 and argv[0] == "job" and argv[1] == "listing":
        print(json.dumps(job_listing(argv[2], argv[3], json.loads(argv[4]))))
        return 0
    if len(argv) == 8 and argv[0] == "job" and argv[1] == "old-tests":
        print(json.dumps(job_old_tests(argv[2], argv[3], argv[4], json.loads(argv[5]),
                                       json.loads(argv[6]), json.loads(argv[7]))))
        return 0
    print("usage: workflow_runs.py job rail|listing <root> <commit> <argv json>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
