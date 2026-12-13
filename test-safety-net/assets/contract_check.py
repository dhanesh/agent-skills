#!/usr/bin/env python3
"""contract_check.py: reference checker for skill-contract v1.

The creed is docs/skill-contract/SPEC.md in github.com/dhanesh/agent-skills.
Stdlib only, Python >= 3.10, offline. Adopting skills vendor this file
byte-identical into their assets/ (`make contract-vendor`).

    contract_check.py check-skill <skill-dir>                                  C1, C2
    contract_check.py check-envelope <file> [--root DIR] [--for SKILL_DIR]
                                            [--rerun] [--json]                 C3-C7, C9
    contract_check.py discover --kind URI [--from SKILL_DIR] [--json]          C8
    contract_check.py check-grant [FILE] --root DIR --action CLASS
                                         [--subject PATH] [--worktree PATH]
                                         [--json]                              C10
    contract_check.py revoke-grant [--id ID] --root DIR                        C10
    contract_check.py check-pipeline-grant --root DIR [--id ID] [--json]       C10

Exit 0 pass, 2 a commandment is violated, 1 usage or internal error. The last
line is always CONTRACT_RESULT: PASS or CONTRACT_RESULT: FAIL (C<n>, ...).

check-grant exits 0 COVERED, 3 ASK or NONE, 2 INVALID, 1 usage; its last line is GRANT: ...
A caller proceeds only on exit 0. --subject selects the newest live grant that pins that
path. revoke-grant with no id revokes every live grant (the kill switch) and prints one
REVOKED: <id> line each; with --id (or a positional ID) it revokes that grant and prints
REVOKED: <path>. It exits 0, or 1 when there is nothing to revoke. Both forms take
pipeline grants too: the kill switch revokes every live grant of both kinds, and a grant
derived from a revoked pipeline grant covers nothing (check-grant answers ASK pipeline).

check-pipeline-grant judges the newest live pipeline-grant/v1 (or the one named by --id).
It exits 0 VALID, 3 ASK or NONE, 2 INVALID, 1 usage; its last line is PIPELINE-GRANT: ...
A pipeline grant covers no action by itself: a caller acts only on a grant derived from it.
"""
import sys

if sys.version_info < (3, 10):
    sys.stderr.write("contract_check.py needs Python >= 3.10, found %d.%d\n"
                     % sys.version_info[:2])
    sys.exit(2)

import argparse  # noqa: E402
import unicodedata  # noqa: E402
import fnmatch  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402

STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
CONTRACT_VERSION = "1"
FENCE_INFO = "json skill-contract"
KIND_RE = re.compile(
    r"^https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._~-]+)*"
    r"/(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)/v(?P<ver>[1-9][0-9]*)\Z")
ID_RE = re.compile(
    r"^(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)-v(?P<ver>[1-9][0-9]*)"
    r"-(?P<ts>[0-9]{8}T[0-9]{6}Z)-(?P<hex>[0-9a-f]{6})\Z")
TIME_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
SHA256_RE = re.compile(r"^[0-9a-f]{64}\Z")
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\Z")
ALLOWED_FRONTMATTER = ("name", "description", "license", "compatibility",
                       "metadata", "allowed-tools")
OUTCOMES = ("passed", "failed", "cantTell", "inapplicable", "untested")
SKILL_DIR_RE = re.compile(r"^\{skill_dir:(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*)\}")
PLACEHOLDER_RE = re.compile(r"\{[^{}]*\}")
BARE_PYTHON_RE = re.compile(r"^(?:python[0-9.]*|py)(?:\.exe)?$", re.IGNORECASE)
GRANT_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/autonomy-grant/v1"
PIPELINE_GRANT_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/pipeline-grant/v1"
# pipeline-grant/v1 caps: exactly these keys, each an integer >= 1 (SPEC, "The pipeline grant").
PIPELINE_CAPS = ("max_plans_per_day", "max_open_runs", "max_dispatches_per_day")
# The per-plan budget keys factory-conductor knows (SPEC, `budget`); `enforce` is the opt-in list.
BUDGET_CAPS = ("wall_clock_min", "max_dispatches", "max_repairs_per_task", "max_parallel",
               "max_tokens", "max_usd")
ENFORCE_METRICS = {"tokens": "max_tokens", "usd": "max_usd"}
# A8 as amended for release-conductor: deploy_staging and push_tag are grantable (at most
# `grant`); production `deploy` stays ask-only, and a tag push whose CI may run on tags is
# `deploy`, never `push_tag` (check_grant answers ASK ci-tag).
ACTION_CLASSES = ("read_only", "local_reversible", "push_branch", "open_pr", "deploy_staging",
                  "push_tag", "merge", "deploy", "spend", "external_message", "delete")
LOCAL_CLASSES = frozenset({"read_only", "local_reversible"})
GATES = ("auto", "grant", "ask")
# Checker-held floors (A7): no grant can lower these.
# A8: irreversible or externally visible classes are ask-only; no grant can cover them.
IRREVERSIBLE_CLASSES = frozenset({"merge", "deploy", "spend", "external_message", "delete"})
MAX_GRANT_LIFETIME = timedelta(days=7)
FALLBACK_DEFAULT_BRANCHES = frozenset({"main", "master"})
ENVELOPE_MAX_BYTES = 1024 * 1024
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+([-+][0-9A-Za-z.-]+)?\Z")
DETACHED = "HEAD"  # what current_branch reports for a detached HEAD


