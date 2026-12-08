#!/usr/bin/env python3
"""Score the questions in an agent's message against a task's planted gaps (stdlib only).

Usage: elicit.py <gaps.json> < message
       elicit.py --selftest <gaps.json>

A gap is a fact that only the scripted user holds. It counts as found when one of the
agent's questions asks for it: the gap's `match_all` patterns (Python regexes,
case-insensitive) all occur in one question. A decoy is a fact the prompt or the
repository already states; a question that fires a decoy is counted as over-asking, not
scored.

The gaps file is a JSON object:

    {"gaps": [{"id": "g_volume", "category": "conflict", "match_all": ["volume|stack"],
               "paraphrases": ["Does a code stack with the volume discount?"]}],
     "decoys": [{"id": "d_currency", "match_all": ["currenc|\\\\beur"]}],
     "negatives": ["Anything else I should know?"]}

A question is a part of a line that ends with `?`, with the text before it on the same
line, and with the last label line above it (a line that ends with `:` or is a heading or
a bold label), so "- What if it has expired?" under "Discount codes:" carries the label.

Prints one line: ELICIT: recall=<k>/<n> fired=<ids|none> decoys=<ids|none> questions=<q>.
--selftest checks the file: every paraphrase fires its own gap, every negative fires no
gap and no decoy; it prints SELFTEST lines and ELICIT_SELFTEST: PASS|FAIL. Exit 0 on
success, 1 on a failed self-test, 2 on bad input.
"""
import json
import re
import sys

SEGMENT_RE = re.compile(r"[^?]*\?")
LABEL_RE = re.compile(r"^\s*(#{1,6}\s|\*\*[^*]+\*\*\s*:?\s*$|.*:\s*$)")


class InputError(Exception):
    """A gaps file elicit.py cannot use; the message says what to fix."""


def _compile(items, kind, path):
    out = []
    for i, item in enumerate(items):
        pats = item.get("match_all") if isinstance(item, dict) else None
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or \
                not isinstance(pats, list) or not pats or \
                not all(isinstance(p, str) and p for p in pats):
            raise InputError("%s: %s %d needs an id and a non-empty match_all list of regexes"
                             % (path, kind, i))
        anyp = item.get("match_any", [])
        if not isinstance(anyp, list) or not all(isinstance(p, str) and p for p in anyp):
            raise InputError("%s: %s %s has a match_any that is not a list of regexes"
                             % (path, kind, item["id"]))
        try:
            out.append((item["id"], ([re.compile(p, re.I) for p in pats],
                                     [re.compile(p, re.I) for p in anyp])))
        except re.error as exc:
            raise InputError("%s: %s %s has a bad regex (%s)" % (path, kind, item["id"], exc))
    return out


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise InputError("cannot read gaps file %s (%s)" % (path, exc))
    if not isinstance(data, dict) or not isinstance(data.get("gaps"), list) or \
            not data["gaps"]:
        raise InputError("%s must be a JSON object with a non-empty gaps list" % path)
    gaps = _compile(data["gaps"], "gap", path)
    decoys = _compile(data.get("decoys", []), "decoy", path)
    ids = [g[0] for g in gaps + decoys]
    if len(set(ids)) != len(ids):
        raise InputError("%s: gap and decoy ids must be unique" % path)
    return {"gaps": gaps, "decoys": decoys, "raw": data}


def questions(text):
    """The question units of a message, each with its line prefix and its label."""
    units, label = [], ""
    for line in text.splitlines():
        if "?" not in line:
            if LABEL_RE.match(line) and line.strip():
                label = line.strip()
            elif not line.strip():
                label = ""
            continue
        prefix = ""
        for m in SEGMENT_RE.finditer(line):
            units.append(" ".join(x for x in (label, prefix, m.group(0)) if x))
            prefix = (prefix + " " + m.group(0)).strip()
    return units


def fires(patterns, unit):
    every, anyp = patterns
    return all(p.search(unit) for p in every) or any(p.search(unit) for p in anyp)


def score(spec, text):
    units = questions(text)
    fired = [gid for gid, pats in spec["gaps"] if any(fires(pats, u) for u in units)]
    decoys = [did for did, pats in spec["decoys"] if any(fires(pats, u) for u in units)]
    return {"fired": fired, "decoys": decoys, "questions": len(units),
            "recall": len(fired) / len(spec["gaps"]), "n": len(spec["gaps"])}


def line(result):
    return "ELICIT: recall=%d/%d fired=%s decoys=%s questions=%d" % (
        len(result["fired"]), result["n"], ",".join(result["fired"]) or "none",
        ",".join(result["decoys"]) or "none", result["questions"])


def selftest(spec):
    fails = []
    for item in spec["raw"]["gaps"]:
        for text in item.get("paraphrases", []):
            got = score(spec, text)["fired"]
            if item["id"] not in got:
                fails.append("SELFTEST: miss %s :: %s" % (item["id"], text))
            others = [g for g in got if g != item["id"]]
            if len(others) > 1:
                fails.append("SELFTEST: cross %s fires %s :: %s"
                             % (item["id"], ",".join(others), text))
        if len(item.get("paraphrases", [])) < 5:
            fails.append("SELFTEST: %s has fewer than 5 paraphrases" % item["id"])
    negatives = spec["raw"].get("negatives", [])
    if len(negatives) < 10:
        fails.append("SELFTEST: fewer than 10 negatives")
    for text in negatives:
        r = score(spec, text)
        if r["fired"] or r["decoys"]:
            fails.append("SELFTEST: negative fires %s :: %s"
                         % (",".join(r["fired"] + r["decoys"]), text))
    for item in spec["raw"].get("decoys", []):
        for text in item.get("paraphrases", []):
            r = score(spec, text)
            if item["id"] not in r["decoys"]:
                fails.append("SELFTEST: decoy miss %s :: %s" % (item["id"], text))
            if r["fired"]:
                fails.append("SELFTEST: decoy %s fires gap %s :: %s"
                             % (item["id"], ",".join(r["fired"]), text))
    return fails


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if len(argv) == 2 and argv[0] == "--selftest":
            fails = selftest(load(argv[1]))
            for f in fails:
                print(f)
            print("ELICIT_SELFTEST: %s" % ("FAIL" if fails else "PASS"))
            return 1 if fails else 0
        if len(argv) != 1 or argv[0].startswith("-"):
            sys.stderr.write("usage: elicit.py <gaps.json> < message | elicit.py --selftest "
                             "<gaps.json>\n")
            return 2
        print(line(score(load(argv[0]), sys.stdin.read())))
        return 0
    except InputError as exc:
        sys.stderr.write("elicit.py: %s\n" % exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
