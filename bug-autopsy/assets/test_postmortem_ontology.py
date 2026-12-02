#!/usr/bin/env python3
"""Tests for the post-mortem `## Ontology` check (R10) — stdlib-only, offline.

The section holds exactly one bullet: `- Broke: <INV id or TERM name> (<path>)`,
`- Missing: <a TERM, VARSET or INV bullet>` or `- None: <4|5> — <reason>`. A
post-mortem with no section gets one WARN line and still passes.

Run standalone: python3 bug-autopsy/assets/test_postmortem_ontology.py
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import postmortem_lint as pml  # noqa: E402
from test_postmortem_lint import make_doc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.join(HERE, "postmortem_lint.py")
SKILL_MD = os.path.join(HERE, os.pardir, "SKILL.md")

VALID_MISSING = ("- Missing: INV1: a delivery id is unique per delivery "
                 "(terms: Delivery; kind: identity; reqs: R1)")
BAD_MISSING = "- Missing: this is not a bullet in the grammar"
BAD_NONE = "- None: 3 — reason"
TWO = ("- Broke: INV2 (docs/ontology.md)\n"
       "- None: 5 — a CI cache key was wrong")


def with_ontology(body):
    """The make_doc() base post-mortem plus a `## Ontology` section."""
    return make_doc() + "\n## Ontology\n\n" + body + "\n"


def ontology_check(text):
    checks, _ = pml.lint_text(text)
    hits = [(ok, detail) for name, ok, detail in checks if name == pml.ONTOLOGY_CHECK]
    return hits[0] if hits else None


def run_cli(text):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "pm.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return subprocess.run([sys.executable, LINT, path],
                              capture_output=True, text=True, timeout=30)


class ProofCases(unittest.TestCase):
    """The five cases of the verify recipe, driven through the CLI."""

    def assert_fail_names_ontology(self, r):
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("POSTMORTEM_LINT: FAIL", r.stdout)
        fails = [ln for ln in r.stdout.splitlines()
                 if ln.startswith("LINT:") and "FAIL" in ln]
        self.assertEqual(len(fails), 1, r.stdout)
        self.assertIn("Ontology", fails[0])

    def test_valid_missing_passes(self):
        r = run_cli(with_ontology(VALID_MISSING))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("POSTMORTEM_LINT: PASS", r.stdout)
        self.assertNotIn("WARN", r.stdout)

    def test_malformed_missing_fails(self):
        r = run_cli(with_ontology(BAD_MISSING))
        self.assert_fail_names_ontology(r)
        self.assertIn("does not parse with the ontology grammar", r.stdout)

    def test_none_3_fails(self):
        r = run_cli(with_ontology(BAD_NONE))
        self.assert_fail_names_ontology(r)
        self.assertIn("category '3'", r.stdout)

    def test_two_bullets_fail(self):
        r = run_cli(with_ontology(TWO))
        self.assert_fail_names_ontology(r)
        self.assertIn("holds 2 bullets", r.stdout)

    def test_absent_section_warns_and_passes(self):
        r = run_cli(make_doc())
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("POSTMORTEM_LINT: PASS", r.stdout)
        warns = [ln for ln in r.stdout.splitlines() if ln.startswith("WARN:")]
        self.assertEqual(len(warns), 1, r.stdout)
        self.assertIn("Ontology", warns[0])

    def test_check_count_grows_by_one_only_when_present(self):
        absent, _ = pml.lint_text(make_doc())
        present, _ = pml.lint_text(with_ontology(VALID_MISSING))
        self.assertEqual(len(present), len(absent) + 1)


class BrokeTests(unittest.TestCase):
    def test_inv_id_and_term_name_pass(self):
        for bullet in ("- Broke: INV3 (docs/specs/2026-01-01-cache.md)",
                       "- Broke: Tenant (docs/ontology.md)",
                       "- broke: INV1 (docs/ontology.md)"):
            ok, detail = ontology_check(with_ontology(bullet))
            self.assertTrue(ok, "%s: %s" % (bullet, detail))

    def test_bad_broke_forms_fail(self):
        for bullet in ("- Broke: INV3",                        # no path
                       "- Broke: INV3 ()",                     # empty path
                       "- Broke: cache key (docs/ontology.md)",  # not a name
                       "- Broke: INV3 (<spec or docs/ontology.md path>)",
                       "- Broke:"):
            ok, detail = ontology_check(with_ontology(bullet))
            self.assertFalse(ok, bullet)
            self.assertIn("Ontology", detail)

    def test_broke_does_not_open_the_named_file(self):
        ok, _ = ontology_check(with_ontology("- Broke: INV1 (no/such/file.md)"))
        self.assertTrue(ok)


class MissingTests(unittest.TestCase):
    def test_term_and_varset_pass(self):
        for bullet in (
                "- Missing: TERM Tenant: an isolated customer account (identity: tenant_id)",
                "- Missing: VARSET Plan: free, paid over api, ui"):
            ok, detail = ontology_check(with_ontology(bullet))
            self.assertTrue(ok, "%s: %s" % (bullet, detail))

    def test_entry_with_errors_fails(self):
        # parse_bullet returns an entry AND errors here (kind is not in the set).
        bullet = ("- Missing: INV1: ids are unique (terms: Delivery; kind: unique; "
                  "reqs: R1)")
        ok, detail = ontology_check(with_ontology(bullet))
        self.assertFalse(ok)
        self.assertIn("kind", detail)

    def test_na_and_std_are_not_proposals(self):
        for bullet in ("- Missing: NA Plan.free x api: free plans have no API",
                       "- Missing: STD Email: RFC 5322 (suite: none)"):
            ok, detail = ontology_check(with_ontology(bullet))
            self.assertFalse(ok, bullet)
            self.assertIn("TERM, VARSET or INV", detail)

    def test_wrapped_missing_says_keep_on_one_line(self):
        wrapped = ("- Missing: INV1: a delivery id is unique per delivery\n"
                   "  (terms: Delivery; kind: identity; reqs: R1)")
        ok, detail = ontology_check(with_ontology(wrapped))
        self.assertFalse(ok)
        self.assertIn("one line", detail)

    def test_empty_missing_fails(self):
        ok, detail = ontology_check(with_ontology("- Missing:"))
        self.assertFalse(ok)
        self.assertIn("empty", detail)


class NoneTests(unittest.TestCase):
    def test_4_and_5_with_any_dash_pass(self):
        for bullet in ("- None: 4 — the payment provider changed its webhook format",
                       "- None: 5 -- a CI cache key was stale",
                       "- None: 5 - a race in the job runner",
                       "- None: 5 – an expired certificate"):
            ok, detail = ontology_check(with_ontology(bullet))
            self.assertTrue(ok, "%s: %s" % (bullet, detail))

    def test_other_categories_fail(self):
        for cat in ("1", "2", "3", "6", "five"):
            ok, detail = ontology_check(with_ontology("- None: %s — reason" % cat))
            self.assertFalse(ok, cat)
            self.assertIn("4", detail)

    def test_missing_reason_fails(self):
        for bullet in ("- None: 5", "- None: 5 —", "- None: 5 — <reason>"):
            ok, detail = ontology_check(with_ontology(bullet))
            self.assertFalse(ok, bullet)


class SectionShapeTests(unittest.TestCase):
    def test_empty_section_fails(self):
        ok, detail = ontology_check(with_ontology("No verdict yet."))
        self.assertFalse(ok)
        self.assertIn("holds 0 bullets", detail)

    def test_unknown_label_fails(self):
        ok, detail = ontology_check(with_ontology("- Unknown: INV1 (docs/ontology.md)"))
        self.assertFalse(ok)
        self.assertIn("not Broke:, Missing: or None:", detail)

    def test_prose_and_fenced_examples_are_ignored(self):
        body = ("Pick one form.\n\n```text\n- Broke: <x>\n- None: 3 — no\n```\n\n"
                "- None: 5 — an ordinary config bug")
        ok, detail = ontology_check(with_ontology(body))
        self.assertTrue(ok, detail)

    def test_heading_prefix_is_case_insensitive(self):
        text = make_doc() + "\n## ontology verdict\n\n- None: 5 — config\n"
        ok, _ = ontology_check(text)
        self.assertTrue(ok)
        self.assertEqual(pml.ontology_warnings(text), [])

    def test_lint_text_warnings_stay_blame_only(self):
        # The Ontology WARN is printed by run(); lint_text's warnings list is
        # the blame advisories only, so its (lineno, phrase) shape is kept.
        _, warnings = pml.lint_text(make_doc())
        self.assertEqual(warnings, [])
        self.assertEqual(len(pml.ontology_warnings(make_doc())), 1)


PROPOSALS = os.path.join(HERE, "ontology_proposals.py")


def tree_state(root):
    """{relative path: sha256} of every file under root, dirs included as None."""
    import hashlib
    state = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for d in dirnames:
            state[os.path.relpath(os.path.join(dirpath, d), root) + "/"] = None
        for name in filenames:
            p = os.path.join(dirpath, name)
            with open(p, "rb") as f:
                state[os.path.relpath(p, root)] = hashlib.sha256(f.read()).hexdigest()
    return state


class ProposalsTool(unittest.TestCase):
    """R11: ontology_proposals.py <dir> lists every Missing: bullet with its
    path (relative to <dir>) and writes nothing."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def put(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_tool(self, *args):
        before = tree_state(self.root) if os.path.isdir(self.root) else None
        r = subprocess.run([sys.executable, PROPOSALS, *args],
                           capture_output=True, text=True, timeout=30)
        if before is not None:
            self.assertEqual(tree_state(self.root), before,
                             "ontology_proposals.py changed or added a file")
        return r

    @staticmethod
    def lines(r, prefix):
        return [ln for ln in r.stdout.splitlines() if ln.startswith(prefix)]

    def test_one_proposal_listed_with_path(self):
        self.put("valid.md", with_ontology(VALID_MISSING))
        self.put("absent.md", make_doc())
        r = self.run_tool(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        props = self.lines(r, "PROPOSAL:")
        self.assertEqual(props, ["PROPOSAL: valid.md: " + VALID_MISSING[len("- Missing: "):]],
                         r.stdout)
        self.assertEqual(self.lines(r, "SKIP:"), [])

    def test_zero_proposals_exit_0(self):
        self.put("absent.md", make_doc())
        self.put("none.md", with_ontology("- None: 5 — a CI cache key was stale"))
        self.put("broke.md", with_ontology("- Broke: INV2 (docs/ontology.md)"))
        r = self.run_tool(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")

    def test_empty_dir_exit_0(self):
        r = self.run_tool(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")

    def test_unparseable_missing_is_skip_line(self):
        self.put("bad.md", with_ontology(BAD_MISSING))
        r = self.run_tool(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.lines(r, "PROPOSAL:"), [])
        skips = self.lines(r, "SKIP:")
        self.assertEqual(len(skips), 1, r.stdout)
        self.assertTrue(skips[0].startswith("SKIP: bad.md: "), skips[0])
        self.assertIn("does not parse", skips[0])

    def test_nested_dirs_walked_in_sorted_order(self):
        self.put("b/deep/two.md", with_ontology(
            "- Missing: TERM Tenant: an isolated customer account (identity: tenant_id)"))
        self.put("a/one.md", with_ontology(VALID_MISSING))
        self.put("a/notes.txt", with_ontology(VALID_MISSING))  # not *.md
        r = self.run_tool(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        paths = [ln.split(": ")[1] for ln in self.lines(r, "PROPOSAL:")]
        self.assertEqual(paths, ["a/one.md", "b/deep/two.md"], r.stdout)

    def test_fenced_example_is_not_a_proposal(self):
        self.put("fenced.md", with_ontology(
            "```text\n" + VALID_MISSING + "\n```\n\n- None: 5 — an ordinary bug"))
        r = self.run_tool(self.root)
        self.assertEqual(r.stdout, "")

    def test_missing_dir_exit_2(self):
        r = self.run_tool(os.path.join(self.root, "no-such-dir"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("not a directory", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_no_argument_exit_2(self):
        r = self.run_tool()
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage", r.stderr)

    def test_no_bytecode_written_next_to_the_tool(self):
        # Run fresh copies of the tool and its siblings, so no earlier import
        # in this process can have cached them already.
        import shutil
        with tempfile.TemporaryDirectory() as tools:
            for name in ("ontology_proposals.py", "postmortem_lint.py",
                         "ontology_grammar.py"):
                shutil.copy(os.path.join(HERE, name), tools)
            self.put("valid.md", with_ontology(VALID_MISSING))
            env = dict(os.environ)
            env.pop("PYTHONDONTWRITEBYTECODE", None)
            r = subprocess.run([sys.executable,
                                os.path.join(tools, "ontology_proposals.py"), self.root],
                               env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(len(self.lines(r, "PROPOSAL:")), 1, r.stdout)
            self.assertEqual(sorted(os.listdir(tools)),
                             ["ontology_grammar.py", "ontology_proposals.py",
                              "postmortem_lint.py"])

def skill_version(path):
    """metadata.version from a SKILL.md frontmatter, or None."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not m:
        return None
    in_meta = False
    for line in m.group(1).splitlines():
        if re.match(r"^metadata:\s*$", line):
            in_meta = True
            continue
        if in_meta and line and not line[0].isspace():
            in_meta = False
        v = re.match(r"^\s+version:\s*[\"']?([^\"'\s]+)[\"']?\s*$", line)
        if in_meta and v:
            return v.group(1)
    return None


class VersionTests(unittest.TestCase):
    def test_skill_md_version_is_1_2_0(self):
        found = skill_version(SKILL_MD)
        self.assertEqual(found, "1.2.0",
                         "bug-autopsy/SKILL.md metadata.version is %r; the Ontology "
                         "section ships in 1.2.0, so set `version: \"1.2.0\"`" % found)


if __name__ == "__main__":
    unittest.main(verbosity=2)