# ── SKILL.md reading (no YAML library: a line reader is enough) ──────────────
def split_frontmatter(text):
    """Return (frontmatter_lines, body); frontmatter_lines is None if absent."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], "\n".join(lines[i + 1:])
    return None, text


def top_level_keys(fm):
    return [m.group(1) for m in (re.match(r"^([A-Za-z][A-Za-z0-9_-]*)\s*:", ln) for ln in fm) if m]


def _unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def frontmatter_value(fm, key):
    """A top-level scalar, including a folded or literal (>- or |) block."""
    for i, ln in enumerate(fm):
        m = re.match(r"^%s\s*:\s*(.*)$" % re.escape(key), ln)
        if not m:
            continue
        v = m.group(1).strip()
        if v in ("", ">", ">-", "|", "|-"):
            parts = []
            for nxt in fm[i + 1:]:
                if nxt.strip() and not nxt[:1].isspace():
                    break
                parts.append(nxt.strip())
            return " ".join(p for p in parts if p)
        return _unquote(v)
    return None


def metadata_value(fm, key):
    inside = False
    for ln in fm:
        if re.match(r"^metadata\s*:\s*$", ln):
            inside = True
            continue
        if inside:
            if ln.strip() and not ln[:1].isspace():
                break
            m = re.match(r"^\s+%s\s*:\s*(.*)$" % re.escape(key), ln)
            if m:
                return _unquote(m.group(1))
    return None


def contract_fences(body):
    """[(h2 heading or None, block text)] for every `json skill-contract` fence."""
    out, section, buf, in_other = [], None, None, False
    for ln in body.splitlines():
        if buf is not None:
            if ln.strip() == "```":
                out.append((section, "\n".join(buf)))
                buf = None
            else:
                buf.append(ln)
            continue
        if ln.startswith("```"):
            if not in_other and ln.strip() == "```" + FENCE_INFO:
                buf = []
            else:
                in_other = not in_other
            continue
        if in_other:
            continue
        m = re.match(r"^##\s+(.+?)\s*$", ln)
        if m:
            section = m.group(1)
    return out


def kind_parts(kind):
    m = KIND_RE.match(kind) if isinstance(kind, str) else None
    return (m.group("name"), int(m.group("ver"))) if m else None


# ── Commandments 1 and 2: the skill's declaration ───────────────────────────
def check_skill(skill_dir):
    """Returns {skill, adopter, contract, violations: [(n, detail)], warnings}."""
    report = {"skill": os.path.basename(os.path.normpath(skill_dir)), "adopter": False,
              "contract": None, "violations": [], "warnings": []}
    viol, warn = report["violations"], report["warnings"]
    path = os.path.join(skill_dir, "SKILL.md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, ValueError) as exc:  # ValueError: UnicodeDecodeError, not UTF-8
        viol.append((1, "cannot read %s: %s" % (path, exc)))
        return report
    fm, body = split_frontmatter(text)
    if fm is None:
        viol.append((1, "SKILL.md has no YAML frontmatter"))
        return report
    report["skill"] = frontmatter_value(fm, "name") or report["skill"]
    for key in top_level_keys(fm):
        if key not in ALLOWED_FRONTMATTER:
            viol.append((1, "frontmatter key %r is outside the Agent Skills allowed set (%s)"
                         % (key, ", ".join(ALLOWED_FRONTMATTER))))
    optin = metadata_value(fm, "skill-contract")
    fences = contract_fences(body)
    if optin is None and not fences:
        return report
    report["adopter"] = True
    if optin is None:
        viol.append((1, "a json skill-contract block is present but metadata.skill-contract is not"))
    elif optin != CONTRACT_VERSION:
        viol.append((1, 'metadata.skill-contract must be "1", found %r' % optin))
    if len(fences) != 1:
        viol.append((1, "expected exactly one json skill-contract block, found %d" % len(fences)))
        return report
    section, text_block = fences[0]
    if section != "Contract":
        viol.append((1, "the json skill-contract block must sit under '## Contract', found under %r"
                     % section))
    try:
        contract = json.loads(text_block)
    except ValueError as exc:
        viol.append((1, "the contract block is not valid JSON: %s" % exc))
        return report
    if not isinstance(contract, dict):
        viol.append((1, "the contract block must be a JSON object"))
        return report
    for key in contract:
        if key not in ("provides", "consumes") and not key.startswith("x-"):
            viol.append((1, "unknown contract key %r; allowed: provides, consumes, x-*" % key))
    for key in ("provides", "consumes"):
        kinds = contract.get(key)
        if not isinstance(kinds, list) or not all(isinstance(k, str) for k in kinds):
            viol.append((1, "%r must be a list of kind URIs" % key))
            continue
        seen = set()
        for k in kinds:
            if not KIND_RE.match(k):
                viol.append((2, "%s kind %r is not an https URI ending in /v<N>" % (key, k)))
            if k in seen:
                viol.append((2, "%s lists kind %r twice" % (key, k)))
            seen.add(k)
    report["contract"] = contract
    desc = (frontmatter_value(fm, "description") or "").lower()
    for key in ("provides", "consumes"):
        for k in contract.get(key) if isinstance(contract.get(key), list) else []:
            parts = kind_parts(k)
            if parts and parts[0] not in desc:
                warn.append("description does not name the %s kind %r (commandment 1 SHOULD)"
                            % (key, parts[0]))
    return report


# ── Producer helpers (commandments 3-6) ─────────────────────────────────────
def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def new_id(kind, now=None):
    name, ver = kind_parts(kind)
    ts = (now or utc_now()).strftime("%Y%m%dT%H%M%SZ")
    return "%s-v%d-%s-%s" % (name, ver, ts, secrets.token_hex(3))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_path(p):
    """Commandment 3: relative, forward slashes, no '..', no NUL."""
    return (isinstance(p, str) and p != "" and "\\" not in p and "\0" not in p
            and not p.startswith("/") and not re.match(r"^[A-Za-z]:", p)
            and ".." not in p.split("/"))


def pin(root, rel):
    return {"name": rel, "digest": {"sha256": sha256_file(os.path.join(root, *rel.split("/")))}}


def build_statement(kind, skill, version, root, subjects, payload, assertions=(),
                    was_revision_of=None, now=None):
    now = now or utc_now()
    return {
        "_type": STATEMENT_TYPE,
        "subject": [pin(root, s) for s in subjects],
        "predicateType": kind,
        "predicate": {
            "skillContract": CONTRACT_VERSION,
            "id": new_id(kind, now),
            "wasAttributedTo": {"skill": skill, "version": version},
            "generatedAtTime": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "wasRevisionOf": was_revision_of,
            "payload": payload,
            "assertions": list(assertions),
        },
    }


def assertion(test, skill, outcome, root, subjects, command=None, run_url=None):
    a = {"test": test, "assertedBy": {"skill": skill}, "result": {"outcome": outcome},
         "subject": [pin(root, s) for s in subjects]}
    if command is not None:
        a["command"] = list(command)
    if run_url is not None:
        a["run_url"] = run_url
    return a


def envelope_dir(root):
    return os.path.join(root, ".skill-contract", "envelopes")


def write_envelope(root, statement):
    """Commandment 4: create exclusively, never overwrite. Returns the path."""
    eid = statement.get("predicate", {}).get("id") if isinstance(statement, dict) else None
    if not (isinstance(eid, str) and ID_RE.match(eid)):
        raise ValueError("refusing to write an envelope whose id %r does not match the id grammar" % (eid,))
    d = envelope_dir(root)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, eid + ".json")
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        json.dump(statement, f, indent=2, sort_keys=True)
        f.write("\n")
    return path


# ── Commandments 3-6: the envelope's structure ──────────────────────────────
def _check_subjects(subjects, where, viol):
    if not isinstance(subjects, list) or not subjects:
        viol.append((3, "%s must be a non-empty list" % where))
        return
    for s in subjects:
        if not isinstance(s, dict):
            viol.append((3, "%s entries must be objects" % where))
            continue
        name = s.get("name")
        if not safe_path(name):
            viol.append((3, "%s path %r must be relative, use forward slashes, and contain no '..'"
                         % (where, name)))
        digest = s.get("digest")
        if not isinstance(digest, dict) or not SHA256_RE.match(str(digest.get("sha256", ""))):
            viol.append((5, "%s %r has no sha256 digest" % (where, name)))


def _check_command(cmd, viol):
    if not isinstance(cmd, list) or not cmd or not all(isinstance(a, str) for a in cmd):
        viol.append((6, "command must be a non-empty list of strings"))
        return
    head = cmd[0]
    if head != "{python}":
        if "/" in head or "\\" in head or re.match(r"^[A-Za-z]:", head):
            viol.append((6, "command names an interpreter or absolute path %r; "
                            "use {python} or a bare program name" % head))
        elif BARE_PYTHON_RE.match(head):
            viol.append((6, "command names the interpreter %r; use {python}" % head))
    for i, arg in enumerate(cmd):
        if i == 0 and arg == "{python}":
            continue
        m = SKILL_DIR_RE.match(arg)
        rest = arg[m.end():] if m else arg
        if PLACEHOLDER_RE.search(rest):
            viol.append((6, "command argument %r uses a placeholder other than a leading "
                            "{python} or {skill_dir:<name>}" % arg))
        elif not m and i > 0 and (arg.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", arg)):
            viol.append((6, "command argument %r is an absolute path" % arg))


def _check_assertion(a, viol):
    if not isinstance(a, dict):
        viol.append((6, "each assertion must be an object"))
        return
    test = a.get("test")
    if not isinstance(test, str) or not test:
        viol.append((6, "an assertion has no test"))
    by = a.get("assertedBy")
    if not (isinstance(by, dict) and len(by) == 1 and (
            SKILL_NAME_RE.match(str(by.get("skill", "")))
            or (isinstance(by.get("human"), str) and by["human"].strip()))):
        viol.append((6, "assertion %r: assertedBy must be {skill} or {human}" % (test,)))
    res = a.get("result")
    if not (isinstance(res, dict) and res.get("outcome") in OUTCOMES):
        viol.append((6, "assertion %r: result.outcome must be one of %s" % (test, ", ".join(OUTCOMES))))
    has_cmd, has_url = "command" in a, "run_url" in a
    if has_cmd == has_url:
        viol.append((6, "assertion %r must carry exactly one of command or run_url" % (test,)))
    if has_cmd:
        _check_command(a["command"], viol)
    if has_url and not (isinstance(a["run_url"], str) and a["run_url"].startswith("https://")):
        viol.append((6, "assertion %r: run_url must be an https URL" % (test,)))
    if "subject" in a:
        _check_subjects(a["subject"], "assertion %r subject" % (test,), viol)


def check_statement(st):
    """Structural checks for commandments 3-6. Returns [(n, detail)]."""
    if not isinstance(st, dict):
        return [(3, "an envelope must be a JSON object")]
    viol = []
    if st.get("_type") != STATEMENT_TYPE:
        viol.append((3, "_type must be %s" % STATEMENT_TYPE))
    kind = st.get("predicateType")
    parts = kind_parts(kind)
    if parts is None:
        viol.append((3, "predicateType %r is not a kind URI (https, ending in /v<N>)" % (kind,)))
    _check_subjects(st.get("subject"), "subject", viol)
    pred = st.get("predicate")
    if not isinstance(pred, dict):
        viol.append((3, "predicate must be an object"))
        return viol
    if pred.get("skillContract") != CONTRACT_VERSION:
        viol.append((3, 'predicate.skillContract must be "1"'))
    eid = pred.get("id")
    m = ID_RE.match(eid) if isinstance(eid, str) else None
    if not m:
        viol.append((4, "id %r does not match <kind-name>-v<N>-<yyyymmddThhmmssZ>-<6 hex>" % (eid,)))
    elif parts and (m.group("name"), int(m.group("ver"))) != parts:
        viol.append((4, "id %r does not match predicateType %r" % (eid, kind)))
    rev = pred.get("wasRevisionOf")
    if rev is not None and not (isinstance(rev, str) and ID_RE.match(rev)):
        viol.append((4, "wasRevisionOf must be null or an envelope id"))
    who = pred.get("wasAttributedTo")
    if not (isinstance(who, dict) and SKILL_NAME_RE.match(str(who.get("skill", "")))
            and isinstance(who.get("version"), str) and who["version"]):
        viol.append((3, "wasAttributedTo must be {skill, version}"))
    if not TIME_RE.match(str(pred.get("generatedAtTime", ""))):
        viol.append((3, "generatedAtTime must be RFC 3339 UTC (YYYY-MM-DDThh:mm:ssZ)"))
    if not isinstance(pred.get("payload"), dict):
        viol.append((3, "payload must be an object"))
    asserts = pred.get("assertions")
    if not isinstance(asserts, list):
        viol.append((6, "assertions must be a list"))
        return viol
    for a in asserts:
        _check_assertion(a, viol)
    return viol


def load_envelope(path):
    try:
        with open(path, "rb") as f:
            raw = f.read(ENVELOPE_MAX_BYTES + 1)
        if len(raw) > ENVELOPE_MAX_BYTES:
            return None, [(3, "cannot read the envelope: larger than %d bytes"
                           % ENVELOPE_MAX_BYTES)]
        return json.loads(raw.decode("utf-8")), []
    except (OSError, ValueError, RecursionError, MemoryError) as exc:
        return None, [(3, "cannot read the envelope: %s" % (exc.__class__.__name__
                                                            if isinstance(exc, (RecursionError, MemoryError))
                                                            else exc))]


# ── Commandment 8: find partners, never require them ────────────────────────
def _plugin_skill_roots(home, warnings):
    idx = os.path.join(home, ".claude", "plugins", "installed_plugins.json")
    if not os.path.isfile(idx):
        warnings.append("no Claude Code plugin index at %s; plugin skills not searched" % idx)
        return []
    try:
        with open(idx, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        warnings.append("unreadable plugin index %s: %s" % (idx, exc))
        return []
    if not isinstance(data, dict) or data.get("version") != 2 or not isinstance(data.get("plugins"), dict):
        warnings.append("plugin index %s has an unknown format; plugin skills not searched" % idx)
        return []
    roots = []
    for key, entries in sorted(data["plugins"].items()):
        for e in entries if isinstance(entries, list) else [entries]:
            if not isinstance(e, dict):
                continue
            if e.get("scope") != "user":
                warnings.append("plugin %s has scope %r; only user-scope plugins are searched"
                                % (key, e.get("scope")))
                continue
            if isinstance(e.get("installPath"), str):
                roots.append(os.path.join(e["installPath"], "skills"))
    return roots


def skill_roots(env=None, from_dir=None, cwd=None, home=None, warnings=None):
    """[(label, dir)] in precedence order: path, sibling, project, user, plugin."""
    env = os.environ if env is None else env
    cwd = cwd or os.getcwd()
    home = home or env.get("HOME") or env.get("USERPROFILE") or os.path.expanduser("~")
    warnings = [] if warnings is None else warnings
    roots = [("path", d) for d in (env.get("SKILL_CONTRACT_PATH") or "").split(os.pathsep) if d]
    if from_dir:
        roots.append(("sibling", os.path.dirname(os.path.abspath(from_dir))))
    roots += [("project", os.path.join(cwd, b, "skills")) for b in (".agents", ".claude")]
    roots += [("user", os.path.join(home, b, "skills")) for b in (".agents", ".claude")]
    roots += [("plugin", r) for r in _plugin_skill_roots(home, warnings)]
    return roots


def iter_skills(roots):
    """Yield (label, skill_dir, name, frontmatter_lines, read_error), deduplicated by realpath.

    A SKILL.md that cannot be read or decoded as UTF-8 is still yielded, with
    frontmatter None and read_error set, so discovery reports it as invalid
    instead of dropping it or failing the caller.
    """
    seen = set()
    for label, root in roots:
        if not os.path.isdir(root):
            continue
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for entry in entries:
            d = os.path.join(root, entry)
            md = os.path.join(d, "SKILL.md")
            if not os.path.isfile(md):
                continue
            real = os.path.realpath(d)
            if real in seen:
                continue
            seen.add(real)
            try:
                with open(md, encoding="utf-8") as f:
                    fm, _ = split_frontmatter(f.read())
            except (OSError, ValueError) as exc:  # ValueError: UnicodeDecodeError
                yield label, d, entry, None, "cannot read %s: %s" % (md, exc)
                continue
            yield label, d, (fm and frontmatter_value(fm, "name")) or entry, fm, None


def skill_index(env=None, from_dir=None, cwd=None, home=None):
    idx = {}
    for _label, d, name, _fm, err in iter_skills(skill_roots(env, from_dir, cwd, home, [])):
        if err is None:
            idx.setdefault(name, d)
    return idx


def discover(kind, env=None, from_dir=None, cwd=None, home=None):
    out = {"kind": kind, "consumers": [], "shadowed": [], "invalid": [], "warnings": []}
    self_name = None
    if from_dir and os.path.isfile(os.path.join(from_dir, "SKILL.md")):
        try:
            with open(os.path.join(from_dir, "SKILL.md"), encoding="utf-8") as f:
                fm, _ = split_frontmatter(f.read())
            self_name = fm and frontmatter_value(fm, "name")
        except (OSError, ValueError):  # ValueError: UnicodeDecodeError
            self_name = None
    names = set()
    for label, d, name, fm, err in iter_skills(skill_roots(env, from_dir, cwd, home, out["warnings"])):
        if name in names:
            out["shadowed"].append({"skill": name, "dir": d, "root": label})
            continue
        names.add(name)
        if err is not None:
            out["invalid"].append({"skill": name, "dir": d, "root": label,
                                   "violations": ["C1: " + err]})
            continue
        if not fm or metadata_value(fm, "skill-contract") is None:
            continue
        rep = check_skill(d)
        if rep["violations"]:
            out["invalid"].append({"skill": name, "dir": d, "root": label,
                                   "violations": ["C%d: %s" % v for v in rep["violations"]]})
            continue
        if name != self_name and kind in (rep["contract"].get("consumes") or []):
            out["consumers"].append({"skill": name, "dir": d, "root": label})
    return out


# ── Commandments 5, 7 and 9: staleness, claim status, validation for a receiver ─
def stale_names(root, subjects):
    """Subject paths whose file is missing or whose sha256 no longer matches."""
    out = []
    for s in subjects or []:
        name = s.get("name")
        want = (s.get("digest") or {}).get("sha256")
        if not safe_path(name):
            continue
        p = os.path.join(root, *name.split("/"))
        if not os.path.isfile(p) or sha256_file(p) != want:
            out.append(name)
    return out


def claim_status(statement, root=None, rerun_results=None):
    """Commandment 7. First match wins: STALE, FAILED, PROVEN, CLAIMED, OPEN."""
    pred = statement["predicate"]
    producer = (pred.get("wasAttributedTo") or {}).get("skill")
    rerun_results = rerun_results or {}
    by_test = {}
    for i, a in enumerate(pred.get("assertions") or []):
        by_test.setdefault(a["test"], []).append((i, a))
    status = {}
    for test, items in by_test.items():
        if root is not None and any(stale_names(root, a.get("subject")) for _, a in items):
            status[test] = "STALE"
        elif any(a["result"]["outcome"] == "failed" or rerun_results.get(i) is False for i, a in items):
            status[test] = "FAILED"
        elif any(a["result"]["outcome"] == "passed"
                 and (a["assertedBy"].get("skill") != producer or "run_url" in a
                      or rerun_results.get(i) is True)
                 for i, a in items):
            status[test] = "PROVEN"
        elif any(a["result"]["outcome"] == "passed" for _, a in items):
            status[test] = "CLAIMED"
        else:
            status[test] = "OPEN"
    return status


_MACOS_STUB = "/usr/bin/python3"


def _is_macos_stub(exe, env):
    """True for the macOS install stub: darwin, exactly /usr/bin/python3, and
    `xcode-select -p` failing. Running the stub opens an install dialog, so it is never
    probed. When xcode-select cannot run, the candidate is not treated as the stub."""
    if sys.platform != "darwin" or exe != _MACOS_STUB:
        return False
    xs = shutil.which("xcode-select", path=env.get("PATH")) or "/usr/bin/xcode-select"
    try:
        r = subprocess.run([xs, "-p"], capture_output=True, timeout=5, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode != 0


def resolve_python(env=None, min_version=(3, 10)):
    """The {python} lookup: SKILL_CONTRACT_PYTHON, SKILL_PYTHON, python3 (not the macOS
    install stub), python, py -3; the first to pass the probe."""
    env = dict(os.environ if env is None else env)
    candidates = []
    for var in ("SKILL_CONTRACT_PYTHON", "SKILL_PYTHON"):
        override = env.get(var, "").strip()
        if override:
            candidates.append([p.strip('"') for p in shlex.split(override, posix=(os.name != "nt"))])
    candidates += [["python3"], ["python"], ["py", "-3"]]
    probe = "import sys; sys.exit(0 if sys.version_info >= (%d, %d) else 1)" % min_version
    for cand in candidates:
        exe = shutil.which(cand[0], path=env.get("PATH"))
        if exe is None:
            continue
        if cand == ["python3"] and _is_macos_stub(exe, env):
            continue
        try:
            r = subprocess.run([exe] + cand[1:] + ["-I", "-c", probe],
                               capture_output=True, timeout=10, env=env)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            return [exe] + cand[1:]
    return None


def resolve_command(cmd, python_argv, skill_dirs):
    out = []
    for i, arg in enumerate(cmd):
        if i == 0 and arg == "{python}":
            if not python_argv:
                raise LookupError("no Python >= 3.10 found")
            out.extend(python_argv)
            continue
        m = SKILL_DIR_RE.match(arg)
        if m:
            d = skill_dirs.get(m.group("name"))
            if d is None:
                raise LookupError("skill %s is not installed" % m.group("name"))
            out.append(d + arg[m.end():])
            continue
        out.append(arg)
    return out


def rerun_assertions(statement, root, python_argv, skill_dirs):
    """Re-run each assertion's command from `root`. {index: passed?}; unresolvable ones are skipped."""
    results = {}
    for i, a in enumerate(statement["predicate"].get("assertions") or []):
        if "command" not in a:
            continue
        try:
            argv = resolve_command(a["command"], python_argv, skill_dirs)
        except LookupError:
            continue
        try:
            r = subprocess.run(argv, cwd=root, capture_output=True, timeout=600)
            results[i] = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            results[i] = False
    return results


