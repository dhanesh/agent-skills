#!/usr/bin/env python3
"""write_grant.py — build an autonomy-grant/v1 envelope after the user says yes.

Called only after the user has explicitly accepted the grant summary spec-first-planning
showed them (design spec §4, "Unattended mode, opt-in"). It refuses (never writes an
envelope) unless the spec is decision-closed under `spec_lint.py --unattended`, `--plan`
names a fresh task-plan/v1 envelope for exactly that spec, the answers are well shaped, and
the resulting statement passes the reference checker's structural and grant-specific checks
— so a malformed, stale or over-broad grant is a bug caught here, not something a consumer
has to notice later.

Usage:
    python3 write_grant.py --root <repo-root> --spec <spec path, relative to --root>
                           --plan <task-plan envelope path> --answers <answers.json>
                           --accepted-by <human name> [--ontology <durable ontology file>]

--spec and --plan may be given relative to --root or as absolute paths; either way, the
path (after following symlinks) must resolve inside --root, or the run is refused — a
symlink pointing out of the root does not count as "inside".

--ontology names the durable ontology file (the repo's docs/ontology.md) that the spec's
`- USE <Name>` bullets import from (spec_lint rule O6). It is passed to every spec_lint
call, so a spec with a USE bullet is refused without it (the O6 message names the flag)
and gets a grant with it. A relative path is resolved against --root. An unreadable file
is a refusal. Without the flag, the lint runs exactly as before.

Before it writes, write_grant.py runs the workflow's pre-grant checks (workflow.py, spec
R8), fresh, and refuses with "REFUSED: workflow step <step> is not done: <line>" while one
fails. It also refuses answers that would block a later step: push_branch and open_pr must
be "grant", local_reversible "grant" or "auto", and budget.wall_clock_min a positive whole
number. --check-answers applies every refusal and writes nothing (CHECK_ANSWERS: PASS);
--accepted-by is optional with it. The grant payload carries a "workflow" block.

answers.json keys (only these 9 are recognised; any other key is refused):
    branch_pattern (str or list, required) -- a glob, e.g. "factory/*", or a list of globs;
                                        it must match the work branch and factory/<plan-slug>
    gate_policy    (dict, required)  -- action class -> "auto" | "grant" | "ask"
    expires_at     (str, required)   -- RFC 3339 UTC, in the future, at most 7 days after
                                        generatedAtTime
    budget         (dict, optional)  -- default {}
    stop_on        (list of str, optional)   -- default []
    defaults       (list of dict, optional)  -- default []
    system_one     (dict, optional)  -- {"allowed": bool, ...}; default {"allowed": false}
    reentry        (dict, optional)  -- consent to scheduled re-entry; checked against
                                        contract_check.reentry_problems (agent_cmd, plus
                                        contract_check.REENTRY_DEFAULTS' interval_min,
                                        stall_min, max_reentries). Absent means no block
                                        is written. When a .release/recipe.json exists
                                        under --root, agent_cmd's --allowedTools (or a
                                        permission-bypass flag) is refused when it would
                                        let an unattended agent run the recipe's
                                        deploy_prod or rollback (design spec D10): the
                                        release grant itself is written only by
                                        `release prep`, with the human present.
    release_defaults (dict, optional) -- exactly {"bump": "patch"|"minor"|"major",
                                        "grant_staging": bool, "grant_tag": bool}; the
                                        unattended interview's release defaults (design
                                        spec D10). Written into the grant payload as
                                        `release_defaults` for a later `release prep` to
                                        read; absent means no key is written.

Installed-skill check: as `spec_lint.py --unattended` does, the grant is refused when an
    installed skill is older than the repository's default branch; the reason is followed
    by its "STALE: <name> installed <v> at <path> is older than <ref> <v>; ..." lines
    (installed_check.py; SPEC_LINT_SKILL_ROOTS overrides the roots it reads, and empty turns
    it off). A current copy or an unknown comparison grants as before.

Exit 0: prints "GRANT: <path>" as its last line. When <root>/.git is a directory, it first
    appends GRANT_EXCLUDE to <root>/.git/info/exclude (once) and says so: a grant is one
    person's acceptance, and check-grant treats a tracked grant as covering nothing.
Exit 1: refused; prints "REFUSED: <reason>" (a GrantRefused: the spec, the plan, the
    answers, the re-entry allowlist's reach into production, or the resulting statement
    failed a check).
Exit 2: usage error (an unreadable or malformed --answers file, or one missing a required
    key; a bad CLI invocation).

--pipeline mode (pipeline-grant/v1, skill-contract SPEC "The pipeline grant"):
    python3 write_grant.py --pipeline --root <repo-root> --answers <answers.json>
                           --accepted-by <human name>
    Answers keys: branch_pattern, gate_policy, expires_at, caps, budget, stop_on,
    reentry, planner (optional: the argv of the agent factory-pipeline's plan stage
    starts, with {prompt} once), pick_policy_path (default .intake/pick-policy.json),
    allowlist_path (default .factory/check-commands.txt). The statement must pass the reference
    checker's check_statement and pipeline_grant_violations and must not be expired, so
    it refuses what check-pipeline-grant refuses. Exit 0 prints REVOKE:/KILL-SWITCH:
    lines and ends with "GRANT: <path>"; exit 1 "REFUSED: <reason>"; exit 2 on usage
    (a missing --accepted-by writes nothing).

--under-pipeline mode (a per-plan grant derived from a pipeline grant, skill-contract SPEC
"A grant derived from a pipeline grant"):
    python3 write_grant.py --under-pipeline <pipeline grant id or path> --root <repo-root>
                           --plan <task-plan envelope path> [--ontology <file>]
    No human is asked: the owner accepted the pipeline grant. It writes an autonomy-grant/v1
    whose payload.derived_from names the pipeline grant (id and sha256), and whose scope,
    gate_policy, budget, stop_on, expires_at and reentry are the pipeline grant's. It
    prints "REFUSED: <reason>" and exits 1, writing nothing, unless all of these hold:
      - check-pipeline-grant answers VALID for the pipeline grant, and the allowlist file's
        current sha256 equals the digest the pipeline grant pins;
      - --plan is a fresh task-plan/v1 envelope, and its spec passes
        `spec_lint.py --unattended` (with --ontology when given; each issue is printed as
        a FAIL: line), including its installed-skill check: an installed skill older than
        the default branch is a "FAIL: STALE: ..." line;
      - the plan came from an autopicked item (every payload.intake_items id has, as its
        latest `pick` in .skill-contract/intake/intake-log.jsonl, `by: policy:<sha256>`
        equal to the pipeline grant's pick-policy digest) or from a go idea (its
        payload.ideas slug has an idea-brief/v1 envelope under
        .skill-contract/ideas/envelopes/ whose decision is go). A hand-written plan, or a
        hand-picked item, is refused;
      - every verify step's command matches the allowlist (spec_to_tasks.allowlist_lines,
        allowlist.py); a step with no command fails;
      - fewer than max_plans_per_day grants derive from this pipeline grant on today's UTC
        date, and fewer than max_open_runs of them have no run-result/v1 envelope yet.
    Every count and check fails closed: a file it cannot read is a refusal. Exit 0 prints
    REVOKE:/KILL-SWITCH: lines and ends with "GRANT: <path>"; exit 2 on usage.

--pipeline-caps mode (the cap counts, for factory-pipeline's tick; it writes nothing):
    python3 write_grant.py --pipeline-caps <pipeline grant id or path> --root <repo-root>
    When check-pipeline-grant answers VALID, it prints one JSON line {"pipeline_grant",
    "date", "caps", "counts": {"max_plans_per_day", "max_open_runs"}, "derived": [ids]} and
    exits 0. The counts come from pipeline_cap_counts, the same counter --under-pipeline
    refuses with, so the two never disagree. Otherwise "REFUSED: <reason>", exit 1: an
    envelope it cannot read is a refusal, never a zero. Exit 2 on usage.

Stdlib only. contract_check (vendored, same dir) needs Python >= 3.10 and is imported
lazily, mirroring spec_to_tasks.py's style, so importing this module doesn't force that
floor on callers that only want GrantRefused or the constants.
"""

import argparse
import fnmatch
import json
import os
import re
import shlex
import sys
import unicodedata
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_lint  # noqa: E402  (shared parser lives beside this script)
import spec_to_tasks  # noqa: E402

USAGE = ("usage: write_grant.py --root DIR --spec REL_SPEC --plan PLAN_ENVELOPE_PATH "
        "--answers ANSWERS.json (--accepted-by NAME | --check-answers) [--ontology FILE] "
        "[--renew GRANT_ID]")
PIPELINE_USAGE = ("usage: write_grant.py --pipeline --root DIR --answers ANSWERS.json "
                  "--accepted-by NAME")

KNOWN_ANSWER_KEYS = frozenset({
    "branch_pattern", "gate_policy", "expires_at", "budget", "stop_on", "defaults", "system_one",
    "reentry", "release_defaults",
})

RELEASE_BUMP_LEVELS = ("patch", "minor", "major")  # mirrors release.py's BUMP_LEVELS (~line 198)
RELEASE_DEFAULTS_KEYS = frozenset({"bump", "grant_staging", "grant_tag"})


# Keeps every grant out of commits in this clone (skill-contract SPEC: a grant MUST NOT be
# committed). info/exclude is per clone and never tracked, so no tracked file is touched.
GRANT_EXCLUDE = ".skill-contract/envelopes/autonomy-grant-v1-*"


