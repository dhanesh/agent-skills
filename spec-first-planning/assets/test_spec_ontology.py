#!/usr/bin/env python3
"""Unit tests for the ## Ontology section (rule O1): ontology_grammar.py and its use in
spec_lint.py — stdlib-only, offline, deterministic.

Run standalone:  python3 spec-first-planning/assets/test_spec_ontology.py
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

FULL_SECTION = """\
- TERM Backend: a storage engine that holds the graph (with its own files) (identity: backend id; values: memory | file; standard: none)
- TERM Surface: an entry point a caller uses (identity: n/a)
- VARSET Backend: memory, file over reopen, /api/pages, session cookie
- NA Backend.memory x reopen: a memory backend has no state to reopen
- INV1: Node order is the same on every backend (terms: Backend; kind: order; reqs: R1, R2)
- INV2: Every surface answers for every backend (terms: Backend, Surface; kind: completeness; reqs: R3)
- STD Backend: RFC 8259 JSON (suite: none)
"""


def with_ontology(text, body):
    """The base spec with a ## Ontology section (body) placed before ## Requirements."""
    return text.replace("## Requirements\n", "## Ontology\n%s\n## Requirements\n" % body, 1)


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

    def run_lint(self, text, *flags):
        path = os.path.join(self.tmp, "spec.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return subprocess.run([sys.executable, "-I", SPEC_LINT, *flags, path],
                              capture_output=True, text=True, cwd=self.tmp)

    def o1(self, text):
        return [i for i in spec_lint.lint(text, "unattended") if i.startswith("O1:")]


class TestSpecLintOntology(_Base):
    def test_base_fixture_passes_unattended(self):
        self.assertEqual(spec_lint.lint(self.base, "unattended"), [])

    def test_malformed_term_bullet_fails_o1(self):
        t = with_ontology(self.base, "- TERM Backend a storage engine with no colon or fields\n")
        r = self.run_lint(t, "--unattended")
        self.assertEqual(r.returncode, 1, r.stdout)
        fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: O1:")]
        self.assertEqual(len(fails), 1, r.stdout)
        self.assertIn("TERM Backend a storage engine", fails[0])
        self.assertIn("write it as 'TERM <Name>:", fails[0])
        self.assertNotIn("WARN:", r.stdout)

    def test_none_passes(self):
        r = self.run_lint(with_ontology(self.base, "- none\n"), "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS"), r.stdout)
        self.assertNotIn("WARN:", r.stdout)

    def test_missing_section_warns_and_passes_in_every_mode(self):
        for flags in ((), ("--converged",), ("--unattended",)):
            with self.subTest(flags=flags):
                r = self.run_lint(self.base, *flags)
                self.assertEqual(r.returncode, 0, r.stdout)
                lines = r.stdout.splitlines()
                warns = [ln for ln in lines if ln.startswith("WARN:")]
                self.assertEqual(len(warns), 1, r.stdout)
                self.assertIn("'## Ontology'", warns[0])
                self.assertTrue(lines[-1].startswith("LINT_RESULT: PASS"), r.stdout)
                self.assertFalse(any(ln.startswith("FAIL:") for ln in lines))

    def test_missing_section_warns_on_a_failing_spec_too(self):
        t = self.base.replace("## Open questions", "## Open questionz")
        r = self.run_lint(t)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(sum(ln.startswith("WARN:") for ln in r.stdout.splitlines()), 1)
        self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: FAIL"))

    def test_inv_id_gap_fails(self):
        body = FULL_SECTION.replace("- INV2:", "- INV3:")
        issues = self.o1(with_ontology(self.base, body))
        self.assertEqual(len(issues), 1, issues)
        self.assertIn("INV1..INV2 in order", issues[0])
        self.assertIn("got INV1, INV3", issues[0])

    def test_repeated_term_name_fails(self):
        body = FULL_SECTION + "- TERM Backend: a second definition (identity: n/a)\n"
        issues = self.o1(with_ontology(self.base, body))
        self.assertEqual(len(issues), 1, issues)
        self.assertIn("TERM name 'Backend' is declared 2 times", issues[0])

    def test_full_section_passes_in_every_mode(self):
        t = with_ontology(self.base, FULL_SECTION)
        for flags in ((), ("--converged",), ("--unattended",)):
            with self.subTest(flags=flags):
                r = self.run_lint(t, *flags)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertNotIn("WARN:", r.stdout)
                self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS"))

    def test_parse_spec_exposes_the_section(self):
        spec = spec_lint.parse_spec(with_ontology(self.base, FULL_SECTION))
        onto = spec["ontology"]
        self.assertEqual([t["name"] for t in onto["terms"]], ["Backend", "Surface"])
        self.assertIsNone(spec_lint.parse_spec(self.base)["ontology"])

    def test_section_bad_in_light_mode_fails(self):
        issues = spec_lint.lint(with_ontology(self.base, "- TERM X:\n"), "light")
        self.assertTrue(any(i.startswith("O1:") for i in issues), issues)