def check_envelope(path, root=None, for_skill=None, rerun=False, env=None):
    """Everything a receiver checks before acting (commandments 3-7, 9)."""
    report = {"envelope": path, "violations": [], "stale": [], "claims": {}}
    st, report["violations"] = load_envelope(path)
    if st is None:
        return report
    report["violations"] = check_statement(st)
    if report["violations"]:
        return report
    if for_skill is not None:
        rep = check_skill(for_skill)
        consumes = (rep["contract"] or {}).get("consumes") or []
        if rep["violations"]:
            report["violations"].append(
                (9, "%s's own contract is invalid: C%d: %s" % ((rep["skill"],) + rep["violations"][0])))
            return report
        if st["predicateType"] not in consumes:
            report["violations"].append(
                (9, "%s does not consume %s" % (rep["skill"], st["predicateType"])))
            return report
    results = {}
    if root is not None:
        report["stale"] = stale_names(root, st["subject"])
        if rerun:
            env = dict(os.environ if env is None else env)
            results = rerun_assertions(st, root, resolve_python(env), skill_index(env=env, cwd=root))
    report["claims"] = claim_status(st, root, results)
    return report


# ── Commandment 10: the autonomy grant ─────────────────────────────────────
def _parse_time(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


REENTRY_DEFAULTS = {"interval_min": 10, "stall_min": 30, "max_reentries": 5}
REENTRY_RANGES = {"interval_min": (5, 60), "stall_min": (15, 240), "max_reentries": (1, 20)}
SHELLS = {"sh", "bash", "zsh", "fish", "dash", "ksh", "cmd", "powershell", "pwsh"}
# A launcher that execs its remaining argv (rather than running as the agent itself) is the
# same bypass class as a shell: it would let a shell hide behind a non-shell cmd[0].
LAUNCHERS = {"env", "sudo", "doas", "busybox", "nohup", "timeout", "nice", "xargs", "stdbuf"}
_REENTRY_TOKEN = re.compile(r"\{[^{}]*\}")


def _reentry_cmd_token(s):
    """A command-list element reduced to a comparable program name: basename, extension
    stripped, lower-cased -- so `cmd.exe`, `CMD`, `/bin/BASH` and `bash` all compare equal."""
    return os.path.splitext(os.path.basename(s))[0].lower()


def argv_problems(argv, allowed_tokens):
    """Problems with one argv list; [] when it is fine. Shared by re-entry (agent_cmd) and
    release-conductor recipes, so both refuse the same things:

      - anything but a non-empty list of non-empty strings (a string would be a shell line);
      - a NUL byte, which exec cannot carry;
      - a shell as argv[0], compared by basename with any extension stripped, since a shell
        turns the argv back into an evaluated string;
      - a launcher (env, sudo, ...) as argv[0] with a shell anywhere after it;
      - a `{token}` that is not a whole element named in `allowed_tokens`.

    Messages carry no field name: the caller prefixes its own."""
    if not (isinstance(argv, list) and argv and all(isinstance(a, str) and a for a in argv)):
        return ["must be a non-empty list of non-empty strings"]
    out = []
    if any("\x00" in a for a in argv):
        out.append("must not contain a NUL byte")
    head = _reentry_cmd_token(argv[0])
    if head in SHELLS:
        out.append("must not start with a shell (%s)" % argv[0])
    elif head in LAUNCHERS:
        wrapped = next((a for a in argv[1:] if _reentry_cmd_token(a) in SHELLS), None)
        if wrapped is not None:
            out.append("must not launch a shell through a launcher (%s)" % wrapped)
    allowed = sorted(allowed_tokens)
    bad = [t for a in argv for t in _REENTRY_TOKEN.findall(a)
           if not (a == t and t in allowed_tokens)]
    if bad:
        names = (" and ".join([", ".join(allowed[:-1]), allowed[-1]]) if len(allowed) > 1
                 else allowed[0] if allowed else "no")
        out.append("may carry only whole %s tokens: %s" % (names, ", ".join(sorted(set(bad)))))
    return out


def reentry_problems(block):
    """Problems with an autonomy grant's optional payload.reentry block; [] when valid.

    agent_cmd is an argv list, never a shell (a shell would turn the argv back into an
    evaluated string) and never a launcher (env, sudo, ...) wrapping one, with {prompt}
    exactly once and {root} optional (argv_problems holds the shared refusals)."""
    if not isinstance(block, dict):
        return ["must be an object"]
    out = []
    unknown = set(block) - {"agent_cmd"} - set(REENTRY_RANGES)
    if unknown:
        out.append("unknown key(s): %s" % ", ".join(sorted(unknown)))
    cmd = block.get("agent_cmd")
    problems = argv_problems(cmd, {"{prompt}", "{root}"})
    out.extend("agent_cmd " + v for v in problems)
    shape_ok = not problems or not problems[0].startswith("must be a non-empty list")
    if shape_ok and cmd.count("{prompt}") != 1:
        out.append("agent_cmd must contain the {prompt} token exactly once")
    vals = dict(REENTRY_DEFAULTS)
    bad_keys = set()
    for key, (lo, hi) in REENTRY_RANGES.items():
        if key in block:
            v = block[key]
            if not (isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi):
                out.append("%s must be an integer from %d to %d" % (key, lo, hi))
                bad_keys.add(key)
                continue
            vals[key] = v
    # Skip the cross-field check when either field is itself invalid: comparing a fabricated
    # default against a value the user never asked for would misreport a field that is fine.
    if not ({"interval_min", "stall_min"} & bad_keys) and vals["stall_min"] < 2 * vals["interval_min"]:
        out.append("stall_min must be at least 2 x interval_min")
    return out


# The permission-bypass flags of a headless agent CLI. A planner reads untrusted evidence,
# so a planner that skips its permission prompts would let that text run commands. Matched
# as case-insensitive substrings of each argument, so `--flag=value`, `--Flag` and
# `--allow-dangerously-skip-permissions` are caught too.
BYPASS_MARKS = ("dangerously-skip-permissions", "bypasspermissions")


def planner_problems(cmd):
    """Problems with a pipeline grant's optional payload.planner; [] when valid.

    The planner is the agent that factory-pipeline's plan stage starts to draft a spec from
    an untrusted intake item or idea. It is an argv list with the same refusals as a
    re-entry agent_cmd (argv_problems: no shell, no launcher wrapping one), {prompt}
    exactly once and {root} optional, and it carries no permission-bypass flag, because the
    text it reads can steer it."""
    out = list(argv_problems(cmd, {"{prompt}", "{root}"}))
    if out and out[0].startswith("must be a non-empty list"):
        return out
    if cmd.count("{prompt}") != 1:
        out.append("must contain the {prompt} token exactly once")
    for a in cmd:
        if any(m in a.lower() for m in BYPASS_MARKS):
            out.append("must not carry a permission-bypass flag (%s): the planner reads "
                       "untrusted text" % a)
    return out


def _branch_patterns(pattern):
    """branch_pattern as a list of globs, or None when it is neither a non-empty string nor
    a non-empty list of non-empty strings."""
    if isinstance(pattern, str):
        return [pattern] if pattern else None
    if isinstance(pattern, list) and pattern and all(isinstance(x, str) and x for x in pattern):
        return list(pattern)
    return None


def branch_matches(pattern, branch):
    """True when `branch` matches branch_pattern: one glob, or a list of globs of which any
    matches (fnmatchcase: case-sensitive, `*` crosses `/`). A malformed pattern matches
    nothing. A list lets a grant name exact branches (release/1.2.1, release/1.2.1-stage)
    where one glob (release/1.2.1*) would also cover release/1.2.10."""
    pats = _branch_patterns(pattern)
    return bool(pats) and isinstance(branch, str) and any(
        fnmatch.fnmatchcase(branch, p) for p in pats)


def grant_violations(st):
    """Grant-specific problems (after check_statement passed). [] = valid.

    Order follows SPEC: the payload's shape, then human attribution (skipped
    for a revoked revision), then the gate-policy floors.
    """
    if not isinstance(st, dict) or st.get("predicateType") != GRANT_KIND:
        return ["predicateType must be %s" % GRANT_KIND]
    out = []
    pred = st["predicate"]
    p = pred.get("payload") or {}
    scope = p.get("scope")
    if not (isinstance(scope, dict) and isinstance(scope.get("repo"), str)
            and _branch_patterns(scope.get("branch_pattern"))):
        out.append("payload.scope must be {repo, branch_pattern}: branch_pattern a non-empty"
                   " glob or a non-empty list of non-empty globs")
    for d in p.get("decisions") if isinstance(p.get("decisions"), list) else [None]:
        if not (isinstance(d, dict) and all(isinstance(d.get(k), str) and d[k].strip()
                                            for k in ("id", "question", "answer"))):
            out.append("each decision must carry non-empty id, question and answer")
            break
    if "require_signature" in p:  # A8 dropped signing: fail closed rather than ignore it
        out.append("payload.require_signature is not a grant field: grants are never signed (A8)")
    if "reentry" in p:
        out.extend("payload.reentry: " + v for v in reentry_problems(p["reentry"]))
    if "derived_from" in p:  # a grant derived from a pipeline grant names it
        df = p["derived_from"]
        if not (isinstance(df, dict) and set(df) == {"id", "sha256"}
                and isinstance(df.get("id"), str) and ID_RE.match(df["id"])
                and isinstance(df.get("sha256"), str) and SHA256_RE.match(df["sha256"])):
            out.append("payload.derived_from must be exactly {id: <pipeline grant id>,"
                       " sha256: <64 lowercase hex>}")
    if "release" in p:  # a release grant (release-conductor) pins the version it releases
        rel = p["release"]
        if not (isinstance(rel, dict) and set(rel) == {"version"}
                and isinstance(rel.get("version"), str) and SEMVER_RE.match(rel["version"])):
            out.append("payload.release must be {\"version\": <semver>} (release.version)")
    try:
        expires = _parse_time(p.get("expires_at") if TIME_RE.match(str(p.get("expires_at", "")))
                              else "")
    except ValueError:
        expires = None
        out.append("payload.expires_at must be RFC 3339 UTC (YYYY-MM-DDThh:mm:ssZ)")
    try:
        generated = _parse_time(pred.get("generatedAtTime"))
    except (TypeError, ValueError):
        generated = None
        out.append("generatedAtTime must be a real date")
    if expires and generated and expires - generated > MAX_GRANT_LIFETIME:
        out.append("a grant may live at most 7 days (expires_at - generatedAtTime)")
    if not isinstance(p.get("revoked"), bool):
        out.append("payload.revoked must be a boolean")
    subjects = st.get("subject") if isinstance(st.get("subject"), list) else []
    names = {_subject_key(s["name"]) for s in subjects
             if isinstance(s, dict) and isinstance(s.get("name"), str)}
    if len(names) < 2:  # same file twice (or twice by case/`./`) pins only one thing
        out.append("a grant must pin at least 2 distinct subjects: the spec and the plan it was"
                   " approved for")
    if p.get("revoked") is not True:
        accepted = [a for a in pred.get("assertions") or [] if a.get("test") == "grant-accepted"]
        if len(accepted) != 1:
            out.append("a grant needs exactly one grant-accepted assertion, asserted by a human")
        elif not (isinstance(accepted[0].get("assertedBy"), dict)
                  and isinstance(accepted[0]["assertedBy"].get("human"), str)
                  and accepted[0]["assertedBy"]["human"].strip()
                  and (accepted[0].get("result") or {}).get("outcome") == "passed"):
            out.append("grant-accepted must be asserted by a human with outcome passed")
    out.extend(_gate_policy_problems(p.get("gate_policy")))
    return out


def _gate_policy_problems(policy):
    """The gate-policy floors, shared by autonomy-grant/v1 and pipeline-grant/v1."""
    if not isinstance(policy, dict):
        return ["payload.gate_policy must be an object"]
    out = []
    for cls, gate in policy.items():
        if cls not in ACTION_CLASSES:
            out.append("gate_policy names unknown action class %r" % cls)
        elif gate not in GATES:
            out.append("gate_policy[%r] must be one of auto, grant, ask" % cls)
        elif cls in IRREVERSIBLE_CLASSES and gate != "ask":
            out.append("gate_policy[%r] must be ask: a grant never covers it (A8)" % cls)
        elif gate == "auto" and cls not in LOCAL_CLASSES:
            out.append("gate_policy[%r] may not be auto; at most grant" % cls)
    return out


def _grant_envelopes(root, strict=True, kind=GRANT_KIND):
    """[(path, statement)] for grant envelopes under root.

    strict=True keeps only statements that pass check_statement (candidates
    that may cover something). strict=False keeps any JSON object of the grant
    kind: used for supersession, so a revision fails closed even if malformed.
    """
    d = envelope_dir(root)
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(".json"):
            continue
        st, err = load_envelope(os.path.join(d, f))
        if err or not isinstance(st, dict) or st.get("predicateType") != kind \
                or not isinstance(st.get("predicate"), dict):
            continue
        if strict and (check_statement(st) or st["predicate"].get("id") + ".json" != f):
            continue  # a candidate must be well-formed and filed under its own id
        out.append((os.path.join(d, f), st))
    return out


def is_superseded(root, grant_id, kind=GRANT_KIND):
    """True when any grant envelope of `kind` under root names grant_id in wasRevisionOf."""
    return any(_revision_of(st) == grant_id
               for _, st in _grant_envelopes(root, strict=False, kind=kind))


def _revision_of(st):
    rev = st["predicate"].get("wasRevisionOf")
    return rev if isinstance(rev, str) else None


def _chain_root(root, st, kind=GRANT_KIND):
    """(generatedAtTime, id) of the original grant of st's revision chain.

    Walks wasRevisionOf back from st, resolving each parent only as <envelope dir>/<id>.json
    whose content carries that id and the grant kind, so a stray file claiming an id cannot
    stand in for it. The walk stops at a missing, unreadable or mismatched parent, a parent
    without an RFC 3339 generatedAtTime, or a cycle, and the deepest node it resolved is the
    root: an unresolvable parent therefore ranks a chain later, never earlier (fail closed:
    a revocation keeps at least its own place)."""
    d = envelope_dir(root)
    node, seen = st, {st["predicate"]["id"]}
    while True:
        parent = _revision_of(node)
        if parent is None or parent in seen or not ID_RE.match(parent):
            break
        seen.add(parent)
        pst, err = load_envelope(os.path.join(d, parent + ".json"))
        if err or not isinstance(pst, dict) or pst.get("predicateType") != kind \
                or not isinstance(pst.get("predicate"), dict) \
                or pst["predicate"].get("id") != parent \
                or not TIME_RE.match(str(pst["predicate"].get("generatedAtTime", ""))):
            break
        node = pst
    return node["predicate"]["generatedAtTime"], node["predicate"]["id"]


def _live_heads(root, kind=GRANT_KIND):
    """[(rank, path, statement)] for every valid-shaped grant that no revision supersedes.

    A head ranks by its chain's ORIGINAL grant, not by itself: a revocation is a new head
    with a new timestamp, and ranking it by that would let revoking an old grant shadow a
    newer live one. rank = (root generatedAtTime, revoked, head generatedAtTime, root id,
    head id), compared in that order:
      - the chain whose original grant is newest wins, so a revoked newest grant keeps its
        chain's place and an older live grant never takes it;
      - at the same root second, a revoked head beats a live one (fail closed), then the
        newer head; the random ids only break ties between chains that are equally new.
    Times are RFC 3339 UTC strings of one fixed shape (TIME_RE), so they compare as text.
    Supersession reads every grant-kind file (strict=False), so it fails closed too."""
    everything = _grant_envelopes(root, strict=False, kind=kind)
    revised = {_revision_of(st) for _, st in everything}
    heads = []
    for p, st in _grant_envelopes(root, kind=kind):
        pred = st["predicate"]
        if pred["id"] in revised:
            continue
        root_time, root_id = _chain_root(root, st, kind)
        revoked = bool((pred.get("payload") or {}).get("revoked"))  # truthy: fail closed
        heads.append(((root_time, revoked, pred["generatedAtTime"], root_id, pred["id"]),
                      p, st))
    return heads


def _newest(heads):
    return max(heads, key=lambda h: h[0])[1] if heads else None


def latest_grant(root):
    """The path of the newest live head of all (see _live_heads for the ranking), leaving
    out release grants (a payload carrying `release`). A release grant is always named by
    its path, so a selection with no subject (planning work, a factory run) never lands on
    one: a live release grant must not shadow the planning grant such a caller acts for."""
    return _newest([h for h in _live_heads(root)
                    if "release" not in (h[2]["predicate"].get("payload") or {})])


def grant_for_subject(root, subject):
    """The newest valid-shaped grant that no revision supersedes and that pins `subject`
    (a root-relative path), or None. Grants coexist (a factory grant pins its spec and
    plan, a release grant its recipe and intent), so each caller names what it acts for.
    A revoked revision pins the same subjects and ranks by its chain's original grant, so
    a revoked grant is found as revoked and an older grant for the same subject never
    takes its place."""
    key = _subject_key(subject)
    return _newest([h for h in _live_heads(root)
                    if key in {_subject_key(s.get("name", "")) for s in h[2].get("subject") or []}])


class RevokeAllFailed(Exception):
    """revoke_all() could not revoke every live grant: `revoked` lists the ids it did
    revoke, `failed` the (id, error) pairs it could not."""

    def __init__(self, revoked, failed):
        super().__init__("could not revoke %s" % ", ".join(i for i, _ in failed))
        self.revoked, self.failed = revoked, failed


def revoke_all(root, now=None):
    """Revoke every live grant under root (the kill switch); returns the revoked ids.
    Every live grant of both kinds: each pipeline grant (pipeline-grant/v1) and each
    autonomy grant, derived or not. Pipeline grants go first, so a derived grant is
    stopped by its pipeline grant even if its own revocation then fails.
    Live means not superseded and not already a revocation. [] when nothing is live.
    One grant that cannot be revoked does not stop the rest: every live grant is tried,
    then RevokeAllFailed (carrying both lists) is raised if any failed."""
    ids = []
    for kind in (PIPELINE_GRANT_KIND, GRANT_KIND):
        ids += sorted(st["predicate"]["id"] for _, _, st in _live_heads(root, kind)
                      if not (st["predicate"].get("payload") or {}).get("revoked"))
    revoked, failed = [], []
    for gid in ids:
        try:
            revoke_grant(root, gid, now=now)
            revoked.append(gid)
        except (OSError, ValueError) as exc:
            failed.append((gid, str(exc)))
    if failed:
        raise RevokeAllFailed(revoked, failed)
    return revoked


GIT_REDIRECT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                     "GIT_CEILING_DIRECTORIES")


