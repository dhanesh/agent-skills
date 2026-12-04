# Benchmark harness

The model-free part of the first-run benchmark. The design is in
`docs/factory/benchmark/2026-12-04-first-run-benchmark-design.md`. The spec is
`docs/factory/2026-12-04-bench-and-briefs-spec.md`.

Every file here uses only the Python standard library. No file runs a model or opens a
network connection. The benchmark compares two arms: `candidate` (the skills at the new
ref) and `baseline` (the skills at the old ref).

## Files

### `stats.py` — the stop-rule statistic

`stats.py <results.json>` reads a results file. The file is a JSON list of runs. Each run
is an object with a `task`, an `arm` and an `outcome`. The `outcome` is the outcome share
of the run, from 0 to 1. The script reads the field `outcome` (it also accepts
`outcome_share`).

The script computes the mean difference in outcome share, `candidate` minus `baseline`,
per task. It weights each task by its share of the runs. It also computes a one-sided
permutation p-value that shuffles the arm labels only inside each task. A seed and a
shuffle count fix the p-value. It prints three lines:

- `STATS: <candidate> vs <baseline> diff=<d> p=<p> runs=<n1>/<n2> tasks=<k>`
- `STATS_RESULT: cross | futility | open`
- `PLATEAU: yes | no`

Exit codes: 0 when it prints a result. 2 for bad input: a missing or malformed file, or a
bad run. 2 also for a task with runs in only one of the two arms; the error names the task.

### `scripted_user.py` — the scripted user

`scripted_user.py <answers.json>` reads one agent message on standard input and prints
the reply. Each rule of the answers file has a `match` regex and a `reply`. The script
prints the reply of every rule that matches, in rule order. When no rule matches, it
prints the fixed fallback. When the last line of the message is `DONE`, it prints
`SCRIPTED_USER: done`. The reply depends only on the message and the rules.

Exit codes: 0 on a reply. 2 for a bad answers file (the error names the rule index, when
a rule is the problem). An answers file with a `fallback` key is bad input, because every
arm must get the same fallback.

### `bench.py` — stage, prepare and check

- `bench.py stage [--variant <6 hex>] <ref> <out dir>` writes the eight factory skills at
  `<ref>` into `<out dir>/variant-<6 hex>/`. It prints
  `STAGE: <ref> <commit> <dir> tree=<hash>`.
- `bench.py prepare <task> <workdir>` copies the task's fixture into an empty workdir
  outside this repository. It makes a git repository with one fixed commit and a bare
  origin at `<workdir>.origin.git`. It checks that no file from `hidden/`, `good/` or
  `bad/` is in the workdir. It prints `PREPARE: <task> <workdir>`.
- `bench.py check <task> <solution dir>` runs the task's `hidden/checks.py` on a solution
  folder. A solution folder holds the solution tree in `tree/` and a `pr.json`. The
  command passes the output and the exit code of the checks through.

Exit codes of `stage` and `prepare`: 0 on success. 2 with a usage line for an unknown
command, task or ref. 2 naming the skill when a skill is missing at the ref. 2 naming the
path for a workdir inside this repository or a workdir that is not empty.

Exit codes of `check`:

| Exit | Meaning |
|---|---|
| 0 | Every check passes. |
| 1 | A check failed. |
| 2 | A harness or input error: an unknown task, or a solution folder with no `tree/` or no `pr.json`. |

A runner takes the score from the `CHECKS_RESULT: <passed>/<total> outcome` line, not
from the exit code alone. The reason: a traceback in `checks.py` also exits 1, and then
there is no `CHECKS_RESULT:` line.

A runner never scores an exit 2 as a pass. A runner never drops an exit 2 silently from
an arm, because a dropped run biases the comparison. An exit 2 stops the pair. Fix the
cause, then run the pair again.

### `test_bench.py` — the self-test of the hidden checks

`test_bench.py [--task <id>] [--tasks-dir <dir>]` runs each task's hidden checks on its
`good/` solution and on its `bad/` solution. It asserts four things:

- Every check passes on the good solution.
- At least one outcome check fails on the bad solution.
- The check ids that `checks.py` prints are the outcome check ids in `task.json`.
- Neither solution folder changes.

Each problem prints `FAIL: <task> <solution> <check>: <what is wrong; what to do>`. The
last line is `BENCH_SELFTEST_RESULT: PASS|FAIL (<n> tasks)`.

Exit codes: 0 on PASS. 1 on FAIL. 2 for an unknown task or a tasks folder with no task.

`scripts/gates/test_gates.sh` runs this self-test, so `make gate` fails when a hidden
check stops telling the good solution from the bad one. The gate also runs a planted
case: a copy of `t1` whose good solution is its bad one. The self-test must fail on that
copy and name `t1`.

### Unit suites

- `test_stats.py` tests `stats.py`.
- `test_scripted_user.py` tests `scripted_user.py`.
- `test_bench_cli.py` tests the three commands of `bench.py`.

Run each one with `python3 scripts/bench/<file>`. Each one is offline and deterministic.

### `tasks/<id>/` — the benchmark tasks

Each task folder holds:

- `task.json`: the id, the neutral prompt, the gate floor, the repeat count, and the id
  and kind (`outcome` or `process`) of each check.
- `answers.json`: the rules for the scripted user.
- `facts.md`: the facts that the scripted user answers from.
- `fixture/`: the start state of the work repository.
- `hidden/checks.py`: the hidden checks. Each check runs on a temporary copy of the
  solution tree. It prints `CHECK: <id> <kind> pass|fail <detail>` per check, then
  `CHECKS_RESULT: <passed>/<total> outcome`.
- `good/` and `bad/`: a known-good and a known-bad solution.

The agent under test never sees `hidden/`, `good/` or `bad/`: `bench.py prepare` copies
only `fixture/`.

Only `t1` exists now. It asks for a `--json` output flag on a small tally tool, and one
PR. The launcher must exist before its process checks (`envelope`, `grant_scope`) can run.

## Built

- The stop-rule statistic (`stats.py`).
- The scripted user (`scripted_user.py`).
- Task `t1` with its hidden checks and its good and bad solutions.
- The `stage`, `prepare` and `check` commands (`bench.py`).
- The self-test (`test_bench.py`), which `make gate` runs.

## Waits for the spike

Section 9 of the design puts a spike first. The spike confirms how skills load under
`claude -p` with an isolated HOME. These parts wait for it:

- Model runs with `claude -p`: the session launcher, the isolation, the shims (`gh`,
  `deploy`, `rollback`) and the init-event check that the arm has the staged skills.
- Results collection: cost and token parsing from the result event, and the results file
  that `stats.py` reads.
- The install smoke test.
- The pilot: the baseline three times per task, then the owner freezes the numbers.
- The paired runs of each pass, `candidate` against `baseline`, until the stop rule.
- The judge (Jev, after the pilot) and tasks `t2` to `t6`.