def exclude_grants(root, pattern=GRANT_EXCLUDE):
    """Append `pattern` (GRANT_EXCLUDE by default) to <root>/.git/info/exclude unless it
    is already there. Returns True when the line is in place, False when <root>/.git is
    not a directory."""
    git_dir = os.path.join(root, ".git")
    if not os.path.isdir(git_dir):
        return False
    path = os.path.join(git_dir, "info", "exclude")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    if pattern in (ln.strip() for ln in text.splitlines()):
        return True
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(("\n" if text and not text.endswith("\n") else "") + pattern + "\n")
    return True


class GrantRefused(Exception):
    """The grant was not written: the spec, the plan, the answers, or the resulting
    statement failed a check. Its message is the single reason to show the user."""


def _norm_rel(p):
    return os.path.normpath(p).replace(os.sep, "/") if isinstance(p, str) else p


def _parse_rfc3339(contract_check, s):
    if not (isinstance(s, str) and contract_check.TIME_RE.match(s)):
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _check_unknown_keys(answers):
    unknown = sorted(k for k in answers if k not in KNOWN_ANSWER_KEYS)
    if unknown:
        key = unknown[0]
        note = " (A8: grants are never signed)" if key == "require_signature" else ""
        raise GrantRefused("unknown answer key %r%s" % (key, note))


def _check_answer_shapes(contract_check, answers):
    budget = answers.get("budget", {})
    if not isinstance(budget, dict):
        raise GrantRefused("answers.budget must be an object")
    stop_on = answers.get("stop_on", [])
    if not (isinstance(stop_on, list) and all(isinstance(s, str) for s in stop_on)):
        raise GrantRefused("answers.stop_on must be a list of strings")
    defaults = answers.get("defaults", [])
    if not (isinstance(defaults, list) and all(isinstance(d, dict) for d in defaults)):
        raise GrantRefused("answers.defaults must be a list of objects")
    system_one = answers.get("system_one", {"allowed": False})
    if not (isinstance(system_one, dict) and isinstance(system_one.get("allowed"), bool)):
        raise GrantRefused("answers.system_one must be an object with a boolean 'allowed'")
    reentry = answers.get("reentry")
    if reentry is not None:
        problems = contract_check.reentry_problems(reentry)
        if problems:
            raise GrantRefused("answers.reentry: " + "; ".join(problems))


def _check_release_defaults(answers):
    """answers.release_defaults, when given, must carry exactly {"bump", "grant_staging",
    "grant_tag"} (design spec D10: "the planning interview records only release
    defaults: the bump level, and whether to grant staging and tag pushes") -- no
    subset, no extra key, so a later `release prep` reads a complete, well-shaped
    default rather than guessing a missing one."""
    if "release_defaults" not in answers:
        return
    rd = answers["release_defaults"]
    if not isinstance(rd, dict):
        raise GrantRefused("answers.release_defaults must be an object")
    unknown = sorted(set(rd) - RELEASE_DEFAULTS_KEYS)
    if unknown:
        raise GrantRefused("answers.release_defaults: unknown key(s): %s" % ", ".join(unknown))
    missing = sorted(RELEASE_DEFAULTS_KEYS - set(rd))
    if missing:
        raise GrantRefused("answers.release_defaults is missing %s" % ", ".join(missing))
    if rd["bump"] not in RELEASE_BUMP_LEVELS:
        raise GrantRefused("answers.release_defaults.bump must be one of %s"
                           % ", ".join(RELEASE_BUMP_LEVELS))
    for key in ("grant_staging", "grant_tag"):
        if not isinstance(rd[key], bool):
            raise GrantRefused("answers.release_defaults.%s must be a boolean" % key)


# ── The production-allowlist refusal (design spec D10, "the allowlist paragraph") ───────
# Copied from release-conductor/assets/release.py's `_split_rules` (~line 2070),
# `allowlist_matches` (~line 2094) and `agent_cmd_exposes` (~line 2143), byte-for-byte in
# logic, because skills do not import each other. release.py's own docstring for
# `allowlist_matches` says so too ("Shared with spec-first-planning's write_grant.py
# (Task 7), which copies it: keep the two in step"). Any fix to the matcher there
# (notably R29's fail-closed malformed-list handling) must be ported here too.
ALLOWED_TOOLS_FLAGS = ("--allowedTools", "--allowed-tools")


def _split_rules(allowed_tools_str):
    """(rules, well_formed) for an --allowedTools value: split on commas AND whitespace
    outside parentheses (Claude Code accepts a comma- or space-separated list; a
    Bash(...) glob may itself carry either), each rule stripped, empties dropped.
    well_formed is False when a `)` closes nothing, a `(` is never closed, or a rule goes
    on after its parentheses close (`Bash(a)Bash(npx *)`, R45c) -- then the split cannot
    be trusted (a stray `(` swallows every rule after it, and a run-on rule hides the
    second glob inside the first one's parentheses)."""
    rules, depth, cur, well_formed, closed = [], 0, [], True, False
    for ch in allowed_tools_str or "":
        if (ch == "," or ch.isspace()) and depth == 0:
            rules.append("".join(cur))
            cur, closed = [], False
            continue
        if closed:
            well_formed = False  # text after the rule's parentheses closed
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth:
                depth -= 1
                closed = depth == 0
            else:
                well_formed = False
        cur.append(ch)
    rules.append("".join(cur))
    return [r.strip() for r in rules if r.strip()], well_formed and depth == 0


_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=\S*\Z")
_GLOB = re.compile(r"[*?\[]")
# Programs that run the command after them (their own options and, for timeout, a
# duration first): a rule naming one reaches whatever follows it.
_RUN_WRAPPERS = ("env", "uvx", "sudo", "doas", "command", "builtin", "exec", "nice",
                 "nohup", "time", "stdbuf", "xargs", "timeout")
# uv's options that take a value (global ones before `run`, and run's or uvx's own).
_UV_VALUE_OPTS = ("--directory", "--project", "--config-file", "--cache-dir", "--color",
                  "--python", "-p", "--with", "-w", "--with-editable",
                  "--with-requirements", "--from", "--env-file", "--index", "--index-url",
                  "--extra-index-url", "--extra", "--group", "--package",
                  "--allow-insecure-host", "--python-preference")
# Each wrapper's options that take a value: the word after one is never the program.
_WRAPPER_VALUE_OPTS = {
    "env": ("-u", "-C", "-S", "--unset", "--chdir", "--split-string"),
    "timeout": ("-s", "-k", "--signal", "--kill-after"),
    "nice": ("-n", "--adjustment"),
    "sudo": ("-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "--user", "--group",
             "--host", "--prompt", "--close-from", "--chdir", "--role", "--type",
             "--other-user"),
    "doas": ("-u", "-C"),
    "stdbuf": ("-i", "-o", "-e", "--input", "--output", "--error"),
    "xargs": ("-I", "-L", "-n", "-P", "-s", "-d", "-a", "-E", "--max-args", "--max-procs",
              "--max-lines", "--max-chars", "--delimiter", "--arg-file", "--replace",
              "--eof"),
    "time": ("-f", "-o", "--format", "--output"),
    "uvx": _UV_VALUE_OPTS,
}
_SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "fish")
_SHELL_VALUE_OPTS = ("-o", "-O", "+o", "+O")
_PYTHON = re.compile(r"(python(3(\.\S+)?)?|py)\Z")  # py: the Windows launcher, `py -3`
_FIND_EXEC = ("-exec", "-execdir", "-ok", "-okdir")
# Modules that run a script or code given to them: `python3 -m <one> *` runs anything.
_PYTHON_RUN_MODULES = ("pdb", "runpy", "cProfile", "profile", "trace", "timeit", "code")
# Words in a literal `python -c` program that let it run another command.
_PYTHON_RUN_WORDS = ("release", "subprocess", "system", "exec", "spawn", "popen", "runpy",
                     "__import__", "pty")


def _skip_options(rest, value_opts):
    """[remainder, ...]: `rest` (a wrapper's words) after its leading options. A known
    value option (`value_opts`) takes the word after it, unless its value is attached
    (`-oL`, `--user=bob`); an unknown option is read alone and also with the word after
    it -- but never when that would leave no plain word (no option, no glob) after it,
    since then the word it took was the program (`env -i pytest *`)."""
    out, todo = [], [list(rest)]
    while todo:
        r = todo.pop()
        if not r or not r[0].startswith("-") or r[0] == "-":
            out.append(r)
            continue
        o = r[0]
        if o == "--":
            out.append(r[1:])
        elif o in value_opts:
            todo.append(r[2:])
        else:
            todo.append(r[1:])
            attached = "=" in o or any(len(v) == 2 and o.startswith(v) for v in value_opts)
            if not attached and any(not w.startswith("-") and not _GLOB.search(w)
                                    for w in r[2:]):
                todo.append(r[2:])
    return out


def _literal_commands(text):
    """The commands a literal shell -c string runs: split on ; & | ` ( ) and $(, each
    piece stripped of quotes and whitespace."""
    return [p.strip().strip("'\"").strip() for p in re.split(r"\$\(|[;&|`()]+", text)
            if p.strip().strip("'\"").strip()]


