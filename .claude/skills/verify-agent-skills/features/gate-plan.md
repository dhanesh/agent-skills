# gate-plan: check a task plan against the feature map and the verify cap before a run

- id: gate-plan
- proven: no
- anchors: verification-skill-forge/assets/gate_plan.py

## What it is

**Status: planned (gate-plan run).** `forge.py gate-plan <plan envelope>` reads a
task-plan envelope and the verify skill that its `verification.skill` names, at a commit
(`--base`, default `HEAD`). It predicts, from each task's `where` paths, which features
factory-conductor's evidence gate will make that task prove. It prints:

- `FAIL: <task> declares <feature>, which has no feature file`;
- `FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where`;
- `WARN: <task> has no where; touched features cannot be predicted`;
- a last line `GATE_PLAN: PASS (<n> findings)` or `GATE_PLAN: FAIL (<n> findings)`.

Exit 0 on PASS, 1 on FAIL, 2 on unreadable input, a wrong `predicateType` or a stale
subject digest. With `--time [--cap <s>]` it runs each distinct verify command once in a
temporary clone and prints `TIME:` lines, a `FAIL:` for a command that does not finish
inside the cap and a `WARN:` at 80% of the cap or more. It refuses (exit 2) a plan that
carries intake items or ideas. It writes nothing in the working tree.

## How to reach it

`python3 verification-skill-forge/assets/forge.py gate-plan <plan> [--root <dir>] [--base <ref>] [--time] [--cap <s>]`

## Drive it

Build a scratch repository under the instance directory. Do not use this repository's
history, because a verifier must see the tool work on a plan it did not write.

```sh
I="$WT/.verify-run/$INSTANCE"; R="$I/repo"; mkdir -p "$R"
# In $R: git init; commit a verify skill at .claude/skills/verify-x with
#   features/alpha.md (- id: alpha, - anchors: src/a.py) and
#   features/beta.md  (- id: beta,  - anchors: src/b.py), plus src/a.py and src/b.py.
# Write three task-plan envelopes under $I (predicateType task-plan/v1, subjects with
# the sha256 of each file they name, payload.verification.skill = .claude/skills/verify-x):
#   plan-bad.json : T1 where [src/b.py], features [alpha]            (beta is undeclared)
#   plan-good.json: T1 where [src/b.py], features [alpha, beta]
#   plan-slow.json: T1 verify command ["{python}", "-c", "import time; time.sleep(3)"]
#   plan-intake.json: plan-slow.json plus "intake_items": ["X-1"]
for p in bad good; do
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-$p -- \
    python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-$p.json" --root "$R"
done
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-slow -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-slow.json" --root "$R" --time --cap 1
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-intake -- \
  python3 "$WT/verification-skill-forge/assets/forge.py" gate-plan "$I/plan-intake.json" --root "$R" --time --cap 1
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gp-status -- \
  git -C "$R" status --short
```

Expected observations. Each one holds from the requirement named in brackets. Before
that requirement has merged, the capture shows the "before" state, and a verifier MUST NOT
count that as a failure of an earlier task:

- `gp-bad` [from R1]: exit 1, a FAIL line naming T1 and beta, and `GATE_PLAN: FAIL`.
  Before R1: exit 2, forge.py has no `gate-plan` command.
- `gp-good` [from R1]: exit 0 and `GATE_PLAN: PASS`.
- `gp-slow` [from R4]: exit 1, a FAIL line naming T1's command and the 1 s cap. Before R4:
  exit 2, an unknown `--time` flag.
- `gp-intake` [from R4]: exit 2, and a line that says intake plans are not timed.
- `gp-status` [from R1]: empty output: gate-plan wrote nothing in the repository.

A task's own proof (its `[proof: ...]` predicate) is what decides its verdict; the
captures for later requirements are context.

### Cells (staged: ontology-chain R5)

Until R5 merges a plan's `cells` are ignored. Give the gp-good plan's task
`"cells": ["Backend.file x reopen"]` (rewrite the envelope digests): gate-plan prints
`FAIL: T1 covers Backend.file x reopen, but no feature it declares lists that cell; ...`
and exits 1. Add `- cells: Backend.file x reopen` to the declared feature's file: it
prints `GATE_PLAN: PASS` and exits 0. The gp-good plan with no `cells` key gives the same
findings as before. Capture as `gp-cells-bad` and `gp-cells-good`.

## Proof

The bad and good captures show that an undeclared derived feature is reported and that
declaring it clears the finding. The slow and intake captures show that the timing pass
catches a command over the cap and refuses intake plans. The status capture shows that
the tool changes nothing.

## Gotchas

- The subject digests in each envelope MUST match the files, or every capture exits 2
  for a stale plan. Write the files first, then the envelope.
- `proven: no` stays until the recipe is driven with SHA-bound evidence.
