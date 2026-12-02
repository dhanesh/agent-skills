#!/usr/bin/env python3
"""Guard the vendored ontology grammar — stdlib-only, offline, deterministic.

bug-autopsy/assets/ontology_grammar.py is a byte-for-byte copy of
spec-first-planning/assets/ontology_grammar.py (the source of truth). This
suite fails when the two differ, so the copies cannot drift. The identity
test skips only when bug-autopsy is installed alone (no spec-first-planning/
directory next to it). When that directory exists but the grammar file is
missing, the test fails: a moved or renamed source does not drop the guard.

Run standalone: python3 bug-autopsy/assets/test_ontology_grammar_vendored.py
"""

import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, os.pardir, os.pardir))
VENDORED = os.path.join(HERE, "ontology_grammar.py")
SOURCE_SKILL = "spec-first-planning"
SOURCE_REL = os.path.join(SOURCE_SKILL, "assets", "ontology_grammar.py")
SOURCE = os.path.join(REPO_ROOT, SOURCE_REL)
FIX = ("re-copy it byte for byte: "
       "cp spec-first-planning/assets/ontology_grammar.py "
       "bug-autopsy/assets/ontology_grammar.py (from the repository root)")


def source_problem(repo_root):
    """Decide whether the source of truth can be compared against.

    Returns (state, message). state is "present" (compare), "standalone"
    (bug-autopsy installed without spec-first-planning: skip), or "missing"
    (spec-first-planning exists but the grammar file does not: fail).
    """
    skill_dir = os.path.join(repo_root, SOURCE_SKILL)
    source = os.path.join(repo_root, SOURCE_REL)
    if os.path.isfile(source):
        return "present", None
    if not os.path.isdir(skill_dir):
        return "standalone", (
            "source %s not found and %s/ is absent: bug-autopsy is installed "
            "without spec-first-planning, so there is nothing to compare "
            "against" % (source, skill_dir))
    return "missing", (
        "source of truth %s is missing, but %s/ exists — the grammar was "
        "moved or renamed. Restore it at that path, or update SOURCE_REL in "
        "%s to its new location, then re-copy the vendored file"
        % (source, skill_dir, os.path.abspath(__file__)))


def vendored_difference(source, vendored):
    """Return None when the two files are byte-identical, else a message.

    The message names the file that differs, the first differing byte offset,
    and the command that fixes it.
    """
    with open(source, "rb") as fh:
        want = fh.read()
    with open(vendored, "rb") as fh:
        got = fh.read()
    if want == got:
        return None
    offset = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b),
                  min(len(want), len(got)))
    return ("vendored copy %s differs from source %s (first difference at "
            "byte %d; sizes %d vs %d bytes) — %s"
            % (vendored, source, offset, len(got), len(want), FIX))


class VendoredGrammarIdentity(unittest.TestCase):
    def test_vendored_copy_exists(self):
        self.assertTrue(os.path.isfile(VENDORED),
                        "missing %s — %s" % (VENDORED, FIX))

    def test_vendored_copy_is_byte_identical(self):
        state, message = source_problem(REPO_ROOT)
        if state == "standalone":
            self.skipTest(message)
        if state == "missing":
            self.fail(message)
        diff = vendored_difference(SOURCE, VENDORED)
        if diff is not None:
            self.fail(diff)


class SourceLocation(unittest.TestCase):
    """Skip only when installed alone; a moved source fails, not skips."""

    def _layout(self, tmp, skill_dir, grammar):
        if skill_dir:
            os.makedirs(os.path.join(tmp, SOURCE_SKILL, "assets"))
        if grammar:
            with open(os.path.join(tmp, SOURCE_REL), "wb") as fh:
                fh.write(b"x")

    def test_standalone_install_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._layout(tmp, skill_dir=False, grammar=False)
            state, message = source_problem(tmp)
            self.assertEqual(state, "standalone")
            self.assertIn("installed without spec-first-planning", message)

    def test_source_dir_present_but_file_missing_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._layout(tmp, skill_dir=True, grammar=False)
            state, message = source_problem(tmp)
            self.assertEqual(state, "missing")
            self.assertIn(os.path.join(tmp, SOURCE_REL), message)
            self.assertIn("moved or renamed", message)

    def test_source_present_is_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._layout(tmp, skill_dir=True, grammar=True)
            self.assertEqual(source_problem(tmp), ("present", None))


class ComparisonCanFail(unittest.TestCase):
    """Prove the check detects a change, so a pass above means something."""

    def _source_for_scratch(self):
        # Use the source of truth when present; else the vendored copy.
        return SOURCE if os.path.isfile(SOURCE) else VENDORED

    def test_identical_scratch_copy_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            scratch = os.path.join(tmp, "ontology_grammar.py")
            shutil.copyfile(self._source_for_scratch(), scratch)
            self.assertIsNone(
                vendored_difference(self._source_for_scratch(), scratch))

    def test_one_appended_byte_is_reported(self):
        src = self._source_for_scratch()
        with tempfile.TemporaryDirectory() as tmp:
            scratch = os.path.join(tmp, "ontology_grammar.py")
            shutil.copyfile(src, scratch)
            with open(scratch, "ab") as fh:
                fh.write(b"\n")
            diff = vendored_difference(src, scratch)
            self.assertIsNotNone(diff, "an appended byte was not detected")
            self.assertIn(scratch, diff)
            self.assertIn("re-copy", diff)
            self.assertIn("spec-first-planning/assets/ontology_grammar.py",
                          diff)

    def test_one_changed_byte_is_reported(self):
        src = self._source_for_scratch()
        with tempfile.TemporaryDirectory() as tmp:
            scratch = os.path.join(tmp, "ontology_grammar.py")
            with open(src, "rb") as fh:
                data = bytearray(fh.read())
            data[0] ^= 0x01
            with open(scratch, "wb") as fh:
                fh.write(bytes(data))
            diff = vendored_difference(src, scratch)
            self.assertIsNotNone(diff, "a changed byte was not detected")
            self.assertIn("byte 0", diff)


if __name__ == "__main__":
    unittest.main(verbosity=2)