def _rule_readings(pat):
    """Every way an agent may reach a Bash(...) pattern's program (fail closed): the
    pattern as written, and each reading reached by repeatedly dropping a leading
    NAME=value or a run-anything wrapper (_RUN_WRAPPERS, `uv run`, `uv tool run`, with
    uv's global options before them) with its options (_skip_options: a known value
    option takes its value; timeout then drops its duration), reducing an absolute or
    relative program path to its basename (`/usr/bin/python3` is python3), reading a
    versioned `python3.N` as python3, dropping python's flags (and the value of -X, -W
    or -Q), and expanding a `~/` or `$HOME/` word. A rule that runs any command reads as
    `*`: a shell (_SHELLS) given -c with a glob (or a shell glob that could be given
    -c), `eval`, `python -c` with a glob or a _PYTHON_RUN_WORDS word, `python -m` with a
    glob or a _PYTHON_RUN_MODULES module, `uv` with a glob that could be `uv run`, and
    find with -exec/-execdir/-ok/-okdir. A shell -c literal reads as the commands in it;
    `command -v`/`-V` only prints. `Bash(uv run *)` thus reads as `*`, and
    `Bash(/usr/bin/env python3 *)` as `python3 *`."""
    home = os.path.expanduser("~")
    out, todo = [], [pat]
    while todo:
        cur = todo.pop()
        if cur in out:
            continue
        out.append(cur)
        words = cur.split(" ")
        todo.append(" ".join(home + w[1:] if w.startswith("~/")
                             else home + w[5:] if w.startswith("$HOME/") else w
                             for w in words))
        head, rest = words[0], words[1:]
        if head == "eval" \
                or (head == "find" and (any(w in _FIND_EXEC for w in rest)
                                        or fnmatch.fnmatch("find . -exec x ;", cur))) \
                or (head in _SHELLS and fnmatch.fnmatch("%s -c x" % head, cur)) \
                or (head == "uv" and fnmatch.fnmatch("uv run x", cur)):
            todo.append("*")  # runs any command
        elif head in _SHELLS:
            i = 0
            while i < len(rest) and rest[i][:1] in ("-", "+") and rest[i] not in ("-", "--"):
                w = rest[i]
                if w in _SHELL_VALUE_OPTS:
                    i += 2
                    continue
                if not w.startswith("--") and "c" in w[1:]:
                    code = " ".join(rest[i + 1:])
                    todo.extend(["*"] if _GLOB.search(code) else _literal_commands(code))
                    break
                i += 1
        elif _ASSIGNMENT.match(head):
            todo.append(" ".join(rest))
        elif "/" in head and head.rsplit("/", 1)[1]:
            todo.append(" ".join([head.rsplit("/", 1)[1]] + rest))
        elif head == "uv":
            for r in _skip_options(rest, _UV_VALUE_OPTS):
                sub = r[1:] if r[:1] == ["run"] else r[2:] if r[:2] == ["tool", "run"] \
                    else None
                if sub is not None:
                    todo.extend(" ".join(s) for s in _skip_options(sub, _UV_VALUE_OPTS))
        elif head in _RUN_WRAPPERS:
            if head == "command" and any(w in ("-v", "-V") for w in rest
                                         if w.startswith("-")):
                continue  # command -v/-V only prints what a name is
            for r in _skip_options(rest, _WRAPPER_VALUE_OPTS.get(head, ())):
                todo.append(" ".join(r))
                if head == "timeout":
                    todo.append(" ".join(r[1:]))  # its duration
        elif _PYTHON.match(head):
            if re.match(r"python3\.\S+\Z", head):
                todo.append(" ".join(["python3"] + rest))
            i, stop = 0, None
            while stop is None and i < len(rest) and rest[i].startswith("-") \
                    and rest[i] not in ("-", "--"):
                w, j = rest[i], 1
                while not w.startswith("--") and j < len(w):
                    if w[j] == "c":
                        stop = ("c", w[j + 1:] or " ".join(rest[i + 1:]))
                        break
                    if w[j] == "m":
                        stop = ("m", w[j + 1:] or (rest[i + 1] if i + 1 < len(rest) else ""))
                        break
                    if w[j] in "XWQ":
                        i += 0 if w[j + 1:] else 1  # its value is the next word
                        break
                    j += 1
                i += 1
            if stop and stop[0] == "c":
                if _GLOB.search(stop[1]) or any(k in stop[1] for k in _PYTHON_RUN_WORDS):
                    todo.append("*")  # python -c runs any code
            elif stop:
                if _GLOB.search(stop[1]) or stop[1] in _PYTHON_RUN_MODULES:
                    todo.append("*")  # a module that runs any script
            elif i:
                todo.append(" ".join([head] + rest[i:]))
    return out


def allowlist_match(allowed_tools_str, argv):
    """The rule of a Claude Code --allowedTools value that would let a headless agent run
    argv without a prompt (the whole value when it is malformed), or None. Rules split on
    commas and whitespace outside parentheses; runs of whitespace in a pattern or a
    command compare as one space; `Bash` and `Bash(*)` match every command;
    `Bash(<glob>)` is matched with fnmatch against shlex.join(argv) -- and, failing
    closed, against " ".join(argv) and both with argv[0] reduced to its basename, since
    an agent may type the command either way; the legacy `Bash(<prefix>:*)` form is a
    prefix match on those same strings (the prefix may itself be a glob: fnmatch against
    prefix + "*"), and is also read as `Bash(<prefix> *)`. Each pattern is tried in every
    reading _rule_readings gives (wrappers such as env and uv run dropped, an absolute
    or versioned interpreter reduced to its name, `~/` expanded). Other tools never
    match. A malformed list fails CLOSED (R29) and counts as matching: unbalanced
    parentheses anywhere, a rule that runs on after its parentheses close (R45c), or a
    rule that starts with the word `Bash` but is not exactly `Bash` or `Bash(...)` -- we
    cannot tell what Claude Code would make of it. (A longer tool name such as
    BashOutput is another tool, not a malformed Bash rule.) Shared with
    spec-first-planning's write_grant.py (Task 7), which copies it: keep the two in
    step."""
    def norm(text):
        return " ".join(text.split())  # runs of whitespace compare as one space
    argv = list(argv)
    forms = {shlex.join(argv), " ".join(argv)}
    if argv:
        short = [os.path.basename(argv[0])] + argv[1:]
        forms |= {shlex.join(short), " ".join(short)}
    forms |= {norm(f) for f in forms}
    rules, well_formed = _split_rules(allowed_tools_str)
    if not well_formed:
        return allowed_tools_str
    for rule in rules:
        if rule in ("Bash", "Bash(*)"):
            return rule
        m = re.match(r"^Bash\((.*)\)\Z", rule, re.S)
        if not m:
            if re.match(r"^Bash(?![A-Za-z0-9_])", rule):
                return rule  # Bash-something we cannot parse: fail closed
            continue
        pat = norm(m.group(1))
        if pat.endswith(":*"):  # `prefix:*`: the prefix is itself a glob
            prefix = pat[:-2]
            for body in _rule_readings(prefix):  # Bash(*:*) and Bash(npx *:*) match too
                if any(f.startswith(body) or fnmatch.fnmatch(f, body + "*") for f in forms):
                    return rule
            pat = norm(prefix + " *")  # and read as `prefix *` (Bash(bash:*) is bash *)
        if any(fnmatch.fnmatch(f, body) for body in _rule_readings(pat) for f in forms):
            return rule
    return None


def allowlist_matches(allowed_tools_str, argv):
    """True when allowlist_match finds a rule that lets a headless agent run argv."""
    return allowlist_match(allowed_tools_str, argv) is not None


def agent_cmd_exposing_rule(agent_cmd, argv):
    """What in a re-entry agent_cmd would let its headless agent run argv unprompted, or
    None: the --allowedTools (or --allowed-tools) rule that matches argv
    (allowlist_match) -- the value is `--flag=value`, or every argument after the flag up
    to the next option, since Claude Code takes the list as several arguments too -- or
    the flag that bypasses permission prompts altogether (--dangerously-skip-permissions,
    --permission-mode bypassPermissions)."""
    if not isinstance(agent_cmd, list):
        return None
    values = []
    i = 0
    while i < len(agent_cmd):
        a = agent_cmd[i] if isinstance(agent_cmd[i], str) else ""
        if a == "--dangerously-skip-permissions" or a == "--permission-mode=bypassPermissions":
            return a
        if a == "--permission-mode" and i + 1 < len(agent_cmd) \
                and agent_cmd[i + 1] == "bypassPermissions":
            return "--permission-mode bypassPermissions"
        flag, eq, val = a.partition("=")
        if flag in ALLOWED_TOOLS_FLAGS:
            if eq:
                values.append(val)
            else:
                j = i + 1
                while j < len(agent_cmd) and isinstance(agent_cmd[j], str) \
                        and not agent_cmd[j].startswith("-"):
                    values.append(agent_cmd[j])
                    j += 1
                i = j
                continue
        i += 1
    for v in values:
        rule = allowlist_match(v, argv)
        if rule is not None:
            return rule
    return None


def agent_cmd_exposes(agent_cmd, argv):
    """True when agent_cmd_exposing_rule finds what lets the agent run argv."""
    return agent_cmd_exposing_rule(agent_cmd, argv) is not None


# R43: release.py's own production commands. An allowlist that lets a headless agent run
# `python3 <...>/release.py deploy --approved-by ...` reaches production as surely as one
# that reaches the recipe's deploy_prod: the agent could forge the yes. Each spelling an
# allowlist author may glob on: the path the caller knows, plus generic ones (bare, the
# skill-relative assets/ path, the $SKILL_DIR form the SKILL writes (bare and in the
# double quotes it is typed with), and an absolute
# install path that a `*/release.py` glob or a `python3 *` rule matches).
RELEASE_TOOL_PATHS = ("release.py", "assets/release.py", "$SKILL_DIR/assets/release.py",
                      '"$SKILL_DIR/assets/release.py"',
                      "/skills/release-conductor/assets/release.py", "./release.py",
                      "~/.claude/skills/release-conductor/assets/release.py",
                      "~/.agents/skills/release-conductor/assets/release.py")
