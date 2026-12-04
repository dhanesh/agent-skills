#!/usr/bin/env python3
"""test_brief_features_docs.py — the documentation of the derived features (bench R9).

SKILL.md (the verifier brief section) and README.md say that `conductor brief verifier`
lists the derived features: the declared ones in plan order, then every other feature
whose anchor the diff touches, sorted, with the evidence gate's rule. They say that it
exits 2 naming the ref when the head map or the diff cannot be read, and that the
conductor fills a verifier brief by hand only when it lists the same features as
`brief verifier` prints. SKILL.md's version is at or above 1.10.0, the conductor and the
ledger carry the same version, and README.md has a 1.10.0 entry.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402
import ledger as L  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
RELEASE = "1.10.0"  # the release that added the derived features; history, not a pin
LISTS = "`brief verifier` lists the derived features"
HAND_FILL = ("The conductor fills a verifier brief by hand only when that brief lists the "
             "same features as `brief verifier` prints")
ORDER = ("the task's declared features in plan order, then every other feature whose "
         "anchor the diff touches, sorted")
EXIT = "exits 2 naming the ref when git cannot read the feature map at the head or the diff"


def read(*parts):
    with open(os.path.join(SKILL_ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def flat(text):
    return " ".join(text.split())


def section(text, heading):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), text, re.S | re.M)
    if not m:
        raise AssertionError("no '## %s' section" % heading)
    return m.group(1)


class SkillMd(unittest.TestCase):
    def setUp(self):
        self.body = flat(section(read("SKILL.md"), "The verifier brief"))

    def test_brief_verifier_lists_the_derived_features(self):
        self.assertIn(LISTS, self.body)
        self.assertIn(ORDER, self.body)
        self.assertIn("the evidence gate's rule", self.body)
        self.assertIn("the feature map at the head and at that merge base", self.body)
        self.assertIn(EXIT, self.body)

    def test_the_hand_fill_rule(self):
        self.assertIn(HAND_FILL, self.body)

    def test_the_old_declared_only_text_is_gone(self):
        text = flat(read("SKILL.md"))
        self.assertNotIn("declared features only", text)
        self.assertNotIn("so add those yourself", text)
        self.assertNotIn("the brief does not use it", text)


class ReadmeMd(unittest.TestCase):
    def test_the_release_entry(self):
        m = re.search(r"(?m)^\*\*%s\.\*\* (.*)$" % re.escape(RELEASE), read("README.md"))
        self.assertIsNotNone(m, "no **%s.** entry in README.md" % RELEASE)
        entry = m.group(1)
        self.assertIn("`conductor brief verifier` lists the derived features", entry)
        self.assertIn(ORDER, entry)
        self.assertIn(EXIT, entry)
        self.assertIn(HAND_FILL, entry)

    def test_the_gate_bullet_points_at_brief_verifier(self):
        self.assertIn("`conductor brief verifier` lists these derived features",
                      flat(read("README.md")))


class Version(unittest.TestCase):
    def test_the_pins_agree_and_reach_the_release(self):
        m = re.search(r'(?m)^  version: "([0-9]+\.[0-9]+\.[0-9]+)"$', read("SKILL.md"))
        self.assertIsNotNone(m, "SKILL.md has no version line")
        v = m.group(1)
        self.assertEqual(C.CONDUCTOR_VERSION, v)
        self.assertEqual(L.LEDGER_VERSION, v)
        self.assertGreaterEqual(tuple(map(int, v.split("."))),
                                tuple(map(int, RELEASE.split("."))))


if __name__ == "__main__":
    unittest.main()
