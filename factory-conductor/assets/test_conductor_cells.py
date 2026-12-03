#!/usr/bin/env python3
"""test_conductor_cells.py — ontology cells at init, in the verifier brief and at the
evidence gate (the ontology-chain spec, R6).

A task in a gated plan MAY carry `cells`, the "<Name>.<variant> x <surface>" cells its
requirement covers. `conductor init` refuses a malformed list with one
`FAIL: task <id> cells: <why>` line and exit 2, and leaves no run directory. Once every
other evidence check passes, `conductor evidence` rejects a cell that the accepted record
of no touched feature lists, as `cell-unproven <cell>`: a new verifier on the same head,
never a repair. A `cells` value that cannot be read from the pinned plan parks the task as
`cells-unreadable`. `brief verifier` lists the cells and how to record them. A task with no
`cells` key gets the same init result, brief and verdict as before.

The parity part runs the conductor's cell check and spec-first-planning's
ontology_grammar.parse_cell on the same hard cases when that skill is in the checkout.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402
from conductor_testkit import repo, write_grant, write_plan_envelope  # noqa: E402
from test_conductor_evidence import Gate, add_verify_skill, git, payload, task  # noqa: E402
from test_conductor_tiers import TierGate, tiered  # noqa: E402

A = "Note.titled x api"
B = "Note.untitled x api"
FEATURES = {"notes-create": "t1.txt", "notes-list": "src/list.py"}
GRAMMAR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir,
                       "spec-first-planning", "assets", "ontology_grammar.py")


def celled(cells, features=("notes-create",), tid="T1"):
    t = task(tid, list(features))
    t["cells"] = cells
    return t


class CellGate(Gate):
    def record(self, feature, sha, cells=None, **kw):
        """A record as verify_evidence.py record writes it; `cells` adds the list that
        `record --cell` writes (None: no `cells` key)."""
        d = super().record(feature, sha, **kw)
        if cells is not None:
            path = os.path.join(d, "evidence.json")
            with open(path) as f:
                doc = json.load(f)
            doc["cells"] = cells
            with open(path, "w") as f:
                json.dump(doc, f)
        return d

    def events(self):
        st = self.state()
        with open(st.log_path) as f:
            return [json.loads(ln) for ln in f if ln.strip()]

    def dispatches(self):
        return [e for e in self.events() if e["event"] == "dispatch"]


# ── init ─────────────────────────────────────────────────────────────────────
class InitCells(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        add_verify_skill(self.root, FEATURES)

    def run_init(self, tasks, verification=True):
        plan = write_plan_envelope(self.root, plan=payload(tasks, verification))
        write_grant(self.root, plan)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = C.main(["init", "--plan", plan, "--root", self.root])
        return rc, out.getvalue(), err.getvalue()

    def branches(self):
        return subprocess.run(["git", "-C", self.root, "branch", "--format=%(refname:short)"],
                              capture_output=True, text=True, check=True).stdout.split()

    def runs(self):
        d = os.path.join(self.root, C.RUNS_DIR)
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def assert_refused(self, tasks, verification=True):
        before = self.branches()
        rc, out, err = self.run_init(tasks, verification)
        self.assertEqual(rc, 2, out + err)
        fails = [ln for ln in err.splitlines() if ln.startswith("FAIL: ")]
        self.assertEqual(len(fails), 1, err)
        self.assertTrue(fails[0].startswith("FAIL: task T1 cells: "), err)
        self.assertEqual(self.runs(), [], "a refused init left a run directory")
        self.assertEqual(self.branches(), before, "a refused init cut a branch")
        self.assertNotIn("RUN:", out)
        return fails[0]

    def test_not_a_list(self):
        self.assertIn('"Note.titled x api"', self.assert_refused([celled(A)]))

    def test_null(self):
        self.assert_refused([celled(None)])

    def test_empty(self):
        self.assertIn("non-empty list", self.assert_refused([celled([])]))

    def test_a_non_string_entry(self):
        self.assertIn("5 is not", self.assert_refused([celled([A, 5])]))

    def test_a_non_cell_entry(self):
        line = self.assert_refused([celled([A, "Note x api"])])
        self.assertIn('"Note x api" is not a <Name>.<variant> x <surface> cell', line)

    def test_a_bad_name(self):
        self.assert_refused([celled(["1Note.titled x api"])])

    def test_a_repeat_after_canonical_form(self):
        line = self.assert_refused([celled([A, "Note.titled\tx   api"])])
        self.assertIn('"Note.titled x api" is listed twice', line)

    def test_cells_without_a_verification_block(self):
        line = self.assert_refused([celled([A], features=())], verification=False)
        self.assertIn("no verification block", line)

    def test_a_valid_list_starts_a_run(self):
        rc, out, err = self.run_init([celled([A, "Note. untitled x  api"])])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("RUN:", out)

    def test_an_uncelled_plan_gets_the_same_init(self):
        tasks = [task("T1", ["notes-create"])]
        self.assertEqual(C.plan_cell_problems(payload(tasks)), [])
        rc, out, err = self.run_init(tasks)
        self.assertEqual(rc, 0, out + err)
        # The same plan in a fresh repo, with the cells check taken out: same output.
        self.root = repo()
        add_verify_skill(self.root, FEATURES)
        with mock.patch.object(C, "plan_cell_problems", lambda plan: []):
            rc2, out2, err2 = self.run_init(tasks)

        def norm(s):
            return re.sub(r"run-\d{8}T\d{6}Z-[0-9a-f]{6}|\d{4}-\d\d-\d\dT[\d:.]+Z|"
                          r"[0-9a-f]{40}|[0-9a-f]{64}|/\S+", "X", s)
        self.assertEqual((rc2, norm(out2), norm(err2)), (rc, norm(out), norm(err)))


# ── the evidence gate ────────────────────────────────────────────────────────
class CellVerdict(CellGate):
    def test_one_of_two_cells_recorded_is_cell_unproven_and_a_new_verifier(self):
        self.init([celled([A, B])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A])
        before = self.state().tasks["T1"]
        disp = len(self.dispatches())
        rc, out, err = self.evidence()
        self.assertEqual((rc, out.splitlines()),
                         (3, ["EVIDENCE: T1 reject cell-unproven %s" % B]), err)
        # U1: names the task and the cell, and says what to do next.
        self.assertIn("task T1 covers cell %s" % json.dumps(B), err)
        self.assertIn("--cell %s" % json.dumps(B), err)
        self.assertIn("record a fail", err)
        t = self.state().tasks["T1"]
        self.assertEqual(t["status"], "reviewing")
        self.assertEqual((t["repairs"], t.get("failures")),
                         (before["repairs"], before.get("failures")))
        self.assertEqual(t["verifier_redos"], 1)
        self.assertEqual(t["evidence"]["reason"], "cell-unproven")
        new = self.dispatches()[disp:]
        self.assertEqual([e["kind"] for e in new], ["verifier"])
        rc, out, _ = self.run_cmd("resume")
        self.assertIn("NEXT: T1 dispatch-verifier %s" % sha, out)
        self.assertNotIn("dispatch-repair", out)
        self.assertIn("cell-unproven", C.EVIDENCE_REDO)
        self.assertNotIn("cell-unproven", C.EVIDENCE_REPAIR + C.EVIDENCE_PARK)
        # The new verifier drives both cells: the same head passes.
        self.record("notes-create", sha, cells=[A, B])
        rc, out, err = self.evidence()
        self.assertEqual((rc, out.strip()), (0, "EVIDENCE: T1 pass %s" % sha), err)
        rc, out, err = self.run_cmd("merge", "T1")
        self.assertEqual(rc, 0, out + err)
        self.assertTrue(self.proven())

    def test_cell_unproven_redos_are_bounded(self):
        self.init([celled([A, B])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A])
        for _ in range(4):
            self.evidence()
        t = self.state().tasks["T1"]
        self.assertEqual((t["status"], t["park_reason"], t["repairs"]),
                         ("parked", "evidence_redo_exhausted", 0))

    def test_a_record_listing_every_cell_passes(self):
        self.init([celled([A, B])])
        _, sha = self.build()
        # Written in another spacing: both sides are compared in canonical form.
        self.record("notes-create", sha, cells=["Note.untitled  x\tapi", A])
        rc, out, err = self.evidence()
        self.assertEqual((rc, out.strip()), (0, "EVIDENCE: T1 pass %s" % sha), err)

    def test_no_cells_in_the_record_is_the_first_cell_unproven(self):
        self.init([celled([A, B])])
        _, sha = self.build()
        self.record("notes-create", sha)
        self.assertEqual(self.evidence()[1].strip(),
                         "EVIDENCE: T1 reject cell-unproven %s" % A)

    def test_a_non_list_cells_in_the_record_lists_no_cell(self):
        self.init([celled([A])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=A)
        self.assertEqual(self.evidence()[1].strip(),
                         "EVIDENCE: T1 reject cell-unproven %s" % A)

    def test_cells_across_two_touched_features_combine(self):
        self.init([celled([A, B], features=("notes-create", "notes-list"))])
        _, sha = self.build(files=("t1.txt", "src/list.py"))
        self.record("notes-create", sha, cells=[A])
        self.record("notes-list", sha, cells=[B])
        rc, out, err = self.evidence()
        self.assertEqual((rc, out.strip()), (0, "EVIDENCE: T1 pass %s" % sha), err)

    def test_a_record_by_another_verifier_does_not_count(self):
        self.init([celled([A, B])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A], instance="a")
        self.record("notes-create", sha, cells=[A, B], instance="b", verifier="someone")
        self.assertEqual(self.evidence()[1].strip(),
                         "EVIDENCE: T1 reject cell-unproven %s" % B)

    def test_a_failing_record_does_not_count(self):
        self.init([celled([A])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A], result="fail")
        rc, out, _ = self.evidence()
        self.assertEqual((rc, out.strip()), (3, "EVIDENCE: T1 reject evidence-failed "
                                                "notes-create"))

    def test_a_cell_the_records_drop_after_the_verdict_blocks_the_merge(self):
        self.init([celled([A, B])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A, B])
        self.assertEqual(self.evidence()[0], 0)
        self.record("notes-create", sha, cells=[A])  # the same record, rewritten
        rc, _, err = self.run_cmd("merge", "T1")
        self.assertEqual(rc, 2)
        self.assertIn("cell-unproven", err)
        self.assertFalse(self.proven())

    def test_an_uncelled_task_gets_the_same_verdict(self):
        self.init([task("T1", ["notes-create"])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A])  # cells on a record change nothing
        st = self.state()
        v = C.evidence_verdict(st, st.tasks["T1"], sha, "verifier", "T1")
        self.assertEqual(set(v), {"ok", "reason", "feature", "features", "paths", "doctor",
                                  "observed"})
        self.assertTrue(v["ok"], v)
        rc, out, err = self.evidence()
        self.assertEqual((rc, out.strip()), (0, "EVIDENCE: T1 pass %s" % sha), err)


class CellsUnreadable(CellGate):
    """A pinned plan whose cells init would refuse, built by hand: init's cells check is
    bypassed, so the plan file and its pin agree."""

    def assert_parks(self, cells):
        plan = write_plan_envelope(self.root, plan=payload([celled(cells)]))
        write_grant(self.root, plan)
        with mock.patch.object(C, "plan_cell_problems", lambda plan: []):
            rc, out, err = self.run_cmd("init", "--plan", plan)
        self.assertEqual(rc, 0, out + err)
        _, sha = self.build()
        self.record("notes-create", sha)  # no cells: cell-unproven, were cells readable
        rc, out, err = self.evidence()
        self.assertEqual((rc, out.splitlines()),
                         (3, ["EVIDENCE: T1 reject cells-unreadable",
                              "PARK: T1 cells-unreadable"]), err)
        self.assertIn("task T1", err)
        self.assertNotIn("Traceback", out + err)
        t = self.state().tasks["T1"]
        self.assertEqual((t["status"], t["park_reason"]), ("parked", "cells-unreadable"))

    def test_a_string(self):
        self.assert_parks(A)

    def test_null(self):
        self.assert_parks(None)

    def test_empty(self):
        self.assert_parks([])

    def test_a_number_entry(self):
        self.assert_parks([5])

    def test_a_non_cell_entry(self):
        self.assert_parks(["Note x api"])

    def test_a_repeat(self):
        self.assert_parks([A, "Note.titled  x api"])

    def test_cells_are_never_read_from_state(self):
        self.init([celled([A])])
        _, sha = self.build()
        self.record("notes-create", sha, cells=[A])
        st = self.state()
        self.assertNotIn("cells", st.tasks["T1"])
        st.tasks["T1"]["cells"] = [B]
        self.assertTrue(C.evidence_verdict(st, st.tasks["T1"], sha, "verifier", "T1")["ok"])


class CellsAfterTiers(CellGate, TierGate):
    def test_tier_below_required_is_reported_before_cell_unproven(self):
        t = tiered()
        t["cells"] = [A]
        self.init([t])
        _, sha = self.build()
        self.record("notes-create", sha)  # no cells, and no proof records
        rc, out, _ = self.evidence()
        self.assertEqual((rc, out.strip()),
                         (3, "EVIDENCE: T1 reject tier-below-required notes-create:C1"))

    def test_a_tiered_celled_task_with_every_proof_reaches_the_cell_check(self):
        t = tiered()
        t["cells"] = [A]
        self.init([t])
        _, sha = self.build()
        self.record("notes-create", sha)
        self.proof("C1", sha)
        self.proof("C2", sha)
        self.assertEqual(self.evidence()[1].strip(),
                         "EVIDENCE: T1 reject cell-unproven %s" % A)


# ── the verifier brief ───────────────────────────────────────────────────────
class Brief(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        add_verify_skill(self.root, FEATURES)

    def brief(self, t, kind="verifier", verification=True):
        plan = write_plan_envelope(self.root, plan=payload([t], verification))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = C.main(["brief", kind, "T1", "--plan", plan, "--base", "main",
                         "--root", self.root])
        return rc, out.getvalue(), err.getvalue()

    def test_the_brief_lists_the_cells_and_how_to_record_them(self):
        rc, out, err = self.brief(celled(["Note. titled x  api", B]))
        self.assertEqual(rc, 0, err)
        self.assertIn("You are verifying task `T1`", out)
        self.assertIn("\n- `%s`\n- `%s`\n" % (A, B), out)
        self.assertIn("pass --cell <cell> once for\neach of these cells that you drove", out)
        self.assertIn("record the feature that ought to drive it as a fail, with "
                      "--observed naming\nthe cell", out)
        self.assertLess(out.index("Cells:"), out.index("Then run the skill's Cleanup."))

    def test_an_uncelled_brief_is_the_celled_one_without_the_cells_paragraph(self):
        rc, celled_out, err = self.brief(celled([A]))
        self.assertEqual(rc, 0, err)
        rc, plain, err = self.brief(task("T1", ["notes-create"]))
        self.assertEqual(rc, 0, err)
        self.assertNotIn("Cells:", plain)
        self.assertNotIn("--cell", plain)
        para = C.VERIFIER_CELLS.replace("<cells>", "\n- `%s`" % A)
        self.assertEqual(celled_out.replace(para, "", 1), plain)

    def test_the_reviewer_brief_bytes_do_not_change(self):
        rc, with_cells, err = self.brief(celled([A, B]), kind="reviewer")
        self.assertEqual(rc, 0, err)
        rc, without, err = self.brief(task("T1", ["notes-create"]), kind="reviewer")
        self.assertEqual(rc, 0, err)
        self.assertEqual(with_cells, without)

    def test_an_ungated_plan_has_no_verifier_brief(self):
        rc, out, err = self.brief(task("T1", []), verification=False)
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("no verification block", err)

    def test_a_malformed_cells_list_has_no_brief(self):
        rc, out, err = self.brief(celled([A, "nope"]))
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("task T1 cells:", err)


# ── parity with ontology_grammar.parse_cell ──────────────────────────────────
HARD = ["Note.titled x api", "Note.\ttitled\tx\tapi", "  Note.titled   x   api  ",
        "Note. titled x  api", "Note.a.b x api", "Note.a b x api", "Note.v x a x b",
        "Note.v x  a  x  b", "Backend.file x reopen", "Note-1_b.v x s", "1Note.v x s",
        "_Note.v x s", "Note x api", "Note.v x", "Note.v xapi", "Note.x x", ".v x s",
        "Note..v x s", "Note.v\nx s", "N.v X s", "Nö.v x s", "", "x"]


@unittest.skipUnless(os.path.isfile(GRAMMAR),
                     "spec-first-planning/assets/ontology_grammar.py is not in this "
                     "checkout, so there is no parse_cell to compare with")
class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("ontology_grammar_parity", GRAMMAR)
        cls.G = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.G)

    def test_the_conductor_agrees_with_parse_cell(self):
        for text in HARD:
            with self.subTest(text=text):
                parts = self.G.parse_cell(text)
                want = "%s.%s x %s" % parts if parts else None
                self.assertEqual(C.canonical_cell(text), want)

    def test_the_patterns_are_the_same(self):
        self.assertEqual(C.CELL_NAME_RE.pattern, self.G.NAME_RE.pattern)
        self.assertEqual(C.CELL_RE.pattern, self.G._CELL_RE.pattern)


if __name__ == "__main__":
    unittest.main()
