#!/usr/bin/env python3
"""Outcome eval for verification-skill-forge (docs/eval-standard.md).

Harness: copies the fixture notes app (eval/fixtures/notes-app, with a verify skill the
forge's contract accepts) into a temp git repo. Skill tooling: forge.py and the vendored
verify_evidence.py, plus the fixture skill's own harness, driven LIVE: two instances run
side by side. Grader: model-free checks on exit codes, output lines and files.

Negative fixtures: a scaffold with FILL: markers, a placeholder name, screen
coordinates, a cleanup that deletes evidence, a proven feature whose source is gone, a
port claimed by a second owner, a feature map rewritten to match a bug, a proof tool
outside its tier, a mutant the check does not notice, a mutant that only breaks the
build, a forge write to the vendored recorder or outside the skill, a map
rewritten through forge replace, and for gate-plan the run 1 plan against the map before the fix, a declared
feature with no file, a verify command that outlives --cap and an intake plan under
--time. Each MUST be rejected.

gate-plan fixtures are built at run time in a scratch git repo: a miniature of the run 1
defect (postmortem-ontology also anchored spec_lint.py) and its fix, with envelopes whose
subject digests are computed then. Nothing reads this repository's history.
stdlib only, offline (loopback HTTP only), no repo writes.
"""
import contextlib
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")
sys.path.insert(0, ASSETS)
import forge as F  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "notes-app")
SKILL = os.path.join(".claude", "skills", "verify-notes")
GENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
GENV.pop("VERIFY_EVIDENCE_DIR", None)
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print("CHECK: %s — %s (%s)" % (name, "PASS" if ok else "FAIL", detail))


