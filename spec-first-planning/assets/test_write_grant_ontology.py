#!/usr/bin/env python3
"""Unit tests for write_grant.py --ontology (R2 of the ontology-chain spec) — stdlib-only,
offline, deterministic.

A spec that imports a term with `- USE <Name>` passes `spec_lint.py --unattended` only with
the durable ontology file (rule O6). write_grant.py must pass --ontology to every spec_lint
call it makes: the autonomy grant a human accepts, and the grant --under-pipeline derives.
(--pipeline lints no spec, so it takes no --ontology.) Every fixture, the durable ontology
file included, is written to a temp dir at run time; no test reads the repo's
docs/ontology.md.

Run standalone:  python3 spec-first-planning/assets/test_write_grant_ontology.py
"""
import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import contract_check  # noqa: E402
import spec_lint  # noqa: E402
import spec_to_tasks  # noqa: E402
import write_grant  # noqa: E402
from test_spec_lint import FULL  # noqa: E402
from test_write_grant import WriteGrantBase  # noqa: E402
from test_write_grant_pipeline import UnderPipelineBase, unattended_intake_spec  # noqa: E402

_SCRIPT = os.path.join(HERE, "write_grant.py")

USE_SECTION = "## Ontology\n- USE PlanKind: plain over static\n\n"
COVERS = " [covers: PlanKind.plain x static]"

DURABLE = """\
# Ontology

The durable ontology of a scratch repo.

## Ontology
- TERM PlanKind: the kind of plan a run executes (identity: plan kind; values: plain | staged)
- VARSET PlanKind: plain, staged over static, live
"""


def with_use(text):
    """text with a ## Ontology section that imports PlanKind with USE, and R1 covering the
    one imported cell."""
    assert text.count("\n## Requirements\n") == 1, "fixture spec has one ## Requirements"
    assert text.count("[parallel-safe]") == 1, "fixture R1 has one independence marker"
    text = text.replace("\n## Requirements\n", "\n" + USE_SECTION + "## Requirements\n", 1)
    return text.replace("[parallel-safe]", "[parallel-safe]" + COVERS, 1)


def write_durable(root, rel="docs/ontology.md", text=DURABLE):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class FixtureSanity(unittest.TestCase):
    """The fixture is lint-clean with the durable file and fails only O6 without it."""

    def test_use_spec_lints_only_with_the_durable_file(self):
        spec = with_use(FULL)
        durable = spec_lint.parse_ontology_file(DURABLE, "ontology.md")
        self.assertEqual(durable["errors"], [])
        self.assertEqual(spec_lint.lint(spec, mode="unattended", durable=durable), [])
        issues = spec_lint.lint(spec, mode="unattended")
        self.assertEqual(len(issues), 1, issues)
        self.assertTrue(issues[0].startswith("O6: "), issues)
        self.assertIn("--ontology", issues[0])


class UseGrantBase(WriteGrantBase):
    """WriteGrantBase with docs/spec.md importing PlanKind, its fresh plan and a durable
    ontology file at docs/ontology.md."""

    def setUp(self):
        super().setUp()
        text = with_use(FULL)
        with open(self.spec, "w", encoding="utf-8") as f:
            f.write(text)
        plan = spec_to_tasks.derive_plan(text)
        self.plan_path = spec_to_tasks.write_task_plan_envelope(plan, self.spec, self.root)
        self.plan_rel = os.path.relpath(self.plan_path, self.root).replace(os.sep, "/")
        self.durable = write_durable(self.root)
        self.answers_path = os.path.join(self.root, "answers.json")
        with open(self.answers_path, "w", encoding="utf-8") as f:
            json.dump(self.answers, f)

    def cli(self, *extra):
        argv = ["--root", self.root, "--spec", "docs/spec.md", "--plan", self.plan_rel,
                "--answers", self.answers_path, "--accepted-by", "Dana", *extra]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = write_grant.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def grants(self):
        d = contract_check.envelope_dir(self.root)
        return sorted(n for n in os.listdir(d) if n.startswith("autonomy-grant")) \
            if os.path.isdir(d) else []


class TestBuildGrantOntology(UseGrantBase):
    def test_refused_without_ontology_names_the_flag(self):
        with self.assertRaises(write_grant.GrantRefused) as cm:
            write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers,
                                    "Dana")
        self.assertIn("O6", str(cm.exception))
        self.assertIn("--ontology", str(cm.exception))

    def test_granted_with_ontology(self):
        st = write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers,
                                     "Dana", ontology="docs/ontology.md")
        self.assertEqual(st["predicateType"], contract_check.GRANT_KIND)
        self.assertEqual(
            st["predicate"]["assertions"][0]["command"],
            ["{python}", "{skill_dir:spec-first-planning}/assets/spec_lint.py",
             "--unattended", "--ontology", "docs/ontology.md", "docs/spec.md"])

    def test_absolute_ontology_path_inside_root_is_recorded_root_relative(self):
        st = write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers,
                                     "Dana", ontology=self.durable)
        self.assertIn("docs/ontology.md", st["predicate"]["assertions"][0]["command"])

    def test_unreadable_ontology_is_refused(self):
        with self.assertRaises(write_grant.GrantRefused) as cm:
            write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers,
                                    "Dana", ontology="docs/missing.md")
        msg = str(cm.exception)
        self.assertIn("cannot read --ontology file docs/missing.md", msg)
        self.assertIn("readable UTF-8 ontology file", msg)

    def test_ontology_with_errors_is_refused(self):
        write_durable(self.root, text=DURABLE + "- TERM Broken\n")
        with self.assertRaises(write_grant.GrantRefused):
            write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers,
                                    "Dana", ontology="docs/ontology.md")


