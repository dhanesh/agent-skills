#!/usr/bin/env python3
"""Unit tests for `verify_evidence.py record --cell` (spec R4; stdlib only, offline).

Each test drives the real CLI in a subprocess against a scratch git repository. The
recorder has its own small cell check (canonical_cell) because it is copied alone into
every generated verify skill; the parity part runs it and spec-first-planning's
`ontology_grammar.parse_cell` on one fixture list, and skips with a reason when
spec-first-planning is not in the repository. A last part checks that the three copies of
the recorder are byte-identical, and skips with a reason when the other copies are absent.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "verify_evidence.py")
REPO = os.path.dirname(os.path.dirname(HERE))
GRAMMAR = os.path.join(REPO, "spec-first-planning", "assets", "ontology_grammar.py")
COPIES = [
    os.path.join(REPO, ".claude", "skills", "verify-agent-skills", "scripts",
                 "verify_evidence.py"),
    os.path.join(REPO, "verification-skill-forge", "eval", "fixtures", "notes-app",
                 ".claude", "skills", "verify-notes", "scripts", "verify_evidence.py"),
]

# The fields of a runtime record before cells existed (the recorder writes keys sorted).
BASE_KEYS = ["schema", "kind", "instance", "feature", "sha", "verifier", "result", "action",
             "observed", "side_effects", "artifacts", "captured_at"]

GENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

# Hard cases from D15, plus the inputs where a join-only comparison and parse_cell differ.
PARITY_FIXTURES = [
    "Note.titled x api",
    "Note.titled\tx\tapi",
    "\tNote.titled x api ",
    "Note.v1.2 x api",
    "Note.long title x web form",
    "Note.titled x api x cli",
    "1Note.titled x api",
    "Note.titled api",
    "",
    "   ",
    "Note. titled x api",
    "Note.titled  x  api",
    "Note.titled X api",
    "Note.titled x",
    "Note.titled x   ",
    "Note x api",
    ".titled x api",
    "No te.titled x api",
    "`Note.titled x api`",
    "Note.`titled` x api",
    "Note_2-b.x x y",
]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class RecordCells(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.root = os.path.join(self.tmp, "app")
        os.makedirs(self.root)
        with open(os.path.join(self.root, "app.txt"), "w", encoding="utf-8") as f:
            f.write("app\n")
        for args in (("init", "-q", "-b", "main"), ("add", "-A"),
                     ("commit", "-q", "-m", "x")):
            subprocess.run(["git", "-C", self.root, *args], env=GENV, check=True,
                           capture_output=True)
        self.sha = subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"],
                                  capture_output=True, text=True, check=True).stdout.strip()
        self.ev = os.path.join(self.tmp, "evidence")
        self.art = os.path.join(self.tmp, "shot.txt")
        with open(self.art, "w", encoding="utf-8") as f:
            f.write("captured\n")
        self.record = os.path.join(self.ev, "a", "notes-create", self.sha, "evidence.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_record(self, *extra):
        env = dict(GENV, VERIFY_EVIDENCE_DIR=self.ev)
        args = [sys.executable, SCRIPT, "record", "--instance", "a",
                "--feature", "notes-create", "--verifier", "v1", "--worktree", self.root]
        return subprocess.run(args + list(extra), capture_output=True, text=True, env=env)

    def run_runtime(self, *cells):
        extra = ["--result", "pass", "--action", "created a note",
                 "--observed", "the note is listed", "--side-effect", "row in db",
                 "--artifact", self.art]
        for c in cells:
            extra += ["--cell", c]
        return self.run_record(*extra)

    def read(self):
        with open(self.record, encoding="utf-8") as f:
            return json.load(f)

    def assertRefused(self, r, *needles):
        self.assertEqual(r.returncode, 2, r.stderr)
        for n in needles:
            self.assertIn(n, r.stderr)
        self.assertFalse(os.path.exists(self.record), "a refused record was written")

    def test_two_cells_land_canonical_in_order(self):
        r = self.run_runtime("Note.untitled\tx  web form", "Note. titled x api")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("EVIDENCE: pass", r.stdout)
        rec = self.read()
        self.assertEqual(rec["cells"], ["Note.untitled x web form", "Note.titled x api"])
        self.assertEqual(set(rec) - set(BASE_KEYS), {"cells"})

    def test_no_cell_writes_no_cells_key(self):
        r = self.run_runtime()
        self.assertEqual(r.returncode, 0, r.stderr)
        rec = self.read()
        self.assertNotIn("cells", rec)
        self.assertEqual(sorted(rec), sorted(BASE_KEYS))
        self.assertEqual(rec["sha"], self.sha)
        self.assertEqual(rec["artifacts"], [{"path": "shot.txt",
                                             "sha256": sha256(self.art)}])

    def test_malformed_cell_exits_2_naming_it(self):
        for bad in ("Note.titled api", "1Note.titled x api", "", "`Note.titled x api`"):
            with self.subTest(cell=bad):
                r = self.run_runtime("Note.titled x api", bad)
                self.assertRefused(r, "--cell %r is not a cell" % bad,
                                   "<Name>.<variant> x <surface>")

    def test_repeated_cell_after_canonicalising_exits_2(self):
        r = self.run_runtime("Note.titled x api", "Note. titled\tx api ")
        self.assertRefused(r, "repeats the cell 'Note.titled x api'",
                           repr("Note. titled\tx api "))

    def test_cell_with_tier_exits_2(self):
        r = self.run_record("--tier", "proved", "--tool", "verus", "--clauses", "C1",
                            "--cmd", "verus x.rs", "--cell", "Note.titled x api")
        self.assertRefused(r, "--cell cannot be used with --tier")
        self.assertFalse(os.path.exists(self.ev), "nothing may be written with --tier")


class Parity(unittest.TestCase):
    def test_recorder_matches_parse_cell(self):
        if not os.path.isfile(GRAMMAR):
            self.skipTest("spec-first-planning/assets/ontology_grammar.py is not in this "
                          "repository, so there is no parse_cell to compare with")
        g = load("ontology_grammar_parity", GRAMMAR)
        v = load("verify_evidence_parity", SCRIPT)
        for text in PARITY_FIXTURES:
            with self.subTest(cell=text):
                parsed = g.parse_cell(text)
                want = None if parsed is None else "%s.%s x %s" % parsed
                self.assertEqual(v.canonical_cell(text), want)


class Copies(unittest.TestCase):
    def test_three_copies_are_byte_identical(self):
        present = [c for c in COPIES if os.path.isfile(c)]
        if len(present) != len(COPIES):
            self.skipTest("the other recorder copies are not in this repository: %s"
                          % ", ".join(os.path.relpath(c, REPO) for c in COPIES
                                      if c not in present))
        want = sha256(SCRIPT)
        for c in COPIES:
            with self.subTest(copy=os.path.relpath(c, REPO)):
                self.assertEqual(sha256(c), want, "copy drifted: cp the source over it")


if __name__ == "__main__":
    unittest.main()
