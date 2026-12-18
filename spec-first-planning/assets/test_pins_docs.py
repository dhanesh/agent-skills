#!/usr/bin/env python3
"""Doc tests for the pin scope, recipe notes and survey fixes (pins-and-monitor R8):
SKILL.md, README.md and references/spec-format.md each describe the bumping-requirement
pin rule, the prose recipe note (a sentence-end full stop still counts), the own-folder
recipe note and the single STALE survey line in both forms (`STALE:` and the
--unattended `FAIL: STALE:`); SKILL.md scopes the checked-command sentence to
--unattended; README.md has an entry for the current version; and the behaviour the docs
describe matches the code. The version is read from SKILL.md: this file pins none.
Stdlib-only, offline, deterministic: nothing here reads installed skills, and nothing
runs the CLI.

Run standalone:  python3 spec-first-planning/assets/test_pins_docs.py
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import spec_lint  # noqa: E402
import spec_to_tasks  # noqa: E402

DOCS = (("SKILL.md",), ("README.md",), ("references", "spec-format.md"))


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised and case-folded, so a rewrapped line still matches."""
    return " ".join(text.split()).lower()


def skill_version():
    front = read("SKILL.md").split("\n---", 1)[0]
    m = re.search(r'(?m)^\s+version:\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$', front)
    if not m:
        raise AssertionError("SKILL.md frontmatter has no metadata.version")
    return m.group(1)


class EachDocNamesEachItem(unittest.TestCase):
    """The 3 x 4 matrix: every doc names every new item."""

    def check(self, parts):
        name = "/".join(parts)
        t = flat(read(*parts))
        # The bumping-requirement pin rule, with the FAIL text that did not change.
        self.assertIn("bumping requirement's own", t,
                      "%s does not say only the bumping requirement's own where list counts"
                      % name)
        self.assertIn("another requirement's where list", t,
                      "%s does not say another requirement's where list does not count" % name)
        self.assertIn("are in no requirement's [where: ...] list", t,
                      "%s does not quote the unchanged FAIL text" % name)
        # The prose recipe note, with the sentence-end full stop.
        self.assertIn("in prose", t, "%s does not name the prose recipe pin" % name)
        self.assertIn("no digit or dot before it and no digit, or dot and digit, after it", t,
                      "%s does not define a prose version as built" % name)
        self.assertIn('"carries version 1.8.1."', t,
                      "%s does not show that a sentence-end full stop still counts" % name)
        self.assertIn('"1.8.1.1"', t, "%s does not show a four-part version is no pin" % name)
        self.assertNotIn("no digit or dot on either side", t,
                         "%s still gives the spec's old prose wording" % name)
        # The own-folder recipe note.
        self.assertIn(".claude/skills/<skill>/features/", t,
                      "%s does not name the own-folder recipe" % name)
        # The single STALE survey line, in both forms.
        self.assertIn("`stale:`", t, "%s does not name the plain STALE: line" % name)
        self.assertIn("`fail: stale:`", t, "%s does not name the FAIL: STALE: line" % name)
        self.assertIn("under the first spec that printed it", t,
                      "%s does not say the stale line prints once, under the first spec" % name)
        self.assertIn("with findings", t, "%s does not say how the stale line counts" % name)

    def test_skill_md(self):
        self.check(DOCS[0])

    def test_readme(self):
        self.check(DOCS[1])

    def test_spec_format(self):
        self.check(DOCS[2])


class CheckedSentenceScope(unittest.TestCase):
    def test_skill_md_scopes_the_must_to_unattended(self):
        t = flat(read("SKILL.md"))
        self.assertIn("the lint sees only backticked names, so under `--unattended` you must "
                      "give every decision that claims something about existing code a "
                      "`[checked: <argv>]` command, with or without backticks, because", t)

    def test_readme_and_spec_format_scope_it_too(self):
        for parts in DOCS[1:]:
            t = flat(read(*parts))
            self.assertRegex(t, r"`--unattended`[^.]*`\[checked: <argv>\]` command, with or "
                                r"without backticks", "/".join(parts))


class VersionPins(unittest.TestCase):
    def test_skill_version_constant(self):
        self.assertEqual(spec_to_tasks.SKILL_VERSION, skill_version())

    def test_readme_has_an_entry(self):
        self.assertIn("**%s.**" % skill_version(), read("README.md"))


class DocsMatchCode(unittest.TestCase):
    """What the docs say is what the code does."""

    def test_prose_form(self):
        prose = spec_lint.prose_regex("1.8.1")
        for text in ("carries version 1.8.1.", "carries version 1.8.1", "(1.8.1)"):
            self.assertTrue(prose.search(text), text)
        for text in ("11.8.1", "1.8.1.1", "v.1.8.1", "1.8.10"):
            self.assertFalse(prose.search(text), text)


if __name__ == "__main__":
    unittest.main()