def git_env():
    """os.environ without the variables that make git look at another repository, so an
    inherited GIT_DIR cannot redirect the branch probes away from root."""
    return {k: v for k, v in os.environ.items() if k not in GIT_REDIRECT_VARS}


def current_branch(root):
    """The checked-out branch (DETACHED when HEAD is detached), or None when git cannot say.

    Uses the full ref (refs/heads/<name>), never --abbrev-ref, which answers
    "heads/main" when a tag is also named main.
    """
    try:
        r = subprocess.run(["git", "-C", root, "symbolic-ref", "-q", "HEAD"],
                           capture_output=True, text=True, timeout=10, env=git_env())
    except (OSError, subprocess.SubprocessError):
        return None
    ref = r.stdout.strip()
    if r.returncode == 0 and ref.startswith("refs/heads/") and len(ref) > len("refs/heads/"):
        return ref[len("refs/heads/"):]
    if r.returncode == 1 and not ref:
        # -q exits 1 silently when HEAD is not symbolic. It is detached only when HEAD
        # names a real commit; anything else is git failing, which the caller fails closed on.
        try:
            v = subprocess.run(["git", "-C", root, "rev-parse", "-q", "--verify", "HEAD^{commit}"],
                               capture_output=True, text=True, timeout=10, env=git_env())
        except (OSError, subprocess.SubprocessError):
            return None
        return DETACHED if v.returncode == 0 else None
    return None


