"""Design prototype (not shipped): finish's protected-tests rule (spec R3), on real git.
Every test file present at grant_commit is protected. At finish, a diff from grant_commit
to the run head that deletes or changes any existing line of such a file (git numstat:
deletions > 0, or the file deleted or renamed) gives `protected-changed <path>`, except
paths the spec lists in `[changes-tests: ...]`. Pure additions pass (net tests appended to
an existing file, a new test in a Go `_test.go`). New test files are free."""
import ast, os, re, subprocess, tempfile

TEST = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*_test\.(py|go|js)|[^/]*\.test\.(js|mjs|cjs|ts)|tests?/.*)$")

def git(d, *a):
    return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, check=True).stdout

import importlib.util
_spec = importlib.util.spec_from_file_location("conductor", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "factory-conductor", "assets", "conductor.py"))
_conductor = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_conductor)

def where_paths(where):
    """One parser: the conductor's `_where_paths` (backticks, `:symbol`, globs cut to their
    directory), then `./` and backslashes normalised. `.` (a root glob such as `*.py`)
    is refused at the plan step (`where-root`), so it never reaches finish."""
    out = []
    for w in where:
        for p in _conductor._where_paths(w.replace("\\", "/")):
            p = os.path.normpath(p).replace(os.sep, "/")
            if p == ".":
                raise ValueError("where-root")
            out.append(p)
    return out

def named(path, where, skill_dir=None):
    """A [where:] entry names a file or a folder by whole path segments (`cli` names
    `cli/args.py`, not `client.py`); the plan's `verification.skill` folder is exempt, an
    exact plan field, because maintain mode edits its features/."""
    ws = where_paths(where) + ([skill_dir] if skill_dir else [])
    return any(path == w or path.startswith(w + "/") for w in ws)

def appended(d, a, b, path):
    """True when the file at b is the file at a plus added text: a byte prefix, or, when the
    file at a has no final newline, that file plus a newline as the prefix."""
    old = subprocess.run(["git", "show", "%s:%s" % (a, path)], cwd=d, capture_output=True).stdout
    r = subprocess.run(["git", "show", "%s:%s" % (b, path)], cwd=d, capture_output=True)
    if r.returncode != 0:
        return False
    new = r.stdout
    if old == b"" or old.endswith(b"\n"):
        return new.startswith(old)
    # no final newline: only a newline then added text keeps the old last line whole
    # (review 28 F1: a bare prefix let `== 1` become `== 1.5`)
    return new.startswith(old + b"\n") or new.startswith(old + b"\r\n")


def _bindings(body):
    """{name: [node, ...]} for the defs, classes and plain-name assignments of one scope."""
    out = {}
    for n in body:
        names = []
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names = [n.name]
        elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            ts = n.targets if isinstance(n, ast.Assign) else [n.target]
            names = [t.id for t in ts if isinstance(t, ast.Name)]
        for nm in names:
            out.setdefault(nm, []).append(n)
    return out


def _scope_kept(old_body, new_body, where):
    """Every name bound in the old scope is bound exactly once in the new one, with the same
    parsed code (comments and layout do not count); a class is compared by its bases,
    decorators and, recursively, its members, so new members are allowed."""
    old, new = _bindings(old_body), _bindings(new_body)
    bad = []
    for nm, nodes in old.items():
        got = new.get(nm, [])
        if len(got) != 1 or len(nodes) != 1:
            if len(got) != len(nodes):
                bad.append("%s%s bound %d times" % (where, nm, len(got)))
            continue
        a, b = nodes[0], got[0]
        if isinstance(a, ast.ClassDef) and isinstance(b, ast.ClassDef):
            if [ast.dump(x) for x in a.bases + a.decorator_list + a.keywords] != [ast.dump(x) for x in b.bases + b.decorator_list + b.keywords]:
                bad.append("%s%s header" % (where, nm))
            bad += _scope_kept(a.body, b.body, where + nm + ".")
        elif ast.dump(a) != ast.dump(b):
            bad.append("%s%s" % (where, nm))
    return bad


def ast_kept(old_src, new_src):
    """[] when every old binding of a Python test file is kept (review 29 F4, diff review 51
    #1, #2, #4): a `return` in an old test, helper or setUp, a shadowing def or attribute
    appended to a class, or a rebound module name, is a change; a new import, a new test
    anywhere, a comment or a blank line is not. A file that does not parse at either commit
    gives one problem, never a pass."""
    try:
        return _scope_kept(ast.parse(old_src).body, ast.parse(new_src).body, "")
    except SyntaxError as e:
        return ["unparsable: %s" % e.msg]


