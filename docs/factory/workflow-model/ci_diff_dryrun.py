"""Design prototype (not shipped): which paths does a push of HEAD bring to origin?

The shipped `changed_since_default` unions the diff from the merge base of every local and
origin ref named like a default branch. A stale ref (a leftover origin/master, a stale local
main, a gitflow main behind develop) then adds files that origin already has, and the CI
check asks with no remedy (review 25 F4). "Newest merge base" fixes that but fails open: a
local main with an unpushed CI commit would drop it.

Proposal: the paths changed by the commits on HEAD that no origin default-named ref reaches
(`git log HEAD --not <origin default refs>`), merges compared with `-c` so a merge that
only brings in origin's work adds nothing. No origin default ref: every commit counts.
Run: python3 ci_diff_dryrun.py  ->  DRY_RESULT: PASS
"""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "crafting-self-prompting-loops", "assets"))
import contract_check as C  # the shipped function, for comparison only

DEFAULTS = ["main", "master", "develop"]


def proposed(root, default_branches):
    keys = {C._branch_key(b) for b in default_branches}
    r = C._git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/origin")
    if r is None or r.returncode != 0:
        return None
    refs = [ref for ref in r.stdout.decode().splitlines()
            if ref.split("/", 3)[-1] != "HEAD" and C._branch_key(ref.split("/", 3)[-1]) in keys]
    d = C._git(root, "-c", "diff.relative=false", "log", "-z", "--format=", "--name-only",
               "--no-renames", "-c", "HEAD", *(["--not"] + refs if refs else []), "--")
    if d is None or d.returncode != 0:
        return None
    cand = {p.strip("\n") for p in d.stdout.decode("utf-8", "surrogateescape").split("\0") if p.strip("\n")}
    if not refs:
        return cand
    # Review 26 F1: history keeps a path the tree no longer changes (added then removed, or
    # reverted). Keep a candidate only when its content at HEAD differs from its content at
    # every boundary commit (a commit origin has that is a parent of a commit it lacks).
    b = C._git(root, "log", "--boundary", "--format=%m %H", "HEAD", "--not", *refs)
    if b is None or b.returncode != 0:
        return None
    bounds = [l.split()[1] for l in b.stdout.decode().splitlines() if l.startswith("-")]
    def blob(rev, path):  # mode and object id: a chmod on a CI script is a change (review 27 F3)
        r = C._git(root, "ls-tree", "--full-tree", rev, "--", path)
        return r.stdout.strip() if r is not None and r.returncode == 0 else None
    return {p for p in cand if not bounds or all(blob("HEAD", p) != blob(x, p) for x in bounds)}