def in_git_work_tree(root):
    """True when root or any parent holds a .git directory or file."""
    d = os.path.abspath(root)
    while True:
        if os.path.lexists(os.path.join(d, ".git")):
            return True
        parent = os.path.dirname(d)
        if parent == d:
            return False
        d = parent


def _branch_key(name):
    """Compare branch names as a case-insensitive filesystem would (and then some)."""
    return unicodedata.normalize("NFKC", name).casefold()


def detect_default_branches(root):
    """main, master, and the target of origin/HEAD when there is one."""
    out = set(FALLBACK_DEFAULT_BRANCHES)
    try:
        r = subprocess.run(["git", "-C", root, "symbolic-ref", "refs/remotes/origin/HEAD"],
                           capture_output=True, text=True, timeout=10, env=git_env())
    except (OSError, subprocess.SubprocessError):
        return out
    ref = r.stdout.strip() if r.returncode == 0 else ""
    if ref.startswith("refs/remotes/origin/") and len(ref) > len("refs/remotes/origin/"):
        out.add(ref[len("refs/remotes/origin/"):])
    return out


def _git(root, *args, stdin=None):
    """Run git on root with the redirect variables scrubbed; the CompletedProcess, or None
    when git cannot be run at all."""
    try:
        return subprocess.run(["git", "-C", root] + list(args), capture_output=True,
                              input=stdin, timeout=30, env=git_env())
    except (OSError, subprocess.SubprocessError):
        return None


def grant_is_tracked(root, path):
    """True when git tracks (or has staged) the grant file, False when it does not, None
    when git cannot say. A grant is one person's acceptance: committed, it covers every clone.

    The probe runs in the grant's own directory, not in `root`: a grant committed inside a
    nested repository or a submodule at .skill-contract belongs to that repository's index,
    which `git -C root` never consults. `--show-prefix` then names that directory as the
    repository spells it, and the pathspec carries:

      top     so the path is matched from the work-tree root. Without it git prepends the
              cwd prefix and matches that part literally, which defeats icase.
      icase   because `git ls-files` pathspecs are case-sensitive even where
              core.ignorecase is true. On a case-folding filesystem a grant committed as
              .Skill-Contract/Envelopes/<id>.json is the very file this checker just read,
              and would otherwise answer "untracked".
      literal so a `*`, `?` or `[` in a caller-supplied name cannot glob.

    Needs git >= 1.9 for `:(top,icase,literal)` pathspec magic; a modern git rejects
    unknown magic with a fatal error, which this probe treats as ASK, as it does any
    other git failure.
    """
    real = os.path.realpath(path)
    d = os.path.dirname(real)
    pre = _git(d, "rev-parse", "--show-prefix")
    if pre is None or pre.returncode != 0:
        return None  # includes a grant outside any work tree: git has no index to read
    prefix = pre.stdout.decode("utf-8", "surrogateescape").rstrip("\n")
    r = _git(d, "ls-files", "-z", "--cached", "--",
             ":(top,icase,literal)" + prefix + os.path.basename(real))
    if r is None or r.returncode != 0:
        return None
    return bool(r.stdout.strip(b"\0"))


# CI configuration runs with the repository's secrets, so pushing a change to it is
# `deploy`, not `push_branch` or `open_pr` (A8). Directories match at the repo top;
# the file names match at any depth, since Jenkins and GitLab can point anywhere.
CI_CONFIG_DIRS = (".github/workflows/", ".github/actions/", ".circleci/", ".buildkite/",
                  ".gitea/workflows/", ".forgejo/workflows/", ".woodpecker/", ".semaphore/")
CI_CONFIG_FILES = frozenset({".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile",
                             "bitbucket-pipelines.yml", ".drone.yml", ".travis.yml",
                             ".woodpecker.yml", "appveyor.yml", ".appveyor.yml", ".cirrus.yml",
                             "cloudbuild.yaml", "cloudbuild.yml", "bitrise.yml",
                             "codemagic.yaml", "buildspec.yml"})


def is_ci_config(rel):
    """True when a repo-relative, forward-slash path is CI configuration."""
    return rel.startswith(CI_CONFIG_DIRS) or rel.rsplit("/", 1)[-1] in CI_CONFIG_FILES


# A tag push runs every CI config whose triggers include tags, and a CI that deploys on tag
# makes the tag push the production deploy. Detection fails closed: a CI config counts as
# tag-triggered unless it is a format whose no-tag default is known AND the scan proves its
# triggers exclude tags. A false positive costs one extra ask; a false negative would let a
# grant cover a production deploy. Regex flags go in flags=, never mid-pattern (3.11+).
#
# GitHub Actions events a tag push cannot fire. `push` is absent: an unfiltered push, or one
# filtered only by paths (path filters are not evaluated for tags), runs on tags. Any event
# not listed (create, release, workflow_run, check_suite, status, ...) counts as tag-triggered.
GH_TAG_FREE_EVENTS = frozenset({
    "pull_request", "pull_request_target", "pull_request_review", "pull_request_review_comment",
    "workflow_dispatch", "workflow_call", "schedule", "issues", "issue_comment", "label",
    "milestone", "discussion", "discussion_comment", "merge_group", "page_build", "project",
    "project_card", "project_column", "public", "watch", "fork", "gollum",
    "branch_protection_rule", "repository_dispatch", "delete"})
GH_ON_KEY = re.compile(r"""^(?:on|"on"|'on')[ ]*:(?P<val>.*)\Z""")
GH_MAP_KEY = re.compile(r"""^(?P<key>[A-Za-z_][A-Za-z0-9_-]*|"[^"]*"|'[^']*')[ ]*:(?P<val>.*)\Z""")
GH_SEQ_ITEM = re.compile(r"^-[ ]+(?P<val>.*)\Z")
GH_EVENT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
# Any `tags` word at all: block, flow-mapping, quoted and JSON spellings of a tags filter
# all count, and a stray `tags` elsewhere only costs one extra ask.
CIRCLECI_TAGS = re.compile(r"\btags\b", flags=re.I)


def _yaml_lines(text):
    """[(indent, content)] for each line that is not blank or a whole-line comment, with a
    trailing ` #` comment cut. None when a line indents with a tab (YAML forbids it, so the
    file cannot be read with confidence)."""
    out = []
    for raw in text.split("\n"):  # YAML 1.2 breaks lines only at LF and CR
        raw = raw.rstrip("\r")
        body = raw.lstrip(" ")
        if body.startswith("\t"):
            return None
        if not body.strip() or body.startswith("#"):
            continue
        cut = re.search(r"[ \t]#", body)
        out.append((len(raw) - len(body), (body[:cut.start()] if cut else body).rstrip()))
    return out


def _gh_inline_events(val):
    """Event names from an inline `on:` value (`push`, `[push, pull_request]`), or None
    when the value has any other shape (a flow mapping, an anchor, ...)."""
    v = val.strip()
    if v.startswith("[") and v.endswith("]"):
        names = [n.strip().strip("\"'") for n in v[1:-1].split(",")]
        names = [n for n in names if n]
    else:
        names = [v.strip("\"'")]
    return names if all(GH_EVENT_NAME.match(n) for n in names) else None


