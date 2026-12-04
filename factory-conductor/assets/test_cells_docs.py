#!/usr/bin/env python3
"""test_cells_docs.py — the documentation of ontology cells (R8).

SKILL.md, README.md and references/run-protocol.md describe a task's `cells` field, the
`init` refusal of a malformed one (FAIL: task <id> cells: <why>), the evidence gate's
`cell-unproven <cell>` reject (a new verifier on the same head, bounded by the verifier
redo cap: the task parks as `evidence_redo_exhausted`) and `cells-unreadable` reject
(park), the verifier brief's cell list and `conductor brief verifier`, and the limit
that a record's cells are the verifier's claim. The verifier brief block in SKILL.md is
byte-for-byte conductor.py's VERIFIER_BRIEF, and the cell paragraph block is
VERIFIER_CELLS, so the two cannot drift. SKILL.md's `metadata.version` agrees with conductor.py, and
README.md's 1.8.0 entry, the release that added cells, describes them.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
CELLS_RELEASE = "1.8.0"  # the README entry that added cells; history, not a pin


def read(*parts):
    with open(os.path.join(SKILL_ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def section(text, heading, level="##"):
    """The body of the `<level> <heading>` section, up to the next heading of that level
    or higher."""
    stop = "|".join("^%s " % ("#" * n) for n in range(1, len(level) + 1))
    m = re.search(r"^%s %s\n(.*?)(?=%s|\Z)" % (level, re.escape(heading), stop),
                  text, re.S | re.M)
    if not m:
        raise AssertionError("no '%s %s' section" % (level, heading))
    return m.group(1)


def skill_version():
    """SKILL.md's `metadata.version`: the one place the version is written."""
    path = os.path.join(SKILL_ROOT, "SKILL.md")
    with open(path, encoding="utf-8") as f:
        m = re.search(r'(?m)^  version: "([0-9]+\.[0-9]+\.[0-9]+)"$', f.read())
    if not m:
        raise AssertionError("SKILL.md has no '  version: \"x.y.z\"' line")
    return m.group(1)


VERSION = skill_version()


def flat(text):
    return " ".join(text.split())


def text_blocks(body):
    """The ```text fenced blocks of a section, in order, each with its final newline."""
    return re.findall(r"^```text\n(.*?\n)```$", body, re.S | re.M)


class Version(unittest.TestCase):
    def test_skill_md_carries_the_conductor_version(self):
        self.assertEqual(VERSION, C.CONDUCTOR_VERSION)

    def test_the_readme_has_a_1_8_0_entry_about_cells(self):
        m = re.search(r"(?m)^\*\*%s\.\*\* (.*)$" % re.escape(CELLS_RELEASE),
                      read("README.md"))
        self.assertIsNotNone(m, "no **%s.** entry in README.md" % CELLS_RELEASE)
        for word in ("cells", "cell-unproven", "cells-unreadable", "brief verifier"):
            self.assertIn(word, m.group(1))


