#!/usr/bin/env python3
"""Watch a branch for new A/B regressions and new spec-survey lines (stdlib only).

    ab_monitor.py record <state> [--ab-output FILE] [--survey-output FILE]
    ab_monitor.py check  <state> [--ab-output FILE] [--survey-output FILE]

`record` saves, from one ab-validate output and one spec survey output:
  - the WORSE and UNPROVEN rows, each keyed by its section label and its row name;
  - the five counts of ab-validate's summary line;
  - the survey's `SURVEY:` lines.

`check` reads a new pair of outputs and prints, for each row or survey line that is not
in the saved state:
    MONITOR: new <WORSE|UNPROVEN> <label> :: <row name>
    MONITOR: new <WORSE|UNPROVEN> <label> :: <row name> (was <old mark>)
    MONITOR: new survey <path>: <line>
The `(was <old mark>)` form is for a row whose key the state holds with another mark
(UNPROVEN that became WORSE, for example). A state file written before the state kept
marks (rows of two items) still reads: such a row matches any mark.
then `MONITOR_RESULT: <n> new (<the summary line>)`, and, when n is above 0, one
`MONITOR_NEXT:` line that says what to do.

The counts come from the summary line only, never from counting words: note text can
say "HELD". Without --ab-output the script runs `scripts/ab-validate.py` (slow: minutes);
without --survey-output it runs `spec_lint.py --survey --unattended .` with
SPEC_LINT_SKILL_ROOTS empty.

Exit: 0 no new item, 3 one or more new items, 2 a usage error, a missing or bad state
file, an ab-validate output with no summary line or from an `--only` run (an
`AB_SUBSET:` line), or a survey output with no SURVEY_RESULT line.
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USAGE = ("usage: ab_monitor.py record|check <state file> "
         "[--ab-output FILE] [--survey-output FILE]")

SECTION = re.compile(r"^=== (?P<label>.+) ===$")
ROW = re.compile(r"^  (?P<dim>\S.*?)\s+old=.*\s(?P<mark>IMPROVED|HELD\*|HELD|WORSE|UNPROVEN)$")
SUMMARY = re.compile(
    r"^(?P<improved>\d+) improved · (?P<held>\d+) guards held · (?P<landed>\d+) landed "
    r"\(HELD\*, proven before this baseline\) · (?P<unproven>\d+) unproven · "
    r"(?P<worse>\d+) worse$")
BAD_MARKS = ("WORSE", "UNPROVEN")


class InputError(Exception):
    """An input the monitor refuses (exit 2)."""


def parse_ab(text, source):
    """Return (bad rows, counts, summary line) from ab-validate output text.

    bad rows: a list of [label, row name, mark] for each WORSE or UNPROVEN row.
    """
    lines = text.splitlines()
    for ln in lines:
        if ln.startswith("AB_SUBSET:"):
            raise InputError(
                "%s is the output of an `--only` run (%s); the monitor needs a full "
                "ab-validate run: run `make ab-validate` and pass its output"
                % (source, ln.strip()))
    summary = None
    for ln in lines:
        if SUMMARY.match(ln.strip()):
            summary = ln.strip()
    if summary is None:
        raise InputError(
            "%s has no ab-validate summary line (\"<i> improved · <h> guards held · "
            "...\"); the run did not finish or crashed: read its tail and run "
            "`make ab-validate` again" % source)
    counts = {k: int(v) for k, v in SUMMARY.match(summary).groupdict().items()}
    rows, label = [], None
    for ln in lines:
        m = SECTION.match(ln)
        if m:
            label = m.group("label")
            continue
        m = ROW.match(ln.rstrip())
        if m and label is not None and m.group("mark") in BAD_MARKS:
            rows.append([label, m.group("dim").rstrip(), m.group("mark")])
    return rows, counts, summary


def parse_survey(text, source):
    """Return the survey's lines (the text after `SURVEY: `), in output order."""
    lines = text.splitlines()
    if not any(ln.startswith("SURVEY_RESULT: ") for ln in lines):
        raise InputError(
            "%s has no SURVEY_RESULT line; the survey did not finish: run "
            "`SPEC_LINT_SKILL_ROOTS= python3 spec-first-planning/assets/spec_lint.py "
            "--survey --unattended .` and read its output" % source)
    return [ln[len("SURVEY: "):] for ln in lines if ln.startswith("SURVEY: ")]