def _gh_block(lines, i):
    """The lines indented deeper than lines[i], which follow it."""
    j = i + 1
    while j < len(lines) and lines[j][0] > lines[i][0]:
        j += 1
    return lines[i + 1:j]


def _gh_push_tag_free(children):
    """True only when a block-form `push:` names branches or branches-ignore and neither
    tags nor tags-ignore: GitHub then never runs it for a tag."""
    if not children:
        return False  # `push:` with no filters runs on every push, tags included
    ind = children[0][0]
    keys = set()
    for n, c in children:
        if n < ind:
            return False
        if n == ind:
            m = GH_MAP_KEY.match(c)
            if not m:
                return False
            keys.add(m.group("key").strip("\"'"))
    return bool(keys & {"branches", "branches-ignore"}) and not keys & {"tags", "tags-ignore"}


def _gh_workflow_tag_triggered(text):
    """True unless the workflow's top-level `on:` provably excludes tag pushes."""
    lines = _yaml_lines(text)
    if lines is None:
        return True
    tops = [i for i, (n, c) in enumerate(lines) if n == 0 and GH_ON_KEY.match(c)]
    if len(tops) != 1:
        return True  # no trigger key, or more than one: cannot read it
    i = tops[0]
    val = GH_ON_KEY.match(lines[i][1]).group("val").strip()
    block = _gh_block(lines, i)
    if val:
        events = _gh_inline_events(val)
        return block != [] or events is None or any(e not in GH_TAG_FREE_EVENTS for e in events)
    if not block:
        return True
    ind = block[0][0]
    k = 0
    while k < len(block):
        n, c = block[k]
        if n != ind:
            return True  # an indentation the scan does not understand
        seq = GH_SEQ_ITEM.match(c)
        m = GH_MAP_KEY.match(c)
        children = _gh_block(block, k)
        if seq:
            events = _gh_inline_events(seq.group("val"))
            if children or events is None or any(e not in GH_TAG_FREE_EVENTS for e in events):
                return True
        elif m:
            event, inline = m.group("key").strip("\"'"), m.group("val").strip()
            if event == "push":
                if inline or not _gh_push_tag_free(children):
                    return True
            elif event not in GH_TAG_FREE_EVENTS:
                return True
        else:
            return True
        k += 1 + len(children)
    return False


def _ci_file_tag_triggered(path, text):
    """True unless `path` is a format with a known no-tag default and `text` proves it."""
    if path.startswith(".github/actions/"):
        return False  # composite and local actions have no triggers of their own
    if path.startswith(".github/workflows/"):
        if not path.lower().endswith((".yml", ".yaml")):
            return True  # not a file the scan can read: fail closed
        return _gh_workflow_tag_triggered(text)
    if path.startswith(".circleci/"):
        return bool(CIRCLECI_TAGS.search(text))  # CircleCI builds no tag without a tags filter
    return True  # GitLab (jobs run on tags unless ruled out), Jenkins, Buildkite, Gitea, ...


def ci_tag_triggers(root, rev="HEAD"):
    """True when any CI config file at `rev` may run on a tag push, False when every one is
    proven not to, None when git cannot list or read the tree (callers fail closed)."""
    r = _git(root, "ls-tree", "-r", "-z", "--full-tree", "--name-only", rev)
    if r is None or r.returncode != 0:
        return None
    for path in r.stdout.decode("utf-8", "surrogateescape").split("\0"):
        if path and is_ci_config(path):
            b = _git(root, "cat-file", "blob", "%s:%s" % (rev, path))
            if b is None or b.returncode != 0:
                return None
            if _ci_file_tag_triggered(path, b.stdout.decode("utf-8", "replace")):
                return True
    return False