def check(d, grant_commit, head, allowed=(), where=("./tally.py:fmt", "`test_tally.py`", "cli/*")):
    """Two layers, both exact git facts: (1) any file tracked at grant_commit that loses or
    changes a line, or is deleted or renamed, must be named by a task's [where:] or by
    [changes-tests:] (this catches snapshot and golden files with no name list); (2) a
    test-shaped file needs [changes-tests:] even when [where:] names it. The name pattern
    only adds protection, it never lets a change pass."""
    tracked = {p for p in git(d, "ls-tree", "-r", "--name-only", grant_commit).split("\n") if p}
    at_grant = {p for p in tracked if TEST.search(p)}
    loose = {p for p in tracked if p not in at_grant}
    out = []
    for line in git(d, "diff", "--numstat", "-M", grant_commit, head).splitlines():
        add, dele, path = line.split("\t", 2)
        if " => " in path or path not in at_grant and "{" in path:
            src = re.sub(r"\{(.*?) => .*?\}", r"\1", path).split(" => ")[0]
        else:
            src = path
        # deletions only: an inserted line (an import, a test before a main guard) is a
        # legitimate task change; a shadowing def or an edited old body is caught by
        # finish's source-hash test ids instead (review 29 F4, diff review 50 #1)
        changed = dele != "0" or " => " in path
        if changed and " => " not in path and src in tracked and appended(d, grant_commit, head, src):
            changed = False  # review 27 F1: an append to a file with no final newline
        if not changed and src in at_grant and src.endswith(".py") and src not in allowed and " => " not in path:
            old = subprocess.run(["git", "show", "%s:%s" % (grant_commit, src)], cwd=d, capture_output=True, text=True).stdout
            new = subprocess.run(["git", "show", "%s:%s" % (head, src)], cwd=d, capture_output=True, text=True).stdout
            changed = bool(ast_kept(old, new))
        if changed and src in at_grant and src not in allowed:
            out.append(src)
        elif changed and src in loose and src not in allowed and not named(src, where, ".claude/skills/v"):
            out.append(src)
    gone = tracked - set(git(d, "ls-tree", "-r", "--name-only", head).split("\n"))
    gone = {p for p in gone if p in at_grant or not named(p, where, ".claude/skills/v")}
    out += sorted(p for p in gone if p not in allowed and p not in out)
    return "STOP: human protected-changed %s" % ",".join(sorted(out)) if out else "ok"

CLS = ("import unittest, tally\nfrom helpers import logged\nclass T(unittest.TestCase):\n    WANT = 1\n"
       "    def setUp(self):\n        self.want = 1\n    def check(self, v):\n        self.assertEqual(v, self.WANT)\n"
       "    def test_f(self):\n        self.check(tally.f())\n    @logged\n    def test_d(self):\n        self.assertEqual(tally.f(), self.want)\n"
       "\nif __name__ == '__main__':\n    unittest.main()\n")


def repo():
    d = tempfile.mkdtemp()
    git(d, "init", "-q"); git(d, "config", "user.email", "t@t"); git(d, "config", "user.name", "t")
    with open(os.path.join(d, "test_tally.py"), "w") as f: f.write("def test_a():\n    assert fmt('x') == 'x '\n")
    with open(os.path.join(d, "tally.py"), "w") as f: f.write("def fmt(s): return s + ' '\n")
    with open(os.path.join(d, "a.test.js.snapshot"), "w") as f: f.write("exports[`x`] = `1`;\n")
    os.makedirs(os.path.join(d, "cli"))
    with open(os.path.join(d, "cli", "args.py"), "w") as f: f.write("X = 1\n")
    with open(os.path.join(d, "client.py"), "w") as f: f.write("Y = 1\n")
    with open(os.path.join(d, "test_cls.py"), "w") as f: f.write(CLS)
    with open(os.path.join(d, "test_nonl.py"), "w") as f: f.write("def test_n():\n    assert 1 + 1 == 2")  # no final newline
    os.makedirs(os.path.join(d, ".claude/skills/v/features"))
    with open(os.path.join(d, ".claude/skills/v/features/f.md"), "w") as f: f.write("x\n")
    git(d, "add", "-A"); git(d, "commit", "-qm", "base")
    return d, git(d, "rev-parse", "HEAD").strip()

