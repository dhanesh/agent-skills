# ab-validate: compare the branch against its baseline

- id: ab-validate
- proven: no
- anchors: scripts/ab-validate.py

## What it is

`make ab-validate` checks the baseline (the merge base with `origin/main` or `main`) out
into a temporary worktree, runs the same fixtures through both trees, and labels each row
IMPROVED, HELD, HELD*, WORSE or UNPROVEN. WORSE and UNPROVEN fail it.

## How to reach it

`make ab-validate [BASE=<ref>]`, or `python3 scripts/ab-validate.py`, from the repo root.

## Drive it

One run takes about 9 minutes. Run it once, through `drive.py capture`, and let that one
capture serve both this recipe and a task's own proof (for example a requirement whose
proof is "an agent runs make ab-validate and sees ..."): give the same capture file to
both records with `--artifact`. Do not run it a second time for the proof.

Save the ab-validate worktrees before and after the run. Compare only the worktrees
whose path holds `/ab-validate-`: under factory-conductor, other tasks add and remove
their own worktrees while this runs, and those are not this command's side effect.

```sh
I="$WT/.verify-run/$INSTANCE"
git worktree list | grep '/ab-validate-' > "$I/ab-worktrees-before.txt"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name ab -- make ab-validate
git worktree list | grep '/ab-validate-' > "$I/ab-worktrees-after.txt"
diff "$I/ab-worktrees-before.txt" "$I/ab-worktrees-after.txt"
```

Expect exit 0. The capture's stdout starts with
`baseline: <short sha> (merge base with origin/main / main)  <subject of that commit>`
and `candidate: working tree`, and ends with a count line
(`<n> improved · <n> guards held · <n> landed (HELD*, proven before this baseline) · 0 unproven · 0 worse`)
and `AB_RESULT: PASS`. Each row is one line that ends with `old=<value> new=<value> <mark>`.
`diff` prints nothing: while the run is in progress, `git worktree list` shows its
`.../ab-validate-<random>/baseline` worktree, and the script removes it before it exits.
A clone with no `main` prints SKIP and also exits 0: drive it in the task worktree, which
shares the repository's refs.

## Proof

The capture's rows: each claimed row IMPROVED, each guard HELD or HELD*. The side effect is
a temporary baseline worktree that the script removes; the empty `diff` of the
ab-validate worktree lists shows no leftover entry.

## Gotchas

- A SKIP proves nothing; check that the capture names the baseline commit.
- A row whose `since` commit is outside the baseline is a live claim and must move the
  numbers, or it reports UNPROVEN.
- The baseline is the merge base with `origin/main` when that ref exists, as this clone
  last fetched it. A pull request merged on the remote after the last `git fetch` is not
  in the baseline, so its rows still count as live claims (IMPROVED), not HELD*.
