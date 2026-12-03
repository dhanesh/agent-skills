# gate-plan: check a task plan against the feature map and the verify cap before a run

- id: gate-plan
- proven: no
- anchors: verification-skill-forge/assets/gate_plan.py

## What it is

**Status: built.** `forge.py gate-plan <plan envelope>` reads a task-plan envelope and the
verify skill that its `verification.skill` names, at a commit (`--base`, default `HEAD`).
It predicts, from each task's `where` paths, which features factory-conductor's evidence
gate will make that task prove. It prints:

- `FAIL: <task> declares <feature>, which has no feature file`;
- `FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where`;
- `FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell to the feature's cells or declare the feature that drives it`;
- `WARN: <task> has no where; touched features cannot be predicted`;
- a last line `GATE_PLAN: PASS (<n> findings)` or `GATE_PLAN: FAIL (<n> findings)`.

Exit 0 on PASS, 1 on FAIL, 2 on unreadable input, a wrong `predicateType` or a stale
subject digest. Each subject of the envelope is a path relative to `--root`, and its
`sha256` must match that file now. With `--time [--cap <s>]` it runs each distinct verify
command once in a temporary clone and prints `TIME:` lines, a `FAIL:` for a command that
does not finish inside the cap and a `WARN:` at 80% of the cap or more. It refuses (exit
2) to time a plan that carries intake items or ideas. It writes nothing in the working
tree.

## How to reach it

`python3 verification-skill-forge/assets/forge.py gate-plan <plan> [--root <dir>] [--base <ref>] [--time] [--cap <s>]`

## Drive it

Build a scratch repository under the instance directory. Do not use this repository's
history, because a verifier must see the tool work on a plan it did not write. The
repository has a verify skill at `.claude/skills/verify-x` with two features, `alpha`
(anchor `src/a.py`) and `beta` (anchor `src/b.py`). `drive.py fixture task-plan` writes
each plan envelope to `$I/<name>.json`, outside the repository, with the sha256 of
`src/a.py` and `src/b.py` as its subjects and `verification.skill` set to the one skill
directory. Each `--task-json` gives one task, or a JSON list of tasks; missing keys get
defaults (`id` `T<n>` in order, `requirement_ids` `R<n>`, one `true` verify command). A
task's `where` is one string; separate two paths with `, ` (`"src/b.py, src/a.py"`
makes gate-plan check both).

```sh
I="$WT/.verify-run/$INSTANCE"; SRC="$I/gp-src"; R="$I/repo"
mkdir -p "$SRC/src" "$SRC/.claude/skills/verify-x/features"
printf -- '---\nname: verify-x\ndescription: fixture\n---\n' > "$SRC/.claude/skills/verify-x/SKILL.md"
printf -- '- [alpha](alpha.md)\n- [beta](beta.md)\n' > "$SRC/.claude/skills/verify-x/features/README.md"
for f in alpha:a beta:b; do
  id="${f%%:*}"; src="${f##*:}"
  printf -- '# %s: %s\n\n- id: %s\n- proven: no\n- anchors: src/%s.py\n\n## What it is\n\nx\n' \
    "$id" "$id" "$id" "$src" > "$SRC/.claude/skills/verify-x/features/$id.md"
  echo "x = 1" > "$SRC/src/$src.py"
done
python3 "$SKILL/scripts/drive.py" fixture verify-skill --instance "$INSTANCE" --name repo --from "$SRC"
plan() { python3 "$SKILL/scripts/drive.py" fixture task-plan --instance "$INSTANCE" --repo repo \
  --subject src/a.py --subject src/b.py "$@"; }
SLOW='"verify": [{"text": "slow", "command": ["{python}", "-c", "import time; time.sleep(3)"]}]'
plan --name plan-bad    --task-json '{"where": "src/b.py", "features": ["alpha"]}'
plan --name plan-good   --task-json '{"where": "src/b.py", "features": ["alpha", "beta"]}'
plan --name plan-slow   --task-json "{\"where\": \"src/b.py\", \"features\": [\"beta\"], $SLOW}"
plan --name plan-intake --task-json "{\"where\": \"src/b.py\", \"features\": [\"beta\"], $SLOW}" --intake-item X-1
for p in bad good; do
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name "gp-$p" -- \
    python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-$p.json" --root "$R"
done
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-slow -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-slow.json" --root "$R" --time --cap 1
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-intake -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-intake.json" --root "$R" --time --cap 1
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-status -- \
  git -C "$R" status --short
```

Each `fixture task-plan` call prints JSON with `plan`, `root`, `subjects` and `tasks`, and
exits 0. Then:

- `gp-bad`: exit 1, `FAIL: T1 will have to prove beta (its where touches src/b.py); declare it or narrow where`
  and `GATE_PLAN: FAIL (1 findings)`.
