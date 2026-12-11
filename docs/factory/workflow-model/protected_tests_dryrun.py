"""Design prototype (not shipped): finish's protected-tests rule (spec R3), on real git.
Every test file present at grant_commit is protected. At finish, a diff from grant_commit
to the run head that deletes or changes any existing line of such a file (git numstat:
deletions > 0, or the file deleted or renamed) gives `protected-changed <path>`, except
paths the spec lists in `[changes-tests: ...]`. For a Python test file, an insertion must
also keep every old statement and add only safe ones (`ast_kept`). Other pure additions pass (net tests appended to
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


def _stores(node):
    """Every name a statement binds: store-context names (for, with, walrus, tuple targets,
    global), def and class names, import aliases; a `*` import binds every name."""
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                out.add("*" if a.name == "*" else (a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.Global):
            out.update(n.names)
    return out


def _new_ok(n, old_names):
    """A statement a task may add: a def, class, import or plain assignment that binds only
    new names, `__all__ += [...]`, or a docstring. Anything else (`T.check = ...`,
    `setattr(...)`, a call, an `if` block) can change how old tests run."""
    binds = _stores(n)
    if "*" in binds or binds & old_names:
        return isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == "__all__"
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
        return True
    if isinstance(n, (ast.Assign, ast.AnnAssign)):
        ts = n.targets if isinstance(n, ast.Assign) else [n.target]
        return all(isinstance(t, ast.Name) for t in ts)
    return isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)


def _scope_kept(old_body, new_body, where):
    """The old statements are a subsequence of the new ones, matched by `ast.dump` (so a
    statement inside an `if`, `try` or `with` block is compared whole, and a name bound
    twice is compared at each place); a class with the same name and header is matched by
    recursing into its body, so it may gain members; every other new statement must pass
    `_new_ok` (diff reviews 51 and 52)."""
    old_names = set().union(*[_stores(n) for n in old_body]) if old_body else set()
    bad, i = [], 0
    for n in new_body:
        o = old_body[i] if i < len(old_body) else None
        if o is not None and ast.dump(o) == ast.dump(n):
            i += 1
            continue
        if (isinstance(o, ast.ClassDef) and isinstance(n, ast.ClassDef) and o.name == n.name
                and [ast.dump(x) for x in o.bases + o.keywords + o.decorator_list]
                == [ast.dump(x) for x in n.bases + n.keywords + n.decorator_list]):
            bad += _scope_kept(o.body, n.body, where + o.name + ".")
            i += 1
            continue
        if not _new_ok(n, old_names):
            bad.append("%sline %d: %s" % (where, n.lineno, type(n).__name__))
    bad += ["%smissing: %s" % (where, getattr(o, "name", type(o).__name__)) for o in old_body[i:]]
    return bad


def ast_kept(old_src, new_src):
    """[] when every old statement of a Python test file is kept and every new one is safe.
    Sources are bytes, so a BOM or a coding cookie parses as Python reads it. A grant-commit
    file that does not parse under this interpreter returns None: the deletion rule alone
    judges it, and `next` names that limit. A head file that does not parse is a change."""
    try:
        old = ast.parse(old_src)
    except (SyntaxError, ValueError):
        return None
    try:
        new = ast.parse(new_src)
    except (SyntaxError, ValueError) as e:
        return ["unparsable: %s" % e]
    return _scope_kept(old.body, new.body, "")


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
        # deletions, plus, for a Python file, ast_kept below: an inserted import or new test
        # is a legitimate change; an inserted line that edits, shadows or patches old code
        # is not (review 29 F4, diff reviews 50 to 52)
        changed = dele != "0" or " => " in path
        if changed and " => " not in path and src in tracked and appended(d, grant_commit, head, src):
            changed = False  # review 27 F1: an append to a file with no final newline
        if not changed and src in at_grant and src.endswith(".py") and src not in allowed and " => " not in path:
            old = subprocess.run(["git", "show", "%s:%s" % (grant_commit, src)], cwd=d, capture_output=True).stdout
            new = subprocess.run(["git", "show", "%s:%s" % (head, src)], cwd=d, capture_output=True).stdout
            changed = bool(ast_kept(old, new))   # None (old file unparsable): deletion rule only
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


IFT = "import unittest\nHAVE_X = True\nif HAVE_X:\n    class U(unittest.TestCase):\n        def test_u(self):\n            self.assertTrue(1)\n"
BOM = b"\xef\xbb\xbfdef test_b():\n    assert 1\n"
L1 = b"# -*- coding: latin-1 -*-\ndef test_l():\n    assert '\xe9'\n"
DUP = "def test_a():\n    assert 1\ndef test_a():\n    assert 2\n"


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
    for n, t in (("test_if.py", IFT), ("test_dup.py", DUP), ("test_all.py", "__all__ = ['T']\ndef test_v(): pass\n")):
        with open(os.path.join(d, n), "w") as f: f.write(t)
    for n, t in (("test_bom.py", BOM), ("test_l1.py", L1)):
        with open(os.path.join(d, n), "wb") as f: f.write(t)
    with open(os.path.join(d, "test_nonl.py"), "w") as f: f.write("def test_n():\n    assert 1 + 1 == 2")  # no final newline
    os.makedirs(os.path.join(d, ".claude/skills/v/features"))
    with open(os.path.join(d, ".claude/skills/v/features/f.md"), "w") as f: f.write("x\n")
    git(d, "add", "-A"); git(d, "commit", "-qm", "base")
    return d, git(d, "rev-parse", "HEAD").strip()

def commit(d, edits):
    for p, t in edits.items():
        if t is None: os.remove(os.path.join(d, p))
        else:
            with open(os.path.join(d, p), "wb" if isinstance(t, bytes) else "w") as f: f.write(t)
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
    ("diff52 #1 return in an old test under if HAVE_X", {"test_if.py": IFT.replace("        def test_u(self):\n", "        def test_u(self):\n            return\n")}, (), "STOP: human protected-changed test_if.py"),
    ("diff52 #2 from-import rebinds an old helper", {"test_cls.py": CLS.replace("\nif __name__", "from os import path as tally\n\nif __name__")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff52 #2 for-loop rebinds an old name", {"test_cls.py": CLS.replace("\nif __name__", "for T in []: pass\n\nif __name__")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff52 #2 star import", {"test_cls.py": "from os import *\n" + CLS}, (), "STOP: human protected-changed test_cls.py"),
    ("diff52 #3 BOM file, appended test passes", {"test_bom.py": BOM + b"def test_c():\n    assert 1\n"}, (), "ok"),
    ("diff52 #4 latin-1 file, appended test passes", {"test_l1.py": L1 + b"def test_c():\n    assert 1\n"}, (), "ok"),
    ("diff52 #6 return in the live copy of a duplicate def", {"test_dup.py": DUP.replace("def test_a():\n    assert 2", "def test_a():\n    return\n    assert 2")}, (), "STOP: human protected-changed test_dup.py"),
    ("diff52 #7 monkeypatch statement inserted", {"test_cls.py": CLS.replace("\nif __name__", "T.check = lambda self, v: None\n\nif __name__")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff52 #8 __all__ += passes", {"test_all.py": "__all__ = ['T']\n__all__ += ['V']\ndef test_v(): pass\n"}, (), "ok"),
    ("diff52 #11 head no longer parses", {"test_cls.py": CLS + "def test_x(:\n"}, (), "STOP: human protected-changed test_cls.py"),
    ("diff52 #11 class decorator inserted", {"test_cls.py": CLS.replace("class T(", "@unittest.skip('x')\nclass T(")}, (), "STOP: human protected-changed test_cls.py"),
    ("diff50 #1 test before a main guard passes", {"test_cls.py": CLS.replace("\nif __name__", "    def test_new(self): pass\n\nif __name__")}, (), "ok"),
    ("source-only change", {"tally.py": "def fmt(s):\n    return s + ' '\n"}, (), "ok"),
]
bad = 0
for name, edits, allowed, want in CASES:
    d, g = repo(); h = commit(d, edits)
    got = check(d, g, h, allowed); ok = got == want; bad += not ok
    print("%s %-36s %s" % ("ok  " if ok else "FAIL", name, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