RELEASE_PROD_COMMANDS = ("deploy", "rollback", "abandon")
# Each interpreter spelling an agent may type before release.py (an empty one runs the
# script by its shebang). _rule_readings covers more (python3.N, env options).
RELEASE_TOOL_INTERPRETERS = (("python3",), ("python",), ("py",), ("py", "-3"),
                             ("/usr/bin/python3",),
                             ("/usr/local/bin/python3",), ("env", "python3"),
                             ("/usr/bin/env", "python3"), ("uv", "run", "python"),
                             ("uv", "run"), ("uvx", "python"), ())


def release_tool_argvs(release_paths):
    """[argv, ...]: every interpreter spelling (RELEASE_TOOL_INTERPRETERS, then this one)
    x every spelling of release.py (`release_paths` first, each also in its `~/` form,
    then RELEASE_TOOL_PATHS) x each production command (deploy, rollback, abandon), bare
    and with the arguments a real call carries."""
    home = os.path.expanduser("~")
    paths = [p for p in release_paths if p]
    paths += ["~" + p[len(home):] for p in paths if p.startswith(home + "/")]
    paths += [p for p in RELEASE_TOOL_PATHS if p not in paths]
    pys = list(RELEASE_TOOL_INTERPRETERS) + ([(sys.executable,)] if sys.executable else [])
    out = []
    for py in pys:
        for path in paths:
            for cmd in RELEASE_PROD_COMMANDS:
                out.append(list(py) + [path, cmd])
                out.append(list(py) + [path, cmd, "--root", ".", "--approved-by", "human"])
    return out


RELEASE_RECIPE_REL = ".release/recipe.json"
_EXPAND_TOKEN = re.compile(r"\{(version|commit|env)\}")
# version/commit/env placeholders: a real release's values aren't known yet when a grant
# is written, so a fixed, glob-safe stand-in is substituted instead. Mirrors release.py's
# `expand` (~line 342) for just this token set, narrowly, rather than importing it.
_PLACEHOLDER_VALUES = {"version": "0.0.0", "commit": "0" * 40, "env": "production"}


def _expand_placeholder(argv):
    """argv with every {version}/{commit}/{env} token replaced by _PLACEHOLDER_VALUES."""
    return [_EXPAND_TOKEN.sub(lambda m: _PLACEHOLDER_VALUES[m.group(1)], a) for a in argv]


def _production_argvs(root):
    """[argv, ...] write_grant must refuse an exposing re-entry allowlist against: the
    repo's .release/recipe.json (release-conductor, design spec D10) `deploy_prod` and
    `rollback` argv (and release.py's own deploy/rollback/abandon, R43), each recipe argv
    checked both as the raw template (an allowlist could glob on
    the literal {version}/{commit}/{env} braces) and with those tokens expanded to a
    fixed placeholder (_expand_placeholder) -- so either spelling an allowlist author
    might have used is caught (R29's fail-closed spirit in release.py). None when there
    is no recipe file: a repo without release-conductor has nothing to check.

    Raises GrantRefused when the recipe exists but cannot be read, is not valid JSON, or
    does not carry a well-formed deploy_prod/rollback argv list -- fail closed rather
    than silently treat an unreadable recipe as "nothing to check"."""
    path = os.path.join(root, *RELEASE_RECIPE_REL.split("/"))
    if not os.path.lexists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise GrantRefused("cannot read %s: %s" % (RELEASE_RECIPE_REL, exc))
    try:
        recipe = json.loads(raw)
    except ValueError as exc:
        raise GrantRefused("%s is not valid JSON: %s" % (RELEASE_RECIPE_REL, exc))
    if not isinstance(recipe, dict):
        raise GrantRefused("%s must be a JSON object" % RELEASE_RECIPE_REL)
    argvs = []
    for key in ("deploy_prod", "rollback"):
        argv = recipe.get(key)
        if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
            raise GrantRefused("%s's %r must be a non-empty list of strings to check the "
                               "production allowlist against" % (RELEASE_RECIPE_REL, key))
        argvs.append(argv)
        argvs.append(_expand_placeholder(argv))
    # R43: release.py's own deploy/rollback/abandon reach production too. Its path is known
    # when release-conductor is installed beside this skill; the generic spellings in
    # release_tool_argvs catch `Bash(python3 *)` and `*/release.py` globs either way.
    argvs.extend(release_tool_argvs(_release_py_paths()))
    return argvs


def _release_py_paths():
    """[path] of release-conductor's release.py when it is installed beside this skill
    (skills install as sibling directories), else []."""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(os.path.dirname(os.path.dirname(here)), "release-conductor",
                        "assets", "release.py")
    return [path] if os.path.isfile(path) else []


def _check_production_allowlist(root, answers):
    """Refuse when answers.reentry.agent_cmd would let the unattended agent it
    reinstalls run the repo's production deploy or rollback (design spec D10): a release
    grant is written only by `release prep`, with the human present, so an unattended
    interview's own re-entry grant must never reach production by way of its allowlist.
    A no-op when answers carries no reentry.agent_cmd: there is then no allowlist of this
    grant's own to check (release prep's own grant, written separately, is covered by
    release.py's own refusal at stage/deploy time)."""
    reentry = answers.get("reentry")
    cmds = [("answers.reentry.agent_cmd",
             reentry.get("agent_cmd") if isinstance(reentry, dict) else None),
            ("answers.planner", answers.get("planner"))]  # a pipeline grant's planner
    cmds = [(name, c) for name, c in cmds if isinstance(c, list)]
    if not cmds:
        return
    argvs = _production_argvs(root)
    if not argvs:
        return
    for name, agent_cmd in cmds:
        for argv in argvs:
            rule = agent_cmd_exposing_rule(agent_cmd, argv)
            if rule is not None:
                raise GrantRefused(
                    "%s's allowlist would let an unattended agent run "
                    "the repo's production deploy or rollback (%s) through rule `%s`; narrow "
                    "that rule. The release grant itself is written only by `release prep`, "
                    "with the human present" % (name, RELEASE_RECIPE_REL, rule))


def _check_accepted_by(accepted_by):
    if not (isinstance(accepted_by, str) and accepted_by.strip()):
        raise GrantRefused("--accepted-by must name the human who said yes")
    if any(unicodedata.category(c)[0] == "C" for c in accepted_by):
        raise GrantRefused("--accepted-by must not contain control characters")
    if accepted_by.strip().lower().startswith("agent:"):
        raise GrantRefused("--accepted-by must be the name the human gave, never agent:<id>: "
                           "a grant is a human's recorded yes, and an agent cannot say it")


def _validate_plan(contract_check, root, spec_rel, spec_path, plan_rel):
    """--plan must be a fresh task-plan/v1 envelope pinning exactly this spec (design spec
    §1: the grant's subjects are the spec and "the task-plan envelope it was approved
    for"). Each check's failure message says which of those five things is wrong."""
    plan_path = os.path.join(root, *plan_rel.split("/"))
    plan_st, errs = contract_check.load_envelope(plan_path)
    if errs:
        raise GrantRefused("--plan %s: %s" % (plan_rel, errs[0][1]))
    plan_viol = contract_check.check_statement(plan_st)
    if plan_viol:
        raise GrantRefused("--plan %s fails the reference checker: C%d: %s"
                           % ((plan_rel,) + plan_viol[0]))
    if plan_st.get("predicateType") != spec_to_tasks.TASK_PLAN_KIND:
        raise GrantRefused("--plan %s is not a task-plan/v1 envelope (predicateType %r)"
                           % (plan_rel, plan_st.get("predicateType")))
    plan_spec = _norm_rel(plan_st["predicate"]["payload"].get("spec"))
    if plan_spec != _norm_rel(spec_rel):
        raise GrantRefused("--plan %s was derived from %r, not %r"
                           % (plan_rel, plan_spec, spec_rel))
    spec_subject = next((s for s in plan_st.get("subject", [])
                         if _norm_rel(s.get("name")) == _norm_rel(spec_rel)), None)
    if spec_subject is None:
        raise GrantRefused("--plan %s does not pin the spec %s" % (plan_rel, spec_rel))
    if (spec_subject.get("digest") or {}).get("sha256") != contract_check.sha256_file(spec_path):
        raise GrantRefused("--plan %s is stale: its digest for %s does not match the file "
                           "on disk" % (plan_rel, spec_rel))
    stale = contract_check.stale_names(root, plan_st.get("subject"))
    if stale:
        raise GrantRefused("--plan %s is stale: %s changed since the plan was written"
                           % (plan_rel, ", ".join(stale)))


def load_ontology(root, given):
    """(durable, shown) for --ontology: durable is spec_lint.load_ontology_file()'s result
    for the file `given` names (a relative path is resolved against root), and shown is the
    path to record in the grant (root-relative when the file is inside root). Raises
    GrantRefused when the file cannot be read, so a bad path never falls back to a lint
    without the durable ontology."""
    path = given if os.path.isabs(given) else os.path.join(root, given)
    try:
        durable = spec_lint.load_ontology_file(path)
    except (OSError, UnicodeDecodeError) as exc:
        raise GrantRefused("cannot read --ontology file %s: %s — pass the path of a readable "
                           "UTF-8 ontology file (the repo's docs/ontology.md), relative to "
                           "--root or absolute" % (given, exc))
    shown = _contained_rel(root, os.path.realpath(root), given) or path
    return durable, shown