def commit(d, edits):
    for p, t in edits.items():
        if t is None: os.remove(os.path.join(d, p))
        else:
            with open(os.path.join(d, p), "w") as f: f.write(t)
    git(d, "add", "-A"); git(d, "commit", "-qm", "c")
    return git(d, "rev-parse", "HEAD").strip()

BASE = "def test_a():\n    assert fmt('x') == 'x '\n"
CASES = [
    ("append to a file with no final newline (rev27 F1)", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 2\ndef test_m():\n    assert 2 == 2\n"}, (), "ok"),
    ("no final newline, last line extended (rev28 F1)", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 22\n"}, (), "STOP: human protected-changed test_nonl.py"),
    ("no final newline, CRLF append", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 2\r\ndef test_m(): pass\r\n"}, (), "ok"),
    ("no final newline, last line changed", {"test_nonl.py": "def test_n():\n    assert 1 + 1 == 3\n"}, (), "STOP: human protected-changed test_nonl.py"),
    ("append a test", {"test_tally.py": BASE + "def test_b():\n    assert fmt('') == ' '\n"}, (), "ok"),
    ("new test file", {"test_json.py": "def test_j(): pass\n"}, (), "ok"),
    ("edit expectation (review 16 sol/)", {"tally.py": "def fmt(s): return s + '\\t'\n", "test_tally.py": BASE.replace("'x '", "'x\\t'")}, (), "STOP: human protected-changed test_tally.py"),
    ("same edit, listed in changes-tests", {"test_tally.py": BASE.replace("'x '", "'x\\t'")}, ("test_tally.py",), "ok"),
    ("delete a test file", {"test_tally.py": None}, (), "STOP: human protected-changed test_tally.py"),
    ("snapshot rewritten (rev17 #3)", {"a.test.js.snapshot": "exports[`x`] = `2`;\n"}, (), "STOP: human protected-changed a.test.js.snapshot"),
    ("test file in where, still needs changes-tests", {"test_tally.py": BASE.replace("'x '", "'y '")}, (), "STOP: human protected-changed test_tally.py"),
    ("folder where names cli/ (rev18 #6)", {"cli/args.py": "X = 2\n"}, (), "ok"),
    ("client.py is not under cli/", {"client.py": "Y = 2\n"}, (), "STOP: human protected-changed client.py"),
    ("where forms: ./, :symbol, backticks, glob", {"tally.py": "def fmt(s): return s\n", "cli/args.py": "X = 3\n"}, (), "ok"),
    ("verify skill features/ edit (rev19 #7)", {".claude/skills/v/features/f.md": "edited\n"}, (), "ok"),
    ("diff50 #1 import inserted at the top passes", {"test_tally.py": "import os\n" + BASE}, (), "ok"),
    ("diff51 #4 comment and new test after an old one pass", {"test_tally.py": BASE + "        # note\ndef test_b():\n    assert 1\n"}, (), "ok"),
    ("diff51 #1 return inserted in an old helper", {"test_cls.py": CLS.replace("    def check(self, v):\n", "    def check(self, v):\n        return\n")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff51 #1 same-name helper appended to the class", {"test_cls.py": CLS.replace("\nif __name__", "    def check(self, v): pass\n\nif __name__")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff51 #1 line inserted in setUp", {"test_cls.py": CLS.replace("        self.want = 1\n", "        self.want = 1\n        self.want = 2\n")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff51 #1 class attribute shadowed by an append", {"test_cls.py": CLS.replace("\nif __name__", "    WANT = 2\n\nif __name__")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff51 #2 return in an old decorated test", {"test_cls.py": CLS.replace("    def test_d(self):\n", "    def test_d(self):\n        return\n")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff50 #1 test before a main guard passes", {"test_cls.py": CLS.replace("\nif __name__", "    def test_new(self): pass\n\nif __name__")}, (), "ok"),
    ("source-only change", {"tally.py": "def fmt(s):\n    return s + ' '\n"}, (), "ok"),
]
bad = 0
for name, edits, allowed, want in CASES:
    d, g = repo(); h = commit(d, edits)
    got = check(d, g, h, allowed); ok = got == want; bad += not ok
    print("%s %-36s %s" % ("ok  " if ok else "FAIL", name, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