class TestGrammar(unittest.TestCase):
    def section(self, text):
        return og.parse_section([ln[2:] for ln in text.splitlines() if ln.startswith("- ")])

    def test_full_section_parses(self):
        out = self.section(FULL_SECTION)
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["none"])
        term = out["terms"][0]
        self.assertEqual(term["definition"],
                         "a storage engine that holds the graph (with its own files)")
        self.assertEqual(term["identity"], "backend id")
        self.assertEqual(term["values"], ["memory", "file"])
        self.assertEqual(term["standard"], "none")
        self.assertIsNone(out["terms"][1]["values"])
        self.assertEqual(out["varsets"][0]["surfaces"], ["reopen", "/api/pages", "session cookie"])
        self.assertEqual(out["nas"][0]["variant"], "memory")
        self.assertEqual(out["invs"][1]["terms"], ["Backend", "Surface"])
        self.assertEqual(out["invs"][0]["reqs"], [1, 2])
        self.assertEqual(out["stds"][0]["suite"], "none")

    def test_none(self):
        self.assertTrue(og.parse_section(["none"])["none"])
        self.assertEqual(og.parse_section(["none"])["errors"], [])

    def test_none_mixed_with_bullets_fails(self):
        errs = og.parse_section(["none", "TERM A: a (identity: n/a)"])["errors"]
        self.assertTrue(any("mixes '- none'" in e for e in errs), errs)

    def test_empty_section_fails(self):
        self.assertTrue(og.parse_section([])["errors"])

    def test_malformed_bullets_fail(self):
        bad = [
            "FOO Bar: baz",
            "TERM Bad Name: def (identity: n/a)",
            "TERM A: def (values: a | b)",
            "TERM A: def (identity: n/a; colour: red)",
            "TERM A: (identity: n/a)",
            "TERM A: def (identity: n/a; values: a | | b)",
            "VARSET A: one over s",
            "VARSET A: x, y",
            "VARSET A: x, x over s",
            "NA A x s: reason",
            "NA A.v x s:",
            "INV1: stmt (terms: A; kind: shape; reqs: R1)",
            "INV1: stmt (terms: A)",
            "INV1: stmt (terms: A; kind: order; reqs: req1)",
            "INV: stmt (terms: A; kind: order)",
            "STD A: RFC 1 (suite)",
            "STD A: RFC 1",
        ]
        for b in bad:
            with self.subTest(bullet=b):
                _, errs = og.parse_bullet(b)
                self.assertTrue(errs, b)
                self.assertTrue(all(e.startswith("O1: ") for e in errs), errs)

    def test_later_rules_are_left_to_the_caller(self):
        # O2 (undefined name), O4 (no reqs), O5 (one value), O3 (duplicate NA) parse here.
        out = og.parse_section([
            "TERM A: def (identity: n/a; values: only)",
            "VARSET Undefined: x, y over s",
            "NA Undefined.x x s: r",
            "NA Undefined.x x s: r",
            "INV1: stmt (terms: Nope; kind: identity)",
            "STD Other: RFC 1 (suite: none)",
        ])
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["invs"][0]["has_reqs"])

    def test_repeated_varset_and_std_names_fail(self):
        out = og.parse_section(["VARSET A: x, y over s", "VARSET A: p, q over s",
                                "STD B: x (suite: none)", "STD B: y (suite: none)"])
        self.assertEqual(len(out["errors"]), 2, out["errors"])

    def test_covers_hint(self):
        cells, errs = og.parse_covers(
            "R1: must work. [covers: Backend.file x reopen, Proxy.alb x session cookie]")
        self.assertEqual(cells, [("Backend", "file", "reopen"),
                                 ("Proxy", "alb", "session cookie")])
        self.assertEqual(errs, [])
        cells, errs = og.parse_covers("[covers: Backend file]")
        self.assertEqual(cells, [])
        self.assertEqual(len(errs), 1)
        self.assertEqual(og.strip_covers("R1: x [covers: A.b x c]").strip(), "R1: x")


if __name__ == "__main__":
    unittest.main()
