#!/usr/bin/env python3
"""Unit tests for gate-plan's cell check (spec docs/factory/2026-12-03-ontology-chain-spec.md,
R5; stdlib only, offline).

A task's `cells` lists the ontology cells it covers. gate-plan FAILs each cell that no
feature the task declares lists on its `- cells:` line, as committed at --base:

    FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell
    to the feature's cells or declare the feature that drives it

Cells compare in canonical form (forge.canonical_cell). A task with no `cells` key gets the
same output as before. A malformed `cells` value is unreadable input: exit 2, no findings.

Each test builds a scratch git repo with a tiny verify skill, commits it, and writes a
task-plan envelope whose subject digest is the real sha256 of a spec file.

Run standalone:  python3 verification-skill-forge/assets/test_gate_plan_cells.py
"""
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
CELL_A = "Backend.file x reopen"
CELL_B = "Backend.s3 x reopen"
HINT = ("covers %s, but no feature it declares lists that cell; add the cell to the "
        "feature's cells or declare the feature that drives it")
FEATURES = {
    "notes-api": "- id: notes-api\n- anchors: src/api.py\n- cells: %s\n" % CELL_A,
    "search": "- id: search\n- anchors: src/search.py\n- cells: %s\n" % CELL_B,
    "plain": "- id: plain\n- anchors: src/plain.py\n",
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


def task(tid, features=(), where="src/other.py", cells=None):
    t = {"id": tid, "features": list(features), "depends_on": [],
         "verify": [{"text": "x", "command": ["{python}", "t.py"]}]}
    if where is not None:
        t["where"] = where
    if cells is not None:
        t["cells"] = cells
    return t


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(self.root)
        git(self.root, "init", "-q", "-b", "main")
        write(self.root, SKILL + "/SKILL.md", "# verify-app\n")
        write(self.root, SKILL + "/features/README.md", "- id: readme\n- anchors: src/\n")
        for name, text in FEATURES.items():
            self.feature(name, text)
        write(self.root, "docs/spec.md", "# spec\n")
        self.commit()
        self.plan = os.path.join(self.tmp, "plan.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def feature(self, name, text):
        write(self.root, "%s/features/%s.md" % (SKILL, name), "# x\n\n" + text)

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "x")

    def envelope(self, tasks):
        with open(os.path.join(self.root, "docs/spec.md"), "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        payload = {"title": "t", "tasks": tasks, "verification": {"skill": SKILL}}
        env = {"_type": "https://in-toto.io/Statement/v1",
               "predicateType": G.TASK_PLAN_TYPE,
               "subject": [{"name": "docs/spec.md", "digest": {"sha256": sha}}],
               "predicate": {"payload": payload}}
        with open(self.plan, "w", encoding="utf-8") as f:
            json.dump(env, f)
        return self.plan

    def gate(self, *extra):
        return run(["gate-plan", self.plan, "--root", self.root, *extra])


class CellFindings(Base):
    def test_unlisted_cell_fails_with_exact_line(self):
        self.envelope([task("T1", ["notes-api"], cells=[CELL_A, CELL_B])])
        rc, out, err = self.gate()
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(out, "FAIL: T1 %s\nGATE_PLAN: FAIL (1 findings)\n"
                         % (HINT % CELL_B))
        self.assertEqual(err, "")

    def test_listing_the_cell_in_a_declared_feature_passes(self):
        self.envelope([task("T1", ["notes-api"], cells=[CELL_A, CELL_B])])
        self.assertEqual(self.gate()[0], 1)
        self.feature("notes-api", "- id: notes-api\n- anchors: src/api.py\n"
                     "- cells: %s, %s\n" % (CELL_A, CELL_B))
        self.commit()
        rc, out, err = self.gate()
        self.assertEqual((rc, out, err), (0, "GATE_PLAN: PASS (0 findings)\n", ""))

    def test_any_declared_feature_may_list_the_cell(self):
        self.envelope([task("T1", ["notes-api", "search"], cells=[CELL_A, CELL_B])])
        self.assertEqual(self.gate(), (0, "GATE_PLAN: PASS (0 findings)\n", ""))

    def test_cell_listed_only_by_an_undeclared_feature_still_fails(self):
        # search lists CELL_B, but T1 does not declare search.
        self.envelope([task("T1", ["notes-api"], cells=[CELL_B])])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL: T1 %s\n" % (HINT % CELL_B), out)

    def test_feature_without_cells_line_lists_nothing(self):
        self.envelope([task("T1", ["plain"], cells=[CELL_A])])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL: T1 %s\n" % (HINT % CELL_A), out)

    def test_map_is_read_at_base_not_the_working_tree(self):
        self.envelope([task("T1", ["plain"], cells=[CELL_A])])
        self.feature("plain", "- id: plain\n- anchors: src/plain.py\n- cells: %s\n"
                     % CELL_A)
        self.assertEqual(self.gate()[0], 1, "an uncommitted cells line must not count")
        self.commit()
        self.assertEqual(self.gate()[0], 0)
        self.assertEqual(self.gate("--base", "HEAD~1")[0], 1)

    def test_canonical_comparison(self):
        # The map writes the cells with a tab, doubled spaces and odd spacing.
        self.feature("plain", "- id: plain\n- anchors: src/plain.py\n"
                     "- cells: Backend.file\tx  reopen, Note. titled x api\n")
        self.commit()
        self.envelope([task("T1", ["plain"], cells=[CELL_A, "Note.titled x api"])])
        self.assertEqual(self.gate(), (0, "GATE_PLAN: PASS (0 findings)\n", ""))
        # And the task side is canonicalised the same way.
        self.envelope([task("T1", ["plain"], cells=["Backend.file  x\treopen"])])
        self.assertEqual(self.gate()[0], 0)

    def test_order_count_and_no_where(self):
        self.envelope([
            task("T1", ["plain"], where=None, cells=[CELL_B, CELL_A]),
            task("T2", ["search"], where="src/api.py", cells=[CELL_A]),
        ])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [
            "WARN: T1 has no where; touched features cannot be predicted",
            "FAIL: T2 will have to prove notes-api (its where touches src/api.py); "
            "declare it or narrow where",
            "FAIL: T1 " + HINT % CELL_B,
            "FAIL: T1 " + HINT % CELL_A,
            "FAIL: T2 " + HINT % CELL_A,
            "GATE_PLAN: FAIL (5 findings)",
        ])

    def test_undeclared_feature_file_lists_nothing(self):
        self.envelope([task("T1", ["ghost"], cells=[CELL_A])])
        rc, out, _ = self.gate()
        self.assertEqual(rc, 1)
        self.assertEqual(out.splitlines(), [
            "FAIL: T1 declares ghost, which has no feature file",
            "FAIL: T1 " + HINT % CELL_A,
            "GATE_PLAN: FAIL (2 findings)",
        ])


class UncelledUnchanged(Base):
    """A task with no `cells` key gets exactly the output it got before R5."""
    GOLDEN = ("WARN: T2 has no where; touched features cannot be predicted\n"
              "FAIL: T3 declares ghost, which has no feature file\n"
              "FAIL: T3 will have to prove notes-api (its where touches src/api.py); "
              "declare it or narrow where\n"
              "GATE_PLAN: FAIL (3 findings)\n")

    def plan_tasks(self):
        return [task("T1", ["search"], where="src/search.py"),
                task("T2", ["plain"], where=None),
                task("T3", ["ghost"], where="src/api.py")]

    def test_golden_output(self):
        self.envelope(self.plan_tasks())
        self.assertEqual(self.gate(), (1, self.GOLDEN, ""))

    def test_same_as_a_map_without_cells_lines(self):
        self.envelope(self.plan_tasks())
        with_cells = self.gate()
        for name, text in FEATURES.items():
            self.feature(name, "".join(ln + "\n" for ln in text.splitlines()
                                       if not ln.startswith("- cells:")))
        self.commit()
        self.assertEqual(self.gate(), with_cells)

    def test_pass_plan(self):
        self.envelope([task("T1", ["notes-api"], where="src/api.py")])
        self.assertEqual(self.gate(), (0, "GATE_PLAN: PASS (0 findings)\n", ""))


class MalformedCells(Base):
    """A malformed `cells` value is unreadable input, as a task without an id is: exit 2,
    a message on stderr that names the task and says to re-emit the plan, no findings."""

    def check(self, cells, *words):
        self.envelope([task("T1", ["notes-api"], cells=cells)])
        rc, out, err = self.gate()
        self.assertEqual(rc, 2, out + err)
        self.assertEqual(out, "")
        self.assertIn("T1", err)
        self.assertIn("re-emit the plan", err)
        for w in words:
            self.assertIn(w, err)

    def test_not_a_list(self):
        self.check(CELL_A, "not a list")

    def test_empty_list(self):
        self.check([], "empty")

    def test_entry_not_a_string(self):
        self.check([CELL_A, 7], "7")

    def test_entry_not_a_cell(self):
        self.check(["Backend file reopen"], "'Backend file reopen'", "is not a cell")

    def test_bad_name(self):
        self.check(["9Backend.file x reopen"], "9Backend")

    def test_repeat(self):
        self.check([CELL_A, "Backend.file  x reopen"], "twice")


if __name__ == "__main__":
    unittest.main(verbosity=1)
