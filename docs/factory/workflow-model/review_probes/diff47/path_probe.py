import os, subprocess, sys, tempfile, time
M = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
sys.path.insert(0, M); import detached_run_dryrun as D
py = sys.executable
w = tempfile.mkdtemp(); hang = [py, "-c", "import time; time.sleep(20)"]
print("call1 full PATH:", D.next_step(w, "c1", hang, 0.3, 60), "boot", D.boot_id())
code = "import sys; sys.path.insert(0,%r); import detached_run_dryrun as D; print(D.next_step(%r,'c1',%r,0.3,60), 'boot', D.boot_id())" % (M, w, hang)
env = dict(os.environ, PATH="/usr/bin:/bin")
for i in (2, 3):
    r = subprocess.run([py, "-c", code], env=env, capture_output=True, text=True)
    print("call%d PATH=/usr/bin:/bin:" % i, r.stdout.strip(), r.stderr.strip()[-200:])
    D._BOOT.clear()
    print("call%d' full PATH:" % i, D.next_step(w, "c1", hang, 0.3, 60))
P = D.paths(w, "c1", hang); D.stop_old(P)
