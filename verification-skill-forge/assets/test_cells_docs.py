#!/usr/bin/env python3
"""Doc tests for ontology cells (1.3.0, spec docs/factory/2026-12-03-ontology-chain-spec.md,
R7): SKILL.md, README.md, references/feature-map.md, references/generated-skill.md and
references/gate-plan.md name the `- cells:` feature-map field, `record --cell`, the
gate-plan cell FAIL line, that a verifier passes each cell it drove (and records `fail`
naming a cell it cannot drive), and that a record's cells are the verifier's claim, as
`--observed` is; SKILL.md carries version 1.4.0 (bumped by the --cmd docs, feedback-fixes R7); and the BCP 14 register check passes for
this skill when the repo's gate is present. Stdlib-only, offline, deterministic.

Run standalone:  python3 verification-skill-forge/assets/test_cells_docs.py
"""

import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REPO = os.path.dirname(SKILL)

VERSION = "1.4.0"
CELL_FAIL = ("FAIL: <task> covers <cell>, but no feature it declares lists that cell; "
             "add the cell to the feature's cells or declare the feature that drives it")
CLAIM = "verifier's claim, as --observed is"


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised, case-folded and with backticks removed, so a rewrapped or
    re-formatted line still matches."""
    return " ".join(text.replace("`", "").split()).lower()


class SkillDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("SKILL.md")
        self.flat = flat(self.text)

    def test_version(self):
        self.assertRegex(self.text, r'(?m)^  version: "%s"$' % re.escape(VERSION))

    def test_cells_field(self):
        self.assertIn("- cells:", self.text)
        self.assertIn("references/feature-map.md", self.text)

    def test_record_cell(self):
        self.assertIn("record --cell", self.flat)

    def test_gate_plan_cell_fail(self):
        self.assertIn(flat(CELL_FAIL), self.flat)

    def test_verifier_passes_each_cell_it_drove(self):
        self.assertIn("each cell it drove", self.flat)
        self.assertIn("cannot drive", self.flat)

    def test_claim_limit(self):
        self.assertIn(flat(CLAIM), self.flat)

    def test_conductor_reads_cells(self):
        self.assertRegex(self.flat, r"factory-conductor's evidence gate reads a record's cells")

    def test_no_skill_relative_helper(self):
        self.assertNotRegex(self.text, r"(?m)^\s*python3? assets/")


class ReadmeDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("README.md")
        self.flat = flat(self.text)

    def test_history(self):
        self.assertRegex(self.text, r"(?m)^- \*\*%s\.\*\*" % re.escape(VERSION))

    def test_names_cells(self):
        for phrase in ("- cells:", "record --cell", "each cell it drove", flat(CLAIM)):
            self.assertIn(flat(phrase), self.flat, "the README does not name %r" % phrase)
        self.assertIn("covers <cell>", self.flat)

    def test_layout(self):
        for name in ("test_forge_cells.py", "test_record_cells.py",
                     "test_gate_plan_cells.py", "test_cells_docs.py"):
            self.assertIn(name, self.text, "the README layout does not name %s" % name)
            self.assertTrue(os.path.isfile(os.path.join(HERE, name)), name)


class FeatureMapDocs(unittest.TestCase):
    def setUp(self):
        self.flat = flat(read("references", "feature-map.md"))

    def test_cells_section(self):
        self.assertIn("## cells (optional)", self.flat)
        self.assertIn("- cells:", self.flat)

    def test_links_record_and_gate_plan(self):
        self.assertIn("record --cell", self.flat)
        self.assertIn("gate-plan", self.flat)
        self.assertIn(flat(CLAIM), self.flat)


class GeneratedSkillDocs(unittest.TestCase):
    def setUp(self):
        self.flat = flat(read("references", "generated-skill.md"))

    def test_verifier_instruction(self):
        self.assertIn("--cell", self.flat)
        self.assertIn("each cell you drove", self.flat)
        self.assertIn("--result fail", self.flat)
        self.assertIn("cannot drive", self.flat)
        self.assertIn(flat(CLAIM), self.flat)


class GatePlanDocs(unittest.TestCase):
    def setUp(self):
        self.flat = flat(read("references", "gate-plan.md"))

    def test_cell_finding(self):
        self.assertIn(flat(CELL_FAIL), self.flat)

    def test_exit_2_causes(self):
        self.assertIn("malformed cells", self.flat)
        self.assertIn("--root that is not a directory", self.flat)

    def test_c6_row_names_bare_python(self):
        self.assertIn("bare python3", self.flat)


class Bcp14Register(unittest.TestCase):
    def test_register_passes_for_this_skill(self):
        script = os.path.join(REPO, "scripts", "gates", "bcp14_registry.py")
        if not os.path.isfile(script):
            self.skipTest("scripts/gates/bcp14_registry.py is not here (an installed skill)")
        r = subprocess.run([sys.executable, "-I", script, "--root", REPO],
                           capture_output=True, text=True, timeout=60)
        mine = [ln for ln in r.stdout.splitlines()
                if ln.startswith("FAIL:") and "verification-skill-forge" in ln]
        self.assertEqual(mine, [], "\n".join(mine))
        self.assertIn("BCP14_RESULT:", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
