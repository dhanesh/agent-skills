#!/usr/bin/env python3
"""Unit tests for gate_plan.py and `forge.py gate-plan` (stdlib only, offline).

Each test builds a scratch git repo with a tiny verify skill, commits it, and writes a
task-plan envelope whose subject digest is the real sha256 of a spec file."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forge as F  # noqa: E402
import gate_plan as G  # noqa: E402

GENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
SKILL = ".claude/skills/verify-app"
FEATURES = {
    "notes-api": "- id: notes-api\n- anchors: `src/api.py:handler`, src/routes/\n\n"
                 "## What it is\n\n- anchors: src/ignored.py\n",
    "search": "- id: search\n- anchors: src/search.py\n",
    # id differs from the file name: not a map entry
    "renamed": "- id: something-else\n- anchors: src/renamed.py\n",
}


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = F.main(argv)
    return rc, out.getvalue(), err.getvalue()


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True,
                          env=GENV, check=True)


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(self.root)
        git(self.root, "init", "-q", "-b", "main")
        write(self.root, SKILL + "/SKILL.md", "# verify-app\n")
        write(self.root, SKILL + "/features/README.md",
              "- id: readme\n- anchors: src/\n")
        for name, text in FEATURES.items():
            write(self.root, "%s/features/%s.md" % (SKILL, name), "# x\n\n" + text)
        write(self.root, "src/api.py", "x = 1\n")
        write(self.root, "docs/spec.md", "# spec\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "x")
        self.plan = os.path.join(self.tmp, "plan.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def envelope(self, tasks, extra=None, verification=True, ptype=G.TASK_PLAN_TYPE,
                 digest=None):
        with open(os.path.join(self.root, "docs/spec.md"), "rb") as f:
            sha = digest or hashlib.sha256(f.read()).hexdigest()
        payload = {"title": "t", "tasks": tasks}
        if verification:
            payload["verification"] = {"skill": SKILL}
        payload.update(extra or {})
        env = {"_type": "https://in-toto.io/Statement/v1", "predicateType": ptype,
               "subject": [{"name": "docs/spec.md", "digest": {"sha256": sha}}],
               "predicate": {"payload": payload}}
        with open(self.plan, "w", encoding="utf-8") as f:
            json.dump(env, f)
        return self.plan

    def gate(self, *extra):
        return run(["gate-plan", self.plan, "--root", self.root, *extra])


def task(tid, features=(), where="src/other.py"):
    t = {"id": tid, "features": list(features), "depends_on": [],
         "verify": [{"text": "x", "command": ["{python}", "t.py"]}]}
    if where is not None:
        t["where"] = where
    return t


class FeatureMapTests(Base):
    def test_map_from_commit(self):
        fmap = G.feature_map_at(self.root, "HEAD", SKILL)
        self.assertEqual(fmap, {"notes-api": ["src/api.py", "src/routes"],
                                "search": ["src/search.py"]})

    def test_map_ignores_working_tree(self):
        write(self.root, SKILL + "/features/new.md", "- id: new\n- anchors: src/n.py\n")
        self.assertNotIn("new", G.feature_map_at(self.root, "HEAD", SKILL))

    def test_app_dir_prefix(self):
        nested = "apps/web/.claude/skills/verify-web"
        write(self.root, nested + "/features/ui.md", "- id: ui\n- anchors: `ui/`\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "y")
        self.assertEqual(G.feature_map_at(self.root, "HEAD", nested),
                         {"ui": ["apps/web/ui"]})

    def test_unreadable_map_is_none(self):
        self.assertIsNone(G.feature_map_at(self.root, "HEAD", "no/such/skill"))

    def test_derived_matching(self):
        fmap = {"a": ["src/routes"], "b": ["src/api.py"]}
        self.assertEqual(G.derived_features(fmap, ["src/routes/x.py"]),
                         {"a": "src/routes"})
        self.assertEqual(G.derived_features(fmap, ["src/routes"]), {"a": "src/routes"})
        self.assertEqual(G.derived_features(fmap, ["src/routesx.py", "src/api.pyc"]), {})

    def test_where_forms(self):
        self.assertEqual(G.where_paths("a.py, `b/c.py` ,"), ["a.py", "b/c.py"])
        self.assertEqual(G.where_paths(["a.py", " b.py "]), ["a.py", "b.py"])
        self.assertEqual(G.where_paths(None), [])


class GatePlanTests(Base):
    def test_undeclared_derived_fails_then_declaring_passes(self):
        self.envelope([task("T1", ["search"], "src/api.py, src/search.py")])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL: T1 will have to prove notes-api (its where touches "
                      "src/api.py); declare it or narrow where", out)
        self.assertEqual(out.strip().splitlines()[-1], "GATE_PLAN: FAIL (1 findings)")
        self.envelope([task("T1", ["search", "notes-api"], "src/api.py, src/search.py")])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.strip().splitlines()[-1], "GATE_PLAN: PASS (0 findings)")

    def test_directory_anchor_and_list_where(self):
        self.envelope([task("T2", [], ["src/routes/notes.py"])])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL: T2 will have to prove notes-api (its where touches "
                      "src/routes)", out)

    def test_unmapped_declared_fails(self):
        self.envelope([task("T1", ["ghost", "something-else"])])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL: T1 declares ghost, which has no feature file", out)
        self.assertIn("FAIL: T1 declares something-else, which has no feature file", out)
        self.assertIn("GATE_PLAN: FAIL (2 findings)", out)

    def test_no_where_warns_and_passes(self):
        self.envelope([task("T1", ["search"], None), task("T2", ["search"], "")])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN: T1 has no where; touched features cannot be predicted", out)
        self.assertIn("WARN: T2 has no where; touched features cannot be predicted", out)
        self.assertIn("GATE_PLAN: PASS (2 findings)", out)

    def test_plan_kinds_give_same_findings(self):
        tasks = [task("T1", ["ghost"], "src/search.py"), task("T2", [], None)]
        outs = []
        for extra in ({}, {"intake_items": [{"id": "I1"}]}, {"ideas": [{"id": "D1"}]}):
            self.envelope(tasks, extra)
            rc, out, _ = self.gate()
            self.assertEqual(rc, 1)
            outs.append(out)
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], outs[2])
        self.assertEqual(G.plan_kind({"intake_items": [1]}), "intake")
        self.assertEqual(G.plan_kind({"ideas": [1]}), "idea")
        self.assertEqual(G.plan_kind({}), "plain")

    def test_wrong_predicate_type_exits_2(self):
        self.envelope([task("T1")], ptype="https://example.com/run-result/v1")
        rc, out, err = self.gate()
        self.assertEqual(rc, 2)
        self.assertIn("task-plan/v1", err)
        self.assertNotIn("GATE_PLAN", out)

    def test_stale_digest_exits_2(self):
        self.envelope([task("T1")])
        write(self.root, "docs/spec.md", "# spec, edited\n")
        rc, _, err = self.gate()
        self.assertEqual(rc, 2)
        self.assertIn("docs/spec.md changed", err)

    def test_unreadable_inputs_exit_2(self):
        with open(self.plan, "w") as f:
            f.write("{not json")
        self.assertEqual(self.gate()[0], 2)
        self.envelope([task("T1")])
        self.assertEqual(self.gate("--base", "no-such-ref")[0], 2)
        self.envelope([task("T1")], {"verification": {"skill": "missing/skill"}})
        rc, _, err = self.gate()
        self.assertEqual(rc, 2)
        self.assertIn("missing/skill/features", err)

    def test_no_verification_block_skips(self):
        self.envelope([task("T1", ["ghost"], None)], verification=False)
        rc, out, _ = self.gate()
        self.assertEqual(rc, 0)
        self.assertIn("INFO:", out)
        self.assertIn("GATE_PLAN: PASS (0 findings)", out)

    def test_base_ref_is_used(self):
        base = git(self.root, "rev-parse", "HEAD").stdout.strip()
        write(self.root, SKILL + "/features/extra.md", "- id: extra\n- anchors: src/e.py\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "z")
        self.envelope([task("T1", ["extra"], "src/e.py")])
        self.assertEqual(self.gate()[0], 0)
        rc, out, _ = self.gate("--base", base)
        self.assertEqual(rc, 1)
        self.assertIn("FAIL: T1 declares extra, which has no feature file", out)

    def test_writes_nothing(self):
        self.envelope([task("T1", [], "src/api.py")])
        before = git(self.root, "status", "--porcelain").stdout
        self.gate()
        self.assertEqual(git(self.root, "status", "--porcelain").stdout, before)

    def test_cli_entry_point(self):
        self.envelope([task("T1", [], "src/search.py")])
        r = subprocess.run([sys.executable, os.path.join(HERE, "forge.py"), "gate-plan",
                            self.plan, "--root", self.root], capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("FAIL: T1 will have to prove search", r.stdout)


if __name__ == "__main__":
    unittest.main()
