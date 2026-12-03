# conductor-review-brief: brief a fresh reviewer and record its verdict

- id: conductor-review-brief
- proven: no
- anchors: factory-conductor/SKILL.md:The reviewer brief, factory-conductor/assets/conductor.py:cmd_review

## What it is

After a task's verify commands pass, factory-conductor dispatches a fresh reviewer. The
conducting session fills in the text template in the "The reviewer brief" section of
`factory-conductor/SKILL.md`: the task, the requirement, each acceptance criterion with
its pinned command, the constraints and the diff from a hardened `git diff` command. The
reviewer answers pass or fail. `conductor review` records that verdict. It refuses a
reviewer who is the task's writer, and under the evidence gate it refuses a review with
no reviewer id. A fail sends the task back for repair.

## How to reach it

- The brief: the `text` block under "## The reviewer brief" in `factory-conductor/SKILL.md`.
  The conducting session fills it in, or prints it filled from a plan with
  `python3 factory-conductor/assets/conductor.py brief reviewer <task> --plan <envelope> --base <ref> [--head <ref>] --root <repo>`.
  That command needs no run and writes no file. It exits 2 for an unknown task.
- The verdict: `python3 factory-conductor/assets/conductor.py review <task> --verdict pass|fail [--detail <text>] [--reviewer <id>] --root <run root>`.

## Drive it

The `gated-run` fixture stops after a pass review by `reviewer`, with T1 in state
`reviewing`, so `review` can be called on it again:

```sh
python3 "$SKILL/scripts/drive.py" fixture gated-run --instance "$INSTANCE" --name rb --feature notes-create=a.txt
```

Expect exit 0 and JSON with `root`, `worktree` and `sha`. Its `steps` end with
`REVIEW: T1 pass`. The run branch is `factory/gate` (the `run_branch` key of
`<root>/.skill-contract/runs/<run-id>/state.json`). Make the diff that the brief pastes,
with the exact command from the brief, then drive the three verdict paths:

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name rb-diff -- \
  git --no-replace-objects -C <worktree> -c core.fsmonitor=false -c core.hooksPath=/dev/null \
  diff --no-ext-diff --no-textconv --text --no-color factory/gate...<sha>
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name rb-noid -- \
  python3 factory-conductor/assets/conductor.py review T1 --verdict pass --root <root>
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name rb-writer -- \
  python3 factory-conductor/assets/conductor.py review T1 --verdict pass --reviewer writer --root <root>
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name rb-fail -- \
  python3 factory-conductor/assets/conductor.py review T1 --verdict fail \
  --detail "adds an unasked change" --reviewer reviewer2 --root <root>
```

- `rb-diff`: exit 0. The diff adds the line `+work` to `a.txt`.
- `rb-noid`: exit 2. stderr says
  `the evidence gate records who reviews: review T1 --reviewer <the reviewer's agent id>`.
- `rb-writer`: exit 2. stderr says
  `task T1: writer wrote this task and cannot review it; dispatch a fresh reviewer`.
- `rb-fail`: exit 3 and `REVIEW: T1 fail`. Then
  `python3 factory-conductor/assets/conductor.py status --root <root>` prints
  `STATUS: T1 verifying review=fail owner="writer"` as its first line.

### Cells in the verifier brief

`conductor brief verifier <task> --plan <envelope> --base <ref> --root <repo>` prints
the verifier brief filled from the plan. For a task with `cells` it adds the cell
paragraph just before the Cleanup line. The command is new with the ontology chain, so
there is no earlier brief to compare with. Compare its output with the two `text` blocks
under "## The verifier brief" in `factory-conductor/SKILL.md` instead: every line must
match, with each `<slot>` standing for any text on that line and `<cells>` for one
`- <cell>` line per cell. Build one gated run with cells (`rbc`) and one without
(`rbn`); the plan is the one task-plan envelope under each root:

