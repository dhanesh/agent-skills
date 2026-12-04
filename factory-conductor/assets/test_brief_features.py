#!/usr/bin/env python3
"""test_brief_features.py — the features slot of `conductor brief verifier` (R8).

`brief verifier <task> --plan <plan> --base <ref> --head <ref>` fills the features slot
with the task's declared features, in the plan's order, then every feature whose anchor
the diff from the merge base of the base and the head to the head touches, sorted. The
anchors come from the feature map at that merge base and at the head, with the evidence
gate's rule, so the set equals the set the gate checks. A map that cannot be read at the
merge base counts as empty. A map that git cannot read at the head, or a diff it cannot
read, exits 2 with a message that names the ref.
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
from conductor_testkit import repo, write_plan_envelope  # noqa: E402
from test_conductor_evidence import (SKILL, Gate, add_verify_skill, git, payload,  # noqa: E402
                                     task)

SLOT = re.compile(r"^For each feature in (.*?): follow", re.M)


def slot(text):
    """The feature ids the brief's features slot lists, in order."""
    m = SLOT.search(text)
    assert m, "the brief has no features slot:\n" + text
    return [f.strip().strip("`") for f in m.group(1).split(",")]


def brief(root, plan, base, head, tid="T1"):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = C.main(["brief", "verifier", tid, "--plan", plan, "--base", base,
                     "--head", head, "--root", root])
    return rc, out.getvalue(), err.getvalue()


def commit(root, files, message="work", remove=()):
    for name in files:
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as f:
            f.write("changed\n")
    for name in remove:
        path = os.path.join(root, name)
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD")


# ── the proof: the brief and the gate name the same features ────────────────
class SameSetAsTheGate(Gate):
    FEATURES = {"a": "a.py", "b": "b.py"}

    def test_brief_lists_a_then_b_and_the_gate_checks_the_same_two(self):
        self.init([task("T1", ["a"])])
        _, sha = self.build(files=("a.py", "b.py"))
        run_branch = self.state().run_branch
        rc, out, err = brief(self.root, self.plan, run_branch, sha)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["a", "b"])
        self.record("a", sha)
        self.record("b", sha)
        rc, out, err = self.evidence()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.state().tasks["T1"]["evidence"]["features"], ["a", "b"])

    def test_the_shared_rule_gives_the_gate_and_the_brief_one_set(self):
        self.init([task("T1", ["b"])])
        _, sha = self.build(files=("a.py", "b.py", "other.txt"))
        st = self.state()
        gate, unmapped, err = C.touched_features(st, st.tasks["T1"], sha)
        self.assertIsNone(err)
        self.assertEqual(unmapped, [])
        feats, err = C.brief_features(self.root, SKILL, st.run_branch, sha, ["b"])
        self.assertIsNone(err)
        self.assertEqual(feats, ["b", "a"])
        self.assertEqual(set(feats), set(gate))


# ── order, the base map and the failure exits ───────────────────────────────
class BriefFeatures(unittest.TestCase):
    FEATURES = {"a": "a.py", "b": "b.py", "c": "src/c", "d": "d.py"}

    def setUp(self):
        self.root = repo()
        add_verify_skill(self.root, self.FEATURES)
        self.base = git(self.root, "rev-parse", "HEAD")

    def plan(self, declared):
        return write_plan_envelope(self.root, plan=payload([task("T1", declared)]))

    def test_declared_first_in_plan_order_then_derived_sorted(self):
        plan = self.plan(["d", "b"])
        head = commit(self.root, ("src/c/x.py", "a.py", "b.py"))
        rc, out, err = brief(self.root, plan, self.base, head)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["d", "b", "a", "c"])

    def test_a_repeated_declared_feature_is_listed_once(self):
        plan = self.plan(["b", "b"])
        head = commit(self.root, ("b.py",))
        rc, out, err = brief(self.root, plan, self.base, head)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["b"])

    def test_the_diff_starts_at_the_merge_base_not_at_the_base(self):
        plan = self.plan(["a"])
        git(self.root, "branch", "side")
        head = commit(self.root, ("b.py",))
        git(self.root, "checkout", "-q", "side")
        side = commit(self.root, ("d.py",))  # only on the base side: not the task's diff
        git(self.root, "checkout", "-q", "factory/p")
        rc, out, err = brief(self.root, plan, side, head)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["a", "b"])

    def test_an_untouched_diff_lists_only_the_declared_features(self):
        plan = self.plan(["a"])
        head = commit(self.root, ("other.txt",))
        rc, out, err = brief(self.root, plan, self.base, head)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["a"])

    def test_a_feature_the_head_reanchors_still_counts_from_the_base_map(self):
        plan = self.plan([])
        path = os.path.join(self.root, *SKILL.split("/"), "features", "b.md")
        with open(path) as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(text.replace("- anchors: b.py", "- anchors: elsewhere.py"))
        head = commit(self.root, ("b.py",))
        rc, out, err = brief(self.root, plan, self.base, head)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["b"])

    def test_a_map_unreadable_at_the_merge_base_counts_as_empty(self):
        root = repo()
        base = git(root, "rev-parse", "HEAD")  # no verify skill at the merge base
        add_verify_skill(root, {"a": "a.py", "b": "b.py"})
        head = commit(root, ("a.py",))
        plan = write_plan_envelope(root, plan=payload([task("T1", [])]))
        rc, out, err = brief(root, plan, base, head)
        self.assertEqual(rc, 0, err)
        self.assertEqual(slot(out), ["a"])

    def test_a_map_unreadable_at_the_head_exits_2_naming_the_ref(self):
        plan = self.plan(["a"])
        commit(self.root, (), remove=(SKILL,))
        git(self.root, "branch", "no-map")
        rc, out, err = brief(self.root, plan, self.base, "no-map")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("--head 'no-map'", err)
        self.assertIn("cannot read %s/features" % SKILL, err)

    def test_a_diff_with_no_merge_base_exits_2_naming_the_refs(self):
        plan = self.plan(["a"])
        git(self.root, "checkout", "-q", "--orphan", "lonely")
        git(self.root, "rm", "-rq", "--cached", ".")
        with open(os.path.join(self.root, "lonely.txt"), "w") as f:
            f.write("x\n")
        git(self.root, "add", "lonely.txt")
        git(self.root, "commit", "-q", "-m", "orphan")
        git(self.root, "checkout", "-q", "-f", "factory/p")
        rc, out, err = brief(self.root, plan, "lonely", "factory/p")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("--base 'lonely'", err)
        self.assertIn("--head 'factory/p'", err)
        self.assertIn("no merge base", err)


if __name__ == "__main__":
    unittest.main()
