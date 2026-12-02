#!/usr/bin/env python3
"""Parity test: gate_plan.py must use exactly factory-conductor's anchor rule (spec
docs/factory/2026-12-03-forge-gate-plan-spec.md, R2). stdlib only, offline.

gate-plan predicts the features a task will have to prove; factory-conductor's evidence
gate decides it. Both read the same feature map, so both must parse anchors and match
paths the same way. Each test builds one scratch git repo with a fixture map and runs
gate_plan's `feature_map_at` + `derived_features` and conductor's `feature_map_at` +
`touched_features` on the same commit and the same paths, then compares.

The fixtures cover a `path:symbol` anchor, a backticked anchor, a trailing slash, a
directory anchor, a verify skill nested under an app directory, a skill at the repo root,
a feature id that differs from its file name, README.md, and a header line after `## `.
A negative control loads scratch copies of gate_plan.py with one anchor rule changed and
shows that the comparison then fails.

conductor.py lives in another skill of this repository. When it is absent (a skill
installed on its own), every test skips with a reason that names the path.
GATE_PLAN_PARITY_CONDUCTOR overrides that path; the skip test uses it."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
CONDUCTOR = os.environ.get("GATE_PLAN_PARITY_CONDUCTOR") or os.path.join(
    REPO, "factory-conductor", "assets", "conductor.py")
GATE_PLAN = os.path.join(HERE, "gate_plan.py")

GENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

NESTED = "apps/web/.claude/skills/verify-web"   # app dir: apps/web
ROOTED = ".claude/skills/verify-app"            # app dir: the repo root

FEATURES = {
    # path:symbol, backticked, and a directory with a trailing slash
    "notes-api.md": "- id: notes-api\n- anchors: `src/api.py:handler`, src/routes/\n\n"
                    "## What it is\n\n- anchors: src/ignored.py\n",
    # backticked directory with a trailing slash
    "assets.md": "- id: assets\n- anchors: `static/`\n",
    # bare directory, no slash; a plain file
    "search.md": "- id: search\n- anchors: lib, src/search.py\n",
    # id differs from the file name: not a map entry
    "renamed.md": "- id: something-else\n- anchors: src/renamed.py\n",
    # the index, never a feature
    "README.md": "- id: README\n- anchors: src/\n",
}

# (case name, paths relative to the app dir)
CASES = [
    ("path:symbol anchor", ["src/api.py"]),
    ("directory anchor with trailing slash", ["src/routes/list.py"]),
    ("sibling of a directory anchor", ["src/routes_old.py"]),
    ("backticked directory anchor", ["static/css/app.css"]),
    ("bare directory anchor", ["lib/util.py"]),
    ("prefix of a file anchor", ["src/search.pyc"]),
    ("feature id differs from its file name", ["src/renamed.py"]),
    ("anchor only after the ## line", ["src/ignored.py"]),
    ("README.md anchors", ["src/other.py"]),
    ("several features at once", ["src/api.py", "static/x.svg", "src/search.py"]),
]


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True,
                          env=GENV, check=True)


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mutant(tmp, name, old, new):
    """A scratch copy of gate_plan.py with one anchor rule changed, loaded as a module."""
    with open(GATE_PLAN, encoding="utf-8") as f:
        src = f.read()
    if src.count(old) != 1:
        raise AssertionError("mutation %s: %r occurs %d times in gate_plan.py"
                             % (name, old, src.count(old)))
    path = os.path.join(tmp, "%s.py" % name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src.replace(old, new))
    return load(name, path)


# Each changes one anchor rule; parity must catch every one.
MUTATIONS = {
    "keeps_trailing_slash": ('.split(":")[0].strip().rstrip("/")', '.split(":")[0].strip()'),
    "keeps_symbol": ('a.strip().strip("`").split(":")[0]', 'a.strip().strip("`")'),
    "keeps_backticks": ('a.strip().strip("`").split(":")[0]', 'a.strip().split(":")[0]'),
    "prefix_match": ('changed.startswith(anchor + "/")', "changed.startswith(anchor)"),
    "ignores_app_dir": ('return os.path.dirname(os.path.dirname(os.path.dirname(skill)))',
                        'return ""'),
    "trusts_any_id": ("if fid == name[:-3]:", "if fid:"),
}


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.C = None
        if os.path.isfile(CONDUCTOR):
            cls.C = load("conductor_under_parity", CONDUCTOR)
        cls.G = load("gate_plan_under_parity", GATE_PLAN)

    def setUp(self):
        if self.C is None:
            self.skipTest("%s is not in this repository; gate-plan parity with "
                          "factory-conductor cannot be checked" % CONDUCTOR)
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(self.root)
        git(self.root, "init", "-q", "-b", "main")
        for skill in (NESTED, ROOTED):
            write(self.root, skill + "/SKILL.md", "# verify\n")
            for name, text in FEATURES.items():
                write(self.root, "%s/features/%s" % (skill, name), text)
        write(self.root, "seed.txt", "seed\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        self.base = git(self.root, "rev-parse", "HEAD").stdout.strip()
        self.heads = {}
        self.conductor = {}  # (skill, sha) -> touched_features result, per scratch repo

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def state(self, skill):
        return types.SimpleNamespace(root=self.root, run_branch="main",
                                     verification={"skill": skill})

    def head(self, paths):
        """A commit on a side branch off main whose diff touches exactly paths."""
        key = tuple(sorted(paths))
        if key not in self.heads:
            branch = "case-%d" % len(self.heads)
            git(self.root, "checkout", "-q", "-b", branch, self.base)
            for p in paths:
                write(self.root, p, "changed %s\n" % p)
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", branch)
            self.heads[key] = git(self.root, "rev-parse", "HEAD").stdout.strip()
            git(self.root, "checkout", "-q", "main")
        return self.heads[key]

    def prefixed(self, skill, paths):
        app = self.G.app_dir(skill)
        return ["%s/%s" % (app, p) if app else p for p in paths]

    def mismatches(self, G):
        """[description] of every place where G disagrees with the conductor."""
        out = []
        for skill in (NESTED, ROOTED):
            st = self.state(skill)
            cmap = self.C.feature_map_at(st, self.base)
            gmap = G.feature_map_at(self.root, self.base, skill)
            if cmap != gmap:
                out.append("%s: feature map conductor=%r gate-plan=%r"
                           % (skill, cmap, gmap))
            for case, rel in CASES:
                paths = self.prefixed(skill, rel)
                sha = self.head(paths)
                if (skill, sha) not in self.conductor:
                    self.conductor[(skill, sha)] = self.C.touched_features(
                        st, {"features": []}, sha)
                want, _, err = self.conductor[(skill, sha)]
                if err is not None:
                    out.append("%s / %s: conductor error %r" % (skill, case, err))
                    continue
                got = sorted(G.derived_features(gmap or {}, paths))
                if want != got:
                    out.append("%s / %s %r: conductor=%r gate-plan=%r"
                               % (skill, case, paths, want, got))
        return out

    def test_feature_maps_and_touched_features_agree(self):
        self.assertEqual(self.mismatches(self.G), [])

    def test_fixtures_exercise_every_rule(self):
        # Guard the fixtures themselves: a map with no entries would agree trivially.
        st = self.state(NESTED)
        fmap = self.C.feature_map_at(st, self.base)
        self.assertEqual(fmap, {
            "notes-api": ["apps/web/src/api.py", "apps/web/src/routes"],
            "assets": ["apps/web/static"],
            "search": ["apps/web/lib", "apps/web/src/search.py"],
        })
        touched = {}
        for case, rel in CASES:
            sha = self.head(self.prefixed(NESTED, rel))
            touched[case] = self.C.touched_features(st, {"features": []}, sha)[0]
        self.assertEqual(touched["path:symbol anchor"], ["notes-api"])
        self.assertEqual(touched["directory anchor with trailing slash"], ["notes-api"])
        self.assertEqual(touched["sibling of a directory anchor"], [])
        self.assertEqual(touched["backticked directory anchor"], ["assets"])
        self.assertEqual(touched["bare directory anchor"], ["search"])
        self.assertEqual(touched["prefix of a file anchor"], [])
        self.assertEqual(touched["feature id differs from its file name"], [])
        self.assertEqual(touched["anchor only after the ## line"], [])
        self.assertEqual(touched["README.md anchors"], [])
        self.assertEqual(touched["several features at once"],
                         ["assets", "notes-api", "search"])

    def test_changed_anchor_rule_breaks_parity(self):
        # Negative control: the comparison must be able to fail.
        for name, (old, new) in MUTATIONS.items():
            with self.subTest(mutation=name):
                G = mutant(self.tmp, "gate_plan_" + name, old, new)
                self.assertNotEqual(self.mismatches(G), [],
                                    "mutation %s went unnoticed" % name)


class Skip(unittest.TestCase):
    def test_skips_with_reason_when_conductor_absent(self):
        missing = os.path.join(tempfile.gettempdir(), "no-such-dir", "conductor.py")
        env = dict(os.environ, GATE_PLAN_PARITY_CONDUCTOR=missing)
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "-v", "Parity"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("skipped", r.stderr)
        self.assertIn(missing, r.stderr)
        self.assertIn("OK (skipped=3)", r.stderr)


if __name__ == "__main__":
    unittest.main()
