#!/usr/bin/env python3
"""Unit tests for `scripts/ab-validate.py --only <skill>` and its check-function map.

stdlib only. One test runs a real, small `--only` subset (tmux-agent-herdr-lite,
a few seconds) against the explicit base HEAD; no test runs the full A/B.
Every subprocess gets HOME and SPEC_LINT_SKILL_ROOTS set to a temporary directory.
"""
import ast
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
AB = os.path.join(HERE, "ab-validate.py")
MONITOR = os.path.join(HERE, "ab_monitor.py")
# Its check function (check_portability_hooks) also emits context-hygiene-kit
# and world-model-ledger rows, and it has bracketed labels, so the row filter
# is exercised, not only the function selection.
SUBSET = "tmux-agent-herdr-lite"


def load_ab():
    spec = importlib.util.spec_from_file_location("ab_validate_only", AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _str_values(node, env):
    """The string values an expression can take, with None for 'not a literal'."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.Name):
        return env.get(node.id, {None})
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return {(a + b if a is not None and b is not None else None)
                for a in _str_values(node.left, env) for b in _str_values(node.right, env)}
    return {None}


def literal_row_labels(source):
    """{function name: set of row labels} read from the `row(` calls in `source`.

    A label counts when it is a string literal, a local name bound only to string
    literals, or a `+` of those. Labels taken from a loop variable are not seen
    here; the full run's MAP: check catches those.
    """
    tree = ast.parse(source)
    found = {}
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        env = {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        ok = isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
                        env.setdefault(t.id, set()).add(n.value.value if ok else None)
        labels = set()
        for n in ast.walk(fn):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "row" and n.args):
                labels |= {v for v in _str_values(n.args[0], env) if v is not None}
        if labels:
            found[fn.name] = labels
    return found


def missing_from_map(source, labels_map):
    """[(function, label)] for each literal row label that the map entry lacks."""
    return sorted((fn, lb) for fn, labels in literal_row_labels(source).items()
                  for lb in labels if lb not in labels_map.get(fn, ()))


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, HOME=self.tmp, SPEC_LINT_SKILL_ROOTS=self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ab(self, *args, env=None, timeout=280):
        return subprocess.run([sys.executable, AB, *args], cwd=REPO, capture_output=True,
                              text=True, env=env or self.env, timeout=timeout)


class MapTests(Env):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_ab()
        with open(AB, encoding="utf-8") as fh:
            cls.source = fh.read()

    def test_every_literal_row_label_is_in_its_map_entry(self):
        gaps = missing_from_map(self.source, self.mod.CHECK_LABELS)
        self.assertEqual(gaps, [], "add these labels to CHECK_LABELS: %r" % gaps)

    def test_the_check_detects_a_planted_label(self):
        # The negative fixture: one function emits a label its entry lacks.
        planted = self.source + (
            '\n\ndef check_planted(old, new):\n'
            '    s = "planted-skill"\n'
            '    row(s, "d", 0, 1, True)\n'
            '    row("planted-skill (qualifier)", "d", 0, 1, True)\n')
        labels = dict(self.mod.CHECK_LABELS, check_planted=("planted-skill",))
        self.assertEqual(missing_from_map(planted, labels),
                         [("check_planted", "planted-skill (qualifier)")])
        # An entry that loses a label the real source emits is caught too.
        trimmed = dict(self.mod.CHECK_LABELS, check_spec_planning=())
        self.assertIn(("check_spec_planning", "spec-first-planning"),
                      missing_from_map(self.source, trimmed))

    def test_map_keys_are_exactly_the_check_functions_main_calls(self):
        tree = ast.parse(self.source)
        defs = {n.name for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name.startswith("check_")}
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "_run")
        calls = [n.func.id for n in ast.walk(main) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id.startswith("check_")]
        self.assertEqual(set(self.mod.CHECK_LABELS), defs)
        self.assertEqual(set(calls), defs)
        ordered = sorted(set(calls), key=calls.index)
        self.assertEqual(list(self.mod.CHECK_LABELS), ordered)

    def test_spec_first_planning_selects_the_functions_its_map_names(self):
        # The expected set comes from CHECK_LABELS itself, so a new check function
        # does not break this test; it still needs at least one function.
        skill = "spec-first-planning"
        expected = [fn for fn, labels in self.mod.CHECK_LABELS.items()
                    if any(lb == skill or lb.startswith(skill + " (") for lb in labels)]
        self.assertGreaterEqual(len(expected), 1)
        self.assertEqual(self.mod.checks_for(skill), expected)
        self.assertEqual(self.mod.checks_for("no-such-skill"), [])
        self.assertIn("check_portability_hooks", self.mod.checks_for(SUBSET))

    def test_label_matches_takes_a_bracketed_qualifier_only(self):
        m = self.mod.label_matches
        self.assertTrue(m("okf-site-kit", "okf-site-kit"))
        self.assertTrue(m("okf-site-kit (consumer)", "okf-site-kit"))
        self.assertFalse(m("okf-site-kit-x", "okf-site-kit"))
        self.assertFalse(m("okf", "okf-site-kit"))

    def test_map_gaps_names_each_unlisted_runtime_label_once(self):
        rows = [{"check": "check_a", "skill": "a"},
                {"check": "check_a", "skill": "b"},
                {"check": "check_a", "skill": "b"},
                {"check": None, "skill": "z"}]
        self.assertEqual(self.mod.map_gaps(rows, {"check_a": ("a",)}), [("check_a", "b")])
        self.assertEqual(self.mod.map_gaps(rows, {"check_a": ("a", "b")}), [])

    def test_tracked_wrapper_records_and_skips(self):
        mod = self.mod
        del mod.ROWS[:]

        def check_fake(old, new):
            mod.row("fake", "d", 0, 0, True, kind="guard")
            mod.row("other", "d", 0, 0, True, kind="guard")

        mod._tracked("check_fake", check_fake, {"check_x"})("o", "n")
        self.assertEqual(mod.ROWS, [])
        mod._tracked("check_fake", check_fake, None)("o", "n")
        self.assertEqual([r["check"] for r in mod.ROWS], ["check_fake", "check_fake"])
        self.assertEqual(mod.map_gaps(mod.ROWS, {"check_fake": ("fake",)}),
                         [("check_fake", "other")])
        del mod.ROWS[:]


class CliTests(Env):
    def test_unknown_skill_exits_2_before_any_skip(self):
        # No git on PATH would SKIP; a usage error must come first.
        env = dict(self.env, PATH=self.tmp)
        r = self.ab("--only", "no-such-skill", env=env)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("usage: ab-validate.py", r.stderr)
        self.assertIn("no-such-skill", r.stderr)
        self.assertNotIn("AB_RESULT", r.stdout)
        r = self.ab("no-such-ref", "--only", "no-such-skill")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("SKIP", r.stdout)

    def test_only_with_report_dir_exits_2(self):
        out = os.path.join(self.tmp, "reports")
        r = self.ab("--only", SUBSET, "--report-dir", out)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("usage: ab-validate.py", r.stderr)
        self.assertFalse(os.path.exists(out))
        r = self.ab("--report-dir", out, "--only", SUBSET)
        self.assertEqual(r.returncode, 2)

    def test_bare_only_exits_2(self):
        r = self.ab("--only")
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage: ab-validate.py", r.stderr)


class SubsetRun(Env):
    """One real `--only` run, shared by the tests below."""

    @classmethod
    def setUpClass(cls):
        cls.tmpc = tempfile.mkdtemp()
        env = dict(os.environ, HOME=cls.tmpc, SPEC_LINT_SKILL_ROOTS=cls.tmpc)
        cls.proc = subprocess.run([sys.executable, AB, "HEAD", "--only", SUBSET],
                                 cwd=REPO, capture_output=True, text=True, env=env,
                                 timeout=280)
        cls.lines = cls.proc.stdout.splitlines()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmpc, ignore_errors=True)

    def test_prints_only_that_skills_rows(self):
        sections = [ln[4:-4] for ln in self.lines if ln.startswith("=== ")]
        self.assertTrue(sections, self.proc.stdout + self.proc.stderr)
        for label in sections:
            self.assertTrue(label == SUBSET or label.startswith(SUBSET + " ("), label)
        self.assertIn(SUBSET + " (isolation)", sections)

    def test_ends_with_summary_subset_and_result(self):
        tail = self.lines[-3:]
        self.assertRegex(tail[0], r"^\d+ improved · \d+ guards held · ")
        self.assertEqual(tail[1], "AB_SUBSET: %s (not the full gate)" % SUBSET)
        self.assertRegex(tail[2], r"^AB_RESULT: (PASS|FAIL)$")
        self.assertEqual(self.proc.returncode, 0 if tail[2].endswith("PASS") else 1)
        self.assertFalse([ln for ln in self.lines if ln.startswith("MAP: ")])

    def test_monitor_refuses_the_subset_output(self):
        ab_out = os.path.join(self.tmp, "only.txt")
        with open(ab_out, "w", encoding="utf-8") as fh:
            fh.write(self.proc.stdout)
        survey = os.path.join(self.tmp, "survey.txt")
        with open(survey, "w", encoding="utf-8") as fh:
            fh.write("SURVEY_RESULT: 0 spec(s), 0 with findings, 0 line(s)\n")
        full = os.path.join(self.tmp, "full.txt")
        with open(full, "w", encoding="utf-8") as fh:
            fh.write("\n".join(ln for ln in self.lines if not ln.startswith("AB_SUBSET:"))
                     + "\n")
        state = os.path.join(self.tmp, "state.json")
        rec = subprocess.run([sys.executable, MONITOR, "record", state, "--ab-output", full,
                              "--survey-output", survey], capture_output=True, text=True,
                             env=self.env)
        self.assertEqual(rec.returncode, 0, rec.stdout + rec.stderr)
        chk = subprocess.run([sys.executable, MONITOR, "check", state, "--ab-output", ab_out,
                              "--survey-output", survey], capture_output=True, text=True,
                             env=self.env)
        self.assertEqual(chk.returncode, 2, chk.stdout + chk.stderr)
        self.assertIn("--only", chk.stderr)


if __name__ == "__main__":
    unittest.main()