def g(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"})


def commit(cwd, path, text="x\n"):
    full = os.path.join(cwd, path)
    os.makedirs(os.path.dirname(full) or cwd, exist_ok=True)
    with open(full, "a") as f:
        f.write(text)
    g(cwd, "add", path); g(cwd, "commit", "-qm", path)


def setup():
    t = tempfile.mkdtemp(); o, w = os.path.join(t, "o.git"), os.path.join(t, "w")
    g(t, "init", "-q", "--bare", "-b", "main", o); g(t, "clone", "-q", o, w)
    commit(w, "a.py"); g(w, "push", "-q", "origin", "main")
    return t, o, w


CI = ".github/workflows/ci.yml"


def case_stale_origin_master():
    t, o, w = setup(); g(w, "push", "-q", "origin", "main:master")          # leftover master
    commit(w, CI); g(w, "push", "-q", "origin", "main")                    # CI lands on main
    g(w, "fetch", "-q"); g(w, "switch", "-qc", "feat/x"); commit(w, "b.py")
    return w, {"b.py"}


def case_stale_local_main():
    t, o, w = setup(); w2 = os.path.join(t, "w2"); g(t, "clone", "-q", o, w2)
    commit(w2, CI); g(w2, "push", "-q", "origin", "main")                  # upstream adds CI
    g(w, "fetch", "-q"); g(w, "switch", "-qc", "feat/x", "origin/main"); commit(w, "b.py")
    return w, {"b.py"}                                                     # local main stale


def case_gitflow():                                                        # origin/HEAD -> develop
    t, o, w = setup(); g(w, "switch", "-qc", "develop"); commit(w, CI)
    g(w, "push", "-q", "origin", "develop"); g(w, "remote", "set-head", "origin", "develop")
    g(w, "switch", "-qc", "feat/x"); commit(w, "b.py")
    return w, {"b.py"}


def case_gitflow_head_unset():                                             # default resolves to main:
    t, o, w = setup(); g(w, "switch", "-qc", "develop"); commit(w, CI)     # a PR into main carries
    g(w, "push", "-q", "origin", "develop"); g(w, "switch", "-qc", "feat/x"); commit(w, "b.py")
    return w, {CI, "b.py"}                                                 # develop's CI: ask is right


def case_add_then_remove_ci():                                             # review 26 F1
    t, o, w = setup(); g(w, "switch", "-qc", "feat/x"); commit(w, CI)
    g(w, "rm", "-q", CI); g(w, "commit", "-qm", "rm ci"); commit(w, "b.py")
    return w, {"b.py"}


def case_revert_ci_edit():
    t, o, w = setup(); commit(w, CI); g(w, "push", "-q", "origin", "main")
    g(w, "switch", "-qc", "feat/x"); commit(w, CI, "edit\n"); g(w, "revert", "--no-edit", "HEAD"); commit(w, "b.py")
    return w, {"b.py"}


def case_chmod_ci():                                                       # must stay closed
    t, o, w = setup(); commit(w, CI); g(w, "push", "-q", "origin", "main"); g(w, "switch", "-qc", "feat/x")
    g(w, "update-index", "--chmod=+x", CI); g(w, "commit", "-qm", "chmod"); commit(w, "b.py")
    return w, {CI, "b.py"}


def case_branch_deletes_ci():                                              # must stay closed
    t, o, w = setup(); g(w, "push", "-q", "origin", "main:master"); commit(w, CI); g(w, "push", "-q", "origin", "main")
    g(w, "switch", "-qc", "feat/x"); g(w, "rm", "-q", CI); g(w, "commit", "-qm", "del"); commit(w, "b.py")
    return w, {CI, "b.py"}


def case_unpushed_local_ci():                                              # must stay closed
    t, o, w = setup(); commit(w, CI)                                       # local main only
    g(w, "switch", "-qc", "feat/x"); commit(w, "b.py")
    return w, {CI, "b.py"}


def case_branch_adds_ci():
    t, o, w = setup(); g(w, "switch", "-qc", "feat/x"); commit(w, CI); commit(w, "b.py")
    return w, {CI, "b.py"}


def case_merge_brings_origin_ci():
    t, o, w = setup(); g(w, "switch", "-qc", "feat/x"); commit(w, "b.py")
    w2 = os.path.join(t, "w2"); g(t, "clone", "-q", o, w2); commit(w2, CI); g(w2, "push", "-q", "origin", "main")
    g(w, "fetch", "-q"); g(w, "merge", "-q", "--no-edit", "origin/main")
    return w, {"b.py"}


def case_merge_resolution_edits_ci():                                      # must stay closed
    t, o, w = setup(); g(w, "switch", "-qc", "feat/x"); commit(w, "b.py")
    w2 = os.path.join(t, "w2"); g(t, "clone", "-q", o, w2); commit(w2, CI); g(w2, "push", "-q", "origin", "main")
    g(w, "fetch", "-q"); g(w, "merge", "-q", "--no-commit", "origin/main")
    with open(os.path.join(w, CI), "a") as f:
        f.write("evil: 1\n")
    g(w, "add", CI); g(w, "commit", "-qm", "merge")
    return w, {CI, "b.py"}


def case_no_origin():
    t = tempfile.mkdtemp(); g(t, "init", "-q", "-b", "main"); commit(t, CI)
    g(t, "switch", "-qc", "feat/x"); commit(t, "b.py")
    return t, {CI, "b.py"}


CASES = [case_stale_origin_master, case_stale_local_main, case_gitflow, case_gitflow_head_unset,
         case_add_then_remove_ci, case_revert_ci_edit, case_chmod_ci, case_branch_deletes_ci, case_unpushed_local_ci,
         case_branch_adds_ci, case_merge_brings_origin_ci, case_merge_resolution_edits_ci, case_no_origin]

bad = 0
for c in CASES:
    w, want = c()
    d = C.detect_default_branches(w)
    old, new = C.changed_since_default(w, d), proposed(w, d)
    ok = new == want
    bad += not ok
    print("%-4s %-34s want=%s new=%s old=%s" % ("ok" if ok else "FAIL", c.__name__[5:], sorted(want), sorted(new or []), sorted(old or [])))
print("DRY_RESULT:", "PASS" if not bad else "FAIL")
sys.exit(1 if bad else 0)
