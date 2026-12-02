#!/usr/bin/env python3
"""Unit tests for the ## Ontology section (rules O1-O5): ontology_grammar.py and its use in
spec_lint.py — stdlib-only, offline, deterministic. Rule O6 (USE imports with --ontology)
is tested in test_spec_ontology_import.py.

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
        issues = self.o1(covered(with_ontology(self.base, body)))
        self.assertEqual(len(issues), 1, issues)
        self.assertIn("INV1..INV2 in order", issues[0])
        self.assertIn("got INV1, INV3", issues[0])

    def test_repeated_term_name_fails(self):
        body = FULL_SECTION + "- TERM Backend: a second definition (identity: n/a)\n"
        issues = self.o1(covered(with_ontology(self.base, body)))
        self.assertEqual(len(issues), 1, issues)
        self.assertIn("TERM name 'Backend' is declared 2 times", issues[0])

    def test_full_section_passes_in_every_mode(self):
        t = covered(with_ontology(self.base, FULL_SECTION))
        for flags in ((), ("--converged",), ("--unattended",)):
            with self.subTest(flags=flags):
                r = self.run_lint(t, *flags)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertNotIn("WARN:", r.stdout)
                self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS"))

    def test_parse_spec_exposes_the_section(self):
        spec = spec_lint.parse_spec(covered(with_ontology(self.base, FULL_SECTION)))
        onto = spec["ontology"]
        self.assertEqual([t["name"] for t in onto["terms"]], ["Backend", "Surface"])
        self.assertIsNone(spec_lint.parse_spec(self.base)["ontology"])

    def test_section_bad_in_light_mode_fails(self):
        issues = spec_lint.lint(with_ontology(self.base, "- TERM X:\n"), "light")
        self.assertTrue(any(i.startswith("O1:") for i in issues), issues)


def with_covers(text, rnum, hint):
    """The spec with a '[covers: hint]' appended to requirement R<rnum>'s bullet."""
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln.startswith("- R%d:" % rnum):
            lines[i] = ln + " [covers: %s]" % hint
            return "\n".join(lines)
    raise AssertionError("no requirement R%d" % rnum)


# The FULL_SECTION cells its NA line leaves open; covered() puts them in a hint on R4,
# a requirement the O2 tests below do not touch, so those tests see O3 pass.
OPEN_CELLS = ("Backend.memory x /api/pages, Backend.memory x session cookie, "
              "Backend.file x reopen, Backend.file x /api/pages, Backend.file x session cookie")


def covered(text):
    """The spec with every open FULL_SECTION cell covered by a hint on R4."""
    return with_covers(text, 4, OPEN_CELLS)


