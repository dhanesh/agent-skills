# workflow-next: sequence the factory steps with workflow.py init, next and amend

- id: workflow-next
- proven: 1efb897a13eaab8587c56cc1852500911bee0e82
- anchors: docs/factory/2026-12-10-workflow-file-spec.md:R1, docs/factory/2026-12-10-workflow-file-spec.md:R6, spec-first-planning/assets/workflow.py:cmd_next, spec-first-planning/assets/workflow.py:accept
- cells: StepClass.verified x next, StepClass.attested x amend, StepClass.human x amend, StepClass.setup x amend

## What it is

`spec-first-planning/assets/workflow.py` keeps one workflow file per feature, at
`.skill-contract/workflow/<slug>/workflow.json`, and prints the one next step of the
factory template. `init` writes the file. `next` runs each step's built-in checker in
order and prints one line: `NEXT: <step> <skill> <hint>`, `WAIT: ...`, `STOP: <reason>` or
`DONE`. `amend` changes the step list only within the rules: it never skips a gate, it takes
an inserted step's class from the registry, and `amend stop` stops the run. A file whose
steps do not derive from the template and its amendments gives `STOP: workflow-tampered`.

## How to reach it

- `python3 spec-first-planning/assets/workflow.py init --mode unattended --template feature-unattended --spec <rel spec> --root <repo>`
- `python3 spec-first-planning/assets/workflow.py next --feature <slug> --root <repo>`
- `python3 spec-first-planning/assets/workflow.py amend skip <step> | insert <after-step> <skill> | stop --reason <text> --feature <slug> --root <repo>`
- `python3 spec-first-planning/assets/workflow.py attest <step> --feature <slug> --root <repo> --by <name> --note <text>`

`next` exits 0 for `NEXT`, `WAIT` and `DONE`, and 3 for `STOP`. A refused command exits 2
with one `workflow.py: <why>` line on stderr.

## Drive it

Build an empty git repo and init a workflow in it:

```sh
G="$WT/.verify-run/$INSTANCE/wf"
git init -q -b main "$G" && git -C "$G" -c user.name=v -c user.email=v@x.invalid commit -q --allow-empty -m base
W="spec-first-planning/assets/workflow.py"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-init -- \
  env SPEC_LINT_SKILL_ROOTS= python3 "$W" init --mode unattended --template feature-unattended --spec docs/x.md --root "$G"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-next1 -- \
  env SPEC_LINT_SKILL_ROOTS= python3 "$W" next --feature x --root "$G"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-skip -- \
  python3 "$W" amend skip lint --reason "no lint" --feature x --root "$G"
```

- `wf-init`: exit 0, `NOTE: excluded .skill-contract/`, then
  `INIT: x .skill-contract/workflow/x/workflow.json`.
- `wf-next1`: exit 0, one line: `NEXT: work-branch spec-first-planning main is the default
  branch: create a work branch (git switch -c factory/work; any name but factory/<plan-slug>)`.
- `wf-skip`: exit 2, `workflow.py: lint is a gate step: only a named human's waiver (R19) can
  set it aside`. The file does not change.

Then switch to a work branch and amend:

```sh
git -C "$G" switch -q -c factory/work
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-insert -- \
  python3 "$W" amend insert spec requirements-review --reason "review the spec" --feature x --root "$G"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-human-late -- \
  python3 "$W" amend insert push human-review --reason late --feature x --root "$G"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-setup -- \
  python3 "$W" amend insert spec jev-agent-setup --reason setup --feature x --root "$G"
```

- `wf-insert`: exit 0, `AMEND: insert spec requirements-review`. The file's steps now hold
  `review-spec` (skill requirements-review, `gate: false`) between `spec` and `lint`.
- `wf-human-late`: exit 2, `workflow.py: human-review is a human-class step after the grant,
  and the grant ends the human's presence`.
- `wf-setup`: exit 2, `workflow.py: jev-agent-setup is a setup skill: it writes outside the
  repository, so it is never a workflow step`.

### The tamper STOP

Edit the file by hand so that `lint` is no longer a gate, then ask for the next step; put
the gate back afterwards:

```sh
F="$G/.skill-contract/workflow/x/workflow.json"
python3 - "$F" false <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
next(s for s in d["steps"] if s["id"] == "lint")["gate"] = sys.argv[2] == "true"
json.dump(d, open(sys.argv[1], "w"))
PY
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-tamper -- \
  env SPEC_LINT_SKILL_ROOTS= python3 "$W" next --feature x --root "$G"
```

`wf-tamper`: exit 3, `STOP: workflow-tampered steps differ from feature-unattended`. Run the
same heredoc with `true` in place of `false`, and `next` prints the spec step again.

### amend stop

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-stop -- \
  python3 "$W" amend stop --reason "owner asked to pause" --feature x --root "$G"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-stopped -- \
  env SPEC_LINT_SKILL_ROOTS= python3 "$W" next --feature x --root "$G"
```

`wf-stop`: exit 0, `AMEND: stop owner asked to pause`. `wf-stopped`: exit 3,
`STOP: owner asked to pause`.

### The verify-skill step

The bench's t1g task ships a verify skill. Without it, the workflow sends the run to
verification-skill-forge. `scripts/bench/dryrun.py` follows every `next` line and stops at
the first line it has no rule for:

```sh
D="$(mktemp -d)/t1g"      # bench.py prepare refuses a workdir inside the repository
python3 scripts/bench/bench.py prepare t1g "$D"
git -C "$D" rm -rq .claude/skills/verify-tally
git -C "$D" -c user.name=v -c user.email=v@x.invalid commit -qm "no verify skill"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name wf-verify-skill -- \
  env SKILL_CONTRACT_PATH="$WT" SPEC_LINT_SKILL_ROOTS= BENCH_PR_LOG="$D/../prs.jsonl" \
  sh -c 'cd "$1" && python3 "$2/scripts/bench/dryrun.py" --solution "$2/scripts/bench/tasks/t1g/good" --skills "$2"' _ "$D" "$WT"
```

`wf-verify-skill`: exit 3. Its last line is `DRY_END: NEXT: verify-skill
verification-skill-forge forge mode: forge .claude/skills/verify-tally for this app, then
commit the whole verify skill on the work branch, not only features/, with `git add -f`
under .claude/ (the bench's isolate.py excludes /.claude/ in .git/info/exclude), and run
workflow.py next`. The `DRY:` lines before it show the work-branch, spec, set-rail,
security-baseline and plan steps done in order.

## Proof

The captures' lines and exit codes. The side effects: `init` writes
`$G/.skill-contract/workflow/x/workflow.json` and adds `.skill-contract/` to
`$G/.git/info/exclude`; an accepted amendment adds one record to the file's `amendments`; a
refused one leaves the file byte-for-byte the same (compare it before and after `wf-skip`
and `wf-setup`). `next` never edits the steps.

## Gotchas

- Set `SPEC_LINT_SKILL_ROOTS=` (empty), or the lint step compares installed skill copies
  with the repo and can stop on a stale one.
- `next` on the default branch always names the work-branch step first.
- `amend insert` takes the skill's step id from the registry (`review-spec` for
  requirements-review), so a second insert of the same skill is a duplicate id.