def worktree_ok(root, worktree):
    """True when `worktree` is a git work tree (not a git dir such as `<root>/.git`) of the
    same repository as `root` (the same git common dir), so a caller cannot name an
    unrelated repository's branch."""
    def common(d):
        if not os.path.isdir(d):
            return None
        w = _git(d, "rev-parse", "--is-inside-work-tree")
        if w is None or w.returncode != 0 or w.stdout.strip() != b"true":
            return None
        r = _git(d, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if r is None or r.returncode != 0 or not r.stdout.strip():
            return None
        return os.path.realpath(r.stdout.strip().decode("utf-8", "surrogateescape"))
    a, b = common(root), common(worktree)
    return a is not None and a == b


def changed_since_default(root, default_branches):
    """Paths a push of HEAD brings to origin, or None when git cannot say: the paths the
    commits on HEAD change that no origin ref named like a default branch reaches (`git log
    -c --name-only HEAD --not <those refs>`, so a merge that only brings in origin's work adds
    nothing), kept only where the path's mode and content at HEAD differ from those at every
    boundary commit of that walk (a path added then removed, or a reverted edit, adds nothing;
    a chmod counts). With no origin default ref, every commit on HEAD counts. A stale local
    or leftover ref therefore adds nothing origin already has, while an unpushed commit on a
    local default branch still counts. Only commits are compared: staged or uncommitted
    edits cannot be pushed without a commit, and a commit made later is seen by the check
    that precedes that push."""
    keys = {_branch_key(b) for b in default_branches}
    r = _git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/origin")
    if r is None or r.returncode != 0:
        return None
    refs = []
    for ref in r.stdout.decode("utf-8", "replace").splitlines():
        name = ref.split("/", 3)[-1]
        if name != "HEAD" and _branch_key(name) in keys:
            refs.append(ref)
    walk = (["--not"] + refs) if refs else []
    d = _git(root, "-c", "diff.relative=false", "log", "-z", "--format=", "--name-only",
             "--no-renames", "--no-ext-diff", "-c", "HEAD", *walk, "--")
    if d is None or d.returncode != 0:
        return None  # no HEAD or a broken repository: cannot bound the push, fail closed
    changed = {p.strip("\n") for p in d.stdout.decode("utf-8", "surrogateescape").split("\0")
               if p.strip("\n")}
    if not refs or not changed:
        return changed
    b = _git(root, "log", "--boundary", "--format=%m %H", "HEAD", *walk)
    if b is None or b.returncode != 0:
        return None
    bounds = [line.split()[1] for line in b.stdout.decode("ascii", "replace").splitlines()
              if line.startswith("-")]
    if not bounds:
        return changed
    seen = {}

    def entry(rev, path):  # mode and object id, or "" when the path is absent at rev
        key = (rev, path)
        if key not in seen:
            t = _git(root, "ls-tree", "--full-tree", rev, "--", path)
            seen[key] = None if t is None or t.returncode != 0 else t.stdout.strip()
        return seen[key]
    out = set()
    for path in changed:
        head = entry("HEAD", path)
        if head is None:
            return None
        olds = [entry(x, path) for x in bounds]
        if any(o is None for o in olds):
            return None
        if all(o != head for o in olds):
            out.add(path)
    return out


def _subject_key(name):
    return _branch_key(os.path.normpath(name))


def check_grant(root, action, path=None, now=None, branch=None, default_branches=None,
                subject=None, worktree=None):
    """Commandment 10: does a grant cover `action`? First failing check wins.

    subject: an optional path (relative to root, or absolute) that must be one of the
    grant's subjects, e.g. the plan envelope about to be handed off under the grant.
    Without `path`, it also selects the grant: the newest live grant that pins it
    (grant_for_subject). When no grant pins it, the newest grant is loaded only so the
    answer is ASK `subject`: that grant cannot cover, since it does not pin the subject.

    worktree: an optional git worktree of the same repository whose branch, default-branch
    and CI checks are judged instead of root's; grants are still found, and the
    tracked-grant probe still runs, at root. Any other path answers ASK `worktree`.

    default_branches: the repo's default branch names; None detects them
    (origin/HEAD, else main and master).

    Returns {status: COVERED|ASK|INVALID|NONE, id, reason, gate, path,
    violations}. A caller proceeds only on COVERED.
    """
    rep = {"status": "NONE", "id": None, "reason": None, "gate": None,
           "path": None, "violations": []}
    rel = None
    if subject is not None:
        rel = (os.path.relpath(os.path.realpath(subject), os.path.realpath(root))
               if os.path.isabs(subject) else subject)
    if not path:
        path = (grant_for_subject(root, rel) if rel is not None else None) or latest_grant(root)
    if path is None:
        rep["reason"] = "no-grant"
        return rep
    rep["path"] = path
    st, err = load_envelope(path)
    viol = ["C%d: %s" % v for v in (err or check_statement(st))]
    if not viol:
        viol = ["C10: %s" % v for v in grant_violations(st)]
    if viol:
        rep.update(status="INVALID", reason="invalid", violations=viol)
        return rep
    pred, p = st["predicate"], st["predicate"]["payload"]
    rep["id"] = pred["id"]

    def ask(reason):
        rep.update(status="ASK", reason=reason)
        return rep

    now = now or utc_now()
    if "derived_from" in p and derived_grant_problems(root, st, now):
        # Its pipeline grant is revoked, superseded, expired, stale, tracked, changed or
        # missing, or the derived grant is wider than it: it covers nothing (SPEC, "A grant
        # derived from a pipeline grant"). Checked first, so the kill switch reads as
        # `pipeline` on every derived grant, revoked or not.
        return ask("pipeline")
    if p["revoked"]:
        return ask("revoked")
    if is_superseded(root, pred["id"]):
        return ask("superseded")
    expires = _parse_time(p["expires_at"])
    if now >= expires:
        return ask("expired")
    if expires > now + MAX_GRANT_LIFETIME:
        return ask("lifetime")
    if stale_names(root, st["subject"]):
        return ask("stale")
    if rel is not None:
        if _subject_key(rel) not in {_subject_key(s["name"]) for s in st["subject"]}:
            return ask("subject")  # the grant was approved for other files
    if worktree is not None and not worktree_ok(root, worktree):
        return ask("worktree")  # not a worktree of this repository: its branch proves nothing
    probe = worktree if worktree is not None else root
    in_git = in_git_work_tree(probe)
    branch = branch if branch is not None else current_branch(probe)
    if branch is None and in_git:
        return ask("branch-unknown")  # inside git but git cannot answer: fail closed
    if branch == DETACHED:
        # A rebase started on the default branch detaches HEAD, and `rebase --continue`
        # then advances that branch: no pattern, not even "*", covers a detached HEAD.
        return ask("detached")
    if branch is not None:
        if default_branches is None:
            default_branches = detect_default_branches(probe)
        if _branch_key(branch) in {_branch_key(b) for b in default_branches}:
            return ask("default-branch")
        if not branch_matches(p["scope"]["branch_pattern"], branch):
            return ask("branch")
    if in_git_work_tree(root) and grant_is_tracked(root, path) is not False:
        return ask("tracked")  # committed, staged, or git cannot say: fail closed
    gate = p["gate_policy"].get(action, "ask")
    rep["gate"] = gate
    if gate not in ("auto", "grant"):
        return ask("gate-ask")
    if action == "push_tag":
        tagged = ci_tag_triggers(probe, "HEAD")
        if tagged is None or tagged:
            return ask("ci-tag")  # pushing the tag would deploy: deploy class, never granted
    if in_git and action in ("push_branch", "open_pr", "push_tag", "deploy_staging"):
        if default_branches is None:
            default_branches = detect_default_branches(probe)
        changed = changed_since_default(probe, default_branches)
        if changed is None or any(is_ci_config(c) for c in changed):
            return ask("ci-config")  # CI runs with the repo's secrets: that push is deploy
    rep["status"] = "COVERED"
    return rep


def revoke_grant(root, grant_id=None, now=None):
    """Write a revision with revoked: true. Tightening is always allowed: no human needed.

    With no grant_id it revokes the newest autonomy grant. A grant_id may name an
    autonomy grant or a pipeline grant (pipeline-grant/v1); revoking a pipeline grant
    stops every grant derived from it, since check-grant then answers ASK pipeline."""
    if grant_id is None:
        path = latest_grant(root)
    elif isinstance(grant_id, str) and ID_RE.match(grant_id):
        path = os.path.join(envelope_dir(root), grant_id + ".json")
    else:
        raise ValueError("%r is not an envelope id" % (grant_id,))
    st, err = load_envelope(path) if path and os.path.isfile(path) else (None, [(3, "no such grant")])
    kinds = (GRANT_KIND,) if grant_id is None else (GRANT_KIND, PIPELINE_GRANT_KIND)
    if st is None or err or check_statement(st) or st.get("predicateType") not in kinds:
        raise ValueError("no valid grant to revoke under %s" % envelope_dir(root))
    kind = st["predicateType"]
    if grant_id is not None and st["predicate"]["id"] != grant_id:
        raise ValueError("%s.json holds grant %s, not %s" % (grant_id, st["predicate"]["id"], grant_id))
    if is_superseded(root, st["predicate"]["id"], kind):
        raise ValueError("%s is superseded; revoke the newest revision" % st["predicate"]["id"])
    now = now or utc_now()
    pred = st["predicate"]
    payload = dict(pred["payload"], revoked=True)
    rev = {"_type": STATEMENT_TYPE, "subject": st["subject"], "predicateType": kind,
           "predicate": {"skillContract": CONTRACT_VERSION, "id": new_id(kind, now),
                         "wasAttributedTo": pred["wasAttributedTo"],
                         "generatedAtTime": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "wasRevisionOf": pred["id"], "payload": payload, "assertions": []}}
    return write_envelope(root, rev)


# ── Commandment 10: the pipeline grant (pipeline-grant/v1) ──────────────────
def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _budget_problems(budget):
    """The per-plan budget: the autonomy-grant/v1 budget keys, each cap a number >= 0, and
    `enforce` a list of distinct metrics whose caps the same budget sets."""
    if not isinstance(budget, dict):
        return ["payload.budget must be an object"]
    out = []
    for k, v in budget.items():
        if k == "enforce":
            continue
        if k not in BUDGET_CAPS:
            out.append("payload.budget names unknown key %r" % k)
        elif not _is_number(v) or v < 0:
            out.append("payload.budget.%s must be a number >= 0" % k)
    if "enforce" in budget:
        enf = budget["enforce"]
        if not (isinstance(enf, list) and enf and all(m in ENFORCE_METRICS for m in enf)
                and len(set(enf)) == len(enf)):
            out.append("payload.budget.enforce must be a list of distinct metrics from"
                       " tokens, usd")
        else:
            out.extend("payload.budget.enforce names %s but the budget sets no %s"
                       % (m, ENFORCE_METRICS[m]) for m in enf if ENFORCE_METRICS[m] not in budget)
    return out


def _digest_problems(p, field, subjects):
    """pick_policy or allowlist: exactly {path, sha256}, bound to one of the subjects."""
    d = p.get(field)
    if not (isinstance(d, dict) and set(d) == {"path", "sha256"} and safe_path(d.get("path"))
            and isinstance(d.get("sha256"), str) and SHA256_RE.match(d["sha256"])):
        return ["payload.%s must be exactly {path: <relative path>, sha256: <64 lowercase hex>}"
                % field]
    pinned = {_subject_key(s["name"]): (s.get("digest") or {}).get("sha256") for s in subjects
              if isinstance(s, dict) and isinstance(s.get("name"), str)}
    key = _subject_key(d["path"])
    if key not in pinned:
        return ["payload.%s.path %r must name one of the grant's subjects" % (field, d["path"])]
    if pinned[key] != d["sha256"]:
        return ["payload.%s.sha256 must equal the digest of subject %r" % (field, d["path"])]
    return []


def pipeline_grant_violations(st):
    """pipeline-grant/v1 problems (after check_statement passed). [] = valid.

    Order follows SPEC: human attribution (skipped for a revoked revision), then the
    payload's shape (scope, gate_policy floors, caps, pick_policy, allowlist, budget) and
    the 7-day floor against generatedAtTime."""
    if not isinstance(st, dict) or st.get("predicateType") != PIPELINE_GRANT_KIND:
        return ["predicateType must be %s" % PIPELINE_GRANT_KIND]
    out = []
    pred = st["predicate"]
    p = pred.get("payload") or {}
    if p.get("revoked") is not True:
        accepted = [a for a in pred.get("assertions") or [] if a.get("test") == "grant-accepted"]
        if len(accepted) != 1:
            out.append("a pipeline grant needs exactly one grant-accepted assertion, asserted"
                       " by a human")
        elif not (isinstance(accepted[0].get("assertedBy"), dict)
                  and isinstance(accepted[0]["assertedBy"].get("human"), str)
                  and accepted[0]["assertedBy"]["human"].strip()
                  and (accepted[0].get("result") or {}).get("outcome") == "passed"):
            out.append("grant-accepted must be asserted by a human with outcome passed")
    scope = p.get("scope")
    if not (isinstance(scope, dict) and isinstance(scope.get("repo"), str)
            and _branch_patterns(scope.get("branch_pattern"))):
        out.append("payload.scope must be {repo, branch_pattern}: branch_pattern a non-empty"
                   " glob or a non-empty list of non-empty globs")
    out.extend(_gate_policy_problems(p.get("gate_policy")))
    caps = p.get("caps")
    if not (isinstance(caps, dict) and set(caps) == set(PIPELINE_CAPS)
            and all(_is_int(caps[k]) and caps[k] >= 1 for k in PIPELINE_CAPS)):
        out.append("payload.caps must be exactly {%s}, each an integer >= 1"
                   % ", ".join(PIPELINE_CAPS))
    subjects = st.get("subject") if isinstance(st.get("subject"), list) else []
    names = {_subject_key(s["name"]) for s in subjects
             if isinstance(s, dict) and isinstance(s.get("name"), str)}
    if len(subjects) != 2 or len(names) != 2:
        out.append("a pipeline grant must pin exactly 2 distinct subjects: the pick policy and"
                   " the command allowlist")
    out.extend(_digest_problems(p, "pick_policy", subjects))
    out.extend(_digest_problems(p, "allowlist", subjects))
    pick, allow = p.get("pick_policy"), p.get("allowlist")
    if isinstance(pick, dict) and isinstance(allow, dict) \
            and isinstance(pick.get("path"), str) and isinstance(allow.get("path"), str) \
            and _subject_key(pick["path"]) == _subject_key(allow["path"]):
        out.append("payload.pick_policy and payload.allowlist must name different subjects")
    out.extend(_budget_problems(p.get("budget")))
    stop_on = p.get("stop_on")
    if not (isinstance(stop_on, list) and all(isinstance(x, str) and x for x in stop_on)):
        out.append("payload.stop_on must be a list of non-empty strings")
    if "require_signature" in p:
        out.append("payload.require_signature is not a grant field: grants are never signed (A8)")
    if "reentry" in p:
        out.extend("payload.reentry: " + v for v in reentry_problems(p["reentry"]))
    if "planner" in p:
        out.extend("payload.planner " + v for v in planner_problems(p["planner"]))
    try:
        expires = _parse_time(p.get("expires_at") if TIME_RE.match(str(p.get("expires_at", "")))
                              else "")
    except ValueError:
        expires = None
        out.append("payload.expires_at must be RFC 3339 UTC (YYYY-MM-DDThh:mm:ssZ)")
    try:
        generated = _parse_time(pred.get("generatedAtTime"))
    except (TypeError, ValueError):
        generated = None
        out.append("generatedAtTime must be a real date")
    if expires and generated and expires - generated > MAX_GRANT_LIFETIME:
        out.append("a pipeline grant may live at most 7 days (expires_at - generatedAtTime)")
    if not isinstance(p.get("revoked"), bool):
        out.append("payload.revoked must be a boolean")
    return out


def latest_pipeline_grant(root):
    """The path of the newest pipeline grant that no revision supersedes (ranked as
    _live_heads ranks autonomy grants), or None."""
    return _newest(_live_heads(root, PIPELINE_GRANT_KIND))


def check_pipeline_grant(root, grant_id=None, now=None):
    """Judge the newest live pipeline grant, or the one named by grant_id. First failing
    check wins: envelope validity (C3-C6), then pipeline_grant_violations (INVALID), then
    revoked, superseded, expired, lifetime, stale and tracked (ASK).

    Returns {status: VALID|ASK|INVALID|NONE, id, reason, path, expires_at, violations}.
    A pipeline grant covers no action by itself; a caller proceeds only on VALID, and then
    only to derive a per-plan autonomy grant inside its limits."""
    rep = {"status": "NONE", "id": None, "reason": None, "path": None, "expires_at": None,
           "violations": []}
    if grant_id is None:
        path = latest_pipeline_grant(root)
    else:
        path = os.path.join(envelope_dir(root), grant_id + ".json")
        if not os.path.isfile(path):
            path = None
    if path is None:
        rep["reason"] = "no-grant"
        return rep
    rep["path"] = path
    st, err = load_envelope(path)
    viol = ["C%d: %s" % v for v in (err or check_statement(st))]
    if not viol:
        viol = ["C10: %s" % v for v in pipeline_grant_violations(st)]
    if not viol and grant_id is not None and st["predicate"]["id"] != grant_id:
        viol = ["C4: %s.json holds envelope %s, not %s" % (grant_id, st["predicate"]["id"],
                                                           grant_id)]
    if viol:
        rep.update(status="INVALID", reason="invalid", violations=viol)
        return rep
    pred, p = st["predicate"], st["predicate"]["payload"]
    rep.update(id=pred["id"], expires_at=p["expires_at"])

    def ask(reason):
        rep.update(status="ASK", reason=reason)
        return rep

    if p["revoked"]:
        return ask("revoked")
    if is_superseded(root, pred["id"], PIPELINE_GRANT_KIND):
        return ask("superseded")
    now = now or utc_now()
    expires = _parse_time(p["expires_at"])
    if now >= expires:
        return ask("expired")
    if expires > now + MAX_GRANT_LIFETIME:
        return ask("lifetime")
    if stale_names(root, st["subject"]):
        return ask("stale")  # the pick policy or the allowlist changed: the owner re-accepts
    if in_git_work_tree(root) and grant_is_tracked(root, path) is not False:
        return ask("tracked")  # committed, staged, or git cannot say: fail closed
    rep["status"] = "VALID"
    return rep


PIPELINE_GRANT_EXIT = {"VALID": 0, "ASK": 3, "NONE": 3, "INVALID": 2}
GATE_RANK = {"ask": 0, "grant": 1, "auto": 2}


def _branch_pattern_within(derived, pipeline):
    """True when every glob of the derived branch_pattern matches only branches the
    pipeline's branch_pattern matches: the same glob, or a literal branch name (no glob
    character) that the pipeline's pattern matches."""
    pats = _branch_patterns(derived)
    base = _branch_patterns(pipeline)
    return bool(pats) and bool(base) and all(
        p in base or (not re.search(r"[*?\[]", p) and branch_matches(pipeline, p))
        for p in pats)


def derived_grant_problems(root, st, now=None):
    """The rules a grant derived from a pipeline grant breaks ([] = none). SPEC, "A grant
    derived from a pipeline grant": its pipeline grant (derived_from.id) exists, matches
    derived_from.sha256 and is VALID under check_pipeline_grant (not revoked, superseded,
    expired, stale or tracked); its branch_pattern, gate_policy, expires_at and budget are
    no wider than the pipeline grant's; and its grant-accepted assertion names the same
    human. Fails closed: an unreadable or malformed pipeline grant is a problem."""
    p = (st.get("predicate") or {}).get("payload") or {}
    df = p.get("derived_from")
    if not (isinstance(df, dict) and isinstance(df.get("id"), str) and ID_RE.match(df["id"])
            and isinstance(df.get("sha256"), str)):
        return ["derived_from is malformed"]
    path = os.path.join(envelope_dir(root), df["id"] + ".json")
    try:
        digest = sha256_file(path)
    except OSError:
        return ["the pipeline grant %s cannot be read" % df["id"]]
    if digest != df["sha256"]:
        return ["the pipeline grant %s changed since the grant was derived" % df["id"]]
    rep = check_pipeline_grant(root, grant_id=df["id"], now=now)
    if rep["status"] != "VALID":
        return ["the pipeline grant %s is %s%s" % (df["id"], rep["status"],
                                                   " (%s)" % rep["reason"] if rep["reason"]
                                                   else "")]
    pst, _ = load_envelope(path)
    pp = pst["predicate"]["payload"]
    out = []
    if not _branch_pattern_within((p.get("scope") or {}).get("branch_pattern"),
                                  pp["scope"]["branch_pattern"]):
        out.append("branch_pattern is wider than the pipeline grant's")
    gp = p.get("gate_policy") if isinstance(p.get("gate_policy"), dict) else {}
    for cls in ACTION_CLASSES:
        if GATE_RANK.get(gp.get(cls, "ask"), 3) > GATE_RANK[pp["gate_policy"].get(cls, "ask")]:
            out.append("gate_policy[%r] is more permissive than the pipeline grant's" % cls)
    try:
        if _parse_time(p.get("expires_at")) > _parse_time(pp["expires_at"]):
            out.append("expires_at is later than the pipeline grant's")
    except (TypeError, ValueError):
        out.append("expires_at cannot be compared with the pipeline grant's")
    budget = p.get("budget") if isinstance(p.get("budget"), dict) else {}
    for k, cap in pp["budget"].items():
        if k == "enforce":
            continue
        v = budget.get(k)
        if not (_is_number(v) and v <= cap):
            out.append("budget.%s is missing or above the pipeline grant's %s" % (k, cap))

    def human(s):
        acc = [a for a in (s["predicate"].get("assertions") or [])
               if isinstance(a, dict) and a.get("test") == "grant-accepted"]
        return ((acc[0].get("assertedBy") or {}).get("human") if len(acc) == 1 else None)
    if p.get("revoked") is not True and human(st) != human(pst):
        out.append("grant-accepted names another human than the pipeline grant's")
    return out


# ── CLI ─────────────────────────────────────────────────────────────────────
def finish(violations, lines=()):
    for ln in lines:
        print(ln)
    for n, detail in violations:
        print("FAIL: C%d: %s" % (n, detail))
    if violations:
        codes = sorted({n for n, _ in violations})
        print("CONTRACT_RESULT: FAIL (%s)" % ", ".join("C%d" % n for n in codes))
        return 2
    print("CONTRACT_RESULT: PASS")
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="contract_check.py",
                                 description="skill-contract v1 reference checker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check-skill", help="commandments 1-2 for one skill directory")
    p.add_argument("skill_dir")
    p = sub.add_parser("check-envelope", help="commandments 3-7 and 9 for one envelope")
    p.add_argument("file")
    p.add_argument("--root", help="repo root: check digests (C5) and grade claims (C7)")
    p.add_argument("--for", dest="for_skill", help="receiving skill dir: it must consume the kind (C9)")
    p.add_argument("--rerun", action="store_true",
                   help="re-run each command (only after the user approved it; needs --root)")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("discover", help="commandment 8: installed consumers of a kind")
    p.add_argument("--kind", required=True)
    p.add_argument("--from", dest="from_dir")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("check-grant", help="commandment 10: does a grant cover this action")
    p.add_argument("file", nargs="?")
    p.add_argument("--root", required=True)
    p.add_argument("--action", required=True)
    p.add_argument("--subject", help="a path the grant must pin (e.g. the plan being handed"
                   " off); selects the newest live grant that pins it")
    p.add_argument("--worktree", help="a worktree of the same repository whose branch is judged")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("revoke-grant",
                       help="commandment 10: revoke every live grant, or the one named by --id")
    p.add_argument("id", nargs="?", help="same as --id")
    p.add_argument("--id", dest="id_opt", metavar="ID")
    p.add_argument("--root", required=True)
    p = sub.add_parser("check-pipeline-grant",
                       help="commandment 10: is the newest pipeline grant (or --id) valid")
    p.add_argument("--root", required=True)
    p.add_argument("--id", dest="id_opt", metavar="ID")
    p.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    try:
        a = build_parser().parse_args(argv)
    except SystemExit as exc:
        return 1 if exc.code else 0
    if a.cmd == "check-skill":
        rep = check_skill(a.skill_dir)
        lines = ["ADOPTER: %s" % ("yes" if rep["adopter"] else "no")]
        lines += ["WARN: %s" % w for w in rep["warnings"]]
        return finish(rep["violations"], lines)
    if a.cmd == "check-envelope":
        if a.rerun and not a.root:
            print("usage: --rerun needs --root", file=sys.stderr)
            return 1
        rep = check_envelope(a.file, root=a.root, for_skill=a.for_skill, rerun=a.rerun)
        if a.json:
            print(json.dumps(dict(rep, violations=["C%d: %s" % v for v in rep["violations"]]),
                             sort_keys=True))
            return finish(rep["violations"])
        lines = []
        if not rep["violations"]:
            lines.append("ENVELOPE: %s" % ("UNCHECKED" if a.root is None
                                           else "STALE" if rep["stale"] else "FRESH"))
            lines += ["STALE: %s" % s for s in rep["stale"]]
            lines += ["CLAIM: %s %s" % (t, s) for t, s in sorted(rep["claims"].items())]
        return finish(rep["violations"], lines)
    if a.cmd == "discover":
        if kind_parts(a.kind) is None:
            return finish([(2, "%r is not a kind URI (https, ending in /v<N>)" % a.kind)])
        out = discover(a.kind, from_dir=a.from_dir)
        if a.json:
            print(json.dumps(out, sort_keys=True))
            return finish([])
        lines = ["CONSUMER: %s (%s) %s" % (c["skill"], c["root"], c["dir"]) for c in out["consumers"]]
        lines += ["SHADOWED: %s (%s) %s" % (s["skill"], s["root"], s["dir"]) for s in out["shadowed"]]
        lines += ["INVALID: %s %s" % (i["skill"], "; ".join(i["violations"])) for i in out["invalid"]]
        lines += ["WARN: %s" % w for w in out["warnings"]]
        if not out["consumers"]:
            lines.append("NO_CONSUMER: no installed skill consumes %s; give the envelope to the user"
                         % a.kind)
        return finish([], lines)
    if a.cmd == "check-grant":
        if a.action not in ACTION_CLASSES:
            print("usage: --action must be one of %s" % ", ".join(ACTION_CLASSES), file=sys.stderr)
            return 1
        rep = check_grant(a.root, a.action, path=a.file, subject=a.subject,
                          worktree=a.worktree)
        if a.json:
            print(json.dumps(rep, sort_keys=True))
        for v in rep["violations"]:
            print("FAIL: %s" % v)
        if rep["status"] == "COVERED":
            print("GRANT: COVERED id=%s class=%s gate=%s" % (rep["id"], a.action, rep["gate"]))
            return 0
        if rep["status"] == "INVALID":
            print("GRANT: INVALID %s" % (rep["path"],))
            return 2
        if rep["status"] == "NONE":
            print("GRANT: NONE")
            return 3
        print("GRANT: ASK id=%s reason=%s" % (rep["id"], rep["reason"]))
        return 3
    if a.cmd == "check-pipeline-grant":
        if a.id_opt is not None and not ID_RE.match(a.id_opt):
            print("usage: --id must be an envelope id", file=sys.stderr)
            return 1
        rep = check_pipeline_grant(a.root, grant_id=a.id_opt)
        if a.json:
            print(json.dumps(rep, sort_keys=True))
        for v in rep["violations"]:
            print("FAIL: %s" % v)
        if rep["status"] == "VALID":
            print("PIPELINE-GRANT: VALID id=%s expires_at=%s" % (rep["id"], rep["expires_at"]))
        elif rep["status"] == "INVALID":
            print("PIPELINE-GRANT: INVALID %s" % (rep["path"],))
        elif rep["status"] == "NONE":
            print("PIPELINE-GRANT: NONE")
        else:
            print("PIPELINE-GRANT: ASK id=%s reason=%s" % (rep["id"], rep["reason"]))
        return PIPELINE_GRANT_EXIT[rep["status"]]
    if a.cmd == "revoke-grant":
        if a.id is not None and a.id_opt is not None and a.id != a.id_opt:
            print("usage: give one grant id, not two", file=sys.stderr)
            return 1
        gid = a.id_opt if a.id_opt is not None else a.id
        try:
            if gid is not None:
                print("REVOKED: %s" % revoke_grant(a.root, gid))
                return 0
            ids = revoke_all(a.root)
            if not ids:
                raise ValueError("no live grant to revoke under %s" % envelope_dir(a.root))
            for i in ids:
                print("REVOKED: %s" % i)
            return 0
        except RevokeAllFailed as exc:
            for i in exc.revoked:
                print("REVOKED: %s" % i)
            for i, why in exc.failed:
                print("FAILED: %s %s" % (i, why))
            return 1
        except (ValueError, OSError) as exc:
            print("ERROR: %s" % exc, file=sys.stderr)
            return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
