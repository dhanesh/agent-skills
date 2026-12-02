#!/usr/bin/env python3
"""Unit tests for rule O6: a spec imports terms from a durable ontology file with
`spec_lint.py --ontology <file>` and `- USE <Name>[: <variants> over <surfaces>]` bullets.
Stdlib-only, offline, deterministic. Every fixture is written to a temp dir; no test
writes a real docs/ontology.md.

Run standalone:  python3 spec-first-planning/assets/test_spec_ontology_import.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ontology_grammar as og  # noqa: E402
import spec_lint  # noqa: E402

SPEC_LINT = os.path.join(HERE, "spec_lint.py")
REPO = os.path.dirname(os.path.dirname(HERE))
# A committed spec that passes --unattended and has no ## Ontology section.
BASE_SPEC = os.path.join(REPO, "docs", "factory", "2026-12-02-domain-ontology-step-spec.md")

# A three-by-three VARSET, a TERM with no VARSET, an NA line, an INV, an STD, and a
# proposal that the owner has not accepted yet.
DURABLE = """\
# Ontology

The durable ontology of this repo. Only the owner edits it.

## Ontology
- TERM Backend: a storage engine that holds the graph (identity: backend id; values: memory | file | remote)
- TERM Tenant: a customer account (identity: tenant id)
- VARSET Backend: memory, file, remote over reopen, query, export
- NA Backend.memory x reopen: a memory backend has no state to reopen
- INV1: Node order is the same on every backend (terms: Backend; kind: order)
- STD Backend: RFC 8259 JSON (suite: none)

## Proposed
- TERM Region: a deployment region (identity: region code)
"""

SUBSET = "- USE Backend: memory, file over reopen, query\n"
FOUR_CELLS = ("Backend.memory x reopen, Backend.file x reopen, "
              "Backend.memory x query, Backend.file x query")


def with_ontology(text, body):
    """The base spec with a ## Ontology section (body) placed before ## Requirements."""
    return text.replace("## Requirements\n", "## Ontology\n%s\n## Requirements\n" % body, 1)


