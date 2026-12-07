#!/usr/bin/env python3
"""Doc tests for the ## Ontology step (2.9.0): spec-format.md, spec-template.md and SKILL.md
name the section, rules O1-O6, the [covers: ...] hint and the Constrain-step question, and
SKILL.md carries the current version (2.16.0). The template's section must also lint clean, and the
example in spec-format.md must pass rules O1-O5 (it has no USE import, so O6 does not apply). Stdlib-only, offline, deterministic.

Run standalone:  python3 spec-first-planning/assets/test_spec_ontology_docs.py
"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ontology_grammar  # noqa: E402
import spec_lint  # noqa: E402

QUESTION = ("does this change add or touch a concept with two or more kinds? (backends, "
            "adapters, proxies, principal kinds, tenants, providers, entry points, config "
            "surfaces)")


def read(*parts):
    with open(os.path.join(SKILL, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    """Whitespace-normalised and case-folded, so a rewrapped line still matches."""
    return " ".join(text.split()).lower()


def section(text, heading_re):
    """The body of the first heading matching heading_re, up to the next heading of the
    same or a higher level. A heading inside a ``` fence is example text, not a heading."""
    m = re.search(heading_re, text, re.MULTILINE)
    if not m:
        return None
    level = len(m.group(1))
    out, fenced = [], False
    for line in text[m.end():].split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,%d} " % level, line):
            break
        out.append(line)
    return "\n".join(out)


class SpecFormatDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("references", "spec-format.md")
        self.onto = section(self.text, r"^(##) Ontology section")

    def test_section_heading(self):
        self.assertIsNotNone(self.onto, "spec-format.md has no '## Ontology section' heading")
        self.assertIn("`## Ontology`", self.onto)

    def test_bullet_forms(self):
        for form in ("- none", "TERM <Name>:", "VARSET <Name>:", "NA <Name>.<variant> x <surface>",
                     "INV<n>:", "STD <Name>:"):
            self.assertIn(form, self.onto, "grammar does not name %r" % form)
        for kind in ontology_grammar.INV_KINDS:
            self.assertIn("`%s`" % kind, self.onto, "INV kind %r is not listed" % kind)

    def test_rules_table(self):
        for n in range(1, 7):
            self.assertRegex(self.onto, r"(?m)^\| O%d \|" % n, "no table row for O%d" % n)

    def test_covers_hint(self):
        self.assertIn("[covers: <Name>.<variant> x <surface>, ...]", self.onto)
        self.assertIn("Covers: <cell>", self.onto)
        self.assertIn("inline code span", self.onto)
        # The requirement-hint list and task derivation point at it too.
        before = self.text.split("## Ontology section", 1)[0]
        self.assertIn("[covers:", before)

    def test_warn_when_missing(self):
        sub = section(self.onto, r"^(###) When the section is missing")
        self.assertIsNotNone(sub)
        self.assertIn("WARN:", sub)
        self.assertIn("--unattended", sub)
        self.assertIn("reason", flat(sub))

    def test_example_passes_rules(self):
        m = re.search(r"```markdown\n(## Ontology\n.*?)```", self.onto, re.DOTALL)
        self.assertIsNotNone(m, "no ```markdown example in the Ontology section")
        example = m.group(1)
        onto_body = example.split("## Requirements", 1)[0]
        bullets = [ln[2:] for ln in onto_body.splitlines() if ln.startswith("- ")]
        parsed = ontology_grammar.parse_section(bullets)
        self.assertEqual(parsed["errors"], [])
        reqs = [(int(m.group(1)), m.group(2)) for m in
                re.finditer(r"(?m)^- R(\d+): (.*)$", example)]
        spec = {"ontology": parsed, "requirements": reqs}
        self.assertEqual(spec_lint.lint_ontology(spec), [])


class TemplateDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("references", "spec-template.md")

    def test_section_defaults_to_none(self):
        body = section(self.text, r"^(##) Ontology\s*$")
        self.assertIsNotNone(body, "spec-template.md has no '## Ontology' section")
        # The linter's own bullet pattern, so a commented example line that would be read
        # as a bullet fails here.
        bullets = [m.group(1) for m in
                   (spec_lint._BULLET_RE.match(ln) for ln in body.splitlines()) if m]
        self.assertEqual(bullets, ["none"], "the template's only Ontology bullet is '- none'")
        self.assertTrue(ontology_grammar.parse_section(bullets)["none"])

    def test_commented_example(self):
        body = section(self.text, r"^(##) Ontology\s*$")
        for kw in ("TERM ", "VARSET ", "NA ", "INV1:", "STD "):
            self.assertIn(kw, body, "commented example lacks %r" % kw)
        self.assertIn("[covers:", body)
        self.assertIn(QUESTION, flat(body))

    def test_template_has_no_ontology_warn(self):
        self.assertEqual(spec_lint.ontology_warnings(self.text), [])


class SkillDocs(unittest.TestCase):
    def setUp(self):
        self.text = read("SKILL.md")

    def test_version(self):
        front = self.text.split("\n---", 1)[0]
        self.assertRegex(front, r'(?m)^\s+version:\s*"2\.16\.0"\s*$')

    def test_constrain_question(self):
        loop = section(self.text, r"^(##) The planning loop")
        self.assertIsNotNone(loop)
        body = flat(loop)
        self.assertIn(QUESTION, body)
        self.assertIn("`- none`", loop)
        self.assertIn("[covers:", loop)
        self.assertIn("references/spec-format.md", loop)
        for n in (1, 6):
            self.assertIn("o%d" % n, body)
        self.assertIn("--ontology docs/ontology.md", loop)
        self.assertIn("- USE <Name>", loop)

    def test_contract_mentions_ontology(self):
        contract = section(self.text, r"^(##) The contract")
        self.assertIn("`## Ontology`", contract)
        self.assertIn("WARN", contract)


if __name__ == "__main__":
    unittest.main()
