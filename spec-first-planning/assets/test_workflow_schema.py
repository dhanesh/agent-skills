#!/usr/bin/env python3
"""workflow.json's published schema matches the fields workflow.py reads and writes
(workflow-file spec R14) — stdlib-only, offline, deterministic.

assets/schemas/workflow.v1.json (JSON Schema 2020-12) is the file format. This suite fails
when its fields and workflow.KNOWN_WF_FIELDS differ, the way test_field_registry.py does
for the task plan. workflow.save() refuses to write a field outside KNOWN_WF_FIELDS, so a
field added to workflow.py fails test_workflow.py until KNOWN_WF_FIELDS has it, and then
fails this suite until the schema has it. It also checks that workflow.py lives only in
spec-first-planning, and that real workflow files validate against the schema.

Run standalone:  python3 spec-first-planning/assets/test_workflow_schema.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import workflow as W  # noqa: E402

SCHEMA = os.path.join(HERE, "schemas", "workflow.v1.json")
SKILLS = os.path.dirname(os.path.dirname(HERE))
IGNORED = "R4:"          # the description that marks a field nobody reads


def schema_fields(node, segs=()):
    """The dotted field paths a schema node names, in KNOWN_WF_FIELDS's notation."""
    if str(node.get("description", "")).startswith(IGNORED) and "type" not in node:
        return [".".join(segs + ("**",))]
    if node.get("type") == "array":
        return schema_fields(node.get("items", {}), segs[:-1] + (segs[-1] + "[]",))
    out = []
    for k, sub in node.get("properties", {}).items():
        out += schema_fields(sub, segs + (k,))
    if isinstance(node.get("additionalProperties"), dict):
        out += schema_fields(node["additionalProperties"], segs + ("*",))
    if not out and segs:
        out.append(".".join(segs))
    return out


def drift(known, schema):
    have, want = set(schema_fields(schema)), set(known)
    return (["field %s is in workflow.KNOWN_WF_FIELDS but not in %s; add it to the schema"
             % (p, SCHEMA) for p in sorted(want - have)]
            + ["field %s is in %s but not in workflow.KNOWN_WF_FIELDS; add it there or "
               "drop it from the schema" % (p, SCHEMA) for p in sorted(have - want)])


TYPES = {"string": str, "integer": int, "boolean": bool, "object": dict, "array": list,
         "null": type(None)}


def problems(value, node, where="$"):
    """A small JSON Schema subset validator: type, const, enum, properties,
    additionalProperties, items, required."""
    out = []
    if "type" in node:
        kinds = node["type"] if isinstance(node["type"], list) else [node["type"]]
        ok = any(isinstance(value, TYPES[k]) and not (k == "integer" and isinstance(value, bool))
                 for k in kinds)
        if not ok:
            return ["%s: %r is not %s" % (where, value, "/".join(kinds))]
    if "const" in node and value != node["const"]:
        out.append("%s: %r is not %r" % (where, value, node["const"]))
    if "enum" in node and value not in node["enum"]:
        out.append("%s: %r is not one of %r" % (where, value, node["enum"]))
    if isinstance(value, dict):
        props = node.get("properties", {})
        out += ["%s: no %s" % (where, k) for k in node.get("required", []) if k not in value]
        for k, v in value.items():
            if k in props:
                out += problems(v, props[k], "%s.%s" % (where, k))
            elif isinstance(node.get("additionalProperties"), dict):
                out += problems(v, node["additionalProperties"], "%s.%s" % (where, k))
            elif node.get("additionalProperties") is False:
                out.append("%s: unknown field %s" % (where, k))
    if isinstance(value, list) and "items" in node:
        for i, v in enumerate(value):
            out += problems(v, node["items"], "%s[%d]" % (where, i))
    return out


class WorkflowSchema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(SCHEMA, encoding="utf-8") as f:
            cls.schema = json.load(f)

    def test_the_schema_is_2020_12(self):
        self.assertEqual(self.schema["$schema"],
                         "https://json-schema.org/draft/2020-12/schema")

    def test_known_fields_and_the_schema_agree(self):
        self.assertEqual(drift(W.KNOWN_WF_FIELDS, self.schema), [])

    def test_a_field_added_to_workflow_py_and_not_to_the_schema_fails(self):
        lines = drift(W.KNOWN_WF_FIELDS + ("observations.new_field",), self.schema)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("observations.new_field", lines[0])

    def test_save_refuses_a_field_known_fields_lacks(self):
        wf = {"version": 1, "slug": "x", "observations": {"new_field": 1}}
        with self.assertRaises(RuntimeError) as cm:
            W.save(tempfile.mkdtemp(), wf)
        self.assertIn("observations.new_field", str(cm.exception))

    def test_a_ready_repos_file_validates(self):
        import workflow_testkit as K
        r = K.ready_repo()
        with open(os.path.join(r["root"], ".skill-contract", "workflow", "x",
                               "workflow.json"), encoding="utf-8") as f:
            wf = json.load(f)
        self.assertEqual(problems(wf, self.schema), [])

    def test_the_validator_rejects_a_wrong_file(self):
        wf = {"version": 2, "slug": "x", "spec": 3, "mode": "attended", "extra": 1}
        out = problems(wf, self.schema)
        for want in ("$.version", "$.spec", "unknown field extra", "no steps"):
            self.assertTrue(any(want in line for line in out), (want, out))


@unittest.skipUnless(os.path.isfile(os.path.join(SKILLS, "spec-first-planning", "SKILL.md")),
                     "not installed side by side with the other skills")
class OnlyHere(unittest.TestCase):
    def test_no_other_skill_holds_a_workflow_py(self):
        found = []
        for name in sorted(os.listdir(SKILLS)):
            d = os.path.join(SKILLS, name)
            if name == "spec-first-planning" or not os.path.isfile(os.path.join(d, "SKILL.md")):
                continue
            for dirpath, dirnames, filenames in os.walk(d):
                dirnames[:] = [n for n in dirnames if n not in ("__pycache__", ".git")]
                if "workflow.py" in filenames:
                    found.append(os.path.relpath(os.path.join(dirpath, "workflow.py"), SKILLS))
        self.assertEqual(found, [], "workflow.py must live only in spec-first-planning (R14)")


if __name__ == "__main__":
    unittest.main()