class SkillMd(unittest.TestCase):
    def setUp(self):
        self.skill = read("SKILL.md")

    def test_preconditions_name_the_field_and_the_init_refusal(self):
        body = flat(section(self.skill, "Preconditions"))
        self.assertIn("`cells`", body)
        self.assertIn("`FAIL: task <id> cells: <why>`", body)
        self.assertIn("`<Name>.<variant> x <surface>`", body)
        self.assertRegex(body, r"`cells` in a plan with no `verification` block")

    def test_the_sources_of_cells_are_named(self):
        body = flat(self.skill)
        self.assertIn("`spec_to_tasks.py`", body)
        self.assertIn("`record --cell`", body)

    def test_loop_step_7_names_both_reasons_and_their_routes(self):
        body = flat(section(self.skill, "The loop"))
        step = body[body.index("7. **Evidence"):body.index("8. **Merge")]
        self.assertIn("`cell-unproven <cell>`", step)
        self.assertIn("`cells-unreadable`", step)
        self.assertIn("new verifier on the same head", step)
        self.assertIn("`evidence_redo_exhausted`", step)
        self.assertRegex(step, r"`cells-unreadable`[^.]*park")

    def test_the_evidence_gate_lists_both_reasons_routes_and_limits(self):
        body = flat(section(self.skill, "The evidence gate"))
        self.assertIn("`cell-unproven <cell>`", body)
        self.assertIn("`cells-unreadable`", body)
        self.assertIn("new verifier on the same head", body)
        self.assertIn("`max_repairs_per_task`", body)
        self.assertIn("`evidence_redo_exhausted`", body)
        self.assertIn("verifier's claim", body)
        self.assertIn("not combined", body)
        self.assertIn("read only from the pinned plan", body)

    def test_what_parks_a_task_names_the_new_parks(self):
        body = flat(section(self.skill, "Stop and park rules"))
        self.assertIn("`cells-unreadable`", body)
        self.assertIn("`evidence_redo_exhausted`", body)

    def test_the_verifier_brief_section_documents_the_command(self):
        body = flat(section(self.skill, "The verifier brief"))
        self.assertIn("`conductor brief verifier <task> --plan <envelope> --base <ref> "
                      "[--head <ref>] [--root <repo>]`", body)
        self.assertIn("`--base`", body)
        self.assertIn("the merge base of `--base` and the head", body)  # 1.10.0: --base is used

    def test_the_verifier_brief_block_is_conductor_py_template(self):
        blocks = text_blocks(section(self.skill, "The verifier brief"))
        self.assertGreaterEqual(len(blocks), 2, "want the brief and the cells blocks")
        self.assertEqual(blocks[0], C.VERIFIER_BRIEF)

    def test_the_cells_block_is_conductor_py_cell_paragraph(self):
        blocks = text_blocks(section(self.skill, "The verifier brief"))
        self.assertGreaterEqual(len(blocks), 2, "want the brief and the cells blocks")
        self.assertEqual(blocks[1], C.VERIFIER_CELLS)
        self.assertIn("--cell", blocks[1])


class RunProtocol(unittest.TestCase):
    def setUp(self):
        self.protocol = read("references", "run-protocol.md")

    def test_init_documents_the_cells_refusal(self):
        body = flat(section(self.protocol, "init", "###"))
        self.assertIn("`cells`", body)
        self.assertIn("`FAIL: task <id> cells: <why>`", body)
        self.assertIn("`verification` block", body)

    def test_the_commands_table_has_brief_verifier(self):
        body = flat(section(self.protocol, "Commands"))
        self.assertIn("`brief verifier <task>", body)

    def test_the_evidence_gate_has_both_rows_and_the_limit(self):
        body = flat(section(self.protocol, "Evidence gate"))
        self.assertIn("`cell-unproven <cell>`", body)
        self.assertIn("`cells-unreadable`", body)
        self.assertIn("`evidence_redo_exhausted`", body)
        self.assertIn("verifier's claim", body)
        self.assertIn("not combined", body)

    def test_the_evidence_gate_table_is_one_block(self):
        """The header row through the cells rows is one run of table lines: a blank line
        would end the table and leave the cells rows as loose pipe text."""
        lines = section(self.protocol, "Evidence gate").splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.startswith("| # | Check |"))
        end = start
        while end < len(lines) and lines[end].startswith("|"):
            end += 1
        table = "\n".join(lines[start:end])
        self.assertIn("`cells-unreadable`", table)
        self.assertIn("`cell-unproven <cell>`", table)
        rows = [ln.split("|")[1].strip() for ln in lines[start + 2:end]]
        self.assertEqual(rows[-2:], ["15", "16"])

    def test_the_redo_bound_names_the_spend_stop(self):
        body = flat(section(self.protocol, "Evidence gate"))
        for reason in ("`budget_dispatches`", "`budget_unmetered`", "`budget_tokens`",
                       "`budget_usd`"):
            self.assertIn(reason, body)

    def test_park_reasons_include_the_new_parks(self):
        body = flat(section(self.protocol, "Task statuses and stop reasons"))
        self.assertIn("`cells-unreadable`", body)
        self.assertIn("`evidence_redo_exhausted`", body)


class Readme(unittest.TestCase):
    def test_the_readme_describes_cells(self):
        body = flat(read("README.md"))
        for word in ("`cells`", "`cell-unproven <cell>`", "`cells-unreadable`",
                     "verifier's claim"):
            self.assertIn(word, body)


if __name__ == "__main__":
    unittest.main()
