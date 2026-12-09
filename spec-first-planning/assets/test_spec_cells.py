#!/usr/bin/env python3
"""Tests for the task `cells` field (2.11.0): spec_to_tasks.py carries a requirement's
[covers: ...] cells as a `cells` list on its task, in --json and in the task-plan/v1
envelope. Each cell is canonical ('<Name>.<variant> x <surface>', single spaces), in hint
order with duplicates removed; the " Covers: ..." verify text stays; a task with no hint
has no `cells` key. The schema defines `cells`, spec-format.md no longer says the schema
does not change, and SKILL.md and SKILL_VERSION carry the current version.

Drives the real CLI (spec_to_tasks.py) via subprocess. Stdlib-only, offline, deterministic.

Run standalone:  python3 spec-first-planning/assets/test_spec_cells.py
"""

import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SPEC_TO_TASKS = os.path.join(HERE, "spec_to_tasks.py")
SCHEMA = os.path.join(HERE, "schemas", "task-plan.v1.json")
sys.path.insert(0, HERE)
import spec_to_tasks  # noqa: E402

VERSION = "2.17.0"

# R1 covers two cells. The first is written with a double space and a tab, the order
# (reopen before query) is not sorted order, and the last entry repeats the first.
# R2 covers none.
SPEC = textwrap.dedent(
    """\
    # Spec: Notes

    ## Problem
    Users lose notes they type because nothing saves them.

    ## Users
    - People who take notes

    ## Goals
    - Notes persist across reloads

    ## Non-goals
    - Sharing notes

    ## Constraints
    - B1 [invariant]: A saved note is never lost.

    ## Required truths
    - RT1 [SPECIFICATION_READY]: Save and list both work. (parent: OUTCOME; maps_to: B1; reqs: R1, R2; confidence: 0.8; check: {python} tests/check_save.py)

    ## Ontology
    - TERM Backend: a storage engine for notes (identity: backend id; values: memory | file; standard: none)
    - VARSET Backend: memory, file over reopen, query
    - NA Backend.memory x reopen: a memory backend has no state to reopen
    - NA Backend.memory x query: out of scope here
    - INV1: Notes keep their order on every backend (terms: Backend; kind: order; reqs: R1)

    ## Requirements
    - R1: The app must save a note when the user presses Save. [covers: Backend.file  x\treopen, Backend.file x query, Backend.file x reopen]
    - R2: The note list must show every saved note, newest first.

    ## Acceptance criteria
    - R1: `{python} tests/check_save.py` exits 0. [cmd: {python} tests/check_save.py]
    - R2: `{python} tests/check_list.py` exits 0. [cmd: {python} tests/check_list.py]

    ## Open questions
    - (none)
    """
)
CELLS = ["Backend.file x reopen", "Backend.file x query"]
COVERS_TEXT = "Covers: Backend.file x reopen, Backend.file x query."


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


class CompiledPlan(unittest.TestCase):
    def setUp(self):
        self.assertIn("x\treopen", SPEC)  # the tab really is in the fixture
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "docs"))
        self.spec = os.path.join(self.root, "docs", "spec.md")
        with open(self.spec, "w", encoding="utf-8") as f:
            f.write(SPEC)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        r = subprocess.run([sys.executable, SPEC_TO_TASKS, *args], cwd=self.root,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "spec_to_tasks.py failed:\n%s%s" % (r.stdout, r.stderr))
        return r

    def json_tasks(self):
        out = json.loads(self.run_cli(self.spec, "--json").stdout)
        return {t["id"]: t for t in out["tasks"]}

    def envelope_payload(self):
        self.run_cli("docs/spec.md", "--envelope", ".")
        paths = glob.glob(os.path.join(self.root, ".skill-contract", "envelopes", "*.json"))
        self.assertEqual(len(paths), 1, paths)
        with open(paths[0], encoding="utf-8") as f:
            return json.load(f)["predicate"]["payload"]

    def test_json_covered_task_has_canonical_cells_in_hint_order(self):
        self.assertEqual(self.json_tasks()["T1"]["cells"], CELLS)

    def test_json_uncovered_task_has_no_cells_key(self):
        self.assertNotIn("cells", self.json_tasks()["T2"])

    def test_json_covers_text_stays_in_the_verify_step(self):
        t = self.json_tasks()
        self.assertIn(COVERS_TEXT, t["T1"]["verify"])
        self.assertNotIn("Covers:", t["T2"]["verify"])

    def test_cells_come_after_the_existing_keys(self):
        self.assertEqual(list(self.json_tasks()["T1"])[-1], "cells")

    def test_envelope_carries_the_same_cells(self):
        payload = self.envelope_payload()
        tasks = {t["id"]: t for t in payload["tasks"]}
        self.assertEqual(tasks["T1"]["cells"], CELLS)
        self.assertNotIn("cells", tasks["T2"])
        self.assertIn(COVERS_TEXT, tasks["T1"]["verify"][0]["text"])
        self.assertEqual(spec_to_tasks.payload_errors(payload), [])


class PayloadCheck(unittest.TestCase):
    def payload(self, cells):
        task = {"id": "T1", "requirement_ids": ["R1"], "title": "t",
                "verify": [{"text": "x", "command": None}], "cells": cells}
        return {"title": "t", "spec": "docs/spec.md", "tasks": [task],
                "coverage": {"R1": ["T1"]}, "uncovered": []}

    def test_canonical_cells_pass(self):
        self.assertEqual(spec_to_tasks.payload_errors(self.payload(list(CELLS))), [])

    def test_bad_cells_are_named(self):
        for bad in ([], ["Backend.file  x reopen"], ["not a cell"], [CELLS[0], CELLS[0]], "x"):
            errs = spec_to_tasks.payload_errors(self.payload(bad))
            self.assertTrue(any("tasks[0].cells" in e for e in errs), (bad, errs))


class SchemaAndDocs(unittest.TestCase):
    def test_schema_defines_cells_as_an_optional_list_of_strings(self):
        with open(SCHEMA, encoding="utf-8") as f:
            items = json.load(f)["properties"]["tasks"]["items"]
        cells = items["properties"]["cells"]
        self.assertEqual(cells["type"], "array")
        self.assertEqual(cells["items"]["type"], "string")
        self.assertNotIn("cells", items["required"])

    def test_spec_format_describes_the_field(self):
        text = " ".join(read("references", "spec-format.md").split())
        self.assertNotIn("schema does not change", text)
        self.assertIn("`cells`", text)

    def test_skill_md_version(self):
        front = read("SKILL.md").split("\n---", 1)[0]
        self.assertRegex(front, r'(?m)^\s+version:\s*"%s"\s*$' % re.escape(VERSION))

    def test_spec_to_tasks_version(self):
        self.assertEqual(spec_to_tasks.SKILL_VERSION, VERSION)


if __name__ == "__main__":
    unittest.main()