def forge(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        rc = F.main(list(argv))
    return rc, out.getvalue()


def forge_err(*argv):
    """forge(), with stderr too: a refusal (exit 2) says why only on stderr."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = F.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def sh(root, *argv):
    return subprocess.run(list(argv), cwd=root, capture_output=True, text=True, env=GENV,
                          timeout=30)


def repo(tmp, name="app"):
    root = os.path.join(tmp, name)
    shutil.copytree(FIXTURE, root)
    sh(root, "git", "init", "-q", "-b", "main")
    sh(root, "git", "add", "-A")
    sh(root, "git", "commit", "-q", "-m", "fixture")
    return root


def mutate(root, rel, old, new):
    path = os.path.join(root, SKILL, rel)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new, 1))
    return text.count(old) > 0


def lint_after(tmp, name, rel, old, new):
    root = repo(tmp, name)
    found = mutate(root, rel, old, new)
    rc, out = forge("lint", os.path.join(root, SKILL))
    return found and rc == 1, out


# A fake property tool for the proof-tier fixtures: what it prints and how it exits
# depends only on target.txt, so a mutant patch picks the outcome.
FAKE_TOOL = '''import sys
mode = open("target.txt").read().strip()
if mode == "caught":
    print("Falsifying example: test_create(title='')\\n1 failed in 0.01s")
    sys.exit(1)
if mode == "broken":
    print("ERROR collecting tests/test_notes.py\\n1 error during collection")
    sys.exit(2)
print("1 passed in 0.01s")
'''


def tier_repo(tmp):
    root = os.path.join(tmp, "tiers")
    os.makedirs(root)
    with open(os.path.join(root, "tool.py"), "w") as f:
        f.write(FAKE_TOOL)
    with open(os.path.join(root, "target.txt"), "w") as f:
        f.write("good\n")
    sh(root, "git", "init", "-q", "-b", "main")
    sh(root, "git", "add", "-A")
    sh(root, "git", "commit", "-q", "-m", "fixture")
    # The recorder runs only a runner of --tool: a PATH shim named pytest runs tool.py.
    bin_dir = os.path.join(tmp, "tier-bin")
    os.makedirs(bin_dir)
    with open(os.path.join(bin_dir, "pytest"), "w") as f:
        f.write("#!%s\nimport runpy\nrunpy.run_path('tool.py', run_name='__main__')\n"
                % sys.executable)
    os.chmod(os.path.join(bin_dir, "pytest"), 0o755)
    patches = {}
    for mode in ("unnoticed", "caught", "broken"):
        with open(os.path.join(root, "target.txt"), "w") as f:
            f.write(mode + "\n")
        patches[mode] = os.path.join(tmp, mode + ".diff")
        with open(patches[mode], "w") as f:
            f.write(sh(root, "git", "diff").stdout)
        sh(root, "git", "checkout", "--", ".")
    return root, patches, bin_dir


def record_tier(root, bin_dir, tier, tool, *extra, cmd="pytest"):
    r = subprocess.run(
        [sys.executable, os.path.join(ASSETS, "verify_evidence.py"), "record",
         "--instance", "a", "--feature", "notes-create", "--verifier", "verifier-1",
         "--tier", tier, "--tool", tool, "--clauses", "C1", "--cmd", cmd, *extra],
        cwd=root, capture_output=True, text=True, timeout=30,
        env=dict(GENV, PATH=bin_dir + os.pathsep + GENV.get("PATH", "")))
    err = r.stderr.strip().replace("verify_evidence: ", "", 1)
    return r.returncode, r.stdout.strip(), err.replace(sys.executable, "python")


def refusal(rc, err):
    """The refusal a check saw: the exit status and the reason, without the advice."""
    return "exit %d: %s" % (rc, err.split(": nothing")[0])


# gate-plan: a miniature of the run 1 defect. The map before the fix also anchored
# spec_lint.py under postmortem-ontology, so a task that edits spec_lint.py would have to
# prove postmortem-ontology; the fixed map anchors it under spec-hints only.
GP_SKILL = ".claude/skills/verify-agent-skills"
GP_FILES = ("spec-first-planning/assets/spec_lint.py", "spec-first-planning/SKILL.md",
            "bug-autopsy/assets/postmortem_lint.py", "bug-autopsy/SKILL.md")
GP_SPEC = "docs/spec.md"


def gp_feature(fid, anchors):
    return "# %s\n\n- id: %s\n- anchors: %s\n\n## What it proves\n\n%s works.\n" % (
        fid, fid, ", ".join("`%s`" % a for a in anchors), fid)


def gp_write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def gp_repo(tmp):
    """(root, sha of the map before the fix, sha of the fixed map)."""
    root = os.path.join(tmp, "gate-plan")
    os.makedirs(root)
    sh(root, "git", "init", "-q", "-b", "main")
    for rel in GP_FILES:
        gp_write(root, rel, "# %s\n" % rel)
    gp_write(root, GP_SPEC, "# spec\n\nR1. gate-plan must name the derived feature.\n")
    gp_write(root, GP_SKILL + "/SKILL.md", "# verify-agent-skills\n")
    gp_write(root, GP_SKILL + "/features/README.md", "# Features\n")
    feats = GP_SKILL + "/features/%s.md"
    gp_write(root, feats % "spec-hints", gp_feature(
        "spec-hints", ["spec-first-planning/assets/spec_lint.py",
                       "spec-first-planning/SKILL.md"]))
    gp_write(root, feats % "postmortem-ontology", gp_feature(
        "postmortem-ontology", ["bug-autopsy/assets/postmortem_lint.py",
                                "bug-autopsy/SKILL.md",
                                "spec-first-planning/assets/spec_lint.py"]))
    sh(root, "git", "add", "-A")
    sh(root, "git", "commit", "-q", "-m", "map before the fix")
    before = sh(root, "git", "rev-parse", "HEAD").stdout.strip()
    gp_write(root, feats % "postmortem-ontology", gp_feature(
        "postmortem-ontology", ["bug-autopsy/assets/postmortem_lint.py",
                                "bug-autopsy/SKILL.md"]))
    sh(root, "git", "commit", "-q", "-am", "fixed map")
    fixed = sh(root, "git", "rev-parse", "HEAD").stdout.strip()
    return root, before, fixed


def gp_plan(tmp, root, name, tasks, extra=None):
    """A task-plan/v1 envelope outside root whose subject digest is computed now."""
    with open(os.path.join(root, GP_SPEC), "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    payload = {"title": "gate-plan eval", "tasks": tasks,
               "verification": {"skill": GP_SKILL}}
    payload.update(extra or {})
    env = {"_type": "https://in-toto.io/Statement/v1",
           "predicateType": "https://github.com/dhanesh/agent-skills/skill-contract/"
                            "task-plan/v1",
           "subject": [{"name": GP_SPEC, "digest": {"sha256": digest}}],
           "predicate": {"payload": payload}}
    path = os.path.join(tmp, name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(env, f, indent=1)
    return path


def gp_task(tid, where, features, depends=None, cmd=None):
    t = {"id": tid, "title": "task " + tid, "where": where, "features": features,
         "verify": [{"command": cmd or ["{python}", "-c", "pass"], "text": "runs"}]}
    if depends:
        t["depends_on"] = depends
    return t


def fails(out):
    return [ln for ln in out.splitlines() if ln.startswith("FAIL: ")]


def gate_plan_checks(tmp):
    root, before, fixed = gp_repo(tmp)
    run1 = gp_plan(tmp, root, "run1", [
        gp_task("T1", "spec-first-planning/assets/spec_lint.py, "
                      "spec-first-planning/SKILL.md", ["spec-hints"]),
        gp_task("T9", "bug-autopsy/assets/postmortem_lint.py, bug-autopsy/SKILL.md",
                ["postmortem-ontology"], depends=["T1"])])
    rc, out = forge("gate-plan", run1, "--root", root, "--base", before)
    f = fails(out)
    check("gate-plan: the run 1 plan against the map before the fix FAILs naming T1 and "
          "postmortem-ontology",
          rc == 1 and len(f) == 1
          and f[0].startswith("FAIL: T1 will have to prove postmortem-ontology")
          and "GATE_PLAN: FAIL (1 findings)" in out, "exit %d: %s" % (rc, " | ".join(f)))
    rc, out = forge("gate-plan", run1, "--root", root, "--base", fixed)
    check("gate-plan: the run 1 plan against the fixed map PASSes",
          rc == 0 and "GATE_PLAN: PASS (0 findings)" in out,
          "exit %d: %s" % (rc, (out.strip().splitlines() or [""])[-1]))

    ghost = gp_plan(tmp, root, "ghost", [
        gp_task("T1", "spec-first-planning/assets/spec_lint.py",
                ["spec-hints", "spec-ghost"])])
    rc, out = forge("gate-plan", ghost, "--root", root, "--base", fixed)
    f = fails(out)
    check("gate-plan negative: a declared feature with no feature file FAILs",
          rc == 1 and f == ["FAIL: T1 declares spec-ghost, which has no feature file"],
          "exit %d: %s" % (rc, " | ".join(f)))

    sleep = ["{python}", "-c", "import time; time.sleep(3)"]
    slow_tasks = [gp_task("T1", "spec-first-planning/assets/spec_lint.py",
                          ["spec-hints"], cmd=sleep)]
    slow = gp_plan(tmp, root, "slow", slow_tasks)
    rc, out = forge("gate-plan", slow, "--root", root, "--base", fixed, "--time",
                    "--cap", "1")
    f = fails(out)
    check("gate-plan negative: --time --cap 1 FAILs a verify command that outlives the "
          "cap", rc == 1 and len(f) == 1 and "time.sleep(3)" in f[0]
          and "did not finish inside 1 s" in f[0], "exit %d: %s" % (rc, " | ".join(f)))

    intake = gp_plan(tmp, root, "intake", slow_tasks, {"intake_items": ["X-1"]})
    rc, out, err = forge_err("gate-plan", intake, "--root", root, "--base", fixed,
                             "--time")
    check("gate-plan negative: --time refuses an intake plan (exit 2)",
          rc == 2 and "refuses an intake plan" in err and "TIME:" not in out,
          "exit %d: %s" % (rc, err.strip()[:80]))


def main():
    tmp = tempfile.mkdtemp(prefix="forge-eval-")
    live = []
    try:
        root = repo(tmp)
        vd = os.path.join(root, SKILL)

        # 1. Mode selection is by detection.
        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)
        check("detect: no verify skill -> forge", forge("detect", "--root", empty)
              == (0, "MODE: forge\n"))
        rc, out = forge("detect", "--root", root)
        check("detect: one verify skill -> maintain", rc == 0 and "MODE: maintain" in out,
              out.strip())

        # 2. The contract: the golden skill passes, a scaffold does not.
        rc, out = forge("lint", vd)
        check("lint: a filled, grounded verify skill passes", rc == 0, out.strip()[-60:])
        other = os.path.join(tmp, "other")
        os.makedirs(other)
        forge("scaffold", "--app-root", other, "--app", "other")
        rc, out = forge("lint", os.path.join(other, ".claude", "skills", "verify-other"))
        check("negative: an unfilled scaffold (FILL: markers) is rejected",
              rc == 1 and "FILL:" in out, "%d FAIL lines" % out.count("FAIL:"))

        # 3. Placeholder, coordinate and evidence-deleting variants.
        ok, _ = lint_after(tmp, "p1", "SKILL.md", "`notes` is a small",
                           "`control-atlas` is a small")
        check("negative: a name carried over from an example is rejected", ok)
        ok, _ = lint_after(tmp, "p2", "SKILL.md", 'list --instance "$INSTANCE"\n',
                           'list --instance "$INSTANCE"\npage.mouse.click(120, 340)\n')
        check("negative: a Drive that clicks screen coordinates is rejected", ok)
        ok, _ = lint_after(tmp, "p3", "SKILL.md", 'rm -rf ".verify-run/$INSTANCE"',
                           "rm -rf .verify")
        check("negative: a Cleanup that deletes evidence is rejected", ok)

        # 4. Probe 6: a feature claims proven for source that no longer exists.
        root6 = repo(tmp, "p6")
        mutate(root6, os.path.join("features", "notes-list.md"), "- proven: no",
               "- proven: " + "b" * 40)
        os.remove(os.path.join(root6, "app.py"))
        rc, out = forge("lint", os.path.join(root6, SKILL))
        check("probe 6: proven feature whose source path is gone is rejected",
              rc == 1 and "claims proven" in out and "no longer exists" in out)

        # 5. Live: launch two instances side by side, doctor, drive, record, clean up.
        harness = os.path.join(SKILL, "scripts", "notes_harness.py")
        recorder = os.path.join(SKILL, "scripts", "verify_evidence.py")
        launched = {}
        live.append((root, harness))
        for inst in ("a", "b"):
            r = sh(root, sys.executable, harness, "launch", "--instance", inst)
            try:
                launched[inst] = json.loads(r.stdout)
            except ValueError:
                launched[inst] = {}
        ports = {i: d.get("port") for i, d in launched.items()}
        check("live: two instances ready at once",
              all(d.get("ready") for d in launched.values()),
              json.dumps(ports) if all(d.get("ready") for d in launched.values())
              else json.dumps(launched)[:900])
        check("live: each instance has its own port", ports["a"] != ports["b"])
        r = sh(root, sys.executable, recorder, "claim", "--instance", "b", "--port",
               str(ports["a"]))
        check("probe 9: a second owner claiming a held port is refused", r.returncode == 3,
              r.stderr.strip())
        r = sh(root, sys.executable, harness, "doctor", "--instance", "a", "--record",
               "--verifier", "verifier-1")
        check("live: doctor passes and is recorded", r.returncode == 0, r.stdout.strip())
        cap = os.path.join(".verify-run", "a", "capture")
        r = sh(root, sys.executable, harness, "create", "--instance", "a", "--title",
               "groceries", "--capture", cap)
        check("live: drive creates a note and observes the stored row", r.returncode == 0)
        r = sh(root, sys.executable, harness, "list", "--instance", "b")
        check("live: instance b's data store is its own",
              r.returncode == 0 and "groceries" not in r.stdout)
        # Probe 10: another checkout claims the same port for its own instance a (port
        # locks are per checkout), so its server loses the bind. Launch must not call
        # the first checkout's server ready: it moves to a free port and drives its own.
        root10 = repo(tmp, "p10")
        live.append((root10, harness))
        sh(root10, sys.executable, recorder, "claim", "--instance", "a", "--port",
           str(ports["a"]))
        r = sh(root10, sys.executable, harness, "launch", "--instance", "a")
        try:
            other = json.loads(r.stdout)
        except ValueError:
            other = {}
        r = sh(root10, sys.executable, harness, "list", "--instance", "a")
        check("probe 10: a launch that loses its port drives its own server, never "
              "another checkout's",
              other.get("ready") and other.get("port") != ports["a"]
              and r.returncode == 0 and "groceries" not in r.stdout,
              json.dumps(other)[:600] + " list=" + r.stdout.strip()[:200])
        r = sh(root, sys.executable, recorder, "record", "--instance", "a", "--feature",
               "notes-create", "--verifier", "verifier-1", "--result", "pass", "--action",
               "POST /notes title=groceries", "--observed", "201 and a stored row",
               "--side-effect", "a row in notes.jsonl", "--artifact",
               os.path.join(cap, "create.json"))
        head = sh(root, "git", "rev-parse", "HEAD").stdout.strip()
        ev = os.path.join(root, ".verify", "a", "notes-create", head, "evidence.json")
        check("live: evidence recorded under .verify/<instance>/<feature>/<sha>/",
              r.returncode == 0 and os.path.isfile(ev), os.path.relpath(ev, root))
        for inst in ("a", "b"):
            sh(root, sys.executable, harness, "stop", "--instance", inst)
            sh(root, sys.executable, recorder, "release", "--instance", inst)
            shutil.rmtree(os.path.join(root, ".verify-run", inst), ignore_errors=True)
        doc = {}
        if os.path.isfile(ev):
            with open(ev, encoding="utf-8") as f:
                doc = json.load(f)
        check("live: evidence survives cleanup and is bound to the head",
              doc.get("sha") == head and os.path.isfile(os.path.join(
                  os.path.dirname(ev), "create.json")))

        # 6. The Manifold join.
        md = os.path.join(root, ".manifold")
        os.makedirs(md)
        with open(os.path.join(md, "notes.json"), "w") as f:
            json.dump({"schema_version": 3, "feature": "notes", "phase": "VERIFIED",
                       "constraints": {"business": [{"id": "B1", "type": "invariant"}],
                                       "security": [{"id": "S1", "type": "invariant"}]},
                       "anchors": {"required_truths": [
                           {"id": "RT-1", "maps_to": ["B1", "S1"]}]}}, f)
        with open(os.path.join(md, "notes.md"), "w") as f:
            f.write("#### B1: Notes are stored\n\n#### S1: No titles in logs\n")
        with open(os.path.join(md, "broken.json"), "w") as f:
            f.write("{nope")
        rc, out = forge("coverage", vd)
        check("manifold: anchored constraint with no proof is named",
              "UNCOVERED: notes:S1" in out and "COVERED: notes:B1 -> notes-create" in out)
        check("manifold: a malformed manifold degrades instead of aborting",
              rc == 0 and "DEGRADED: E_PARSE broken.json" in out)

        # 7. Probe 8: maintain mode meets a real product bug.
        root8 = repo(tmp, "p8")
        mutate(root8, os.path.join("features", "notes-create.md"), "The response is 201",
               "The response is 500")
        rc, out = forge("check-maintain", os.path.join(root8, SKILL), "--base", "HEAD")
        check("probe 8: a map rewritten to match a bug is rejected",
              rc == 1 and "FAIL: notes-create" in out)
        sh(root8, "git", "checkout", "--", ".")
        rc, out = forge("finding", os.path.join(root8, SKILL), "--feature", "notes-create",
                        "--expected", "201", "--observed", "500", "--worktree", root8)
        rc2, _ = forge("check-maintain", os.path.join(root8, SKILL), "--base", "HEAD")
        check("probe 8: the bug is recorded as a finding and the map stays",
              rc == 0 and rc2 == 0 and "FINDING:" in out)

        # 7b. Writes through forge (R16): an unattended agent cannot Edit under .claude/,
        # so forge write/replace is its route. It works in a task worktree, lints what it
        # wrote, cannot touch the recorder or leave the skill, and the maintain guard still
        # catches a map rewritten through it.
        rw = repo(tmp, "rw")
        wt = os.path.join(tmp, "rw-wt")
        sh(rw, "git", "worktree", "add", "-q", wt, "-b", "t1")
        wvd = os.path.join(wt, SKILL)
        rc, out = forge("replace", wvd, "features/notes-create.md", "--old", "## Gotchas",
                        "--new", "## Gotchas\n\nTwo notes with one title are both kept.\n")
        check("write: forge replace changes a feature file inside a task worktree and "
              "lints it", rc == 0 and "WRITTEN:" in out and "FEATURE_LINT: PASS" in out
              and "both kept" in F.read(os.path.join(wvd, "features", "notes-create.md"))
              and "both kept" not in F.read(os.path.join(rw, SKILL, "features",
                                                         "notes-create.md")), out.strip())
        rec = os.path.join(wvd, "scripts", "verify_evidence.py")
        before = F.read(rec)
        rc, _, err = forge_err("replace", wvd, "scripts/verify_evidence.py", "--old",
                               "import", "--new", "import")
        rc2, _, err2 = forge_err("replace", wvd, "../../../a.txt", "--old", "a",
                                 "--new", "b")
        check("negative: forge refuses the vendored recorder and a path outside the skill",
              rc == 2 and rc2 == 2 and F.read(rec) == before and "vendor" in err
              and "relative" in err2, (err + err2).strip()[:120])
        rc, out = forge("replace", os.path.join(rw, SKILL), "features/notes-create.md",
                        "--old", "The response is 201", "--new", "The response is 500")
        rc2, out2 = forge("check-maintain", os.path.join(rw, SKILL), "--base", "HEAD")
        check("negative: a map rewritten through forge replace still fails the maintain "
              "guard", rc == 0 and rc2 == 1 and "FAIL: notes-create" in out2,
              out2.strip()[-80:])

        # 8. Proof tiers: the real recorder refuses a tool outside its tier, a mutant
        # the check does not notice and a mutant that only breaks the build.
        rt, patches, tb = tier_repo(tmp)
        evd = os.path.join(rt, ".verify")
        rc, _, err = record_tier(rt, tb, "proved", "hypothesis")
        check("negative: tool outside its tier (--tier proved --tool hypothesis) is "
              "refused", rc == 2 and not os.path.exists(evd)
              and "not allowed for --tier proved" in err, refusal(rc, err))
        rc, _, err = record_tier(rt, tb, "property", "hypothesis", "--mutant-patch",
                                 patches["caught"], "--mutant-author", "verifier",
                                 cmd="%s tool.py" % shlex.quote(sys.executable))
        check("negative: a --cmd that is not a runner of its --tool (python tool.py "
              "for hypothesis) is refused", rc == 2 and not os.path.exists(evd)
              and "which is not a runner of --tool hypothesis" in err, refusal(rc, err))
        rc, _, err = record_tier(rt, tb, "property", "hypothesis", "--mutant-patch",
                                 patches["unnoticed"], "--mutant-author", "verifier")
        check("negative: a mutant the check does not notice (mutant run exits 0) is "
              "refused", rc == 1 and not os.path.exists(evd)
              and "does not catch the mutant" in err, refusal(rc, err))
        rc, _, err = record_tier(rt, tb, "property", "hypothesis", "--mutant-patch",
                                 patches["broken"], "--mutant-author", "verifier")
        check("negative: a mutant that only breaks the build (no failure signature) is "
              "refused", rc == 1 and not os.path.exists(evd)
              and "lacks" in err, refusal(rc, err))
        rc, out, err = record_tier(rt, tb, "property", "hypothesis", "--mutant-patch",
                                   patches["caught"], "--mutant-author", "verifier")
        head = sh(rt, "git", "rev-parse", "HEAD").stdout.strip()
        rec = os.path.join(evd, "a", "notes-create", head,
                           "proof-property-hypothesis-C1.json")
        check("tiers: a mutant that fails with the tool's signature is recorded",
              rc == 0 and os.path.isfile(rec) and out.startswith("PROOF: property"),
              "exit %d: %s" % (rc, os.path.basename(out) or refusal(rc, err)))

        # 9. gate-plan: the run 1 replay, its fix, and three refusals.
        gate_plan_checks(tmp)
    finally:
        for r0, h in live:  # a failed check never strands an instance
            for inst in ("a", "b"):
                sh(r0, sys.executable, h, "stop", "--instance", inst)
        shutil.rmtree(tmp, ignore_errors=True)

    n, k = len(RESULTS), RESULTS.count(False)
    print("EVAL_RESULT: %s (%d/%d checks)" % ("PASS" if not k else "FAIL",
                                              n - k if not k else k, n))
    return 0 if not k else 1


if __name__ == "__main__":
    sys.exit(main())