class TestSpecLintO2(_Base):
    def o2(self, text, mode="unattended"):
        return [i for i in spec_lint.lint(text, mode) if i.startswith("O2:")]

    def one(self, text, *needles):
        issues = spec_lint.lint(text, "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O2: "), issues)
        for n in needles:
            self.assertIn(n, issues[0])
        return issues[0]

    def test_positive_section_and_hints_pass(self):
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 1,
                        "Backend.file x reopen, Backend.memory x /api/pages")
        t = with_covers(t, 2, "Backend.file x session cookie")
        self.assertEqual(spec_lint.lint(t, "unattended"), [])
        r = self.run_lint(t, "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_undefined_term_in_covers_fails_via_cli(self):
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 1, "Proxy.alb x reopen")
        for flags in ((), ("--converged",), ("--unattended",)):
            with self.subTest(flags=flags):
                r = self.run_lint(t, *flags)
                self.assertEqual(r.returncode, 1, r.stdout)
                fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]
                self.assertEqual(len(fails), 1, r.stdout)
                self.assertTrue(fails[0].startswith("FAIL: O2: R1 [covers: ...]"), fails)
                self.assertIn("'Proxy', which is not a TERM", fails[0])
                self.assertIn("add a 'TERM Proxy:", fails[0])

    def test_undefined_term_in_inv_terms_fails(self):
        body = FULL_SECTION.replace("(terms: Backend; kind: order", "(terms: Backend, Nope; kind: order")
        self.one(covered(with_ontology(self.base, body)), "INV1 'terms:'", "'Nope', which is not a TERM")

    def test_undefined_varset_name_fails(self):
        body = FULL_SECTION + "- VARSET Proxy: alb, nginx over cookie\n"
        self.one(covered(with_ontology(self.base, body)), "VARSET Proxy", "'Proxy', which is not a TERM")

    def test_undefined_std_name_fails(self):
        body = FULL_SECTION + "- STD Proxy: RFC 6265 (suite: none)\n"
        self.one(covered(with_ontology(self.base, body)), "STD Proxy", "'Proxy', which is not a TERM")

    def test_undefined_na_name_fails(self):
        body = FULL_SECTION + "- NA Proxy.alb x reopen: no proxy on reopen\n"
        self.one(covered(with_ontology(self.base, body)), "NA Proxy.alb x reopen",
                 "'Proxy', which is not a TERM")

    def test_names_are_case_sensitive(self):
        body = FULL_SECTION.replace("- STD Backend:", "- STD backend:")
        self.one(covered(with_ontology(self.base, body)), "STD backend", "'backend', which is not a TERM")

    def test_unknown_variant_fails_in_na_and_covers(self):
        body = FULL_SECTION + "- NA Backend.sqlite x reopen: not built\n"
        self.one(covered(with_ontology(self.base, body)), "variant 'sqlite' of 'Backend'",
                 "variants: memory, file")
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 3, "Backend.sqlite x reopen")
        self.one(t, "R3 [covers: ...]", "variant 'sqlite' of 'Backend'")

    def test_unknown_surface_fails_in_na_and_covers(self):
        body = FULL_SECTION + "- NA Backend.file x /api/nodes: not served\n"
        self.one(covered(with_ontology(self.base, body)), "surface '/api/nodes' of 'Backend'",
                 "surfaces: reopen, /api/pages, session cookie")
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 2, "Backend.file x cookie")
        self.one(t, "R2 [covers: ...]", "surface 'cookie' of 'Backend'")

    def test_unknown_variant_and_surface_both_fail(self):
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 1, "Backend.sqlite x cli")
        self.assertEqual(len(self.o2(t)), 2)

    def test_cell_of_a_term_with_no_varset_fails(self):
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 1, "Surface.a x b")
        self.one(t, "'Surface' has no VARSET")

    def test_malformed_covers_entry_fails_o1(self):
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 1, "Backend file")
        issues = spec_lint.lint(t, "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O1: R1 [covers: ...] entry 'Backend file'"), issues)

    def test_covers_in_inline_code_is_prose(self):
        t = covered(with_ontology(self.base, FULL_SECTION)).replace(
            "- R1:", "- R1: see `[covers: Proxy.alb x reopen]` here;", 1)
        self.assertEqual(spec_lint.lint(t, "unattended"), [])

    def test_o2_runs_in_light_mode(self):
        t = with_covers(covered(with_ontology(self.base, FULL_SECTION)), 1, "Proxy.alb x reopen")
        self.assertEqual(len(self.o2(t, "light")), 1)

    def test_none_and_missing_section_skip_o2(self):
        t = with_covers(self.base, 1, "Proxy.alb x reopen")
        self.assertEqual(spec_lint.lint(t, "unattended"), [])
        self.assertEqual(spec_lint.lint(with_ontology(t, "- none\n"), "unattended"), [])


# A two-variant, two-surface matrix: four cells, one surface name with a space.
MATRIX_SECTION = """\
- TERM Mode: how the tool runs (identity: mode flag)
- VARSET Mode: batch, live over cli, web ui
"""
MODES = ((), ("--converged",), ("--unattended",))