def read_file(path, what):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError as exc:
        raise InputError("cannot read the %s %s (%s); pass a file that exists"
                         % (what, path, exc.strerror))


def fresh_ab():
    proc = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "ab-validate.py")],
                          cwd=REPO, capture_output=True, text=True)
    return proc.stdout + proc.stderr, "a fresh scripts/ab-validate.py run"


def fresh_survey():
    env = dict(os.environ, SPEC_LINT_SKILL_ROOTS="")
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO, "spec-first-planning", "assets", "spec_lint.py"),
         "--survey", "--unattended", "."],
        cwd=REPO, env=env, capture_output=True, text=True)
    return proc.stdout + proc.stderr, "a fresh spec survey run"


def gather(ab_path, survey_path):
    if ab_path:
        ab_text, ab_src = read_file(ab_path, "ab-validate output"), ab_path
    else:
        ab_text, ab_src = fresh_ab()
    rows, counts, summary = parse_ab(ab_text, ab_src)
    if survey_path:
        sv_text, sv_src = read_file(survey_path, "survey output"), survey_path
    else:
        sv_text, sv_src = fresh_survey()
    survey = parse_survey(sv_text, sv_src)
    return {"rows": rows, "counts": counts, "summary": summary, "survey": survey}


def load_state(path):
    text = read_file(path, "state file")
    try:
        state = json.loads(text)
        rows = {}
        for r in state["rows"]:
            # A row of two items comes from a state file written before marks were
            # kept: None stands for "any mark".
            mark = r[2] if len(r) > 2 else None
            rows.setdefault((r[0], r[1]), set()).add(mark)
        survey = list(state["survey"])
    except (ValueError, KeyError, TypeError, IndexError):
        raise InputError("the state file %s is not a monitor state; run "
                         "`ab_monitor.py record %s` first" % (path, path))
    return rows, set(survey)


def parse_args(argv):
    if len(argv) < 2 or argv[0] not in ("record", "check"):
        raise InputError(USAGE)
    cmd, state, opts = argv[0], argv[1], {"--ab-output": None, "--survey-output": None}
    if state.startswith("--"):
        raise InputError(USAGE)
    rest = argv[2:]
    while rest:
        flag = rest.pop(0)
        if flag not in opts or not rest or opts[flag] is not None:
            raise InputError(USAGE)
        opts[flag] = rest.pop(0)
    return cmd, state, opts["--ab-output"], opts["--survey-output"]


def main(argv):
    try:
        cmd, state_path, ab_path, survey_path = parse_args(argv)
        if cmd == "check":
            saved_rows, saved_survey = load_state(state_path)
        now = gather(ab_path, survey_path)
    except InputError as exc:
        print("MONITOR_ERROR: %s" % exc, file=sys.stderr)
        return 2

    if cmd == "record":
        with open(state_path, "w", encoding="utf-8") as fh:
            json.dump(now, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        print("MONITOR_RECORDED: %s: %d WORSE/UNPROVEN row(s), %d survey line(s) (%s); "
              "run `ab_monitor.py check %s` after each merge"
              % (state_path, len(now["rows"]), len(now["survey"]), now["summary"],
                 state_path))
        return 0

    new = 0
    seen = set()
    for label, dim, mark in now["rows"]:
        key = (label, dim)
        if key in seen:
            continue
        seen.add(key)
        old = saved_rows.get(key)
        if old is None:
            print("MONITOR: new %s %s :: %s" % (mark, label, dim))
        elif None in old or mark in old:
            continue
        else:
            print("MONITOR: new %s %s :: %s (was %s)"
                  % (mark, label, dim, "/".join(sorted(old))))
        new += 1
    for ln in dict.fromkeys(now["survey"]):
        if ln not in saved_survey:
            print("MONITOR: new survey %s" % ln)
            new += 1
    print("MONITOR_RESULT: %d new (%s)" % (new, now["summary"]))
    if new:
        print("MONITOR_NEXT: each line above is new since %s was recorded; fix it, or "
              "stop and ask the owner before the next merge" % state_path)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
