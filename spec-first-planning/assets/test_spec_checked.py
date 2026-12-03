#!/usr/bin/env python3
"""Unit tests for spec_lint's [checked: <argv>] decision hint and the checked rule (5g).

Stdlib-only, offline, deterministic. Every CLI test builds a scratch git repository in
a temporary directory and points HOME at a temporary directory and
SPEC_LINT_SKILL_ROOTS at an empty value, so it never reads the real ~/.agents or
~/.claude and the installed-skill check stays off.

Run standalone:  cd spec-first-planning/assets && python3 test_spec_checked.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
import test_spec_lint  # noqa: E402  (FULL: a spec that is clean under --unattended)

SPEC_LINT = os.path.join(HERE, "spec_lint.py")
BASE_DECISION = "- D1: May the export add a dependency? -> no (source: sweep)\n"
assert BASE_DECISION in test_spec_lint.FULL

# D14 and D15 of docs/factory/2026-12-03-ontology-chain-spec.md, verbatim.
D14 = ("- D14: Which route does `cell-unproven` take? -> A new verifier on the same head, as "
       "the other non-repair reasons do: cell evidence lives outside the repository, so a "
       "repair would force an empty commit. A verifier that cannot drive a listed cell "
       "records `fail` with the cell named in `--observed`, which takes the existing "
       "`evidence-failed` repair route; redispatch is bounded by the dispatch budget "
       "(source: advisor, 2026-12-03, after Jev chose repair at confidence 0.24)")
D15 = ("- D15: How do four skills agree on the cell form? -> Each compares cells after "
       "`\" \".join(cell.split())`, and a parity test in each skill runs its cell check and "
       "`ontology_grammar.parse_cell` on one fixture list (tabs, a variant with a dot or a "
       "space, a surface holding ` x `, a bad name) when spec-first-planning is in the "
       "repository, skipping with a reason when it is not; no module is vendored, because "
       "the recorder is copied into every generated verify skill (source: advisor, "
       "2026-12-03; Jev chose vendoring at confidence 0.64, so the owner may overrule on "
       "the grant summary)")
CHECK14 = " [checked: git grep -n evidence-failed -- conductor.py]"
CHECK15 = " [checked: {python} -c \"import ontology_grammar; ontology_grammar.parse_cell\"]"


def spec_with(*decisions):
    """FULL with its decision list replaced by decisions (bullet lines, no newline)."""
    return test_spec_lint.FULL.replace(BASE_DECISION, "".join(d + "\n" for d in decisions))


class Repo:
    """A scratch git repository with tracked code, a spec, a fake HOME."""

    def __init__(self, tmp):
        self.repo = os.path.join(tmp, "repo")
        self.home = os.path.join(tmp, "home")
        os.makedirs(self.repo)
        os.makedirs(self.home)
        self.env = dict(os.environ, HOME=self.home, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
                        SPEC_LINT_SKILL_ROOTS="")
        self.git("init", "-q")
        self.spec = os.path.join(self.repo, "docs", "spec.md")

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, env=self.env,
                       capture_output=True)

    def write(self, rel, text, track=True):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        if track:
            self.git("add", rel)
            self.git("commit", "-q", "--allow-empty", "-m", rel)

    def lint(self, text, *flags, track_spec=True):
        self.write("docs/spec.md", text, track=track_spec)
        r = subprocess.run([sys.executable, SPEC_LINT, *flags, self.spec],
                           capture_output=True, text=True, env=self.env, cwd=self.repo)
        return r


def fails(r):
    return [ln for ln in r.stdout.splitlines() if ln.startswith("FAIL: ")]


class ParseTests(unittest.TestCase):
    def test_trailing_hint_is_split_off(self):
        spec = spec_lint.parse_spec(spec_with(D14 + CHECK14))
        self.assertEqual(spec["malformed_decisions"], [])
        (d,) = spec["decisions"]
        self.assertEqual(d["id"], "D14")
        self.assertEqual(d["checked"], "git grep -n evidence-failed -- conductor.py")
        self.assertTrue(d["source"].endswith("confidence 0.24"))

    def test_no_hint_is_none(self):
        (d,) = spec_lint.parse_spec(spec_with(D14))["decisions"]
        self.assertIsNone(d["checked"])

    def test_backticked_mention_is_not_a_hint(self):
        mention = ("- D9: Hint? -> the spec uses no `[checked: ...]` hint (source: owner)")
        spec = spec_lint.parse_spec(spec_with(mention, mention.replace("D9", "D10") + CHECK14))
        self.assertEqual(spec["malformed_decisions"], [])
        self.assertIsNone(spec["decisions"][0]["checked"])
        self.assertTrue(spec["decisions"][1]["checked"].startswith("git grep"))
        for mode in ("light", "converged", "unattended"):
            issues = spec_lint.lint(spec_with(mention), mode)
            self.assertFalse([i for i in issues if "checked" in i], (mode, issues))

    def test_cited_names(self):
        (d14, d15) = spec_lint.parse_spec(spec_with(D14, D15))["decisions"]
        # `fail` (a plain word) and `--observed` (a bare flag) are not code-shaped.
        self.assertEqual(spec_lint.cited_names(d14), [
            ("cell-unproven", "cell-unproven"), ("evidence-failed", "evidence-failed")])
        # Code (`" ".join(...)`) and a padded one-letter span (` x `) are not names.
        self.assertEqual(spec_lint.cited_names(d15),
                         [("ontology_grammar.parse_cell", "parse_cell")])
        (d,) = spec_lint.parse_spec(spec_with(
            "- D1: Q `spec_lint.py`, `R6`, `a/b.py`, `main`, `--cmd`, `--max-repairs`, "
            "`camelCase`, `a_b`, `x y_z`? -> a (source: `parse_x`)"))["decisions"]
        # A short last part searches the whole name; short names, paths, plain words,
        # flags, spans with a space and the source are skipped.
        self.assertEqual(spec_lint.cited_names(d), [
            ("spec_lint.py", "spec_lint.py"), ("camelCase", "camelCase"), ("a_b", "a_b")])

    def test_is_cited_name(self):
        for yes in ("parse_cell", "a.bcd", "evidence-failed", "x-1", "fooBar", "SPEC_LINT"):
            self.assertTrue(spec_lint.is_cited_name(yes), yes)
        for no in ("main", "where", "model", "cells", "property", "fail", "--cmd",
                   "--max-repairs", "-x_y", "a_", "a/b_c", "a _b", "Main", "MAIN"):
            self.assertFalse(spec_lint.is_cited_name(no), no)


class FormTests(unittest.TestCase):
    """The hint's command is checked like [cmd: ...], in every mode, with no repo."""

    def issues(self, hint, mode="light"):
        return [i for i in spec_lint.lint(spec_with(D14 + hint), mode) if "D14" in i]

    def test_good_hint_passes_every_mode(self):
        for mode in ("light", "converged", "unattended"):
            self.assertEqual(spec_lint.lint(spec_with(D14 + CHECK14), mode), [], mode)
            self.assertEqual(spec_lint.lint(spec_with(D15 + CHECK15), mode), [], mode)

    def test_bad_commands_fail_every_mode(self):
        cases = {
            " [checked: ]": "is empty",
            " [checked: grep 'x]": "does not parse",
            " [checked: python3 -c 1]": "breaks the command rule (C6)",
            " [checked: /usr/bin/grep x f]": "breaks the command rule (C6)",
            " [checked: grep​ x f]": "hidden or control character U+200B",
        }
        for hint, want in cases.items():
            for mode in ("light", "unattended"):
                got = self.issues(hint, mode)
                self.assertEqual(len(got), 1, (hint, mode, got))
                self.assertIn("D14 [checked: ...]", got[0])
                self.assertIn(want, got[0])

    def test_misplaced_hint_fails(self):
        bad = "- D1: Q? -> a [checked: grep x f] (source: s)"
        got = spec_lint.lint(spec_with(bad))
        self.assertIn("D1 [checked: ...] must end the decision, after its (source: ...)", got)

    def test_converged_decision_reference_still_resolves(self):
        text = spec_with("- D1: Tie? -> OPT-A (source: owner)" + CHECK14).replace(
            "Recommended: OPT-A — satisfies", "Recommended: OPT-A (decision: D1) — satisfies")
        self.assertEqual(spec_lint.lint(text, "converged"), [])

    def test_text_api_runs_no_checked_rule(self):
        # Callers that pass only text (write_grant.py) get the issues they got before.
        self.assertEqual(spec_lint.lint(spec_with(D14, D15), "unattended"), [])


class CheckedRuleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Repo(self._tmp.name)
        self.r.write("conductor.py", 'ROUTES = {"evidence-failed": "repair"}\n')
        self.r.write("ontology_grammar.py", "def parse_cell(text):\n    return text\n")

    def tearDown(self):
        self._tmp.cleanup()

    def test_proof_d14_d15_fail_then_pass(self):
        r = self.r.lint(spec_with(D14, D15), "--unattended")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        got = fails(r)
        self.assertEqual(len(got), 2, got)
        self.assertTrue(got[0].startswith("FAIL: D14 cites `evidence-failed`, found in "
                                          "tracked code (conductor.py), with no "
                                          "[checked: <argv>] hint;"), got[0])
        self.assertIn("add one after its source", got[0])
        self.assertTrue(got[1].startswith("FAIL: D15 cites `ontology_grammar.parse_cell`, "
                                          "found in tracked code (ontology_grammar.py)"),
                        got[1])
        self.assertIn("LINT_RESULT: FAIL (2 issue(s), mode=unattended)", r.stdout)
        r = self.r.lint(spec_with(D14 + CHECK14, D15 + CHECK15), "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("LINT_RESULT: PASS", r.stdout)

    def test_every_found_name_on_one_line(self):
        self.r.write("tool.py", "# cell-unproven --observed\n")
        got = fails(self.r.lint(spec_with(D14), "--unattended"))
        self.assertEqual(len(got), 1, got)
        self.assertIn("D14 cites `cell-unproven`, `evidence-failed`, found", got[0])
        self.assertIn("(tool.py, conductor.py)", got[0])

    def test_plain_word_substring_and_flag_do_not_trigger(self):
        self.r.write("tool.py", "branch = 'main'  # --observed fail\n")
        for d in ("- D1: Base `main`? -> yes (source: s)",          # a plain word
                  "- D1: Route `fail`? -> yes (source: s)",         # in "evidence-failed"
                  "- D1: Route `evidence-fail`? -> yes (source: s)",  # a substring only
                  "- D1: Flag `--observed`? -> yes (source: s)"):   # a bare flag
            r = self.r.lint(spec_with(d), "--unattended")
            self.assertEqual(r.returncode, 0, (d, r.stdout + r.stderr))

    def test_rule_is_unattended_only(self):
        for flags in ((), ("--converged",)):
            r = self.r.lint(spec_with(D14, D15), *flags)
            self.assertEqual(r.returncode, 0, (flags, r.stdout))

    def test_not_found_is_clean(self):
        for where, track in (("notes.md", True), ("README.markdown", True),
                             ("scratch.py", False)):
            self.r.write(where, "cell-unproven fail\n", track=track)
        # Only in Markdown, only in an untracked file, or only in the spec itself.
        r = self.r.lint(spec_with("- D1: Is `cell-unproven` a reason? -> yes (source: s)"),
                        "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_untracked_spec_is_excluded_too(self):
        r = self.r.lint(spec_with("- D1: Is `cell-unproven` a reason? -> yes (source: s)"),
                        "--unattended", track_spec=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_source_names_are_not_cited(self):
        r = self.r.lint(spec_with("- D1: Q? -> a (source: `parse_cell` review)"),
                        "--unattended")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bad_checked_command_fails_with_repo(self):
        r = self.r.lint(spec_with(D14 + " [checked: python3 -c 1]"), "--unattended")
        got = fails(r)
        self.assertEqual(len(got), 1, got)
        self.assertIn("D14 [checked: ...] breaks the command rule (C6)", got[0])


class OutsideRepoTests(unittest.TestCase):
    def test_spec_outside_git_gets_no_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            os.makedirs(home)
            spec = os.path.join(tmp, "spec.md")
            with open(spec, "w", encoding="utf-8") as f:
                f.write(spec_with(D14, D15))
            env = dict(os.environ, HOME=home, SPEC_LINT_SKILL_ROOTS="",
                       GIT_CEILING_DIRECTORIES=tmp)
            r = subprocess.run([sys.executable, SPEC_LINT, "--unattended", spec],
                               capture_output=True, text=True, env=env, cwd=tmp)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
