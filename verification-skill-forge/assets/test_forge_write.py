#!/usr/bin/env python3
"""forge.py write and replace: an agent changes a verify skill without the Edit tool.

Claude Code asks before its Edit and Write tools change a file under any .claude/ folder,
so an unattended run (R16 of the bench) had every hand edit of a feature map refused.
These commands are the script path: they write only inside the verify skill, keep the
vendored recorder untouched, and print the lint findings of a feature file they wrote.
stdlib only, offline."""
import contextlib
import io
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forge as F  # noqa: E402
from test_forge import Base, run  # noqa: E402

FORGE = os.path.join(HERE, "forge.py")


def run_stdin(argv, text):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO(text)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = F.main(argv)
    finally:
        sys.stdin = old
    return rc, out.getvalue(), err.getvalue()


class Write(Base):
    def feature(self, fid="notes-create"):
        return os.path.join(self.vd, "features", fid + ".md")

    def test_write_replaces_a_feature_file_and_lints_it(self):
        text = F.read(self.feature())
        new = text.replace("## Gotchas", "## Gotchas\n\nA second note keeps the first.\n", 1)
        rc, out, _ = run_stdin(["write", self.vd, "features/notes-create.md"], new)
        self.assertEqual(rc, 0, out)
        self.assertIn("WRITTEN: %s" % os.path.realpath(self.feature()), out)
        self.assertIn("FEATURE_LINT: PASS", out)
        self.assertEqual(F.read(self.feature()), new)
        self.assertIn("LINT_RESULT: PASS", self.lint()[1])

    def test_write_reports_the_lint_findings_of_that_feature_only(self):
        text = F.read(self.feature()).replace("- id: notes-create", "- id: wrong-id", 1)
        rc, out, _ = run_stdin(["write", self.vd, "features/notes-create.md"], text)
        self.assertEqual(rc, 0, out)
        self.assertIn("FEATURE_LINT: FAIL (1)", out)
        self.assertIn("features/notes-create.md: '- id:'", out)
        self.assertNotIn("notes-list", out)

    def test_a_new_feature_file_says_the_index_does_not_list_it(self):
        text = F.read(self.feature()).replace("- id: notes-create", "- id: notes-edit", 1)
        rc, out, _ = run_stdin(["write", self.vd, "features/notes-edit.md"], text)
        self.assertEqual(rc, 0, out)
        self.assertIn("features/notes-edit.md is not listed in features/README.md", out)

    def test_write_takes_the_content_from_a_file(self):
        src = os.path.join(self.tmp, "draft.md")
        with open(src, "w", encoding="utf-8") as f:
            f.write(F.read(self.feature()))
        rc, out = run(F.main, ["write", self.vd, "features/notes-create.md", "--from", src])
        self.assertEqual(rc, 0, out)
        self.assertIn("FEATURE_LINT: PASS", out)

    def test_write_keeps_an_executable_bit(self):
        path = os.path.join(self.vd, "scripts", "notes_harness.py")
        os.chmod(path, 0o755)
        rc, out, _ = run_stdin(["write", self.vd, "scripts/notes_harness.py"],
                               F.read(path) + "\n# changed\n")
        self.assertEqual(rc, 0, out)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o755)
        self.assertNotIn("FEATURE_LINT", out)

    def test_write_refuses_empty_content(self):
        before = F.read(self.feature())
        rc, _, err = run_stdin(["write", self.vd, "features/notes-create.md"], "  \n")
        self.assertEqual(rc, 2)
        self.assertIn("empty", err)
        self.assertEqual(F.read(self.feature()), before)

    def test_refuses_paths_outside_the_verify_skill(self):
        for rel in ("../../../README.md", "/etc/passwd", "features/../../x.md", "", "features/"):
            rc, _, err = run_stdin(["write", self.vd, rel], "x\n")
            self.assertEqual(rc, 2, rel)
            self.assertTrue(err.strip(), rel)
        self.assertFalse(os.path.exists(os.path.join(self.root, "x.md")))

    def test_refuses_a_symlink_that_leaves_the_skill(self):
        outside = os.path.join(self.tmp, "outside.md")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("keep\n")
        os.symlink(outside, os.path.join(self.vd, "features", "link.md"))
        rc, _, err = run_stdin(["write", self.vd, "features/link.md"], "x\n")
        self.assertEqual(rc, 2)
        self.assertIn("outside", err)
        self.assertEqual(F.read(outside), "keep\n")

    def test_refuses_the_vendored_recorder(self):
        for rel in ("scripts/verify_evidence.py", "./scripts/verify_evidence.py"):
            rc, _, err = run_stdin(["write", self.vd, rel], "x\n")
            self.assertEqual(rc, 2, rel)
            self.assertIn("forge.py vendor", err)

    def test_refuses_a_directory_that_is_not_a_verify_skill(self):
        rc, _, err = run_stdin(["write", self.root, "README.md"], "x\n")
        self.assertEqual(rc, 2)
        self.assertIn("not a verify skill", err)


class Replace(Base):
    def test_replace_changes_one_occurrence(self):
        path = os.path.join(self.vd, "features", "notes-create.md")
        text = F.read(path)
        rc, out = run(F.main, ["replace", self.vd, "features/notes-create.md",
                               "--old", "## Gotchas", "--new", "## Gotchas\n\nOne more.\n"])
        self.assertEqual(rc, 0, out)
        self.assertIn("FEATURE_LINT: PASS", out)
        self.assertEqual(F.read(path), text.replace("## Gotchas", "## Gotchas\n\nOne more.\n"))

    def test_replace_refuses_a_missing_or_repeated_old_text(self):
        path = os.path.join(self.vd, "features", "notes-create.md")
        before = F.read(path)
        for old in ("not in the file at all", "##", ""):
            rc, _ = run(F.main, ["replace", self.vd, "features/notes-create.md",
                                 "--old", old, "--new", "x"])
            self.assertEqual(rc, 2, old)
        self.assertEqual(F.read(path), before)

    def test_replace_refuses_a_file_that_does_not_exist(self):
        rc, _ = run(F.main, ["replace", self.vd, "features/nope.md", "--old", "a",
                             "--new", "b"])
        self.assertEqual(rc, 2)


class CommandLine(Base):
    def test_heredoc_from_a_shell_in_a_worktree(self):
        """The R16 shape: a task worktree's copy of the verify skill, changed from Bash."""
        wt = os.path.join(self.tmp, "wt")
        subprocess.run(["git", "-C", self.root, "worktree", "add", "-q", wt, "-b", "t1"],
                       check=True, capture_output=True)
        vd = os.path.join(wt, ".claude", "skills", "verify-notes")
        text = F.read(os.path.join(vd, "features", "notes-create.md"))
        r = subprocess.run([sys.executable, FORGE, "write", vd, "features/notes-create.md"],
                           input=text + "\n", capture_output=True, text=True, cwd=wt)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FEATURE_LINT: PASS", r.stdout)
        self.assertEqual(F.read(os.path.join(vd, "features", "notes-create.md")), text + "\n")
        self.assertNotEqual(F.read(os.path.join(self.vd, "features", "notes-create.md")),
                            text + "\n")


if __name__ == "__main__":
    unittest.main()