def with_covers(text, rnum, hint):
    """The spec with a '[covers: hint]' appended to requirement R<rnum>'s bullet."""
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln.startswith("- R%d: " % rnum):
            lines[i] = ln + " [covers: %s]" % hint
            return "\n".join(lines)
    raise AssertionError("no R%d bullet" % rnum)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(BASE_SPEC, encoding="utf-8") as f:
            cls.base = f.read()
        assert spec_lint.parse_spec(cls.base)["ontology"] is None
        assert cls.base.count("\n## Requirements\n") == 1

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_lint(self, spec_text, *flags, durable=DURABLE):
        """Run the CLI on spec_text. durable=None passes no --ontology flag."""
        spec = self.write("spec.md", spec_text)
        args = list(flags)
        if durable is not None:
            args += ["--ontology", self.write("ontology.md", durable)]
        return subprocess.run([sys.executable, "-I", SPEC_LINT, *args, spec],
                              capture_output=True, text=True, cwd=self.tmp)

    def fails(self, r):
        return [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL:")]

    def assert_pass(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS"), r.stdout)

    def assert_one_fail(self, r, *needles):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        fails = self.fails(r)
        self.assertEqual(len(fails), 1, r.stdout)
        for needle in needles:
            self.assertIn(needle, fails[0])
        return fails[0]

    def subset_spec(self, section=SUBSET, cells=FOUR_CELLS):
        t = with_ontology(self.base, section)
        return with_covers(t, 1, cells) if cells else t


class TestImportProof(_Base):
    """The proof an agent drives: a covered two-by-two subset passes; an unknown name fails."""

    def test_covered_subset_passes(self):
        r = self.run_lint(self.subset_spec(), "--unattended")
        self.assert_pass(r)
        self.assertNotIn("WARN:", r.stdout)

    def test_unknown_imported_name_fails(self):
        r = self.run_lint(self.subset_spec("- USE Proxy\n", cells=None), "--unattended")
        f = self.assert_one_fail(r, "FAIL: O6: 'USE Proxy'", "not a TERM in",
                                 os.path.join(self.tmp, "ontology.md"),
                                 "Backend, Tenant", "ask the ontology owner")

    def test_cells_outside_subset_not_required(self):
        # The durable VARSET has nine cells; only the four imported ones need cover,
        # and the durable NA line for Backend.memory x reopen does not carry over.
        issues = spec_lint.lint(self.subset_spec(), "unattended",
                                durable=spec_lint.parse_ontology_file(DURABLE, "o.md"))
        self.assertEqual(issues, [])
        self.assertFalse([i for i in issues if "remote" in i or "export" in i])

    def test_uncovered_cell_inside_subset_fails_o3(self):
        # Proves the O3 check runs on imported cells at all.
        three = "Backend.memory x reopen, Backend.file x reopen, Backend.memory x query"
        r = self.run_lint(self.subset_spec(cells=three), "--unattended")
        self.assert_one_fail(r, "FAIL: O3: cell 'Backend.file x query' is not covered",
                             "[covers: Backend.file x query]")

    def test_imported_cell_marked_na_in_spec_passes(self):
        section = SUBSET + "- NA Backend.memory x reopen: a memory backend has no state\n"
        cells = "Backend.file x reopen, Backend.memory x query, Backend.file x query"
        self.assert_pass(self.run_lint(self.subset_spec(section, cells), "--unattended"))


class TestImportOutsideVarset(_Base):
    def test_variant_outside_varset_fails(self):
        r = self.run_lint(self.subset_spec("- USE Backend: memory, sqlite over reopen\n",
                                           cells=None))
        self.assert_one_fail(r, "FAIL: O6: 'USE Backend: ...' names variant 'sqlite'",
                             "not in 'VARSET Backend'", "variants: memory, file, remote",
                             "import only variants of that VARSET")

    def test_surface_outside_varset_fails(self):
        r = self.run_lint(self.subset_spec("- USE Backend: memory, file over cookie\n",
                                           cells=None))
        self.assert_one_fail(r, "FAIL: O6: 'USE Backend: ...' names surface 'cookie'",
                             "surfaces: reopen, query, export")

    def test_subset_of_name_with_no_varset_fails(self):
        r = self.run_lint(self.subset_spec("- USE Tenant: a, b over web\n", cells=None))
        self.assert_one_fail(r, "FAIL: O6: 'USE Tenant: ...' imports a subset",
                             "has no 'VARSET Tenant'", "write 'USE Tenant'")

    def test_hint_outside_imported_subset_fails_o2(self):
        t = with_covers(self.subset_spec(), 2, "Backend.remote x reopen")
        r = self.run_lint(t)
        self.assert_one_fail(r, "FAIL: O2: R2 [covers: ...] names variant 'remote'",
                             "not in the imported subset", "'USE Backend: ...' subset")

    def test_one_variant_subset_passes(self):
        t = self.subset_spec("- USE Backend: file over reopen\n", "Backend.file x reopen")
        self.assert_pass(self.run_lint(t, "--unattended"))


class TestImportDecisions(_Base):
    def test_imported_name_counts_as_term_for_o2(self):
        section = ("- USE Backend\n- USE Tenant\n"
                   "- INV1: One tenant owns each backend (terms: Backend, Tenant; "
                   "kind: ownership; reqs: R1)\n")
        self.assert_pass(self.run_lint(self.subset_spec(section, cells=None), "--unattended"))

    def test_bare_use_imports_term_only(self):
        # Decision: 'USE <Name>' imports the TERM, never the matrix, so none of the
        # nine durable cells is required.
        self.assert_pass(self.run_lint(self.subset_spec("- USE Backend\n", cells=None)))

    def test_bare_use_cell_hint_says_use_subset_form(self):
        r = self.run_lint(self.subset_spec("- USE Backend\n", "Backend.file x query"))
        self.assert_one_fail(r, "FAIL: O2: R1 [covers: ...]", "'USE Backend' imports the TERM "
                             "only", "write 'USE Backend: <variants> over <surfaces>'")

    def test_local_term_with_imported_name_is_o1_duplicate(self):
        section = "- TERM Tenant: a customer (identity: tenant id)\n- USE Tenant\n"
        r = self.run_lint(self.subset_spec(section, cells=None))
        self.assert_one_fail(r, "FAIL: O1: TERM name 'Tenant' is declared in '## Ontology' "
                             "and also imported by 'USE Tenant'", "remove the local TERM")

    def test_local_varset_with_subset_name_is_o1_duplicate(self):
        section = SUBSET + "- VARSET Backend: memory, file over reopen, query\n"
        r = self.run_lint(self.subset_spec(section))
        self.assert_one_fail(r, "FAIL: O1: VARSET name 'Backend' is declared",
                             "keep one")

    def test_two_use_bullets_for_one_name_fail_o1(self):
        r = self.run_lint(self.subset_spec("- USE Tenant\n- USE Tenant\n", cells=None))
        self.assert_one_fail(r, "FAIL: O1: USE name 'Tenant' is declared 2 times")

    def test_use_without_ontology_flag_fails(self):
        r = self.run_lint(self.subset_spec(), durable=None)
        self.assert_one_fail(r, "FAIL: O6:", "'USE Backend'",
                             "no durable ontology file was given",
                             "pass --ontology <file>")

    def test_proposed_bullet_cannot_be_imported(self):
        r = self.run_lint(self.subset_spec("- USE Region\n", cells=None))
        self.assert_one_fail(r, "FAIL: O6: 'USE Region' names a bullet under '## Proposed'",
                             "ask the ontology owner to move it out of '## Proposed'")

    def test_proposed_varset_cannot_be_imported(self):
        doc = DURABLE + "- VARSET Tenant: free, paid over web, api\n"
        r = self.run_lint(self.subset_spec("- USE Tenant: free over web\n", cells=None),
                          durable=doc)
        self.assert_one_fail(r, "FAIL: O6: 'USE Tenant: ...' imports a subset",
                             "'VARSET Tenant' is under '## Proposed'",
                             "ask the ontology owner to move it out of '## Proposed'")

    def test_local_varset_over_bare_import_with_durable_varset_fails(self):
        section = "- USE Backend\n- VARSET Backend: sqlite, redis over cookie\n"
        cells = ("Backend.sqlite x cookie, Backend.redis x cookie")
        r = self.run_lint(self.subset_spec(section, cells))
        self.assert_one_fail(r, "FAIL: O6: '## Ontology' declares 'VARSET Backend'",
                             "already has 'VARSET Backend'", "write 'USE Backend: <variants>")

    def test_local_varset_over_bare_import_without_durable_varset_passes(self):
        section = "- USE Tenant\n- VARSET Tenant: free, paid over web\n"
        cells = "Tenant.free x web, Tenant.paid x web"
        self.assert_pass(self.run_lint(self.subset_spec(section, cells)))

    def test_none_section_unchanged_with_ontology_flag(self):
        self.assert_pass(self.run_lint(with_ontology(self.base, "- none\n"), "--unattended"))
        self.assert_pass(self.run_lint(with_ontology(self.base, "- none\n"), "--unattended",
                                       durable=None))

    def test_mode_flag_after_ontology_flag(self):
        spec = self.write("spec.md", self.subset_spec())
        onto = self.write("ontology.md", DURABLE)
        r = subprocess.run([sys.executable, "-I", SPEC_LINT, "--ontology", onto,
                            "--unattended", spec], capture_output=True, text=True)
        self.assert_pass(r)
        self.assertIn("mode=unattended", r.stdout)


class TestDurableFile(_Base):
    def test_missing_ontology_file_exits_2(self):
        spec = self.write("spec.md", self.subset_spec())
        missing = os.path.join(self.tmp, "nope", "ontology.md")
        r = subprocess.run([sys.executable, "-I", SPEC_LINT, "--ontology", missing, spec],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("cannot read --ontology file %s" % missing, r.stderr)
        self.assertIn("pass the path of a readable", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_undecodable_ontology_file_exits_2(self):
        spec = self.write("spec.md", self.subset_spec())
        bad = os.path.join(self.tmp, "ontology.md")
        with open(bad, "wb") as f:
            f.write(b"- TERM \xff\xfe broken\n")
        r = subprocess.run([sys.executable, "-I", SPEC_LINT, "--ontology", bad, spec],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("cannot read --ontology file", r.stderr)

    def test_ontology_flag_without_value_is_usage_error(self):
        spec = self.write("spec.md", self.subset_spec())
        r = subprocess.run([sys.executable, "-I", SPEC_LINT, spec, "--ontology"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run([sys.executable, "-I", SPEC_LINT, "--ontology"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--ontology <file>", r.stderr)

    def test_durable_grammar_error_names_the_file(self):
        bad = DURABLE.replace("- TERM Tenant: a customer account (identity: tenant id)",
                              "- TERM Tenant a customer account")
        r = self.run_lint(self.subset_spec(), durable=bad)
        path = os.path.join(self.tmp, "ontology.md")
        f = self.assert_one_fail(r, "FAIL: O1: %s: Ontology bullet 'TERM Tenant a customer" % path)
        # The error fails even when the spec imports nothing from the broken bullet.
        r = self.run_lint(with_ontology(self.base, "- none\n"), durable=bad)
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_durable_o2_and_o5_name_the_file(self):
        bad = DURABLE.replace("## Proposed\n", "- VARSET Proxy: alb, nginx over web\n"
                              "- TERM Mode: a run mode (identity: n/a; values: on | on)\n"
                              "## Proposed\n")
        r = self.run_lint(self.subset_spec(), durable=bad)
        fails = self.fails(r)
        self.assertEqual(r.returncode, 1, r.stdout)
        path = os.path.join(self.tmp, "ontology.md")
        self.assertTrue(any(f.startswith("FAIL: O2: %s: VARSET Proxy" % path) for f in fails),
                        fails)
        self.assertTrue(any(f.startswith("FAIL: O5: %s: TERM Mode" % path) for f in fails),
                        fails)
        self.assertEqual(len(fails), 2, fails)

    def test_durable_use_bullet_fails(self):
        bad = DURABLE.replace("## Proposed\n", "- USE Other\n## Proposed\n")
        r = self.run_lint(self.subset_spec(), durable=bad)
        self.assert_one_fail(r, "FAIL: O6: %s: Ontology bullet 'USE Other'"
                             % os.path.join(self.tmp, "ontology.md"))

    def test_bullets_in_fences_are_ignored(self):
        doc = DURABLE.replace("## Proposed\n", "```\n- not a bullet\n```\n## Proposed\n")
        self.assert_pass(self.run_lint(self.subset_spec(), durable=doc))

    def test_parse_ontology_file_shape(self):
        d = spec_lint.parse_ontology_file(DURABLE, "docs/ontology.md")
        self.assertEqual(d["errors"], [])
        self.assertEqual(sorted(d["terms"]), ["Backend", "Tenant"])
        self.assertEqual(d["varsets"]["Backend"]["variants"], ["memory", "file", "remote"])
        self.assertEqual(d["proposed"], {"Region"})


class TestUseGrammar(unittest.TestCase):
    def test_bare_and_subset_forms(self):
        e, errs = og.parse_bullet("USE Backend")
        self.assertEqual(errs, [])
        self.assertEqual((e["kind"], e["name"], e["variants"], e["surfaces"]),
                         ("use", "Backend", None, None))
        e, errs = og.parse_bullet("USE Backend: memory, file over reopen, query")
        self.assertEqual(errs, [])
        self.assertEqual((e["variants"], e["surfaces"]), (["memory", "file"], ["reopen", "query"]))

    def test_malformed_use_fails_o1(self):
        for bullet in ("USE", "USE Backend: memory, file", "USE Back.end",
                       "USE Backend: memory, memory over reopen"):
            with self.subTest(bullet=bullet):
                _e, errs = og.parse_bullet(bullet)
                self.assertTrue(errs and errs[0].startswith("O1: "), errs)

    def test_section_collects_uses(self):
        out = og.parse_section(["USE Backend", "USE Tenant: a, b over web"])
        self.assertEqual(out["errors"], [])
        self.assertEqual([u["name"] for u in out["uses"]], ["Backend", "Tenant"])


if __name__ == "__main__":
    unittest.main()
