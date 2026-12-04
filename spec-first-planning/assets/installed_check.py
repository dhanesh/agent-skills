#!/usr/bin/env python3
"""installed_check.py — is an installed skill older than the repository's default branch?

spec_lint.py calls check() for a spec that sits in a git repository. For each
installed skill whose frontmatter name matches a top-level skill directory of the
default branch (read with `git show`, never the work tree), it compares the frontmatter `metadata.version` numerically per dotted
part, so 2.10.0 is newer than 2.9.0.

The default branch is the target of `refs/remotes/origin/HEAD` when that symbolic ref
exists and resolves to a commit, else the first of `origin/main`, `main`,
`origin/master` and `master` that resolves. It is read with local git only
(`git symbolic-ref`), never `git remote set-head` or a fetch. Each STALE line names
the ref that was used.

Installed skills are read only from the user and plugin roots of
contract_check.skill_roots, or from the directories in SPEC_LINT_SKILL_ROOTS (split
on os.pathsep) when that variable is set. A root inside the repository is never
read, so the repository's own source is never compared with itself. An empty
SPEC_LINT_SKILL_ROOTS turns the whole check off, so suites, evals and A/B probes do
not depend on this machine's installs.

check() returns {"stale": [...], "notes": [...]}:
  stale  one "STALE: <name> installed <v> at <path> is older than <ref> <v>; reinstall
         it from the repository" line per installed copy that is older.
  notes  one line per comparison that is unknown (no default-branch ref, a version
         that does not parse). An unknown comparison never refuses anything.
A copy that is equal or newer gives nothing. A spec outside a git repository gives
nothing. Stdlib-only, offline: it runs only local `git` commands.
"""

import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ENV_ROOTS = "SPEC_LINT_SKILL_ROOTS"
ORIGIN_HEAD = "refs/remotes/origin/HEAD"
REFS = ("origin/main", "main", "origin/master", "master")
_VERSION = re.compile(r"^\d+(\.\d+)*$")


def parse_version(text):
    """A tuple of ints for a dotted numeric version ('2.10.0'), else None."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    if not _VERSION.match(text):
        return None
    return tuple(int(p) for p in text.split("."))


def compare_versions(a, b):
    """-1, 0 or 1 for parsed versions a and b; missing parts count as 0 (2.1 == 2.1.0)."""
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return (a > b) - (a < b)


def _git(repo, *args, data=None):
    try:
        r = subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True,
                           timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def repo_root(path):
    """The top level of the git work tree that holds path, or None."""
    start = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    out = _git(start or ".", "rev-parse", "--show-toplevel")
    if not out:
        return None
    return out.decode("utf-8", "replace").strip() or None


def _is_commit(repo, ref):
    return _git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}") is not None


def origin_head(repo):
    """The short name of the branch that refs/remotes/origin/HEAD points at
    ('origin/trunk'), or None when that symbolic ref does not exist. Local git only."""
    out = _git(repo, "symbolic-ref", "--quiet", ORIGIN_HEAD)
    if not out:
        return None
    target = out.decode("utf-8", "replace").strip()
    prefix = "refs/remotes/"
    if not target.startswith(prefix) or len(target) == len(prefix):
        return None
    return target[len(prefix):]


def default_ref(repo):
    """The default-branch ref to compare with: the target of origin/HEAD when it
    resolves to a commit, else the first of REFS that does, else None."""
    head = origin_head(repo)
    if head is not None and _is_commit(repo, head):
        return head
    for ref in REFS:
        if _is_commit(repo, ref):
            return ref
    return None


def branch_skills(repo, ref):
    """{frontmatter name: (directory, version string or None)} for every top-level
    directory of ref that holds a SKILL.md, read with `git show`, not the work tree."""
    import contract_check  # lazy: needs Python >= 3.10, like spec_lint's use of it

    out = _git(repo, "ls-tree", "-r", "--name-only", ref)
    if out is None:
        return {}
    dirs = sorted({p.split("/")[0] for p in out.decode("utf-8", "replace").splitlines()
                   if p.count("/") == 1 and p.endswith("/SKILL.md") and not p.startswith(".")})
    skills = {}
    for d in dirs:
        blob = _git(repo, "show", "%s:%s/SKILL.md" % (ref, d))
        if blob is None:
            continue
        fm, _ = contract_check.split_frontmatter(blob.decode("utf-8", "replace"))
        name = (fm and contract_check.frontmatter_value(fm, "name")) or d
        version = fm and contract_check.metadata_value(fm, "version")
        skills.setdefault(name, (d, version))
    return skills


def _inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def installed_roots(env, home, repo):
    """[(label, dir)]: SPEC_LINT_SKILL_ROOTS when set, else the user and plugin roots;
    never a directory inside the repository. None when the check is turned off."""
    import contract_check

    if ENV_ROOTS in env:
        raw = env[ENV_ROOTS]
        if raw == "":
            return None
        roots = [("override", d) for d in raw.split(os.pathsep) if d]
    else:
        roots = [(label, d) for label, d in contract_check.skill_roots(env=env, home=home)
                 if label in ("user", "plugin")]
    return [(label, d) for label, d in roots if not _inside(d, repo)]


def check(spec_path, env=None, home=None):
    """{"stale": [lines], "notes": [lines]} for the spec at spec_path (see module doc)."""
    env = os.environ if env is None else env
    result = {"stale": [], "notes": []}
    if ENV_ROOTS in env and env[ENV_ROOTS] == "":
        return result
    repo = repo_root(spec_path)
    if repo is None:
        return result
    ref = default_ref(repo)
    if ref is None:
        result["notes"].append(
            "installed-skill check skipped: %s has no origin/HEAD, 'origin/main', 'main', "
            "'origin/master' or 'master' ref, so no installed skill can be compared; fetch "
            "or create the default branch to turn it on" % repo)
        return result
    roots = installed_roots(env, home, repo)
    if not roots:
        return result
    source = branch_skills(repo, ref)
    if not source:
        return result
    import contract_check

    for _label, d, name, fm, err in contract_check.iter_skills(roots):
        if name not in source:
            continue
        if err is not None:
            result["notes"].append("installed skill %s at %s cannot be compared: %s; "
                                   "reinstall it from the repository" % (name, d, err))
            continue
        _src_dir, src_raw = source[name]
        inst_raw = fm and contract_check.metadata_value(fm, "version")
        inst_v, src_v = parse_version(inst_raw), parse_version(src_raw)
        if inst_v is None or src_v is None:
            bad = ("installed %r at %s" % (inst_raw, d)) if inst_v is None \
                else ("%s %r" % (ref, src_raw))
            result["notes"].append(
                "installed skill %s cannot be compared with %s: version %s is not a dotted "
                "number; check its metadata.version" % (name, ref, bad))
            continue
        if compare_versions(inst_v, src_v) < 0:
            result["stale"].append(
                "STALE: %s installed %s at %s is older than %s %s; reinstall it from the "
                "repository" % (name, inst_raw, d, ref, src_raw))
    return result
