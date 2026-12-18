#!/usr/bin/env python3
"""Check the frozen bench plan in the decision log (workflow-file spec R16). Stdlib only.

Usage: check_frozen_plan.py <decisions.md> [--runs <runs folder>]

The owner freezes the bench plan before the first session, as one entry of the decision
log: a bullet that starts with `- YYYY-MM-DD HH:MM IST, frozen bench plan`, and its
indented lines. The entry must:

- pin a commit (7 to 40 hex digits) for arm (a) and arm (c), and f08ad3e for arm (b);
- name arm (d), the arm with no factory skill (each arm on its own line);
- give the cap as `cap: $<amount>`;
- give the thresholds against arm (d): `cost per success` and `wall per success`, each
  with a number.

With `--runs`, every `run.json` under the runs folder must be newer than the entry, so
no session ran before the plan was frozen. The last entry wins when there are several.

Prints one `FAIL: <what is wrong>` line per problem, then `FROZEN_PLAN: ok <date> <time>
IST` or `FROZEN_PLAN: FAIL (<n>)`. Exit 0 when it passes, 1 when it fails, 2 for a usage
error or a log that cannot be read.
"""
import argparse
import calendar
import os
import re
import sys
import time

ENTRY_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) IST, frozen bench plan\b.*$",
                      re.M)
COMMIT = r"[0-9a-f]{7,40}"
IST_OFFSET = 5 * 3600 + 30 * 60  # IST is UTC+05:30 all year


def entry_text(text):
    """(date, time, body) of the last frozen-plan entry, or None."""
    matches = list(ENTRY_RE.finditer(text))
    if not matches:
        return None
    m = matches[-1]
    lines = [m.group(0)]
    for line in text[m.end():].split("\n")[1:]:
        if line.startswith("  ") or not line.strip():
            if not line.strip() and lines and not lines[-1].strip():
                break
            lines.append(line)
        else:
            break
    return m.group(1), m.group(2), "\n".join(lines)


def problems(body):
    out = []
    for arm in ("a", "c"):
        m = re.search(r"(?m)^\s+arm \(%s\):\s*(\S+)" % arm, body)
        if not m:
            out.append("arm (%s) is not named" % arm)
        elif not re.fullmatch(COMMIT, m.group(1).rstrip(",;")):
            out.append("arm (%s) pins no commit (got %r)" % (arm, m.group(1)))
    m = re.search(r"(?m)^\s+arm \(b\):\s*(\S+)", body)
    if not m:
        out.append("arm (b) is not named")
    elif m.group(1).rstrip(",;") != "f08ad3e":
        out.append("arm (b) must pin f08ad3e (got %r)" % m.group(1))
    if not re.search(r"(?m)^\s+arm \(d\):", body):
        out.append("arm (d) is not named")
    if not re.search(r"\bcap:\s*\$\d+(\.\d+)?\b", body):
        out.append("the cap is missing (write `cap: $<amount>`)")
    for name in ("cost per success", "wall per success"):
        if not re.search(r"%s[^;\n]*?\d" % re.escape(name), body):
            out.append("the %s threshold against arm (d) is missing" % name)
    return out


def early_runs(runs, entry_epoch):
    out = []
    for root, dirs, files in os.walk(runs):
        dirs[:] = [d for d in dirs if d != ".git"]
        if "run.json" in files:
            path = os.path.join(root, "run.json")
            if os.stat(path).st_mtime <= entry_epoch:
                out.append(root)
    return sorted(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the frozen bench plan entry.")
    ap.add_argument("decisions")
    ap.add_argument("--runs")
    args = ap.parse_args(argv)
    try:
        with open(args.decisions, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print("check_frozen_plan.py: cannot read %s (%s)" % (args.decisions, exc),
              file=sys.stderr)
        return 2
    found = entry_text(text)
    if found is None:
        print("FAIL: no frozen bench plan entry (`- YYYY-MM-DD HH:MM IST, frozen bench "
              "plan ...`) in %s" % args.decisions)
        print("FROZEN_PLAN: FAIL (1)")
        return 1
    day, hour, body = found
    fails = problems(body)
    if args.runs:
        if not os.path.isdir(args.runs):
            print("check_frozen_plan.py: no runs folder %s" % args.runs, file=sys.stderr)
            return 2
        epoch = calendar.timegm(time.strptime("%s %s" % (day, hour), "%Y-%m-%d %H:%M"))
        for folder in early_runs(args.runs, epoch - IST_OFFSET):
            fails.append("run folder %s ran before the plan was frozen" % folder)
    for line in fails:
        print("FAIL: %s" % line)
    if fails:
        print("FROZEN_PLAN: FAIL (%d)" % len(fails))
        return 1
    print("FROZEN_PLAN: ok %s %s IST" % (day, hour))
    return 0


if __name__ == "__main__":
    sys.exit(main())
