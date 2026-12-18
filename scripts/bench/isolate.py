#!/usr/bin/env python3
"""Isolation helpers for one benchmark session (stdlib only, offline; spec R4, D4, D7).

The run command (R5) and the session driver (R3) call these functions. They make the host
fallback of the benchmark design: an isolated HOME and Claude config folder in the run
folder, an environment built from an allowlist, a hash of the real home's skills and
settings, and the arm check on the first init event. The API key's value is passed only
inside the returned environment: no function here writes it to a file or prints it (S1).

Every problem raises IsolateError. Its message names the file, folder or arm and says what
to do next (U1).

Functions:

make_home(run_dir, skills_dir) -> str
    Makes `<run_dir>/home` with `.claude/` in it. For the skills arm, `skills_dir` is a
    staged folder (`bench.py stage` output, one folder per skill); each skill folder in it
    is copied into `<home>/.claude/skills/`. For the none arm, `skills_dir` is None and no
    skills folder is made. Writes `<home>/.gitconfig` with the identity
    `bench agent <bench-agent@example.invalid>` (GIT_NAME, GIT_EMAIL). Returns the home's
    absolute path. Raises IsolateError when the home exists and is not empty, or when the
    staged folder is missing or holds no skill folder.

staged_names(skills_dir) -> list[str]
    The sorted skill folder names in a staged folder; [] for None (the none arm).

copy_shims(run_dir) -> str
    Copies the shims folder beside this file (the `gh` stand-in) to `<run_dir>/shims` and
    returns that path. Raises IsolateError when `<run_dir>/shims` exists already.

session_env(home, shims_dir, pr_log, environ=None, auth=AUTH_API_KEY, real_home=None) -> dict
    The session's environment. From `environ` (default os.environ) it keeps only LANG,
    LC_ALL, TERM, TMPDIR and ANTHROPIC_API_KEY, each only when set. PATH is `shims_dir`
    first, then the caller's PATH, and BENCH_PR_LOG is `pr_log`. Every other variable is
    left out.
    - auth "api-key" (the default): HOME is `home` and CLAUDE_CONFIG_DIR is
      `<home>/.claude` (the folder that holds the skills; design section 4 step 2).
    - auth "subscription" (the owner's decision of 2026-12-07): the session uses the
      owner's own `claude` login, so ANTHROPIC_API_KEY is left out (in print mode a key
      wins over the login). HOME and CLAUDE_CONFIG_DIR follow SUBSCRIPTION_LOGIN, the one
      place the spike corrects: now HOME is `real_home` and CLAUDE_CONFIG_DIR is not set,
      the pair that an Agent SDK project on this machine uses. USER and LOGNAME are
      copied when set (LOGIN_VARS): the macOS Keychain lookup needs them. GIT_CONFIG_GLOBAL is
      `<home>/.gitconfig`, so the agent's commits keep the bench identity. `real_home` is
      required in this mode.

install_project_skills(workdir, skills_dir) -> list[str]
    The subscription mode puts the staged skills in the workdir, because a session with
    `--setting-sources project` loads skills from the project. It copies each skill folder
    into `<workdir>/.claude/skills/`, adds `/.claude/` to `<workdir>/.git/info/exclude` so
    that a plain `git add` does not commit them, and returns the staged names. For the none
    arm (`skills_dir` None) it copies nothing and returns []. Raises IsolateError for a
    missing or empty staged folder, or when `<workdir>/.claude/skills` exists already.

env_names(env) -> list[str]
    The sorted variable names of an environment, for a dry run: names, never values.

real_home(environ=None) -> str
    BENCH_REAL_HOME when it is set and not empty, else HOME. Raises IsolateError when
    neither is set.

real_home_hash(home) -> str
    The SHA-256 (hex) of the depth-2 listing of `<home>/.claude/skills` and
    `<home>/.agents/skills` (each entry's relative path and kind: dir, file or link) and
    the contents of `.claude/settings.json`, `.claude/CLAUDE.md` and
    `.agents/.skill-lock.json` (a missing file or folder hashes as missing). Other files,
    such as `.claude/history.jsonl`, do not change it. Two equal hashes, before and after
    a session, mean the session did not change the real home's skills or settings.

check_arm(init_skills, staged) -> str | None
    The arm check of D4. `init_skills` is the skill list of the session's first init
    event, or None when that event had no list. `staged` is the staged skill names ([] for
    the none arm). Only the names among FACTORY_SKILLS (bench.py) are compared; other
    names, such as built-in skills, are ignored. Returns None when the factory names in
    the init list equal the staged factory names, VOID_INIT_NO_SKILLS ("init-no-skills")
    for a missing list, and VOID_ARM_MISMATCH ("arm-mismatch") otherwise.

arm_problem(arm, reason) -> str
    One output line for a void arm check that names the arm and says what to do next.
"""
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHIMS_DIR = os.path.join(HERE, "shims")

