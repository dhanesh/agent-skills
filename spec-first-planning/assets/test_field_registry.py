#!/usr/bin/env python3
"""The task-plan/v1 field registry matches the planner's schema (replay-and-pins R7) —
stdlib-only, offline, deterministic.

docs/skill-contract/task-plan-fields.md has one table row per top-level and task field of
assets/schemas/task-plan.v1.json, `critical` included. This suite fails when the schema's
fields and the registry's rows differ, and when the registry's gate column differs from
spec_to_tasks.CRITICAL_FIELDS. It skips only when the registry file is absent: an installed
copy of the skill outside the repository has no docs/ directory.

Run standalone:  python3 spec-first-planning/assets/test_field_registry.py
"""

import json
import os
import re
import shutil
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import spec_to_tasks  # noqa: E402

SCHEMA = os.path.join(_HERE, "schemas", "task-plan.v1.json")
REGISTRY = os.path.normpath(os.path.join(_HERE, "..", "..", "docs", "skill-contract",
                                         "task-plan-fields.md"))
_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*(yes|no)\s*\|")


def registry_rows(path):
    """{field path: is gate field} from the registry's table rows."""
    rows = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = _ROW.match(line)
            if m:
                if m.group(1) in rows:
                    raise ValueError("%s: field %s has two rows" % (path, m.group(1)))
                rows[m.group(1)] = m.group(2) == "yes"
    return rows


def schema_paths(path):
    """The top-level and tasks[].<name> field paths of a task-plan/v1 schema."""
    with open(path, encoding="utf-8") as f:
        schema = json.load(f)
    props = schema["properties"]
    task_props = props["tasks"]["items"]["properties"]
    return set(props) | {"tasks[].%s" % k for k in task_props}


def drift(schema_path, registry_path):
    """Lines that say how the schema and the registry differ ([] when they agree)."""
    fields = schema_paths(schema_path)
    rows = set(registry_rows(registry_path))
    out = ["field %s is in %s but has no row in %s; add the row"
           % (p, schema_path, registry_path) for p in sorted(fields - rows)]
    out += ["row %s in %s is not a field of %s; remove the row or add the field"
            % (p, registry_path, schema_path) for p in sorted(rows - fields)]
    return out


@unittest.skipUnless(os.path.isfile(REGISTRY),
                     "no field registry at %s: this is an installed copy outside the "
                     "agent-skills repository, so there is nothing to compare" % REGISTRY)
class FieldRegistry(unittest.TestCase):
    def test_schema_and_registry_list_the_same_fields(self):
        self.assertEqual(drift(SCHEMA, REGISTRY), [])

    def test_critical_has_a_row(self):
        self.assertIn("critical", registry_rows(REGISTRY))

    def test_gate_column_equals_critical_fields(self):
        gates = sorted(p for p, g in registry_rows(REGISTRY).items() if g)
        self.assertEqual(gates, sorted(spec_to_tasks.CRITICAL_FIELDS))

    def test_a_fake_schema_field_fails(self):
        """A field added to a scratch copy of the schema shows as drift (the R7 proof)."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        with open(SCHEMA, encoding="utf-8") as f:
            schema = json.load(f)
        schema["properties"]["fake_field"] = {"type": "string"}
        schema["properties"]["tasks"]["items"]["properties"]["fake_task_field"] = {}
        scratch = os.path.join(tmp, "task-plan.v1.json")
        with open(scratch, "w", encoding="utf-8") as f:
            json.dump(schema, f)
        lines = drift(scratch, REGISTRY)
        self.assertEqual(len(lines), 2, lines)
        self.assertIn("field fake_field is in", lines[0])
        self.assertIn("field tasks[].fake_task_field is in", lines[1])

    def test_a_stale_row_fails(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        scratch = os.path.join(tmp, "task-plan-fields.md")
        with open(REGISTRY, encoding="utf-8") as f:
            text = f.read()
        with open(scratch, "w", encoding="utf-8") as f:
            f.write(text + "| `tasks[].gone` | no | envelope | x | y |\n")
        lines = drift(SCHEMA, scratch)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("row tasks[].gone in", lines[0])


if __name__ == "__main__":
    unittest.main()
