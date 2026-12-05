#!/usr/bin/env python3
"""The repo guide's benchmark paragraph (R9 of docs/factory/2026-12-05-bench-launcher-spec.md).

Reads CLAUDE.md, takes the section "## The benchmark harness: `scripts/bench/`" up to the
next "## " heading, and checks that it states four facts:

- run:     `bench.py run` starts one session with an isolated home and a budget of at most $10;
- fake:    every test that starts a session uses the fake claude;
- collect: `collect` reports every void run (and exits 3 when there is one);
- spike:   the first real run is the owner's spike.

The checks normalise whitespace and backticks, so a rewrapped paragraph still passes. A
negative test removes each fact from a copy of the section and expects that fact's
predicate to fail while the other three still pass. It also checks that the old claim
("the session launcher ... wait for the owner's spike") is gone. stdlib only, offline.
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GUIDE = os.path.join(REPO, "CLAUDE.md")
HEADING = "## The benchmark harness: `scripts/bench/`"


def section(text):
    """Return the section under HEADING, up to the next '## ' heading."""
    lines = text.splitlines()
    try:
        start = lines.index(HEADING)
    except ValueError:
        return None
    body = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body)


def norm(text):
    """Join wrapped lines, drop backticks, and lower-case the text."""
    return re.sub(r"\s+", " ", text.replace("`", "")).strip().lower()


def norm_keep_case(text):
    return re.sub(r"\s+", " ", text.replace("`", "")).strip()


def has_run(text):
    # "bench.py run" must be stated, with an isolated home and the $10 cap close by.
    t = norm(text)
    i = t.find("bench.py run")
    if i < 0:
        return False
    window = t[i:i + 300]
    return ("one session" in window and "isolated home" in window
            and "at most $10" in window)


def has_fake(text):
    t = norm(text)
    return ("every test that starts a session uses the fake claude" in t
            and "no test runs the real claude" in t)


def has_collect(text):
    t = norm(text)
    i = t.find("bench.py collect")
    if i < 0:
        return False
    window = t[i:i + 300]
    return "reports every void run" in window and "exits 3" in window


def has_spike(text):
    t = norm(text)
    return ("first real run" in t and "owner's spike" in t
            and "spike checks" in t)


FACTS = {
    "run": (has_run, ["one session", "isolated home", "at most $10"]),
    "fake": (has_fake, ["the fake claude", "no test runs the real"]),
    "collect": (has_collect, ["reports every void run"]),
    "spike": (has_spike, ["owner's spike"]),
}


def remove(text, phrase):
    """Remove a phrase from the normalised text (so wrapping cannot hide it)."""
    t = norm_keep_case(text)
    out = re.sub(re.escape(phrase), "", t, flags=re.IGNORECASE)
    assert out != t, f"phrase not in section: {phrase}"
    return out


class BenchGuide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(GUIDE, encoding="utf-8") as f:
            cls.sec = section(f.read())

    def test_section_found(self):
        self.assertIsNotNone(self.sec, f"no '{HEADING}' heading in CLAUDE.md")
        self.assertTrue(self.sec.strip())

    def test_each_fact(self):
        for name, (pred, _) in FACTS.items():
            with self.subTest(fact=name):
                self.assertTrue(pred(self.sec), f"CLAUDE.md bench section lacks fact: {name}")

    def test_points_to_readme(self):
        self.assertIn("scripts/bench/readme.md", norm(self.sec))

    def test_old_claim_gone(self):
        t = norm(self.sec)
        self.assertNotIn("model-free part", t)
        self.assertNotIn("the session launcher, cost parsing and the pilot) wait", t)

    def test_rewrap_tolerant(self):
        rewrapped = re.sub(r"\s+", "\n", self.sec)
        for name, (pred, _) in FACTS.items():
            with self.subTest(fact=name):
                self.assertTrue(pred(rewrapped))

    def test_removing_a_fact_fails(self):
        # Negative fixtures: a copy with one fact removed fails that fact's predicate,
        # and only that one, so each predicate is specific to its fact.
        for name, (pred, phrases) in FACTS.items():
            for phrase in phrases:
                with self.subTest(fact=name, removed=phrase):
                    broken = remove(self.sec, phrase)
                    self.assertFalse(pred(broken), f"{name} still passes without '{phrase}'")
                    for other, (opred, _) in FACTS.items():
                        if other != name:
                            self.assertTrue(opred(broken), f"{other} fails when '{phrase}' is removed")

    def test_missing_heading(self):
        self.assertIsNone(section("# Guide\n\n## Other\ntext\n"))


if __name__ == "__main__":
    unittest.main()