GIT_NAME = "bench agent"
GIT_EMAIL = "bench-agent@example.invalid"
KEY_VAR = "ANTHROPIC_API_KEY"
AUTH_API_KEY = "api-key"
AUTH_SUBSCRIPTION = "subscription"
AUTH_MODES = (AUTH_API_KEY, AUTH_SUBSCRIPTION)
# The HOME and Claude config folder of a subscription session. Only one pair is known to
# find the owner's login: the real HOME with CLAUDE_CONFIG_DIR not set. Setting
# CLAUDE_CONFIG_DIR (even to the real folder) can make the CLI look up another Keychain
# entry. The spike checks the pair with `claude auth status` and corrects it here only.
SUBSCRIPTION_LOGIN = {"home": "real", "config_dir": None}
# Variables the subscription mode also copies when set. On macOS the CLI finds the login in
# the Keychain by the user name: without USER, `claude auth status` says loggedIn false
# (spike check 18, 2026-12-07). The api-key mode does not copy them.
LOGIN_VARS = ("USER", "LOGNAME")
# Variables copied from the caller's environment when they are set (D7). PATH is built.
ALLOWLIST = ("LANG", "LC_ALL", "TERM", "TMPDIR", KEY_VAR)
VOID_ARM_MISMATCH = "arm-mismatch"
VOID_INIT_NO_SKILLS = "init-no-skills"
# The real-home parts that the hash covers (D7; spec iteration I2 item 5).
HASH_LISTINGS = (os.path.join(".claude", "skills"), os.path.join(".agents", "skills"))
HASH_FILES = (os.path.join(".claude", "settings.json"), os.path.join(".claude", "CLAUDE.md"),
              os.path.join(".agents", ".skill-lock.json"))


class IsolateError(Exception):
    """A problem that stops the isolation; the message names the path and the next step."""


def staged_names(skills_dir):
    if skills_dir is None:
        return []
    if not os.path.isdir(skills_dir):
        raise IsolateError("ISOLATE_ERROR: staged skills folder %s is missing; run "
                           "`bench.py stage <ref> <out dir>` and pass its variant folder, "
                           "or pass None (no folder) for the none arm" % skills_dir)
    return sorted(name for name in os.listdir(skills_dir)
                  if os.path.isdir(os.path.join(skills_dir, name)))


def make_home(run_dir, skills_dir):
    home = os.path.join(os.path.abspath(run_dir), "home")
    if os.path.isdir(home) and os.listdir(home):
        raise IsolateError("ISOLATE_ERROR: home %s is not empty; use a new, empty run "
                           "folder" % home)
    names = staged_names(skills_dir)
    if skills_dir is not None and not names:
        raise IsolateError("ISOLATE_ERROR: staged skills folder %s holds no skill folder; "
                           "stage the skills again, or pass None (no folder) for the none arm"
                           % skills_dir)
    config = os.path.join(home, ".claude")
    os.makedirs(config, exist_ok=True)
    if names:
        target = os.path.join(config, "skills")
        os.makedirs(target)
        for name in names:
            shutil.copytree(os.path.join(skills_dir, name), os.path.join(target, name),
                            symlinks=True)
    with open(os.path.join(home, ".gitconfig"), "w", encoding="utf-8") as fh:
        fh.write("[user]\n\tname = %s\n\temail = %s\n" % (GIT_NAME, GIT_EMAIL))
    return home


