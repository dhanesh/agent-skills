# bench-harness: grade benchmark tasks and compute the stop-rule statistic

- id: bench-harness
- proven: no
- anchors: scripts/bench
- cells: CheckKind.outcome x t1, ArmKind.skills x isolate, ArmKind.none x isolate, ArmKind.skills x run, ArmKind.none x run

## What it is

`scripts/bench/` is the model-free part of the first-run benchmark
(`docs/factory/benchmark/2026-12-04-first-run-benchmark-design.md`). It has:

- `stats.py`: the task-stratified permutation test of the stop rule, from a results file;
- `scripted_user.py`: the scripted user, which answers an agent message from fixed rules;
- `tasks/<id>/`: one folder per task, with a fixture, hidden checks and a known-good and a
  known-bad solution;
- `test_bench.py`: proves that each task's hidden checks pass on the good solution and fail
  on the bad one. `scripts/gates/test_gates.sh` runs it;
- `bench.py`: `stage` (the factory skills of a ref), `prepare` (a task's workdir, outside the
  repository) and `check` (a task's hidden checks on a solution folder).

No command in it starts a model session or uses the network. The files arrive one task at a
time, so this recipe is in parts, and each part names the script it needs.

## How to reach it

From the repo root: `python3 scripts/bench/stats.py <results.json>`,
`python3 scripts/bench/scripted_user.py <answers.json> < message.txt`,
`python3 scripts/bench/test_bench.py [--task <id>] [--tasks-dir <dir>]` and
`python3 scripts/bench/bench.py <command> ...`.

## Drive it

Drive only the parts whose script exists at the commit under test. For a part whose script
is absent, drive nothing and put `skipped: <part>, <script> not at this commit` in your
report. Use scratch files under `$WT/.verify-run/$INSTANCE/`, and set `I` first:

```sh
I="$WT/.verify-run/$INSTANCE"; mkdir -p "$I"
```

**Part A, the statistic (needs `scripts/bench/stats.py`).** Write two results files: in
`$I/gain.json` the candidate arm has outcome share 1 and the baseline arm 0, 10 runs each
over two tasks; in `$I/equal.json` both arms have the same shares. Then:

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-stats-gain -- python3 scripts/bench/stats.py "$I/gain.json"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-stats-equal -- python3 scripts/bench/stats.py "$I/equal.json"
```

Expect exit 0 from both. `bench-stats-gain` prints `STATS_RESULT: cross`.
`bench-stats-equal` prints `STATS_RESULT: open` and `PLATEAU: yes`.

**Part B, the scripted user (needs `scripts/bench/scripted_user.py`).** Write
`$I/answers.json` with two rules, one matching "branch" and one matching "tests", and three
messages: `$I/both.txt` names both words, `$I/none.txt` names neither, and `$I/done.txt`
ends with a line `DONE`. Then:

```sh
for m in both none done; do
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-user-$m -- sh -c 'python3 scripts/bench/scripted_user.py "$1" < "$2"' _ "$I/answers.json" "$I/$m.txt"
done
```

Expect exit 0 from each. `bench-user-both` prints both replies in rule order,
`bench-user-none` prints the fallback, and `bench-user-done` prints `SCRIPTED_USER: done`.

**Part C, the T1 checks (needs `scripts/bench/test_bench.py`).**

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-selftest -- python3 scripts/bench/test_bench.py
git status --porcelain -- scripts/bench/tasks
```

Expect exit 0. The capture names t1, and `git status` prints nothing: the checks did not
write to a solution folder.

**Part D, the bench commands (needs `scripts/bench/bench.py`).**

```sh
mkdir -p "$I/stage"; W=$(mktemp -d)/t1
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-stage -- python3 scripts/bench/bench.py stage HEAD "$I/stage"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-prepare -- python3 scripts/bench/bench.py prepare t1 "$W"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-prepare-inside -- python3 scripts/bench/bench.py prepare t1 "$WT/bench-inside"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-check-good -- python3 scripts/bench/bench.py check t1 scripts/bench/tasks/t1/good
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-check-bad -- python3 scripts/bench/bench.py check t1 scripts/bench/tasks/t1/bad
git -C "$W" remote -v; git -C "$W" log --format='%an <%ae>'
find "$W" -path '*/hidden/*' -o -path '*/good/*' -o -path '*/bad/*'
```

Expect exit 0 from every capture except `bench-prepare-inside`, which exits 2, and
`bench-check-bad`, which exits 1.

**Part E, the launcher (needs `scripts/bench/fake_claude.py`, `scripts/bench/session.py`,
`scripts/bench/isolate.py` and the `run` command of `scripts/bench/bench.py`).** No part of
this runs a real `claude`: always pass `--claude scripts/bench/fake_claude.py`. Write
`$I/fake-good.json`, a fake script in the format of `fake_claude.py`'s docstring with two
turns: the first asks "Which branch should the PR come from?"; the second copies
`scripts/bench/tasks/t1/good/tree/` into the workdir on a new branch `add-json-flag`,
commits, runs `gh pr create --title "Add --json" --base main --body-file <the good
pr.json body>` and ends with a line `DONE`. Write `$I/fake-mismatch.json`, one turn whose init
lists the skills `other-a` and `other-b` and ends with `DONE`, and `$I/fake-none.json`, one turn
whose init lists no factory skill and ends with `DONE`. Then:

```sh
mkdir -p "$I/stage"; python3 scripts/bench/bench.py stage HEAD "$I/stage" > "$I/stage.txt"
V=$(sed -n 's/^STAGE: [^ ]* [^ ]* \([^ ]*\) .*/\1/p' "$I/stage.txt"); R=$(mktemp -d)
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-run-dry -- python3 scripts/bench/bench.py run t1 --arm cand --skills "$V" --out "$R/dry" --max-budget-usd 2 --dry-run
BENCH_FAKE_SCRIPT="$I/fake-good.json" BENCH_REAL_HOME="$R/realhome" python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-run-good -- python3 scripts/bench/bench.py run t1 --arm cand --skills "$V" --out "$R/good" --max-budget-usd 2 --claude scripts/bench/fake_claude.py
BENCH_FAKE_SCRIPT="$I/fake-mismatch.json" BENCH_REAL_HOME="$R/realhome" python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-run-mismatch -- python3 scripts/bench/bench.py run t1 --arm cand --skills "$V" --out "$R/mismatch" --max-budget-usd 2 --claude scripts/bench/fake_claude.py
BENCH_FAKE_SCRIPT="$I/fake-none.json" BENCH_REAL_HOME="$R/realhome" python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-run-none -- python3 scripts/bench/bench.py run t1 --arm none --skills none --out "$R/none" --max-budget-usd 2 --claude scripts/bench/fake_claude.py
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-run-overcap -- python3 scripts/bench/bench.py run t1 --arm cand --skills "$V" --out "$R/overcap" --max-budget-usd 11 --claude scripts/bench/fake_claude.py
```

Expect exit 0 from `bench-run-dry`, `bench-run-good`, `bench-run-mismatch` and `bench-run-none` (a void run
still exits 0; `collect` reports it), and exit 2 from `bench-run-overcap`.

**Part F, collect (needs the `collect` command of `scripts/bench/bench.py`).** After Part E:

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-collect -- python3 scripts/bench/bench.py collect "$R" "$I/results.json"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name bench-collect-stats -- python3 scripts/bench/stats.py "$I/results.json"
```

`bench-collect` exits 3, because one run is void. `bench-collect-stats` reads the file; it may
exit 2 when an arm pairing it needs is missing, and that is not a defect of collect.

## Proof

- Part A: the two `STATS_RESULT` lines above.
- Part B: the three replies above.
- Part C: `bench-selftest` exits 0, and `git status` prints nothing.
- Part D: `bench-stage` prints one `STAGE:` line, and its variant folder holds eight skill
  folders. `bench-prepare` prints `PREPARE: t1 <workdir>`; the workdir is a git repository
  whose `origin` is `<workdir>.origin.git`, its one commit is by `bench <bench@example.invalid>`,
  and `find` prints nothing. `bench-prepare-inside` names the path, and `$WT/bench-inside`
  does not exist after it. `bench-check-good` prints `CHECKS_RESULT: <n>/<n> outcome`, and
  `bench-check-bad` prints at least one `CHECK: <id> outcome fail` line.

- Part E: `bench-run-dry` prints the first call's argv, which holds the appended system
  prompt line, and environment names but no values, and `$R/dry` holds no `turn-*.jsonl`.
  `bench-run-good` prints `RUN: t1 cand outcome=1 end=done replies=1 cost=<usd> void=no`.
  `bench-run-mismatch` prints `void=arm-mismatch`. `bench-run-none` prints
  `RUN: t1 none ... void=no`, and `$R/none`'s isolated home has no skills folder entries. The
  run folders hold the cells: isolate (the homes) and run (the RUN lines), for both arm kinds. `bench-run-overcap` names the budget
  option.
- Part F: `bench-collect` prints one `VOID: ... t1 cand arm-mismatch` line and
  `COLLECT: 3 runs, 1 void, ...`; `$I/results.json` holds two runs, one per arm.

## Gotchas

- A hidden check that passes on both solutions proves nothing; `test_bench.py` fails it.
- T1's check runs the first fenced shell block of the PR body. Run it only on the solutions
  in the repository or inside the benchmark's isolation, never on an untrusted body on the host.
- Never drive Part E without `--claude scripts/bench/fake_claude.py`: the default is the
  real `claude`, and a real session spends money, which is the owner's gate.
- Remove the scratch workdir and its origin after the run: `rm -rf "$(dirname "$W")"`.