def stale_installed(spec_path):
    """The STALE lines spec_lint.py --unattended fails on for the spec at spec_path: one
    per installed skill older than the default branch (installed_check.check). spec_lint.lint()
    does not run that check (only spec_lint's CLI does), so the grant writers call it here.
    spec_lint.installed_skill_findings imports installed_check tolerantly: a copy of these
    tools without installed_check.py beside them gets no STALE line, never a crash. A
    current copy, or an unknown comparison (no default-branch ref, a version that does not
    parse, SPEC_LINT_SKILL_ROOTS empty), gives no line, so the grant is written as before."""
    return list(spec_lint.installed_skill_findings(spec_path)["stale"])


def build_grant(root, spec_rel, plan_rel, answers, accepted_by, now=None, ontology=None,
                workflow=None):
    """Build (but do not write) the autonomy-grant/v1 statement.

    Raises GrantRefused when: an answers key is unrecognised or malformed,
    answers.release_defaults is not exactly {bump, grant_staging, grant_tag} well shaped,
    answers.reentry.agent_cmd's allowlist would reach the repo's .release/recipe.json
    deploy_prod or rollback, --accepted-by is blank or carries a control character,
    expires_at is not a valid RFC 3339 timestamp in the future, the spec cannot be read or
    is not decision-closed, an installed skill is older than the default branch (the
    STALE lines of spec_lint.py --unattended, see stale_installed), --plan is not a fresh
    task-plan/v1 envelope for exactly this
    spec, or the resulting statement fails contract_check's structural (C3-C6) or
    grant-specific (C10) checks — including the 7-day lifetime cap, which
    grant_violations enforces.

    ontology is None, or the --ontology path (absolute, or relative to root): the durable
    ontology the spec's USE bullets import from. It is passed to spec_lint.lint, and the
    grant-accepted assertion's command records it.
    """
    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)

    _check_unknown_keys(answers)
    _check_answer_shapes(contract_check, answers)
    _check_release_defaults(answers)
    _check_production_allowlist(root, answers)
    _check_accepted_by(accepted_by)

    now = now or contract_check.utc_now()
    expires = _parse_rfc3339(contract_check, answers.get("expires_at"))
    if expires is None:
        raise GrantRefused("expires_at must be RFC 3339 UTC (YYYY-MM-DDThh:mm:ssZ)")
    if expires <= now:
        raise GrantRefused("expires_at must be in the future")
    durable, onto_shown = load_ontology(root, ontology) if ontology else (None, None)

    spec_path = os.path.join(root, *spec_rel.split("/"))
    try:
        with open(spec_path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise GrantRefused("cannot read --spec %s: %s" % (spec_rel, exc))
    issues = spec_lint.lint(text, mode="unattended", durable=durable)
    if issues:
        raise GrantRefused("spec is not decision-closed: " + issues[0])
    stale = stale_installed(spec_path)
    if stale:
        raise GrantRefused("an installed skill is older than the repository's default "
                           "branch, so spec_lint.py --unattended refuses this spec; "
                           "reinstall it and run write_grant again\n" + "\n".join(stale))

    _validate_plan(contract_check, root, spec_rel, spec_path, plan_rel)

    spec = spec_lint.parse_spec(text)
    reentry = answers.get("reentry")
    payload = {
        "scope": {"repo": ".", "branch_pattern": answers["branch_pattern"]},
        "decisions": [{"id": d["id"], "question": d["question"], "answer": d["answer"],
                       "source": d["source"]} for d in spec["decisions"]],
        "defaults": answers.get("defaults", []),
        "gate_policy": answers["gate_policy"],
        "budget": answers.get("budget", {}),
        "stop_on": answers.get("stop_on", []),
        "expires_at": answers["expires_at"],
        "system_one": answers.get("system_one", {"allowed": False}),
        "revoked": False,
        **({"reentry": dict(contract_check.REENTRY_DEFAULTS, **reentry)} if reentry else {}),
        **({"release_defaults": answers["release_defaults"]}
           if "release_defaults" in answers else {}),
        **({"workflow": workflow} if workflow else {}),
        # R19: the human's yes covers these records; a later one is workflow-tampered
        **({"workflow_waivers": [r for r in workflow.get("human_records") or []
                                 if r.get("kind") == "waive"],
            "workflow_attestations": [r for r in workflow.get("human_records") or []
                                      if r.get("kind") == "attest"],
            "workflow_approvals": [r for r in workflow.get("human_records") or []
                                   if r.get("kind") == "approve-commands"]}
           if workflow else {}),
    }
    accepted = {"test": "grant-accepted", "assertedBy": {"human": accepted_by.strip()},
                "result": {"outcome": "passed"},
                "command": ["{python}", "{skill_dir:spec-first-planning}/assets/spec_lint.py",
                            "--unattended"]
                           + (["--ontology", onto_shown] if onto_shown else []) + [spec_rel],
                "subject": [contract_check.pin(root, spec_rel)]}
    st = contract_check.build_statement(contract_check.GRANT_KIND, "spec-first-planning",
                                        spec_to_tasks.SKILL_VERSION, root, [spec_rel, plan_rel],
                                        payload, [accepted], now=now)
    viol = ["C%d: %s" % v for v in contract_check.check_statement(st)] \
        or contract_check.grant_violations(st)
    if viol:
        raise GrantRefused(viol[0])
    return st


# ── --pipeline: the standing pipeline grant (pipeline-grant/v1, skill-contract SPEC) ─────
# The validation is the reference checker's own (check_statement, then
# pipeline_grant_violations, then the "expired" answer check-pipeline-grant gives), so this
# writer refuses what check-pipeline-grant would refuse and keeps no second rule list.
PIPELINE_ANSWER_KEYS = frozenset({
    "branch_pattern", "gate_policy", "expires_at", "caps", "budget", "stop_on", "reentry",
    "planner", "pick_policy_path", "allowlist_path",
})
PICK_POLICY_REL = ".intake/pick-policy.json"      # ops-intake's registered pick policy
ALLOWLIST_REL = ".factory/check-commands.txt"     # the owner's committed command allowlist
PIPELINE_GRANT_EXCLUDE = ".skill-contract/envelopes/pipeline-grant-v1-*"


def _pinned_rel(root, answers, key, default):
    """The root-relative path answers[key] (or `default`) names, refused when it is not a
    safe relative path, resolves outside root, or is not a readable file."""
    rel = answers.get(key, default)
    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)
    if not contract_check.safe_path(rel):
        raise GrantRefused("answers.%s must be a relative path inside --root" % key)
    root_real = os.path.realpath(root)
    if _contained_rel(root, root_real, rel) is None:
        raise GrantRefused("answers.%s %s resolves outside --root" % (key, rel))
    if not os.path.isfile(os.path.join(root, *rel.split("/"))):
        raise GrantRefused("%s does not exist: the pipeline grant pins it by sha256" % rel)
    return rel


def build_pipeline_grant(root, answers, accepted_by, now=None):
    """Build (but do not write) a pipeline-grant/v1 statement.

    Its subjects pin the pick policy (default .intake/pick-policy.json) and the command
    allowlist (default .factory/check-commands.txt); answers.pick_policy_path and
    answers.allowlist_path override them. Raises GrantRefused when an answers key is
    unknown, --accepted-by is blank, a pinned file is missing or outside --root, the
    re-entry allowlist reaches production (as for an autonomy grant), or the statement
    fails check_statement (C3-C6) or pipeline_grant_violations (C10), or is already
    expired."""
    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)

    unknown = sorted(k for k in answers if k not in PIPELINE_ANSWER_KEYS)
    if unknown:
        note = " (A8: grants are never signed)" if unknown[0] == "require_signature" else ""
        raise GrantRefused("unknown answer key %r for --pipeline%s" % (unknown[0], note))
    _check_accepted_by(accepted_by)
    _check_production_allowlist(root, answers)
    pick_rel = _pinned_rel(root, answers, "pick_policy_path", PICK_POLICY_REL)
    allow_rel = _pinned_rel(root, answers, "allowlist_path", ALLOWLIST_REL)

    now = now or contract_check.utc_now()
    reentry = answers.get("reentry")
    payload = {
        "scope": {"repo": ".", "branch_pattern": answers.get("branch_pattern")},
        "gate_policy": answers.get("gate_policy"),
        "caps": answers.get("caps"),
        "pick_policy": {"path": pick_rel,
                        "sha256": contract_check.sha256_file(
                            os.path.join(root, *pick_rel.split("/")))},
        "allowlist": {"path": allow_rel,
                      "sha256": contract_check.sha256_file(
                          os.path.join(root, *allow_rel.split("/")))},
        "budget": answers.get("budget", {}),
        "stop_on": answers.get("stop_on", []),
        "expires_at": answers.get("expires_at"),
        "revoked": False,
    }
    if reentry is not None:
        payload["reentry"] = (dict(contract_check.REENTRY_DEFAULTS, **reentry)
                              if isinstance(reentry, dict) else reentry)
    if "planner" in answers:  # pipeline_grant_violations checks it (planner_problems)
        payload["planner"] = answers["planner"]
    accepted = {"test": "grant-accepted", "assertedBy": {"human": accepted_by.strip()},
                "result": {"outcome": "passed"},
                "command": ["{python}", "{skill_dir:spec-first-planning}/assets/contract_check.py",
                            "check-pipeline-grant", "--root", "."],
                "subject": [contract_check.pin(root, pick_rel),
                            contract_check.pin(root, allow_rel)]}
    st = contract_check.build_statement(contract_check.PIPELINE_GRANT_KIND,
                                        "spec-first-planning", spec_to_tasks.SKILL_VERSION,
                                        root, [pick_rel, allow_rel], payload, [accepted], now=now)
    viol = ["C%d: %s" % v for v in contract_check.check_statement(st)] \
        or ["C10: %s" % v for v in contract_check.pipeline_grant_violations(st)]
    if viol:
        raise GrantRefused(viol[0])
    if contract_check._parse_time(payload["expires_at"]) <= now:
        raise GrantRefused("expires_at must be in the future (check-pipeline-grant answers "
                           "ASK expired)")
    return st


