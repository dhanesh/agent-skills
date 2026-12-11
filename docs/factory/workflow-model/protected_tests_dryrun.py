"""Design prototype (not shipped): finish's protected-tests rule (spec R3), on real git.
Every test file present at grant_commit is protected. At finish, a diff from grant_commit
to the run head that deletes or changes any existing line of such a file (git numstat:
deletions > 0, or the file deleted or renamed) gives `protected-changed <path>`, except
paths the spec lists in `[changes-tests: ...]`. Pure additions pass (net tests appended to
an existing file, a new test in a Go `_test.go`). New test files are free."""
import os, re, subprocess, tempfile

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
        # a test file present at grant_commit is append-only: a pure insertion (deletions 0)
        # is a change too, so a def inserted mid-class or a `return` at the top of an old body
        # is caught (review 29 F4); other tracked files keep the deletion rule
        changed = dele != "0" or " => " in path or (src in at_grant and add != "0")
        if changed and " => " not in path and src in tracked and appended(d, grant_commit, head, src):
            changed = False  # review 27 F1: an append to a file with no final newline
        if changed and src in at_grant and src not in allowed:
            out.append(src)
        elif changed and src in loose and src not in allowed and not named(src, where, ".claude/skills/v"):
            out.append(src)
    gone = tracked - set(git(d, "ls-tree", "-r", "--name-only", head).split("\n"))
    gone = {p for p in gone if p in at_grant or not named(p, where, ".claude/skills/v")}
    out += sorted(p for p in gone if p not in allowed and p not in out)
    return "STOP: human protected-changed %s" % ",".join(sorted(out)) if out else "ok"

def repo():
    d = tempfile.mkdtemp()
    git(d, "init", "-q"); git(d, "config", "user.email", "t@t"); git(d, "config", "user.name", "t")
    with open(os.path.join(d, "test_tally.py"), "w") as f: f.write("def test_a():\n    assert fmt('x') == 'x '\n")
    with open(os.path.join(d, "tally.py"), "w") as f: f.write("def fmt(s): return s + ' '\n")
    with open(os.path.join(d, "a.test.js.snapshot"), "w") as f: f.write("exports[`x`] = `1`;\n")
    os.makedirs(os.path.join(d, "cli"))
    with open(os.path.join(d, "cli", "args.py"), "w") as f: f.write("X = 1\n")
    with open(os.path.join(d, "client.py"), "w") as f: f.write("Y = 1\n")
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
    ("rev29 F4 def inserted mid-file", {"test_tally.py": "def test_z():\n    assert 1\n" + BASE}, (), "STOP: human protected-changed test_tally.py"),
    ("rev29 F4 return at top of an old body", {"test_tally.py": "def test_a():\n    return\n    assert fmt('x') == 'x '\n"}, (), "STOP: human protected-changed test_tally.py"),
    ("source-only change", {"tally.py": "def fmt(s):\n    return s + ' '\n"}, (), "ok"),
]
bad = 0
for name, edits, allowed, want in CASES:
    d, g = repo(); h = commit(d, edits)
    got = check(d, g, h, allowed); ok = got == want; bad += not ok
    print("%s %-36s %s" % ("ok  " if ok else "FAIL", name, got))
print("DRY_RESULT:", "PASS" if not bad else "FAIL %d" % bad)
