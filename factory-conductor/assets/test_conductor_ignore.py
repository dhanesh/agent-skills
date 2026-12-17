#!/usr/bin/env python3
"""A run keeps all of .skill-contract/ out of `git status`, with no write under .git/.

Bench run R16: an agent saw the plan and grant envelopes as untracked files and tried
to append `.skill-contract/` to .git/info/exclude. Claude Code refuses a shell redirect
into .git/ when nobody can approve it, so the session stalled. A `*` .gitignore inside
.skill-contract/ makes that step unneeded. stdlib only, offline."""
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from conductor_testkit import new_run, payload, read_text, repo  # noqa: E402

HAVE_GIT = __import__("shutil").which("git") is not None
PLAN = payload({"T1": ([], [{"text": "t", "command": ["true"]}])})


def status(root):
    return subprocess.run(["git", "-C", root, "status", "--porcelain", "-uall"],
                          capture_output=True, text=True, check=True).stdout


@unittest.skipUnless(HAVE_GIT, "git not installed")
class SkillContractIgnoresItself(unittest.TestCase):
    def setUp(self):
        self.root = repo()
        exclude = os.path.join(self.root, ".git", "info", "exclude")
        with open(exclude, "w") as f:   # no help from the fixture's exclude line
            f.write("")
        self.exclude = exclude

    def test_a_new_run_leaves_git_status_clean(self):
        new_run(self.root, PLAN)
        self.assertEqual(status(self.root), "")
        self.assertIn("*", read_text(os.path.join(self.root, ".skill-contract",
                                                  ".gitignore")).splitlines())
        self.assertEqual(read_text(self.exclude), "")

    def test_an_existing_gitignore_is_kept(self):
        os.makedirs(os.path.join(self.root, ".skill-contract"))
        mine = os.path.join(self.root, ".skill-contract", ".gitignore")
        with open(mine, "w") as f:
            f.write("envelopes/\nruns/\n")
        new_run(self.root, PLAN)
        self.assertEqual(read_text(mine), "envelopes/\nruns/\n")


if __name__ == "__main__":
    unittest.main()