def _revoke_lines(root, grant_id):
    """The two revoke commands to show the user: this grant alone, and the kill switch."""
    cc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contract_check.py")
    base = ["python3", cc, "revoke-grant", "--root", root]
    return ["REVOKE: %s" % shlex.join(base + ["--id", grant_id]),
            "KILL-SWITCH: %s" % shlex.join(base)]


def main_pipeline(argv):
    """`write_grant.py --pipeline`: write a pipeline-grant/v1 after the user says yes."""
    ap = argparse.ArgumentParser(prog="write_grant.py --pipeline",
                                 description="build the pipeline-grant/v1 envelope after the "
                                             "user says yes")
    ap.add_argument("--pipeline", action="store_true", required=True)
    ap.add_argument("--root", required=True, help="repo root")
    ap.add_argument("--answers", required=True, help="path to a JSON file of answers")
    ap.add_argument("--accepted-by", required=True, dest="accepted_by",
                    help="the human who said yes")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return exc.code if exc.code else 0
    root = os.path.abspath(a.root)
    try:
        with open(a.answers, encoding="utf-8") as f:
            answers = json.load(f)
    except (OSError, ValueError) as exc:
        print(PIPELINE_USAGE, file=sys.stderr)
        print("usage: cannot read --answers %s: %s" % (a.answers, exc), file=sys.stderr)
        return 2
    if not isinstance(answers, dict):
        print(PIPELINE_USAGE, file=sys.stderr)
        print("usage: --answers must be a JSON object", file=sys.stderr)
        return 2
    try:
        st = build_pipeline_grant(root, answers, a.accepted_by)
    except GrantRefused as exc:
        print("REFUSED: %s" % exc)
        return 1

    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)
    try:
        path = contract_check.write_envelope(root, st)
    except (OSError, ValueError) as exc:
        print("REFUSED: cannot write the envelope: %s" % exc)
        return 1
    try:
        excluded = exclude_grants(root, PIPELINE_GRANT_EXCLUDE)
    except (OSError, UnicodeDecodeError) as exc:
        print("WARNING: could not add %s to .git/info/exclude (%s); do not commit the grant: "
              "check-pipeline-grant treats a tracked grant as covering nothing"
              % (PIPELINE_GRANT_EXCLUDE, exc))
    else:
        if excluded:
            print("NOTE: the grant is yours alone and is kept out of commits "
                  "(.git/info/exclude lists %s)" % PIPELINE_GRANT_EXCLUDE)
    for line in _revoke_lines(root, st["predicate"]["id"]):
        print(line)
    print("GRANT: %s" % path)
    return 0


# ── --under-pipeline: a per-plan grant derived from a pipeline grant (R4) ───────────────
RUN_RESULT_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/run-result/v1"
IDEA_BRIEF_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/idea-brief/v1"
INTAKE_LOG_REL = ".skill-contract/intake/intake-log.jsonl"   # ops-intake's append-only log
IDEA_ENVELOPES_REL = ".skill-contract/ideas/envelopes"       # idea-validation's handoffs
POLICY_BY = "policy:"  # ops-intake's `by` for an autopick: policy:<registered sha256>
UNDER_PIPELINE_USAGE = ("usage: write_grant.py --under-pipeline <pipeline grant id or path> "
                        "--root DIR --plan PLAN_ENVELOPE_PATH")


def _pipeline_id(contract_check, root, ref):
    """The pipeline grant id that `ref` names: an envelope id, or the path of
    <root>/.skill-contract/envelopes/<id>.json."""
    if isinstance(ref, str) and contract_check.ID_RE.match(ref):
        return ref
    name = os.path.basename(ref or "")
    gid = name[:-len(".json")] if name.endswith(".json") else ""
    if not contract_check.ID_RE.match(gid) or os.path.realpath(ref) != os.path.realpath(
            os.path.join(contract_check.envelope_dir(root), name)):
        raise GrantRefused("%s does not name a pipeline grant in %s"
                           % (ref, contract_check.envelope_dir(root)))
    return gid


def _autopicked(root, item_id, policy_sha):
    """True when the latest `pick` of item_id in the intake log has `by` equal to
    policy:<policy_sha>. Fails closed: an unreadable log, or a line that is not a JSON
    object, raises GrantRefused, since a torn line could hide a later hand pick."""
    path = os.path.join(root, *INTAKE_LOG_REL.split("/"))
    by = None
    try:
        with open(path, "rb") as f:
            for no, raw in enumerate(f, 1):
                try:
                    rec = json.loads(raw.decode("utf-8"))
                except ValueError:
                    raise GrantRefused("%s line %d is not JSON" % (INTAKE_LOG_REL, no))
                if not isinstance(rec, dict):
                    raise GrantRefused("%s line %d is not an intake log record"
                                       % (INTAKE_LOG_REL, no))
                if rec.get("event") == "pick" and rec.get("id") == item_id:
                    by = rec.get("by")
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise GrantRefused("cannot read %s: %s" % (INTAKE_LOG_REL, exc))
    return by == POLICY_BY + policy_sha


def _go_idea(contract_check, root, slug):
    """True when an idea-brief/v1 envelope for `slug` with a go decision exists under
    .skill-contract/ideas/envelopes/ (idea_request.payload_of judges it). Fails closed: a
    file in that directory that cannot be read raises GrantRefused."""
    import idea_request  # noqa: E402  (beside this script)
    d = os.path.join(root, *IDEA_ENVELOPES_REL.split("/"))
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise GrantRefused("cannot read %s: %s" % (IDEA_ENVELOPES_REL, exc))
    for n in names:
        st, err = contract_check.load_envelope(os.path.join(d, n))
        if err:
            raise GrantRefused("cannot read %s/%s: %s" % (IDEA_ENVELOPES_REL, n, err[0][1]))
        if not isinstance(st, dict) or st.get("predicateType") != IDEA_BRIEF_KIND:
            continue
        if (st.get("predicate") or {}).get("payload", {}).get("slug") != slug:
            continue
        try:
            idea_request.payload_of(st)
        except idea_request.Refused:
            continue
        return True
    return False


def _check_origin(contract_check, root, plan_payload, policy_sha):
    """R4: the plan came from an autopicked intake item or a go idea."""
    items = plan_payload.get("intake_items") or []
    ideas = plan_payload.get("ideas") or []
    if not items and not ideas:
        raise GrantRefused("the plan names no intake item and no idea: a hand-written plan "
                           "waits for the owner")
    for item in items:
        if not _autopicked(root, item, policy_sha):
            raise GrantRefused("intake item %s was not picked by the pipeline's pick policy "
                               "(policy:%s): it waits for the owner" % (item, policy_sha))
    for slug in ideas:
        if not _go_idea(contract_check, root, slug):
            raise GrantRefused("idea %s has no go handoff (idea-brief/v1): it waits for the "
                               "owner" % slug)


def _check_plan_allowlist(root, plan_payload, allow_rel):
    """Every verify command of the plan matches the allowlist (allowlist.py, through
    spec_to_tasks.allowlist_lines). A lint failure or a step with no command refuses."""
    import allowlist  # noqa: E402  (beside this script)
    try:
        patterns, problems = allowlist.load(os.path.join(root, *allow_rel.split("/")))
    except (OSError, UnicodeDecodeError) as exc:
        raise GrantRefused("cannot read the allowlist %s: %s" % (allow_rel, exc))
    if problems:
        raise GrantRefused("the allowlist %s fails its lint (line %d: %s)"
                           % ((allow_rel,) + tuple(problems[0])))
    tasks = plan_payload.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise GrantRefused("the plan has no tasks")
    plan = {"tasks": [{"id": t.get("id"),
                       "_verify_cmds": [v.get("command") if isinstance(v, dict) else None
                                        for v in t.get("verify") or [None]]}
                      for t in tasks if isinstance(t, dict)]}
    if len(plan["tasks"]) != len(tasks):
        raise GrantRefused("the plan has a malformed task")
    for t in plan["tasks"]:
        t["_verify_cmds"] = [c if isinstance(c, list) and all(isinstance(a, str) for a in c)
                             and c else None for c in t["_verify_cmds"]]
    lines, ok = spec_to_tasks.allowlist_lines(plan, patterns)
    if not ok:
        bad = next(ln for ln in lines if ln.startswith("ALLOWLIST: fail"))
        raise GrantRefused("a check command is not on the allowlist (%s); the plan waits for "
                           "the owner's read" % bad)


