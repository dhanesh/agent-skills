#!/usr/bin/env python3
"""Doc tests for gate-plan --cmd (1.4.0, spec docs/factory/2026-12-03-feedback-fixes-spec.md,
R7): SKILL.md, README.md and references/gate-plan.md each describe `gate-plan --time
--cmd`, the `-` task column, that the exit code is printed but not judged, the C6 rule
(with `--cmd /bin/true` as the example that breaks it) and the exit-2 refusals; the
documented TIME line matches the format gate_plan.py prints; SKILL.md carries 1.4.0 and
README.md has a 1.4.0 entry; no forge doc test still pins 1.3.0; and the BCP 14 register
check passes for this skill when the repo's gate is present.
Stdlib-only, offline, deterministic: nothing here runs a timed command.

Run standalone:  python3 verification-skill-forge/assets/test_cmd_docs.py
"""

import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REPO = os.path.dirname(SKILL)
sys.path.insert(0, HERE)
import gate_plan  # noqa: E402

VERSION = "1.4.0"
OLD_VERSION = ".".join(("1", "3", "0"))  # built, so this file does not pin it
DOCS = (("SKILL.md",), ("README.md",), ("references", "gate-plan.md"))
TIME_LINE = "TIME: - <seconds>s <command> (exit <n>)"


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised, case-folded and with backticks removed, so a rewrapped or
    re-formatted line still matches."""
    return " ".join(text.replace("`", "").split()).lower()


class EachDocDescribesCmd(unittest.TestCase):
    def check(self, parts):
        name = "/".join(parts)
        text = flat(read(*parts))
        for phrase in ("gate-plan --time --cmd", "time: - <seconds>s <command> (exit <n>)",
                       "--cmd /bin/true", "c6"):
            self.assertIn(phrase, text, "%s does not name %r" % (name, phrase))
        self.assertRegex(text, r"exit 2", "%s does not name the exit-2 refusals" % name)
        self.assertRegex(text, r"--cmd (together )?with a plan argument",
                         "%s does not say --cmd with a plan argument is refused" % name)
        self.assertIn("--cmd without --time", text,
                      "%s does not say --cmd without --time is refused" % name)
        self.assertRegex(text, r"(not judged|does not make the run fail)",
                         "%s does not say the exit code is not judged" % name)

    def test_skill_md(self):
        self.check(("SKILL.md",))

    def test_readme(self):
        self.check(("README.md",))

    def test_reference(self):
        self.check(("references", "gate-plan.md"))


class SkillSection(unittest.TestCase):
    def test_cmd_is_in_the_gate_plan_section(self):
        text = read("SKILL.md")
        m = re.search(r"(?ms)^## Gate a plan before a run\n(.*?)(?=^## )", text)
        self.assertIsNotNone(m, "SKILL.md has no '## Gate a plan before a run'")
        body = flat(m.group(1))
        for phrase in ("--cmd", "[checked: ...]", "shlex", "{skill_dir}", "not timed"):
            self.assertIn(phrase, body, "the gate-plan section does not name %r" % phrase)

    def test_no_skill_relative_helper(self):
        self.assertNotRegex(read("SKILL.md"), r"(?m)^\s*python3? assets/")


class ReferenceDetail(unittest.TestCase):
    def setUp(self):
        self.text = read("references", "gate-plan.md")
        self.flat = flat(self.text)

    def test_usage_line(self):
        self.assertIn('forge.py" gate-plan --time --cmd <command>', self.text)

    def test_section_and_flag_row(self):
        self.assertIn("## Timing commands with `--cmd`", self.text)
        self.assertRegex(self.text, r"(?m)^\| `--cmd` \|")

    def test_cap_fail_line(self):
        self.assertIn("fail: - <command> did not finish inside <cap> s", self.flat)

    def test_unsplittable_and_empty(self):
        self.assertIn("empty", self.flat)
        self.assertIn("shlex cannot split", self.flat)


class DocsMatchCode(unittest.TestCase):
    def test_task_column(self):
        self.assertEqual(gate_plan.CMD_TASK, "-")

    def test_time_line_format(self):
        # gate_plan.py's docstring is the format it prints; the docs quote the same line.
        self.assertIn(TIME_LINE, gate_plan.__doc__)
        for parts in DOCS:
            self.assertIn(flat(TIME_LINE), flat(read(*parts)), "/".join(parts))

    def test_bin_true_breaks_c6(self):
        self.assertTrue(gate_plan.c6_problems(["/bin/true"]))
        self.assertEqual(gate_plan.c6_problems(["true"]), [])


class Version(unittest.TestCase):
    def test_skill_md(self):
        self.assertRegex(read("SKILL.md"), r'(?m)^  version: "%s"$' % re.escape(VERSION))

    def test_readme_history(self):
        self.assertRegex(read("README.md"), r"(?m)^- \*\*%s\.\*\*" % re.escape(VERSION))

    def test_no_doc_test_pins_the_old_version(self):
        pin = re.compile(r'VERSION = "%s"' % re.escape(OLD_VERSION))
        stale = [n for n in sorted(os.listdir(HERE))
                 if n.startswith("test_") and n.endswith("_docs.py")
                 and pin.search(open(os.path.join(HERE, n), encoding="utf-8").read())]
        self.assertEqual(stale, [], "these doc tests still pin %s" % OLD_VERSION)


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
