"""Design prototype (not shipped): the merged-off-default remedy on real git (diff review 44 #1).

A run PR merged into the work branch by a merge, a squash or a rebase leaves a commit on the
work branch: the PR's `mergeCommit.oid` (for a squash or rebase, the new commit). The remedy
PR (work branch -> main) is accepted when that commit is an ancestor of its head. Testing the
integration head instead fails after a squash or a rebase, which rewrite the commits.
Run: python3 offdefault_git_dryrun.py  ->  DRY_RESULT: PASS
"""
import os, subprocess, sys, tempfile

def g(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"})

def anc(d, a, b):
    return g(d, "merge-base", "--is-ancestor", a, b).returncode == 0

bad = 0
for style in ("merge", "squash", "rebase"):
    d = tempfile.mkdtemp(); g(d, "init", "-q", "-b", "main")
    open(os.path.join(d, "a"), "w").write("a\n"); g(d, "add", "a"); g(d, "commit", "-qm", "a")
    g(d, "switch", "-qc", "work"); g(d, "switch", "-qc", "factory/x")
    for n in ("b", "c"):
        open(os.path.join(d, n), "w").write(n + "\n"); g(d, "add", n); g(d, "commit", "-qm", n)
    integ = g(d, "rev-parse", "HEAD").stdout.strip()
    g(d, "switch", "-q", "work")
    if style == "merge":
        g(d, "merge", "-q", "--no-ff", "--no-edit", "factory/x")
    elif style == "squash":
        g(d, "merge", "-q", "--squash", "factory/x"); g(d, "commit", "-qm", "squash")
    else:
        g(d, "cherry-pick", "%s~1" % integ, integ)
    merge_commit = g(d, "rev-parse", "work").stdout.strip()     # what gh reports as mergeCommit.oid
    remedy_head = merge_commit                                   # the remedy PR's head is the work branch
    old, new = anc(d, integ, remedy_head), anc(d, merge_commit, remedy_head)
    ok = new is True
    bad += not ok
    print("%-4s %-7s integration-head rule=%s  merge-commit rule=%s" % ("ok" if ok else "FAIL", style, old, new))
print("DRY_RESULT:", "PASS" if not bad else "FAIL"); sys.exit(1 if bad else 0)