```sh
I="$WT/.verify-run/$INSTANCE"
python3 "$SKILL/scripts/drive.py" fixture gated-run --instance "$INSTANCE" --name rbc \
  --feature notes-create=a.txt --task-json '{"cells": ["Backend.file x reopen", "Backend.s3 x reopen"]}'
python3 "$SKILL/scripts/drive.py" fixture gated-run --instance "$INSTANCE" --name rbn --feature notes-create=a.txt
for n in rbc rbn; do
  PLAN="$(ls "$I/$n"/.skill-contract/envelopes/task-plan-v1-*.json)"
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name "$n-brief" -- \
    python3 factory-conductor/assets/conductor.py brief verifier T1 --plan "$PLAN" --base factory/base --root "$I/$n"
done
cat > "$I/brief_match.py" <<'EOF'
import json, re, sys
md = open(sys.argv[1], encoding="utf-8").read().split("## The verifier brief", 1)[1]
fence = "`" * 3  # spelled out, so this script can sit inside a Markdown fence
brief_tmpl, cells_tmpl = re.findall(fence + r"text\n(.*?)\n" + fence, md, re.S)[:2]
lines = brief_tmpl.split("\n")
if sys.argv[3] == "cells":
    k = next(i for i, t in enumerate(lines) if t.startswith("Then run the skill's Cleanup"))
    lines[k:k] = cells_tmpl.split("\n")
def pat(line):
    parts = re.split(r"(<[^<>\n]*>)", line)
    return "".join("(\n- .*)*" if p == "<cells>" else ".*" if p.startswith("<") else re.escape(p)
                   for p in parts)
got = json.load(open(sys.argv[2], encoding="utf-8"))["stdout"].rstrip("\n")
ok = re.fullmatch("\n".join(pat(l) for l in lines), got) is not None
print("BRIEF_MATCHES_SKILL_MD: %s (%s, %d lines)" % (ok, sys.argv[3], got.count("\n") + 1))
EOF
python3 "$I/brief_match.py" factory-conductor/SKILL.md "$I/captures/rbc-brief.json" cells
python3 "$I/brief_match.py" factory-conductor/SKILL.md "$I/captures/rbn-brief.json" plain
python3 "$I/brief_match.py" factory-conductor/SKILL.md "$I/captures/rbc-brief.json" plain
```

- `rbc-brief` and `rbn-brief`: exit 0. The filled slots are in backticks (task `` `T1` ``,
  features `` `notes-create` ``, skill `` `.claude/skills/verify-app` ``). The worktree,
  root and verifier-id slots stay as `<...>` for the dispatching session to fill.
- `rbc-brief` holds `Cells: this task covers the cells below, ...`, then
  ``- `Backend.file x reopen` `` and ``- `Backend.s3 x reopen` ``, then the
  `When you record a feature's evidence (not a --tier record), pass --cell <cell> ...`
  lines, just before `Then run the skill's Cleanup. Evidence stays.`
- The three matches print `BRIEF_MATCHES_SKILL_MD: True (cells, 35 lines)`,
  `BRIEF_MATCHES_SKILL_MD: True (plain, 26 lines)` and, as the negative check,
  `BRIEF_MATCHES_SKILL_MD: False (plain, 35 lines)`: the celled brief is not the plain
  template.

## Proof

The captures' lines and exit codes, and the run's
`<root>/.skill-contract/runs/<run-id>/autonomy-log.jsonl`. It gains a `review_refused`
event with `"reason": "writer"`, then a `review` event with `"verdict": "fail"`,
`"reviewer": "reviewer2"` and the verified head, then a `dispatch` event with
`"kind": "repair"`. The refusal with no reviewer id adds no event.

## Gotchas

- `<root>`, `<worktree>` and `<sha>` come from the fixture's JSON; copy them, do not guess.
- `writer` and `reviewer` are the fixture's identities, not yours.
- After `rb-fail`, T1 is back in `verifying`, so a second `review` call is refused until
  the task is verified again. Build a new fixture (another `--name`) to drive again.
- The brief's diff command neutralises git config, attribute and replace-ref tricks. Do
  not drop its flags when you reproduce it.