def pipeline_cap_counts(contract_check, root, pipeline_id, now):
    """Count what the pipeline caps limit, from <root>/.skill-contract/envelopes/:
    {"date": today (UTC), "max_plans_per_day": grants derived from pipeline_id on that
    date, "max_open_runs": derived grants with no run-result/v1 yet, "derived": the ids of
    every grant derived from pipeline_id}. The one counter for --under-pipeline and
    --pipeline-caps (factory-pipeline's tick). Fails closed: an envelope that cannot be
    read raises GrantRefused."""
    d = contract_check.envelope_dir(root)
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    except FileNotFoundError:
        names = []
    except OSError as exc:
        raise GrantRefused("cannot read %s: %s" % (d, exc))
    derived, closed = [], set()
    for n in names:
        st, err = contract_check.load_envelope(os.path.join(d, n))
        if err or not isinstance(st, dict) or not isinstance(st.get("predicate"), dict):
            raise GrantRefused("cannot read envelope %s, so the caps cannot be counted" % n)
        pred = st["predicate"]
        payload = pred.get("payload") if isinstance(pred.get("payload"), dict) else {}
        if st.get("predicateType") == RUN_RESULT_KIND:
            g = payload.get("grant")
            if not (isinstance(g, dict) and isinstance(g.get("id"), str)):
                raise GrantRefused("run result %s names no grant id" % n)
            closed.add(g["id"])
        elif st.get("predicateType") == contract_check.GRANT_KIND \
                and pred.get("wasRevisionOf") is None:
            df = payload.get("derived_from")
            if isinstance(df, dict) and df.get("id") == pipeline_id:
                at = pred.get("generatedAtTime")
                if not (isinstance(at, str) and contract_check.TIME_RE.match(at)):
                    raise GrantRefused("derived grant %s has no valid generatedAtTime" % n)
                derived.append((pred.get("id"), at))
    today = now.strftime("%Y-%m-%d")
    return {"date": today,
            "max_plans_per_day": sum(1 for _, at in derived if at[:10] == today),
            "max_open_runs": sum(1 for gid, _ in derived if gid not in closed),
            "derived": [gid for gid, _ in derived]}


def _check_caps(contract_check, root, pipeline_id, caps, now):
    """max_plans_per_day (derived grants dated today, UTC) and max_open_runs (derived grants
    with no run-result/v1 yet). Fails closed: an envelope that cannot be read refuses."""
    counts = pipeline_cap_counts(contract_check, root, pipeline_id, now)
    today = counts["date"]
    per_day = counts["max_plans_per_day"]
    if per_day >= caps["max_plans_per_day"]:
        raise GrantRefused("max_plans_per_day reached: %d of %d plans derived on %s"
                           % (per_day, caps["max_plans_per_day"], today))
    open_runs = counts["max_open_runs"]
    if open_runs >= caps["max_open_runs"]:
        raise GrantRefused("max_open_runs reached: %d of %d runs are open"
                           % (open_runs, caps["max_open_runs"]))


def build_derived_grant(root, pipeline_ref, plan_rel, now=None, ontology=None):
    """Build (but do not write) an autonomy-grant/v1 derived from a pipeline grant (R4).
    Raises GrantRefused on any rule the module docstring lists for --under-pipeline.
    ontology is None or the --ontology path, passed to the spec lint as in build_grant."""
    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)

    now = now or contract_check.utc_now()
    durable = load_ontology(root, ontology)[0] if ontology else None
    pid = _pipeline_id(contract_check, root, pipeline_ref)
    rep = contract_check.check_pipeline_grant(root, grant_id=pid, now=now)
    if rep["status"] != "VALID":
        raise GrantRefused("the pipeline grant %s is %s (%s)"
                           % (pid, rep["status"], rep["reason"] or "; ".join(rep["violations"])))
    pipe_path = rep["path"]
    pst, err = contract_check.load_envelope(pipe_path)
    if err:
        raise GrantRefused("cannot read the pipeline grant %s: %s" % (pid, err[0][1]))
    pp = pst["predicate"]["payload"]
    allow_rel = pp["allowlist"]["path"]
    try:
        allow_sha = contract_check.sha256_file(os.path.join(root, *allow_rel.split("/")))
    except OSError as exc:
        raise GrantRefused("cannot read the allowlist %s: %s" % (allow_rel, exc))
    if allow_sha != pp["allowlist"]["sha256"]:
        raise GrantRefused("the allowlist %s changed since the pipeline grant pinned it"
                           % allow_rel)

    plan_path = os.path.join(root, *plan_rel.split("/"))
    plan_st, errs = contract_check.load_envelope(plan_path)
    if errs:
        raise GrantRefused("--plan %s: %s" % (plan_rel, errs[0][1]))
    if contract_check.check_statement(plan_st) \
            or plan_st.get("predicateType") != spec_to_tasks.TASK_PLAN_KIND:
        raise GrantRefused("--plan %s is not a valid task-plan/v1 envelope" % plan_rel)
    plan_payload = plan_st["predicate"]["payload"]
    spec_rel = plan_payload.get("spec")
    if not (isinstance(spec_rel, str) and contract_check.safe_path(spec_rel)
            and _contained_rel(root, os.path.realpath(root), spec_rel) is not None):
        raise GrantRefused("--plan %s names no spec inside --root" % plan_rel)
    spec_path = os.path.join(root, *spec_rel.split("/"))
    try:
        with open(spec_path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise GrantRefused("cannot read the spec %s: %s" % (spec_rel, exc))
    # A derived grant runs unattended, so the spec must pass the same decision-closed lint
    # as any autonomy grant (build_grant): spec_lint.py --unattended, not the light pass.
    issues = spec_lint.lint(text, mode="unattended", durable=durable)
    issues += stale_installed(spec_path)  # an older installed skill fails it too (R2)
    if issues:
        raise GrantRefused("the spec fails spec_lint.py --unattended (%d issue(s))\n%s"
                           % (len(issues), "\n".join("FAIL: " + i for i in issues)))
    _validate_plan(contract_check, root, spec_rel, spec_path, plan_rel)
    _check_origin(contract_check, root, plan_payload, pp["pick_policy"]["sha256"])
    _check_plan_allowlist(root, plan_payload, allow_rel)
    _check_caps(contract_check, root, pid, pp["caps"], now)

    spec = spec_lint.parse_spec(text)
    human = next(a["assertedBy"]["human"] for a in pst["predicate"]["assertions"]
                 if a.get("test") == "grant-accepted")
    payload = {
        "scope": {"repo": ".", "branch_pattern": pp["scope"]["branch_pattern"]},
        "decisions": [{"id": d["id"], "question": d["question"], "answer": d["answer"],
                       "source": d["source"]} for d in spec["decisions"]],
        "defaults": [],
        "gate_policy": dict(pp["gate_policy"]),
        "budget": dict(pp["budget"]),
        "stop_on": list(pp["stop_on"]),
        "expires_at": pp["expires_at"],
        "system_one": {"allowed": False},
        "revoked": False,
        "derived_from": {"id": pid, "sha256": contract_check.sha256_file(pipe_path)},
        **({"reentry": pp["reentry"]} if "reentry" in pp else {}),
    }
    accepted = {"test": "grant-accepted", "assertedBy": {"human": human},
                "result": {"outcome": "passed"},
                "command": ["{python}", "{skill_dir:spec-first-planning}/assets/contract_check.py",
                            "check-pipeline-grant", "--root", ".", "--id", pid],
                "subject": [contract_check.pin(root, spec_rel)]}
    st = contract_check.build_statement(contract_check.GRANT_KIND, "spec-first-planning",
                                        spec_to_tasks.SKILL_VERSION, root, [spec_rel, plan_rel],
                                        payload, [accepted], now=now)
    viol = ["C%d: %s" % v for v in contract_check.check_statement(st)] \
        or contract_check.grant_violations(st) \
        or contract_check.derived_grant_problems(root, st, now)
    if viol:
        raise GrantRefused(viol[0])
    return st


def main_under_pipeline(argv):
    """`write_grant.py --under-pipeline <grant>`: derive a per-plan grant (R4)."""
    ap = argparse.ArgumentParser(prog="write_grant.py --under-pipeline",
                                 description="derive a per-plan autonomy grant from a "
                                             "pipeline grant")
    ap.add_argument("--under-pipeline", required=True, dest="pipeline",
                    help="the pipeline grant id, or its envelope path")
    ap.add_argument("--root", required=True, help="repo root")
    ap.add_argument("--plan", required=True, help="the task-plan envelope path")
    ap.add_argument("--ontology", default=None,
                    help="the durable ontology file the spec's USE bullets import from "
                         "(the repo's docs/ontology.md), relative to --root or absolute")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return exc.code if exc.code else 0
    root = os.path.abspath(a.root)
    plan_rel = _contained_rel(root, os.path.realpath(root), a.plan)
    if plan_rel is None:
        print("REFUSED: --plan %s is outside --root %s" % (a.plan, root))
        return 1
    try:
        st = build_derived_grant(root, a.pipeline, plan_rel, ontology=a.ontology)
    except GrantRefused as exc:
        print("REFUSED: %s" % exc)
        return 1

    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)
    try:
        path = contract_check.write_envelope(root, st)
    except (OSError, ValueError) as exc:
        print("REFUSED: cannot write the envelope: %s" % exc)
        return 1
    try:
        exclude_grants(root)
    except (OSError, UnicodeDecodeError) as exc:
        print("WARNING: could not add %s to .git/info/exclude (%s); do not commit the grant"
              % (GRANT_EXCLUDE, exc))
    for line in _revoke_lines(root, st["predicate"]["id"]):
        print(line)
    print("GRANT: %s" % path)
    return 0


