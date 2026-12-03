#!/usr/bin/env python3
"""test_fields_docs.py — the documentation of unknown plan fields (replay-and-pins R9).

SKILL.md (Preconditions), README.md and references/run-protocol.md (### init) describe
the `init` field check: the `WARN: plan field ...` line for an unknown field (the run
starts), the `FAIL: plan field ...` refusal of an unknown field that the plan's
`critical` list names (exit 2, no run directory, no branch) and the field registry
link. The documented line formats are the lines a real `init` prints, with `<path>` and
`<version>` filled in, so a paraphrase fails. The version is read from SKILL.md; the
only literal here is FIELDS_RELEASE, the release that added the check (history, not a
pin), and SKILL.md's version is at or above it.
"""
import contextlib
import io
import os
import re
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402
from conductor_testkit import payload, repo, write_grant, write_plan_envelope  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
FIELDS_RELEASE = "1.9.0"  # the README entry that added the field check; history, not a pin
WARN = "WARN: plan field <path> is unknown to factory-conductor <version>; " + C.PLAN_FIELDS_HINT
FAIL = ("FAIL: plan field <path> is critical and unknown to factory-conductor <version>; "
        + C.PLAN_FIELDS_HINT)
SUMMARY = ("invalid plan: a field the plan marks critical is unknown to this conductor, or "
           "`critical` is not a list of strings; see the lines above")
GATE_FIELDS = ("`verification`", "`tasks[].cells`", "`tasks[].min_tier`", "`tasks[].clauses`")


def read(*parts):
    with open(os.path.join(SKILL_ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def skill_version():
    m = re.search(r'(?m)^  version: "([0-9]+\.[0-9]+\.[0-9]+)"$', read("SKILL.md"))
    if not m:
        raise AssertionError('SKILL.md has no \'  version: "x.y.z"\' line')
    return m.group(1)


def section(text, heading, level="##"):
    stop = "|".join("^%s " % ("#" * n) for n in range(1, len(level) + 1))
    m = re.search(r"^%s %s\n(.*?)(?=%s|\Z)" % (level, re.escape(heading), stop),
                  text, re.S | re.M)
    if not m:
        raise AssertionError("no '%s %s' section" % (level, heading))
    return m.group(1)


def flat(text):
    return " ".join(text.split())


def fill(template, path):
    return template.replace("<path>", path).replace("<version>", C.CONDUCTOR_VERSION)


class Version(unittest.TestCase):
    def test_the_version_is_the_conductors_and_at_least_the_fields_release(self):
        v = skill_version()
        self.assertEqual(v, C.CONDUCTOR_VERSION)
        self.assertGreaterEqual(tuple(map(int, v.split("."))),
                                tuple(map(int, FIELDS_RELEASE.split("."))))

    def test_the_readme_entry_names_the_warn_the_refusal_and_the_registry(self):
        m = re.search(r"(?m)^\*\*%s\.\*\* (.*)$" % re.escape(FIELDS_RELEASE),
                      read("README.md"))
        self.assertIsNotNone(m, "no **%s.** entry in README.md" % FIELDS_RELEASE)
        entry = m.group(1)
        self.assertIn("`WARN: plan field <path> is unknown to factory-conductor <version>;",
                      entry)
        self.assertIn("`FAIL: plan field <path> is critical and unknown to "
                      "factory-conductor <version>;", entry)
        self.assertIn("`critical`", entry)
        self.assertIn("exit 2", entry)
        link = re.search(r"\]\(([^)]*task-plan-fields\.md)\)", entry)
        self.assertIsNotNone(link, "the entry has no link to the field registry")
        self.assertTrue(os.path.isfile(os.path.normpath(os.path.join(SKILL_ROOT,
                                                                     link.group(1)))),
                        link.group(1))


class Docs(unittest.TestCase):
    def check(self, body):
        self.assertIn("`%s`" % WARN, body)
        self.assertIn("`%s`" % FAIL, body)
        self.assertIn(C.PLAN_FIELDS_URL, body)
        self.assertIn("`critical`", body)
        self.assertIn("no run directory and no branch", body)
        for field in GATE_FIELDS:
            self.assertIn(field, body)
        self.assertIn("`[]` is accepted", body)
        self.assertIn("run `init` again", body)

    def test_skill_md_preconditions(self):
        body = flat(section(read("SKILL.md"), "Preconditions"))
        self.check(body)
        self.assertIn("the run starts", body)
        self.assertIn("exit 2", body)

    def test_run_protocol_init(self):
        body = flat(section(read("references", "run-protocol.md"), "init", "###"))
        self.check(body)
        self.assertIn("``%s``" % SUMMARY, body)
        self.assertIn("the plan's field names", body)
        self.assertIn("`docs/skill-contract/task-plan-fields.md`", body)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class RealInit(unittest.TestCase):
    """A real `init` prints the documented lines."""

    def run_init(self, plan):
        root = repo()
        env = write_plan_envelope(root, plan=plan)
        write_grant(root, env)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = C.main(["init", "--plan", env, "--root", root])
        return rc, err.getvalue().splitlines()

    def plan(self, **top):
        p = payload({"T1": ([], [{"text": "ok", "command": ["true"]}]),
                     "T2": ([], [{"text": "ok", "command": ["true"]}])})
        for t in p["tasks"]:
            t["future_hint"] = 1
        p.update(top)
        return p

    def test_an_unknown_field_warns_with_the_documented_line_and_starts(self):
        rc, err = self.run_init(self.plan())
        self.assertEqual(rc, 0, err)
        self.assertEqual([ln for ln in err if ln.startswith("WARN: plan field")],
                         [fill(WARN, "tasks[].future_hint")])

    def test_an_unknown_critical_field_fails_with_the_documented_lines(self):
        rc, err = self.run_init(self.plan(critical=["tasks[].future_gate"]))
        self.assertEqual(rc, 2, err)
        self.assertIn(fill(FAIL, "tasks[].future_gate"), err)
        self.assertIn(fill(WARN, "tasks[].future_hint"), err)
        self.assertEqual(err[-1], SUMMARY)


if __name__ == "__main__":
    unittest.main()