class TestSpecLintO3(_Base):
    def o3(self, text, mode="unattended"):
        return [i for i in spec_lint.lint(text, mode) if i.startswith("O3:")]

    def matrix(self, extra=""):
        """The 2x2 spec with three cells covered (R1, R2) and 'Mode.live x web ui' open."""
        t = with_ontology(self.base, MATRIX_SECTION + extra)
        t = with_covers(t, 1, "Mode.batch x cli, Mode.batch x web ui")
        return with_covers(t, 2, "Mode.live x cli")

    def test_uncovered_cell_fails_then_na_clears_it_via_cli(self):
        bad, good = self.matrix(), self.matrix("- NA Mode.live x web ui: live mode has no UI\n")
        for flags in MODES:
            with self.subTest(flags=flags):
                r = self.run_lint(bad, *flags)
                self.assertEqual(r.returncode, 1, r.stdout)
                fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]
                self.assertEqual(len(fails), 1, r.stdout)
                self.assertTrue(fails[0].startswith("FAIL: O3: cell 'Mode.live x web ui'"), fails)
                self.assertIn("add '[covers: Mode.live x web ui]'", fails[0])
                self.assertIn("'- NA Mode.live x web ui: <reason>'", fails[0])
                r = self.run_lint(good, *flags)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS"),
                                r.stdout)

    def test_named_cell_is_pasteable(self):
        issue = self.o3(self.matrix())[0]
        name = issue.split("'")[1]
        self.assertEqual(og.parse_cell(name), ("Mode", "live", "web ui"))

    def test_a_hint_clears_the_cell(self):
        t = with_covers(self.matrix(), 3, "Mode.live x web ui")
        self.assertEqual(spec_lint.lint(t, "unattended"), [])

    def test_fully_covered_passes_in_every_mode(self):
        t = with_covers(self.matrix(), 3, "Mode.live x web ui")
        for flags in MODES:
            with self.subTest(flags=flags):
                r = self.run_lint(t, *flags)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: PASS"))

    def test_every_uncovered_cell_is_named(self):
        t = with_ontology(self.base, MATRIX_SECTION)
        names = [i.split("'")[1] for i in self.o3(t)]
        self.assertEqual(names, ["Mode.batch x cli", "Mode.batch x web ui",
                                 "Mode.live x cli", "Mode.live x web ui"])

    def test_covered_and_na_fails(self):
        t = self.matrix("- NA Mode.live x web ui: no UI\n- NA Mode.batch x cli: not needed\n")
        issues = spec_lint.lint(t, "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O3: cell 'Mode.batch x cli' is covered by R1 "
                                             "and also marked NA"), issues)
        self.assertIn("remove the 'NA Mode.batch x cli' line", issues[0])

    def test_covered_and_na_fails_via_cli(self):
        t = self.matrix("- NA Mode.live x web ui: no UI\n- NA Mode.batch x cli: not needed\n")
        for flags in MODES:
            with self.subTest(flags=flags):
                r = self.run_lint(t, *flags)
                self.assertEqual(r.returncode, 1, r.stdout)
                fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]
                self.assertEqual(len(fails), 1, r.stdout)
                self.assertTrue(fails[0].startswith("FAIL: O3: cell 'Mode.batch x cli'"), fails)

    def test_cell_covered_by_two_requirements_passes(self):
        t = with_covers(self.matrix(), 3, "Mode.live x web ui, Mode.batch x cli")
        self.assertEqual(spec_lint.lint(t, "unattended"), [])

    def test_double_na_fails(self):
        t = self.matrix("- NA Mode.live x web ui: no UI\n- NA Mode.live x web ui: again\n")
        issues = spec_lint.lint(t, "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O3: cell 'Mode.live x web ui' has 2 NA lines"),
                        issues)
        self.assertIn("keep exactly one", issues[0])

    def test_o3_runs_in_light_mode(self):
        self.assertEqual(len(self.o3(self.matrix(), "light")), 1)

    def test_bad_names_fail_only_o2(self):
        for extra, hint in (("", "Proxy.alb x cli"),                    # bad hint name
                            ("- NA Mode.dry x cli: nothing\n", None),  # bad NA variant
                            ("- VARSET Proxy: alb, nginx over cli\n", None)):  # non-TERM VARSET
            with self.subTest(extra=extra, hint=hint):
                t = with_covers(self.matrix(extra), 3, "Mode.live x web ui")
                if hint:
                    t = with_covers(t, 4, hint)
                issues = spec_lint.lint(t, "unattended")
                self.assertEqual(len(issues), 1, issues)
                self.assertTrue(issues[0].startswith("O2: "), issues)

    def test_none_and_missing_section_skip_o3(self):
        self.assertEqual(self.o3(with_ontology(self.base, "- none\n")), [])
        self.assertEqual(self.o3(self.base), [])


