#!/usr/bin/env python3
"""Check the workflow-file spec's two Lean models (R12). Stdlib only.

Usage: check_lean.py [--self-test]

It compiles FactoryPlan.lean and WorkflowModel.lean with `lean` (the toolchain in
lean-toolchain, through elan when it is installed). It fails when:
  - a file does not compile, or `lean` prints any warning (Lean only warns on `sorry`);
  - a file holds `sorry`, `admit` or an `axiom` declaration (a proof by assumption);
  - a theorem that R12 names is gone, so a property cannot disappear without notice.

Output: one `LEAN: <file> ok` or `LEAN: <file> FAIL <why>` line per file, then
`LEAN_RESULT: PASS` or `LEAN_RESULT: FAIL`. Exit 0 on PASS, 1 on FAIL, 2 when `lean` is
not installed. `--self-test` plants a `sorry`, a warning and a missing theorem in temporary
copies and checks that each one fails.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# R12's properties, one theorem each.
REQUIRED = {
    "FactoryPlan.lean": (
        "feature_valid",                 # the R3 template reaches the delivery goal
        "feature_every_step_needed",     # every step is needed in a bare repo
        "ready_repo_skips_loop_and_net",  # loop and net cost nothing in a ready repo
        "templateI5_invalid", "templateI6_invalid",   # the earlier templates cannot
        "no_retarget_not_delivered",     # retarget carries the change to the default branch
        "waived_run_valid", "waived_run_not_full_goal",  # a waiver reaches only its goal
        "waiver_after_grant_invalid",    # a waiver after the grant is impossible
        "ci_change_present_stop",        # a CI change on the run's branch blocks
        "net_needs_suite_in_plan",       # a plan that does not run the tests blocks
        "stale_skills_stop", "not_ignored_stop", "run_branch_taken_stop",
        "no_fresh_agents_stop",
    ),
    "WorkflowModel.lean": (
        "gates_preserved", "verdict_refused", "verdict_tampered",
        "next_prefix_has_evidence", "done_means_gates_have_evidence",
        "gates_preserved_stricter",
    ),
}
FORBIDDEN = re.compile(r"\b(sorry|admit)\b|^\s*axiom\s", re.M)


def strip_comments(src):
    src = re.sub(r"/-.*?-/", "", src, flags=re.S)
    return re.sub(r"--[^\n]*", "", src)


def lean_cmd():
    if not shutil.which("lean"):
        return None
    return ["lean"]


def check(path, required, lean):
    name = os.path.basename(path)
    with open(path, encoding="utf-8") as f:
        src = strip_comments(f.read())
    m = FORBIDDEN.search(src)
    if m:
        return "FAIL holds `%s`" % m.group(0).strip()
    missing = [t for t in required
               if not re.search(r"^\s*theorem\s+%s\b" % re.escape(t), src, re.M)]
    if missing:
        return "FAIL theorem(s) gone: %s" % ", ".join(missing)
    p = subprocess.run(lean + [name], cwd=os.path.dirname(path), capture_output=True,
                       text=True, timeout=600)
    out = p.stdout + p.stderr
    if p.returncode != 0:
        return "FAIL lean exit %d: %s" % (p.returncode, " | ".join(out.strip().splitlines()[:3]))
    if re.search(r"\bwarning\b", out):
        return "FAIL lean warns: %s" % " | ".join(
            l for l in out.splitlines() if "warning" in l)[:300]
    return None


def run(folder, required):
    lean = lean_cmd()
    if lean is None:
        print("LEAN: not installed (install elan, then the toolchain in lean-toolchain)")
        return 2
    bad = False
    for name, req in required.items():
        why = check(os.path.join(folder, name), req, lean)
        print("LEAN: %s %s" % (name, why or "ok"))
        bad = bad or why is not None
    print("LEAN_RESULT: %s" % ("FAIL" if bad else "PASS"))
    return 1 if bad else 0


def self_test():
    """Each planted defect must fail its file."""
    plants = {
        "sorry": ("WorkflowModel.lean", lambda s: s + "\ntheorem planted : 1 = 2 := by sorry\n"),
        "warning": ("WorkflowModel.lean",
                    lambda s: s + "\ndef planted (x : Nat) : Nat := 1\n"),   # unused variable
        "axiom": ("WorkflowModel.lean", lambda s: s + "\naxiom planted : False\n"),
        "gone": ("FactoryPlan.lean",
                 lambda s: re.sub(r"theorem feature_valid\b", "theorem feature_valid_x", s)),
    }
    ok = True
    for label, (target, edit) in plants.items():
        tmp = tempfile.mkdtemp()
        try:
            for n in list(REQUIRED) + ["lean-toolchain"]:
                shutil.copy(os.path.join(HERE, n), tmp)
            with open(os.path.join(tmp, target), encoding="utf-8") as f:
                src = f.read()
            with open(os.path.join(tmp, target), "w", encoding="utf-8") as f:
                f.write(edit(src))
            with open(os.devnull, "w") as null:
                old, sys.stdout = sys.stdout, null
                try:
                    code = run(tmp, REQUIRED)
                finally:
                    sys.stdout = old
            print("SELFTEST: %s %s" % (label, "caught" if code == 1 else "MISSED (exit %d)" % code))
            ok = ok and code == 1
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("SELFTEST_RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if sys.argv[1:]:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        sys.exit(2)
    sys.exit(run(HERE, REQUIRED))