def main_pipeline_caps(argv):
    """`write_grant.py --pipeline-caps <grant> --root R`: print the cap counts as JSON."""
    ap = argparse.ArgumentParser(prog="write_grant.py --pipeline-caps",
                                 description="count what a pipeline grant's caps limit")
    ap.add_argument("--pipeline-caps", required=True, dest="pipeline",
                    help="the pipeline grant id, or its envelope path")
    ap.add_argument("--root", required=True, help="repo root")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return exc.code if exc.code else 0
    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)
    root = os.path.abspath(a.root)
    now = contract_check.utc_now()
    try:
        pid = _pipeline_id(contract_check, root, a.pipeline)
        rep = contract_check.check_pipeline_grant(root, grant_id=pid, now=now)
        if rep["status"] != "VALID":
            raise GrantRefused("the pipeline grant %s is %s (%s)"
                               % (pid, rep["status"],
                                  rep["reason"] or "; ".join(rep["violations"])))
        pst, err = contract_check.load_envelope(rep["path"])
        if err:
            raise GrantRefused("cannot read the pipeline grant %s: %s" % (pid, err[0][1]))
        caps = pst["predicate"]["payload"]["caps"]
        counts = pipeline_cap_counts(contract_check, root, pid, now)
    except GrantRefused as exc:
        print("REFUSED: %s" % exc)
        return 1
    print(json.dumps({"pipeline_grant": pid, "date": counts["date"], "caps": caps,
                      "counts": {k: counts[k] for k in ("max_plans_per_day",
                                                        "max_open_runs")},
                      "derived": counts["derived"]}, sort_keys=True))
    return 0


def _contained_rel(root, root_real, given):
    """Root-relative, forward-slash path for `given` (absolute, or relative to root), or
    None when it resolves — after following symlinks — outside root. Used for both --spec
    and --plan so a symlink out of the root, a `..` escape, or an absolute path elsewhere
    is refused rather than silently pinned."""
    abs_path = given if os.path.isabs(given) else os.path.join(root, given)
    real = os.path.realpath(abs_path)
    try:
        rel = os.path.relpath(real, root_real)
    except ValueError:
        return None  # e.g. a different drive on Windows
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        return None
    return rel.replace(os.sep, "/")


def build_parser():
    ap = argparse.ArgumentParser(prog="write_grant.py",
                                 description="build the autonomy-grant/v1 envelope after the "
                                             "user says yes")
    ap.add_argument("--root", required=True, help="repo root")
    ap.add_argument("--spec", required=True,
                    help="the spec path, relative to --root (or absolute) — must resolve "
                         "inside --root")
    ap.add_argument("--plan", required=True,
                    help="the task-plan envelope path, relative to --root (or absolute) — "
                         "must resolve inside --root")
    ap.add_argument("--answers", required=True, help="path to a JSON file of answers")
    ap.add_argument("--check-answers", action="store_true", dest="check_answers",
                    help="apply every refusal, including the workflow's pre-grant checks, "
                         "and write nothing; prints CHECK_ANSWERS: PASS")
    ap.add_argument("--accepted-by", default=None, dest="accepted_by",
                    help="the human who said yes (not needed with --check-answers)")
    ap.add_argument("--renew", default=None, metavar="GRANT_ID",
                    help="renew this feature's lapsed workflow grant mid-run: re-check only "
                         "the answers and the plan pin, copy its workflow block, run no "
                         "pre-grant step check")
    ap.add_argument("--ontology", default=None,
                    help="the durable ontology file the spec's USE bullets import from "
                         "(the repo's docs/ontology.md), relative to --root or absolute")
    return ap


def renew_block(root, slug, plan_rel, answers, gid):
    """(refusal, stop) or (None, block): the workflow block of grant `gid`, when it is an
    autonomy grant of this feature that pins this plan, and the answers pass the workflow's
    answer check against it."""
    import contract_check
    import workflow
    if not contract_check.ID_RE.match(gid or ""):
        return "--renew %s is not a grant id" % gid, True
    path = os.path.join(contract_check.envelope_dir(root), gid + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            env = json.load(f)
        block = env["predicate"]["payload"]["workflow"]
        kind = env.get("predicateType")
    except (OSError, ValueError, KeyError, TypeError):
        return "--renew %s names no workflow grant in %s" % (
            gid, contract_check.envelope_dir(root)), True
    if kind != workflow.GRANT_KIND or not isinstance(block, dict) or block.get("slug") != slug:
        return "--renew %s is not a workflow grant of feature %s" % (gid, slug), True
    pinned = (block.get("plan") or {}).get("path")
    if os.path.normpath(str(pinned)) != os.path.normpath(plan_rel):
        return "--renew %s pins plan %s, not --plan %s" % (gid, pinned, plan_rel), True
    problem = workflow.workflow_answer_problem(answers, block.get("work_branch"),
                                               (block.get("plan") or {}).get("run_branch"))
    if problem:
        return problem, False
    return None, block


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if any(x == "--under-pipeline" or x.startswith("--under-pipeline=") for x in args):
        return main_under_pipeline(args)
    if any(x == "--pipeline-caps" or x.startswith("--pipeline-caps=") for x in args):
        return main_pipeline_caps(args)
    if "--pipeline" in (sys.argv[1:] if argv is None else argv):
        return main_pipeline(sys.argv[1:] if argv is None else list(argv))
    try:
        a = build_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if exc.code else 0

    root = os.path.abspath(a.root)
    root_real = os.path.realpath(root)

    spec_rel = _contained_rel(root, root_real, a.spec)
    if spec_rel is None:
        print("REFUSED: --spec %s is outside --root %s" % (a.spec, root))
        return 1
    plan_rel = _contained_rel(root, root_real, a.plan)
    if plan_rel is None:
        print("REFUSED: --plan %s is outside --root %s" % (a.plan, root))
        return 1

    try:
        with open(a.answers, encoding="utf-8") as f:
            answers = json.load(f)
    except (OSError, ValueError) as exc:
        print(USAGE, file=sys.stderr)
        print("usage: cannot read --answers %s: %s" % (a.answers, exc), file=sys.stderr)
        return 2
    if not isinstance(answers, dict):
        print(USAGE, file=sys.stderr)
        print("usage: --answers must be a JSON object", file=sys.stderr)
        return 2
    missing = [k for k in ("branch_pattern", "gate_policy", "expires_at") if k not in answers]
    if missing:
        print(USAGE, file=sys.stderr)
        print("usage: --answers is missing %s" % ", ".join(missing), file=sys.stderr)
        return 2

    if not a.check_answers and a.accepted_by is None:
        print(USAGE, file=sys.stderr)
        print("usage: --accepted-by is required (it is optional only with --check-answers)",
              file=sys.stderr)
        return 2
    accepted_by = a.accepted_by if a.accepted_by is not None else "check-answers"
    import workflow
    slug = workflow.slug_of(spec_rel)

    def refuse(reason, stop):
        # R8: the last REFUSED line is recorded in the workflow file (not under
        # --check-answers, which writes nothing); a refusal that is neither a workflow
        # step nor an answer check is shown by next as STOP: human grant <reason>
        if not a.check_answers:
            workflow.record_grant(root, slug, refusal=reason, stop=stop)
        print("REFUSED: %s" % reason)
        return 1

    try:
        st = build_grant(root, spec_rel, plan_rel, answers, accepted_by, ontology=a.ontology)
    except GrantRefused as exc:
        return refuse(str(exc), True)

    if a.renew:
        # R8 --renew: the tree is on the run branch with merged tasks, where the posture
        # keys or the branch check would fail for no fault; the old block (grant_commit,
        # human records) is copied, so every later check keeps the original baseline
        refusal, block = renew_block(root, slug, plan_rel, answers, a.renew)
        if refusal:
            return refuse(refusal, block is True)
        print("RENEW: %s grant_commit=%s work_branch=%s" % (
            a.renew, block["grant_commit"], block["work_branch"]))
        for rec in block.get("human_records") or []:
            print("RENEW: record %s by %s" % (rec.get("kind"), rec.get("by")))
    else:
        # The workflow's pre-grant checks (spec R8): run fresh, and no flag skips them.
        try:
            refusal, block = workflow.grant_gate(root, spec_rel, plan_rel, answers,
                                                 ontology=a.ontology,
                                                 write=not a.check_answers)
        except workflow.Refused as exc:
            refusal, block = str(exc), True
        if refusal:
            return refuse(refusal, block is True)
    # R3: the spec's [changes-tests:] paths go in the grant summary for the human's yes
    with open(os.path.join(root, spec_rel), encoding="utf-8", errors="replace") as f:
        for path in workflow.changes_tests_of(f.read()):
            print("CHANGES_TESTS: %s" % path)
    if a.check_answers:
        print("CHECK_ANSWERS: PASS")
        return 0
    try:
        st = build_grant(root, spec_rel, plan_rel, answers, accepted_by, ontology=a.ontology,
                         workflow=block)
    except GrantRefused as exc:
        return refuse(str(exc), True)

    import contract_check  # lazy: needs Python >= 3.10 (see the module docstring)
    try:
        path = contract_check.write_envelope(root, st)
    except (OSError, ValueError) as exc:
        print("REFUSED: cannot write the envelope: %s" % exc)
        return 1
    try:
        excluded = exclude_grants(root)
    except (OSError, UnicodeDecodeError) as exc:
        print("WARNING: could not add %s to .git/info/exclude (%s); do not commit the grant: "
              "check-grant treats a tracked grant as covering nothing" % (GRANT_EXCLUDE, exc))
    else:
        if excluded:
            print("NOTE: the grant is yours alone and is kept out of commits "
                  "(.git/info/exclude lists %s)" % GRANT_EXCLUDE)
    reentry = st["predicate"]["payload"].get("reentry")
    if reentry:
        print("REENTRY: %s every %d min" % (shlex.join(reentry["agent_cmd"]),
                                             reentry["interval_min"]))
        if not os.path.isabs(reentry["agent_cmd"][0]):
            print("warning: agent_cmd[0] is not an absolute path; the timer's PATH is the "
                  "one captured at reentry install", file=sys.stderr)
    workflow.record_grant(root, slug, block=block)
    print("GRANT: %s" % path)
    print("NEXT: run workflow.py next", file=sys.stderr)   # stdout unchanged (R9)
    return 0


if __name__ == "__main__":
    sys.exit(main())
