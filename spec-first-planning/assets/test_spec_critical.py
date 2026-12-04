#!/usr/bin/env python3
"""Tests for the task-plan payload's `critical` list (replay-and-pins R5) — stdlib-only,
offline, deterministic.

`spec_to_tasks.py --envelope` writes a sorted `critical` list of the gate fields the plan
uses (`verification`, `tasks[].cells`, `tasks[].min_tier`, `tasks[].clauses`) and no
`critical` key when it uses none, so an old plan's envelope does not change.

Run standalone:  python3 spec-first-planning/assets/test_spec_critical.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import spec_to_tasks  # noqa: E402
from test_spec_to_tasks import GOOD, _schema_errors  # noqa: E402
from test_spec_tiers import PLAIN_SPEC, spec, R1, R2, TIERED  # noqa: E402

_SCRIPT = os.path.join(_HERE, "spec_to_tasks.py")
_SCHEMA = os.path.join(_HERE, "schemas", "task-plan.v1.json")

# GOOD has no ## Verification section and no gate hint. COVERS_VERIFIED adds a covers
# hint to R2 and a ## Verification section: the proof in R5.
COVERS_VERIFIED = GOOD.replace(
    "- R2: The exported CSV must contain the same rows and columns as the on-screen "
    "table, in the same order.",
    "- R2: The exported CSV must contain the same rows and columns as the on-screen "
    "table, in the same order. [covers: Export.csv x web]", 1).replace(
    "## Open questions",
    "## Verification\nVerify skill: .claude/skills/verify-export\n\n## Open questions", 1)
# PLAIN_SPEC has a ## Verification section; TIERED_SPEC adds [tier:] and [contract:].
TIERED_SPEC = spec(TIERED, R2)


def _envelope_payload(text, isolated_home):
    """Run the real CLI with --envelope on a scratch repo; return the payload."""
    root = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(root, "docs"))
        path = os.path.join(root, "docs", "spec.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        env = dict(os.environ)
        # No installed skills and no real HOME: the CLI reads neither from here.
        for key in ("HOME", "SPEC_LINT_SKILL_ROOTS"):
            env[key] = isolated_home
        r = subprocess.run([sys.executable, _SCRIPT, path, "--envelope", root],
                           capture_output=True, text=True, timeout=60, env=env)
        if r.returncode != 0:
            raise AssertionError("spec_to_tasks.py --envelope exited %d: %s"
                                 % (r.returncode, r.stderr))
        edir = os.path.join(root, ".skill-contract", "envelopes")
        names = sorted(os.listdir(edir))
        if len(names) != 1:
            raise AssertionError("expected one envelope in %s, found %r" % (edir, names))
        with open(os.path.join(edir, names[0]), encoding="utf-8") as f:
            return json.load(f)["predicate"]["payload"]
    finally:
        shutil.rmtree(root, ignore_errors=True)


class TestCriticalList(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp()
        with open(_SCHEMA, encoding="utf-8") as f:
            cls.schema = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home, ignore_errors=True)

    def _check_valid(self, payload):
        self.assertEqual(_schema_errors(payload, self.schema), [])
        self.assertEqual(spec_to_tasks.payload_errors(payload), [])

    def test_verification_and_covers_give_exactly_those_two(self):
        self.assertNotEqual(COVERS_VERIFIED, GOOD)  # the fixture edits really applied
        payload = _envelope_payload(COVERS_VERIFIED, self.home)
        self.assertEqual(payload["critical"], ["tasks[].cells", "verification"])
        self._check_valid(payload)

    def test_a_plan_with_no_gate_field_has_no_critical_key(self):
        payload = _envelope_payload(GOOD, self.home)
        self.assertNotIn("critical", payload)
        self.assertNotIn("verification", payload)
        self._check_valid(payload)

    def test_verification_alone(self):
        payload = _envelope_payload(PLAIN_SPEC, self.home)
        self.assertEqual(payload["critical"], ["verification"])
        self._check_valid(payload)

    def test_tier_and_contract_hints_add_min_tier_and_clauses(self):
        payload = _envelope_payload(TIERED_SPEC, self.home)
        self.assertEqual(payload["critical"],
                         ["tasks[].clauses", "tasks[].min_tier", "verification"])
        self.assertEqual(payload["critical"], sorted(payload["critical"]))
        self._check_valid(payload)

    def test_every_critical_path_is_one_factory_conductor_knows(self):
        # Path forms must match factory-conductor's KNOWN_PLAN_FIELDS exactly.
        conductor = os.path.join(_HERE, "..", "..", "factory-conductor", "assets")
        if not os.path.isfile(os.path.join(conductor, "conductor.py")):
            self.skipTest("factory-conductor is not beside this skill")
        sys.path.insert(0, conductor)
        try:
            import conductor as cond
        finally:
            sys.path.remove(conductor)
        for path in spec_to_tasks.CRITICAL_FIELDS:
            self.assertIn(path, cond.KNOWN_PLAN_FIELDS)
        self.assertIn("critical", cond.KNOWN_PLAN_FIELDS)

    def test_json_output_has_no_critical_key(self):
        # `critical` is an envelope field, like `verification`; --json stays as it was.
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "spec.md")
            with open(p, "w", encoding="utf-8") as f:
                f.write(COVERS_VERIFIED)
            r = subprocess.run([sys.executable, _SCRIPT, p, "--json"],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("critical", json.loads(r.stdout))


class TestCriticalValidation(unittest.TestCase):
    """Negative fixtures: payload_errors and the schema reject a malformed `critical`."""

    def setUp(self):
        with open(_SCHEMA, encoding="utf-8") as f:
            self.schema = json.load(f)
        self.payload = spec_to_tasks.to_task_plan_payload(
            spec_to_tasks.derive_plan(COVERS_VERIFIED), "docs/spec.md")
        self.assertEqual(self.payload["critical"], ["tasks[].cells", "verification"])

    def test_schema_allows_critical_as_a_list_of_strings(self):
        prop = self.schema["properties"]["critical"]
        self.assertEqual(prop["type"], "array")
        self.assertEqual(prop["items"], {"type": "string"})
        self.assertNotIn("critical", self.schema["required"])

    def test_not_a_list_is_rejected(self):
        self.payload["critical"] = "verification"
        self.assertNotEqual(spec_to_tasks.payload_errors(self.payload), [])
        self.assertNotEqual(_schema_errors(self.payload, self.schema), [])

    def test_a_non_string_item_is_rejected(self):
        self.payload["critical"] = ["verification", 3]
        self.assertNotEqual(spec_to_tasks.payload_errors(self.payload), [])
        self.assertNotEqual(_schema_errors(self.payload, self.schema), [])

    def test_unsorted_or_empty_is_rejected(self):
        self.payload["critical"] = ["verification", "tasks[].cells"]
        self.assertNotEqual(spec_to_tasks.payload_errors(self.payload), [])
        self.payload["critical"] = []
        self.assertNotEqual(spec_to_tasks.payload_errors(self.payload), [])


if __name__ == "__main__":
    unittest.main()