- `gp-good`: exit 0 and `GATE_PLAN: PASS (0 findings)`.
- `gp-slow`: exit 1, `INFO: timing 1 distinct command(s) in a temporary clone at <12 hex>, cap 1 s; ...`,
  `TIME: T1 1.01s {python} -c 'import time; time.sleep(3)' (stopped at the cap)` (the
  seconds vary a little), `FAIL: T1 {python} -c 'import time; time.sleep(3)' did not finish inside 1 s`
  and `GATE_PLAN: FAIL (1 findings)`. The plan declares `beta`, so the timing FAIL is the
  only finding.
- `gp-intake`: exit 2, empty stdout, and stderr `--time refuses an intake plan: no human
  has approved its commands to run. Run gate-plan without --time for the static checks`.
- `gp-status`: exit 0 and empty output: gate-plan wrote nothing in the repository.

`python3 docs/skill-contract/reference/contract_check.py check-envelope "$I/plan-good.json" --root "$R"`
prints `ENVELOPE: FRESH` and `CONTRACT_RESULT: PASS` with exit 0: the fixture's envelope
is a valid task-plan/v1 envelope.

### Cells

gate-plan compares each task's `cells` with the `- cells:` lines of the features that
the task declares, in the map at `--base` (default `HEAD`). An uncommitted `- cells:`
line does not count, so commit it. Write a plan whose task covers one cell, then add the
cell to `beta.md` in a fixture commit:

```sh
I="$WT/.verify-run/$INSTANCE"; R="$I/repo"     # as in the first block
plan() { python3 "$SKILL/scripts/drive.py" fixture task-plan --instance "$INSTANCE" --repo repo \
  --subject src/a.py --subject src/b.py "$@"; }
plan --name plan-cells --task-json '{"where": "src/b.py", "features": ["alpha", "beta"], "cells": ["Backend.file x reopen"]}'
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-cells-bad -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-cells.json" --root "$R"
sed 's/^- anchors: src\/b.py$/- anchors: src\/b.py\n- cells: Backend.file x reopen/' \
  "$R/.claude/skills/verify-x/features/beta.md" > "$I/beta-cells.md"
python3 "$SKILL/scripts/drive.py" fixture commit --instance "$INSTANCE" --name repo \
  --put ".claude/skills/verify-x/features/beta.md=$I/beta-cells.md"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-cells-good -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-cells.json" --root "$R"
```

- `gp-cells-bad`: exit 1, `FAIL: T1 covers Backend.file x reopen, but no feature it
  declares lists that cell; add the cell to the feature's cells or declare the feature
  that drives it` and `GATE_PLAN: FAIL (1 findings)`.
- `gp-cells-good`: exit 0 and `GATE_PLAN: PASS (0 findings)`. The plan stays fresh,
  because `beta.md` is not one of its subjects.
- `gp-good`, a plan with no `cells` key, gives the same findings as before.

### Time a command with no plan (staged: feedback-fixes R5)

`gate-plan --time --cmd <command>` (repeatable, in place of the plan) times each command
in a temporary clone of the committed head, under the same command rule, `{python}`
substitution, cap and kill as a plan's commands. Use the scratch repository `$R`:

```sh
I="$WT/.verify-run/$INSTANCE"; R="$I/repo"     # as in the first block
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-cmd -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan --root "$R" --time --cap 1 \
  --cmd "{python} -c pass" --cmd "{python} -c 'import time; time.sleep(3)'"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-cmd-plan -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-good.json" --root "$R" --time --cmd true
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-cmd-notime -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan --root "$R" --cmd true
```

- `gp-cmd`: exit 1, one `TIME: - <seconds>s <command> ...` line for each command (the
  spec gives the form `TIME: - <seconds>s <command> (exit <n>)`), a `FAIL:` that names
  the sleep command and the 1 s cap, and `GATE_PLAN: FAIL`. A command that breaks the
  command rule also gives a `FAIL:`.
- `gp-cmd-plan` (`--cmd` with a plan) and `gp-cmd-notime` (`--cmd` without `--time`):
  exit 2.
- Before R5: each of the three exits 2 with `forge.py: error: unrecognized arguments:
  --cmd ...` on stderr. (In `gp-cmd`, argparse takes the first command as the plan.)

## Proof

The bad and good captures show that an undeclared derived feature is reported and that
declaring it clears the finding. The slow and intake captures show that the timing pass
catches a command over the cap and refuses intake plans. The status capture shows that
the tool changes nothing.

## Gotchas

- The subject digests in each envelope MUST match the files, or every capture exits 2
  for a stale plan. Write the files first, then the envelope: `drive.py fixture task-plan`
  reads the digests when it runs, so an edit to `src/a.py` or `src/b.py` after it makes
  the plan stale.
- Do not write a plan envelope inside `$R`: an untracked file there makes `gp-status`
  non-empty. The fixture writes it to `$I/<name>.json`.
- `proven: no` stays until the recipe is driven with SHA-bound evidence.