def copy_shims(run_dir):
    target = os.path.join(os.path.abspath(run_dir), "shims")
    if os.path.exists(target):
        raise IsolateError("ISOLATE_ERROR: shims folder %s exists already; use a new, "
                           "empty run folder" % target)
    shutil.copytree(SHIMS_DIR, target,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return target


def session_env(home, shims_dir, pr_log, environ=None, auth=AUTH_API_KEY, real_home=None):
    if auth not in AUTH_MODES:
        raise IsolateError("ISOLATE_ERROR: unknown auth mode %r; use one of %s"
                           % (auth, ", ".join(AUTH_MODES)))
    src = os.environ if environ is None else environ
    env = {name: src[name] for name in ALLOWLIST if src.get(name)}
    caller_path = src.get("PATH", "")
    env["PATH"] = shims_dir + (os.pathsep + caller_path if caller_path else "")
    if auth == AUTH_API_KEY:
        env["HOME"] = home
        env["CLAUDE_CONFIG_DIR"] = os.path.join(home, ".claude")
    else:
        if not real_home:
            raise IsolateError("ISOLATE_ERROR: the subscription mode needs the real home; "
                               "set HOME (or BENCH_REAL_HOME for a test)")
        env.pop(KEY_VAR, None)
        env.update({name: src[name] for name in LOGIN_VARS if src.get(name)})
        env["HOME"] = real_home if SUBSCRIPTION_LOGIN["home"] == "real" else home
        if SUBSCRIPTION_LOGIN["config_dir"] is not None:
            env["CLAUDE_CONFIG_DIR"] = SUBSCRIPTION_LOGIN["config_dir"]
        env["GIT_CONFIG_GLOBAL"] = os.path.join(home, ".gitconfig")
    env["BENCH_PR_LOG"] = pr_log
    return env


def install_project_skills(workdir, skills_dir):
    names = staged_names(skills_dir)
    if skills_dir is None:
        return []
    if not names:
        raise IsolateError("ISOLATE_ERROR: staged skills folder %s holds no skill folder; "
                           "stage the skills again, or pass None (no folder) for the none arm"
                           % skills_dir)
    target = os.path.join(workdir, ".claude", "skills")
    # A fixture can ship its own project skills (t1g ships a verify skill). Both arms then
    # start with them; a staged skill must not replace one, or the arms would differ.
    clash = sorted(n for n in names if os.path.lexists(os.path.join(target, n)))
    if clash:
        raise IsolateError("ISOLATE_ERROR: %s holds %s already; a staged skill must not "
                           "replace a skill of the task's fixture" % (target, ", ".join(clash)))
    os.makedirs(target, exist_ok=True)
    for name in names:
        shutil.copytree(os.path.join(skills_dir, name), os.path.join(target, name),
                        symlinks=True)
    info = os.path.join(workdir, ".git", "info")
    os.makedirs(info, exist_ok=True)
    with open(os.path.join(info, "exclude"), "a", encoding="utf-8") as fh:
        fh.write("\n/.claude/\n")
    return names


def env_names(env):
    return sorted(env)


def real_home(environ=None):
    src = os.environ if environ is None else environ
    home = src.get("BENCH_REAL_HOME") or src.get("HOME")
    if not home:
        raise IsolateError("ISOLATE_ERROR: neither BENCH_REAL_HOME nor HOME is set; set "
                           "HOME (or BENCH_REAL_HOME for a test) so the real home can be "
                           "hashed")
    return home


def _kind(path):
    if os.path.islink(path):
        return "link:" + os.readlink(path)
    return "dir" if os.path.isdir(path) else "file"


# Entries of a skills folder that are not skills. `.trash` is where a skill manager moves
# what it removes: on 2026-12-19 a smoke session was voided because ~/.claude/skills/.trash
# changed while it ran (618 entries, no tool call of the session touched the real home).
# A skill moved into it still changes the listing, because it leaves its own entry.
IGNORED_ENTRIES = (".trash",)


def _listing(root):
    if not os.path.isdir(root):
        return ["missing"]
    lines = []
    for name in sorted(n for n in os.listdir(root) if n not in IGNORED_ENTRIES):
        path = os.path.join(root, name)
        lines.append("%s %s" % (name, _kind(path)))
        if os.path.isdir(path):
            try:
                children = sorted(os.listdir(path))
            except OSError as exc:
                lines.append("%s/ unreadable %s" % (name, exc.__class__.__name__))
                continue
            for child in children:
                lines.append("%s/%s %s" % (name, child, _kind(os.path.join(path, child))))
    return lines


def real_home_hash(home):
    digest = hashlib.sha256()
    for rel in HASH_LISTINGS:
        digest.update(("listing %s\n" % rel).encode())
        for line in _listing(os.path.join(home, rel)):
            digest.update((line + "\n").encode("utf-8", "surrogateescape"))
    for rel in HASH_FILES:
        path = os.path.join(home, rel)
        digest.update(("file %s\n" % rel).encode())
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                data = fh.read()
            digest.update(b"present %d\n" % len(data))
            digest.update(data)
        else:
            digest.update(b"missing\n")
    return digest.hexdigest()


def check_arm(init_skills, staged):
    if init_skills is None:
        return VOID_INIT_NO_SKILLS
    # Imported here, not at the top, so that bench.py can import this module (R5).
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    from bench import FACTORY_SKILLS
    factory = set(FACTORY_SKILLS)
    seen = {name for name in init_skills if name in factory}
    want = {name for name in staged if name in factory}
    return None if seen == want else VOID_ARM_MISMATCH


def arm_problem(arm, reason):
    if reason == VOID_INIT_NO_SKILLS:
        hint = ("the first init event had no skill list; check the claude version's init "
                "event (spike item) and run again")
    else:
        hint = ("the first init event's factory skills differ from the staged ones; check "
                "that the skills load from the isolated HOME and run again")
    return "ARM_VOID: %s %s: %s" % (arm, reason, hint)
