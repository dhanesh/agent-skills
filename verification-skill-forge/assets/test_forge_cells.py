#!/usr/bin/env python3
"""Unit tests for a feature's `- cells:` line in `forge.py lint` (stdlib only, offline).

A cell is `<Name>.<variant> x <surface>`. Forge has its own small check (cell_problem,
canonical_cell) instead of a vendored grammar module. The parity part runs that check and
spec-first-planning's `ontology_grammar.parse_cell` on one fixture list, so the two cannot
drift apart; it skips with a reason when spec-first-planning is not in the repository.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FORGE = os.path.join(HERE, "forge.py")
FIXTURE = os.path.join(os.path.dirname(HERE), "eval", "fixtures", "notes-app")
VERIFY = os.path.join(".claude", "skills", "verify-notes")
FEATURE = os.path.join(VERIFY, "features", "notes-create.md")
REL = "features/notes-create.md"
HEADER_END = "- constraints: notes:B1\n"
GRAMMAR = os.path.join(os.path.dirname(os.path.dirname(HERE)), "spec-first-planning",
                       "assets", "ontology_grammar.py")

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
    "Note.titled X api",
    "Note.titled x",
    "Note.titled x   ",
    "Note x api",
    ".titled x api",
    "No te.titled x api",
    "`Note.titled x api`",
    "Note_2-b.x x y",
]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(*args):
    return subprocess.run([sys.executable, FORGE, *args], capture_output=True, text=True)


class CellsLintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "app")
        shutil.copytree(FIXTURE, self.root)
        self.vd = os.path.join(self.root, VERIFY)
        self.feature = os.path.join(self.root, FEATURE)
        with open(self.feature, encoding="utf-8") as f:
            self.plain = f.read()
        self.assertIn(HEADER_END, self.plain)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def lint(self, cells_line):
        """Lint the fixture with `cells_line` (or no cells line when None)."""
        text = self.plain
        if cells_line is not None:
            text = text.replace(HEADER_END, HEADER_END + cells_line + "\n", 1)
        with open(self.feature, "w", encoding="utf-8") as f:
            f.write(text)
        return cli("lint", self.vd)

    def fail_lines(self, r):
        return [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]

    def assertFailsOn(self, r, entry, words):
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("LINT_RESULT: FAIL", r.stdout)
        lines = self.fail_lines(r)
        hits = [ln for ln in lines if REL in ln and entry in ln and words in ln]
        self.assertTrue(hits, "no FAIL line names %s, %r and %r: %s"
                        % (REL, entry, words, lines))

    def assertPasses(self, r):
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_no_cells_line_lints_as_before(self):
        self.assertPasses(self.lint(None))

    def test_canonical_cells_pass(self):
        self.assertPasses(self.lint("- cells: Note.titled x api, Note.untitled x api"))

    def test_malformed_cell_fails_naming_file_and_entry(self):
        r = self.lint("- cells: Note.titled x api, 1Note.bad x api")
        self.assertFailsOn(r, "'1Note.bad x api'", "is not a cell")
        self.assertEqual(len(self.fail_lines(r)), 1, r.stdout)

    def test_cell_with_no_x_fails(self):
        self.assertFailsOn(self.lint("- cells: Note.titled api"), "'Note.titled api'",
                           "is not a cell")

    def test_repeat_after_whitespace_normalisation_fails(self):
        r = self.lint("- cells: Note.titled x api, Note.titled \t x  api")
        self.assertFailsOn(r, "Note.titled x api", "is listed twice")
        self.assertEqual(len(self.fail_lines(r)), 1, r.stdout)

    def test_empty_entry_fails(self):
        self.assertFailsOn(self.lint("- cells: Note.titled x api, , Note.untitled x api"),
                           "''", "is not a cell")

    def test_empty_cells_line_fails(self):
        self.assertFailsOn(self.lint("- cells:"), "cells", "lists no cells")

    def test_fix_then_pass(self):
        """The R3 proof: a malformed cell fails, the fixed map passes."""
        r = self.lint("- cells: Note.titled api")
        self.assertFailsOn(r, "'Note.titled api'", "is not a cell")
        self.assertPasses(self.lint("- cells: Note.titled x api"))


class CellCheckTests(unittest.TestCase):
    def setUp(self):
        self.forge = load("forge_under_test", FORGE)

    def test_canonical_form(self):
        self.assertEqual(self.forge.canonical_cell("\tNote. titled\tx  api "),
                         "Note.titled x api")
        self.assertIsNone(self.forge.canonical_cell("Note.titled api"))

    def test_cell_problem(self):
        self.assertIsNone(self.forge.cell_problem("Note.titled x api"))
        self.assertIn("name", self.forge.cell_problem("1Note.titled x api"))
        self.assertTrue(self.forge.cell_problem(""))


class ParityTests(unittest.TestCase):
    """Forge's check and ontology_grammar.parse_cell agree on every fixture."""

    def setUp(self):
        if not os.path.isfile(GRAMMAR):
            self.skipTest("spec-first-planning is not in this repository (%s missing), so "
                          "there is no parse_cell to compare with" % GRAMMAR)
        self.grammar = load("ontology_grammar_parity", GRAMMAR)
        self.forge = load("forge_parity", FORGE)

    def test_agree_on_every_fixture(self):
        for text in PARITY_FIXTURES:
            with self.subTest(cell=text):
                parsed = self.grammar.parse_cell(text)
                ours = self.forge.canonical_cell(text)
                problem = self.forge.cell_problem(text)
                self.assertEqual(parsed is None, ours is None, "accept/reject differs")
                self.assertEqual(parsed is None, problem is not None,
                                 "cell_problem disagrees with canonical_cell")
                if parsed is not None:
                    self.assertEqual(ours, "%s.%s x %s" % parsed, "canonical form differs")

    def test_fixtures_hold_both_outcomes(self):
        outcomes = {self.grammar.parse_cell(t) is None for t in PARITY_FIXTURES}
        self.assertEqual(outcomes, {True, False})


if __name__ == "__main__":
    unittest.main()
