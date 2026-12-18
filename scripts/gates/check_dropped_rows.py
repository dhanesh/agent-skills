#!/usr/bin/env python3
"""Each BCP 14 register row that a lean SKILL.md body drops names what replaces it
(workflow-file spec R17). Stdlib only.

Usage: check_dropped_rows.py <skill> [--body <file> | --ref <git ref>] [--root <repo>]

The lean body is read from --body, or from `<ref>:<skill>/SKILL.md` (default ref:
bench/lean-sfp, the lean body that the frozen bench plan pins). A row is dropped when its
rule (final MUST, SHOULD or MAY, not marked `removed`) quotes no sentence of the lean body,
by the same presence test as scripts/gates/bcp14_registry.py. Each dropped row needs a line
in the "### Dropped by the lean body" table of the skill's section of
docs/rfc2119/2026-09-19-classification.md:

    | c12 | check: spec-first-planning/assets/test_workflow.py::GrantTest |
    | c30 | decision: 2026-12-12 18:25 IST |

A check names a tracked file, and optionally `::<name>`, a name that the file holds. A
decision names the date and time of an entry in docs/decisions.md.

Output: `DROPPED: <id> <check|decision> ...` per dropped row with a valid line, `FAIL: ...`
per problem, then `DROPS_RESULT: PASS (<n> dropped)` or `DROPS_RESULT: FAIL`. Exit 0 on
PASS, 1 on FAIL, 2 when the body or the register cannot be read.
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bcp14_registry as B  # noqa: E402

DEFAULT_REF = "bench/lean-sfp"
DROP_ROW = re.compile(r"^\|\s*(c\d+)\s*\|\s*(check|decision):\s*(.+?)\s*\|\s*$")


def drop_lines(register, skill):
    """{row id: (kind, value)} from the skill section's "Dropped by the lean body" table."""
    out, cur, inside = {}, None, False
    with open(register, encoding="utf-8") as f:
        for ln in f:
            h = re.match(r"^## (\S+)", ln)
            if h:
                cur, inside = h.group(1), False
                continue
            if cur != skill:
                continue
            if ln.startswith("### "):
                inside = ln.strip() == "### Dropped by the lean body"
                continue
            m = DROP_ROW.match(ln.rstrip("\n")) if inside else None
            if m:
                out[m.group(1)] = (m.group(2), m.group(3))
    return out


def present_in(rows, text):
    """{row id: bool}: the bcp14 gate's presence test over a SKILL.md text."""
    body = B.body_of(text)
    texts = [B.normalise(raw)[0] for raw in B.blocks(body)] + B.fenced_texts(body)
    raw_lines = {ln.strip() for ln in body}
    whole = B.normalise(" ".join(B.QUOTE.sub("", ln).strip() for ln in body))[0]
    out = {}
    for r in rows:
        if len(r["prefix"]) >= B.MIN_PREFIX:
            out[r["id"]] = any(B.quoted_in(r, t) for t in texts)
        elif r["prefix"]:
            out[r["id"]] = r["prefix"] in whole
        else:
            out[r["id"]] = r["sentence"].replace("\\|", "|").strip() in raw_lines
    return out


def valid(kind, value, root):
    if kind == "check":
        path, _, name = value.partition("::")
        full = os.path.join(root, path.strip())
        if not os.path.isfile(full):
            return "the check file %s does not exist" % path.strip()
        if name:
            with open(full, encoding="utf-8") as f:
                if name.strip() not in f.read():
                    return "%s holds no %s" % (path.strip(), name.strip())
        return None
    stamp = value.strip()
    with open(os.path.join(root, "docs", "decisions.md"), encoding="utf-8") as f:
        log = f.read()
    if not re.search(r"^- %s\b" % re.escape(stamp), log, re.M):
        return "docs/decisions.md has no entry dated %s" % stamp
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("skill")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--body")
    g.add_argument("--ref", default=DEFAULT_REF)
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(HERE)))
    a = ap.parse_args(argv)
    register = os.path.join(a.root, B.REGISTER)
    try:
        if a.body:
            with open(a.body, encoding="utf-8") as f:
                text = f.read()
        else:
            p = subprocess.run(["git", "-C", a.root, "show", "%s:%s/SKILL.md" % (a.ref, a.skill)],
                               capture_output=True, text=True)
            if p.returncode != 0:
                raise OSError(p.stderr.strip() or "git show failed")
            text = p.stdout
        rows = B.parse_register(register).get(a.skill)
    except OSError as e:
        print("check_dropped_rows.py: cannot read the lean body or the register: %s" % e,
              file=sys.stderr)
        return 2
    if rows is None:
        print("FAIL: the register has no section for %s" % a.skill)
        print("DROPS_RESULT: FAIL")
        return 1
    rules = [r for r in rows if not r["removed"] and r["level"] != "plain"]
    here = present_in(rules, text)
    lines, bad, n = drop_lines(register, a.skill), False, 0
    for r in rules:
        if here[r["id"]]:
            if r["id"] in lines:
                print("FAIL: row %s has a drop line, but the lean body keeps it" % r["id"])
                bad = True
            continue
        n += 1
        if r["id"] not in lines:
            print("FAIL: row %s (%s) is dropped by the lean body and names no check or "
                  "decision: %s" % (r["id"], r["final"], r["sentence"][:120]))
            bad = True
            continue
        kind, value = lines[r["id"]]
        why = valid(kind, value, a.root)
        if why:
            print("FAIL: row %s: %s" % (r["id"], why))
            bad = True
        else:
            print("DROPPED: %s %s %s" % (r["id"], kind, value))
    print("DROPS_RESULT: %s" % ("FAIL" if bad else "PASS (%d dropped)" % n))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