class ReadyUseBase(unittest.TestCase):
    """A ready repo (workflow_testkit) whose spec imports PlanKind with USE: every
    pre-grant workflow step passes, so the CLI can write a grant (spec R8)."""

    def setUp(self):
        import shutil
        import tempfile
        import workflow_testkit as K
        r = K.ready_repo(slug="spec", edit_spec=with_use,
                         feature_cells=["PlanKind.plain x static"])
        self.root = r["root"]
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.plan_rel = r["plan"]
        self.durable = write_durable(self.root)      # untracked: --ontology names it
        self.answers_path = os.path.join(tempfile.mkdtemp(), "answers.json")
        with open(self.answers_path, "w", encoding="utf-8") as f:
            json.dump(K.good_answers(r), f)

    cli = UseGrantBase.cli
    grants = UseGrantBase.grants


class TestCliOntology(ReadyUseBase):
    def test_refused_without_flag(self):
        rc, out, _ = self.cli()
        self.assertEqual(rc, 1, out)
        last = out.strip().splitlines()[-1]
        self.assertTrue(last.startswith("REFUSED: "), out)
        self.assertIn("--ontology", last)
        self.assertEqual(self.grants(), [])

    def test_grant_with_flag(self):
        rc, out, _ = self.cli("--ontology", "docs/ontology.md")
        self.assertEqual(rc, 0, out)
        last = out.strip().splitlines()[-1]
        self.assertTrue(last.startswith("GRANT: "), out)
        rep = contract_check.check_grant(self.root, "local_reversible", branch="factory/spec")
        self.assertEqual(rep["status"], "COVERED", rep)

    def test_unreadable_flag_is_refused_and_writes_nothing(self):
        rc, out, _ = self.cli("--ontology", "nope/ontology.md")
        self.assertEqual(rc, 1, out)
        self.assertIn("REFUSED: cannot read --ontology file nope/ontology.md", out)
        self.assertEqual(self.grants(), [])

    def test_subprocess_cli(self):
        base = [sys.executable, _SCRIPT, "--root", self.root, "--spec", "docs/spec.md",
                "--plan", self.plan_rel, "--answers", self.answers_path,
                "--accepted-by", "Dana"]
        p = subprocess.run(base, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("REFUSED: ", p.stdout)
        self.assertIn("--ontology", p.stdout)
        p = subprocess.run(base + ["--ontology", self.durable], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("GRANT: ", p.stdout)


class TestNoUseUnchanged(WriteGrantBase):
    """A spec with no USE bullet gets a grant with or without the flag."""

    def test_flag_is_optional(self):
        st = write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers,
                                     "Dana")
        self.assertNotIn("--ontology", st["predicate"]["assertions"][0]["command"])
        write_durable(self.root)
        write_grant.build_grant(self.root, "docs/spec.md", self.plan_rel, self.answers, "Dana",
                                ontology="docs/ontology.md")


class TestUnderPipelineOntology(UnderPipelineBase):
    """--under-pipeline lints the plan's spec too, so it takes --ontology."""

    def use_plan(self):
        self.log_pick("policy:" + self.policy_sha)
        return self.write_plan(with_use(unattended_intake_spec()))

    def derive_with(self, plan_rel, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = write_grant.main(["--under-pipeline", self.pipe_id, "--root", self.root,
                                   "--plan", plan_rel, *extra])
        return rc, out.getvalue(), err.getvalue()

    def test_refused_without_flag(self):
        rc, out, _ = self.derive_with(self.use_plan())
        self.assertEqual(rc, 1, out)
        self.assertIn("REFUSED: ", out)
        self.assertIn("--ontology", out)

    def test_grant_with_flag(self):
        plan = self.use_plan()
        write_durable(self.root)
        rc, out, _ = self.derive_with(plan, "--ontology", "docs/ontology.md")
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.strip().splitlines()[-1].startswith("GRANT: "), out)

    def test_unreadable_flag_is_refused(self):
        rc, out, _ = self.derive_with(self.use_plan(), "--ontology", "docs/missing.md")
        self.assertEqual(rc, 1, out)
        self.assertIn("REFUSED: cannot read --ontology file docs/missing.md", out)


if __name__ == "__main__":
    unittest.main()