class TestSpecLintO4O5(_Base):
    def full(self, body=FULL_SECTION):
        return covered(with_ontology(self.base, body))

    def rule(self, text, prefix, mode="unattended"):
        return [i for i in spec_lint.lint(text, mode) if i.startswith(prefix)]

    def test_full_section_passes_o4_and_o5(self):
        self.assertEqual(spec_lint.lint(self.full(), "unattended"), [])

    def test_inv_with_no_reqs_fails_o4(self):
        for old, new in (("; reqs: R1, R2)", ")"), ("; reqs: R1, R2)", "; reqs: )")):
            with self.subTest(new=new):
                issues = spec_lint.lint(self.full(FULL_SECTION.replace(old, new)), "unattended")
                self.assertEqual(len(issues), 1, issues)
                self.assertTrue(issues[0].startswith("O4: INV1 names no requirement in 'reqs:'"),
                                issues)
                self.assertIn("add 'reqs: R<k>, ...'", issues[0])

    def test_inv_with_unknown_req_fails_o4(self):
        body = FULL_SECTION.replace("reqs: R1, R2)", "reqs: R1, R99)")
        issues = spec_lint.lint(self.full(body), "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O4: INV1 'reqs:' names R99, which is not a "
                                             "requirement"), issues)
        self.assertIn("R1, R2, R3", issues[0])

    def test_inv_with_known_reqs_passes(self):
        body = FULL_SECTION.replace("reqs: R1, R2)", "reqs: R4, R16)")
        self.assertEqual(self.rule(self.full(body), "O4:"), [])

    def test_single_value_term_fails_o5(self):
        body = FULL_SECTION.replace("values: memory | file", "values: memory")
        issues = spec_lint.lint(self.full(body), "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O5: TERM Backend has 1 distinct value"), issues)
        self.assertIn("list two or more distinct values", issues[0])

    def test_repeated_value_fails_o5(self):
        for values, needle in (("memory | memory", "has 1 distinct value"),
                               ("memory | file | memory", "repeats value 'memory'")):
            with self.subTest(values=values):
                body = FULL_SECTION.replace("values: memory | file", "values: " + values)
                issues = spec_lint.lint(self.full(body), "unattended")
                self.assertEqual(len(issues), 1, issues)
                self.assertTrue(issues[0].startswith("O5: TERM Backend"), issues)
                self.assertIn(needle, issues[0])

    def test_two_distinct_values_pass(self):
        self.assertEqual(self.rule(self.full(), "O5:"), [])

    def test_term_without_values_passes(self):
        body = FULL_SECTION.replace("; values: memory | file", "")
        self.assertEqual(spec_lint.lint(self.full(body), "unattended"), [])

    def test_empty_value_is_o1_only(self):
        body = FULL_SECTION.replace("values: memory | file", "values: memory | ")
        issues = spec_lint.lint(self.full(body), "unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O1: "), issues)

    def test_none_skips_o4_and_o5(self):
        t = with_ontology(self.base, "- none\n")
        self.assertEqual(self.rule(t, "O4:") + self.rule(t, "O5:"), [])

    def test_o4_and_o5_fail_via_cli_in_every_mode(self):
        body = (FULL_SECTION.replace("; reqs: R1, R2)", ")")
                .replace("values: memory | file", "values: memory"))
        t = self.full(body)
        for flags in MODES:
            with self.subTest(flags=flags):
                r = self.run_lint(t, *flags)
                self.assertEqual(r.returncode, 1, r.stdout)
                fails = [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]
                self.assertEqual(len(fails), 2, r.stdout)
                self.assertTrue(any(f.startswith("FAIL: O4: INV1") for f in fails), fails)
                self.assertTrue(any(f.startswith("FAIL: O5: TERM Backend") for f in fails), fails)
                self.assertTrue(r.stdout.splitlines()[-1].startswith("LINT_RESULT: FAIL"))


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

    def test_covers_in_code_span_is_not_a_hint(self):
        text = "R1: a `[covers: ...]` hint and ``[covers: A.b x c]`` [covers: A.v x s]"
        cells, errs = og.parse_covers(text)
        self.assertEqual(cells, [("A", "v", "s")])
        self.assertEqual(errs, [])
        self.assertEqual(og.strip_covers(text).strip(),
                         "R1: a `[covers: ...]` hint and ``[covers: A.b x c]``")


if __name__ == "__main__":
    unittest.main()
