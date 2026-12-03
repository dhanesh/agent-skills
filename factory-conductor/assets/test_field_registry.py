#!/usr/bin/env python3
"""The task-plan/v1 field registry matches the conductor's known fields (replay-and-pins
R7) — stdlib-only, offline, deterministic.

docs/skill-contract/task-plan-fields.md is the page that the conductor's unknown-field
WARN and FAIL lines link to (conductor.PLAN_FIELDS_URL). This suite fails when
conductor.KNOWN_PLAN_FIELDS and the registry's rows differ, and when the URL does not
name the registry. It skips only when the registry file is absent: an installed copy of
the skill outside the repository has no docs/ directory.

Run standalone:  python3 factory-conductor/assets/test_field_registry.py
"""

import os
import re
import shutil
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import conductor as C  # noqa: E402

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


def drift(known, registry_path):
    """Lines that say how the known fields and the registry differ ([] when they agree)."""
    rows = set(registry_rows(registry_path))
    known = set(known)
    out = ["field %s is in conductor.KNOWN_PLAN_FIELDS but has no row in %s; add the row"
           % (p, registry_path) for p in sorted(known - rows)]
    out += ["row %s in %s is not in conductor.KNOWN_PLAN_FIELDS; add it to "
            "KNOWN_PLAN_FIELDS in conductor.py" % (p, registry_path)
            for p in sorted(rows - known)]
    return out


@unittest.skipUnless(os.path.isfile(REGISTRY),
                     "no field registry at %s: this is an installed copy outside the "
                     "agent-skills repository, so there is nothing to compare" % REGISTRY)
class FieldRegistry(unittest.TestCase):
    def test_known_fields_and_registry_agree(self):
        self.assertEqual(drift(C.KNOWN_PLAN_FIELDS, REGISTRY), [])

    def test_known_fields_have_no_duplicates(self):
        self.assertEqual(len(C.KNOWN_PLAN_FIELDS), len(set(C.KNOWN_PLAN_FIELDS)))

    def test_url_names_the_registry(self):
        self.assertTrue(C.PLAN_FIELDS_URL.endswith("/docs/skill-contract/task-plan-fields.md"),
                        C.PLAN_FIELDS_URL)

    def test_gate_fields_are_known(self):
        gates = {p for p, g in registry_rows(REGISTRY).items() if g}
        self.assertEqual(gates, {"verification", "tasks[].cells", "tasks[].min_tier",
                                 "tasks[].clauses"})
        self.assertLessEqual(gates, set(C.KNOWN_PLAN_FIELDS))

    def test_an_unknown_field_fails(self):
        lines = drift(C.KNOWN_PLAN_FIELDS + ("tasks[].fake",), REGISTRY)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("field tasks[].fake is in conductor.KNOWN_PLAN_FIELDS", lines[0])

    def test_a_row_the_conductor_lacks_fails(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        scratch = os.path.join(tmp, "task-plan-fields.md")
        with open(REGISTRY, encoding="utf-8") as f:
            text = f.read()
        with open(scratch, "w", encoding="utf-8") as f:
            f.write(text + "| `newer_field` | yes | envelope | x | y |\n")
        lines = drift(C.KNOWN_PLAN_FIELDS, scratch)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("row newer_field in", lines[0])


if __name__ == "__main__":
    unittest.main()
