# gate-plan: check a task plan before a run

`forge.py gate-plan` reads a task-plan envelope and the verify skill that the plan names.
It tells you which tasks will fail factory-conductor's evidence gate because of the plan
itself, before the run starts. With `--time`, it also tells you which verify commands
cannot finish inside the conductor's per-command cap.

gate-plan only reports. It approves nothing and blocks nothing. A `GATE_PLAN: PASS` is not
an approval of the plan, and no tool refuses a plan because of a FAIL. The planner fixes
each FAIL before it shows the plan to the human.

## Why it exists

The evidence gate makes each task prove every feature that it declares. It also makes the
task prove every feature whose anchor the task's diff touches. When a task touches an
anchor of a feature that a later task builds, no commit can pass. When a verify command
takes longer than the cap, no commit can pass. Both defects are in the plan, and both are
visible before the run.

## Command

```sh
python3 "$SKILL_DIR/assets/forge.py" gate-plan <plan envelope> [--root <repo>] [--base <ref>] [--time [--cap <s>]]
python3 "$SKILL_DIR/assets/forge.py" gate-plan --time --cmd <command> [--cmd <command> ...] [--root <repo>] [--base <ref>] [--cap <s>]
```

| Flag | Default | Meaning |
|---|---|---|
| `--root` | `.` | The repository. The plan's subject files are read under it. |
| `--base` | `HEAD` | The commit to read the feature map from. gate-plan does not read the map from the working tree. |
| `--time` | off | Also run and time each distinct verify command. |
| `--cap` | 600 s | The seconds before `--time` stops a command. Use it only with `--time`. |
| `--cmd` | none | A command to time with no plan. Repeat it for more commands. Use it in place of the plan argument, and only with `--time`. See "Timing commands with `--cmd`". |

The default cap, 600 s, is the same value as factory-conductor's `VERIFY_TIMEOUT`.
`test_gate_plan_time.py` keeps the two values equal when `conductor.py` is in the same
repository.

## What it checks in the envelope

Before it reads a task, gate-plan checks the envelope:

- The `predicateType` must be task-plan/v1.
- Each subject digest must match the sha256 of its file under `--root`. A stale subject
  digest means that the spec changed after the plan was written. Write the plan again
  from the current spec.
- The payload must have a `tasks` list, and each task must have an `id`.
- When a task has a `cells` key, its value must be a list that is not empty. Each entry
  must be a cell (`<Name>.<variant> x <surface>`), and no cell can occur twice after
  whitespace is normalised. A task with malformed cells gives exit 2, because the fix is
  to write the plan again. factory-conductor's `init` refuses the same plan.

If one of these checks fails, gate-plan stops with exit 2.

## Static findings

The static checks run on every plan kind: plain, intake and idea. They run no command.

gate-plan reads the feature map at `--base` from the verify skill in the plan's
`verification.skill`. It uses the same anchor rule as factory-conductor's `feature_map_at`
and `touched_features`. `test_gate_plan_parity.py` runs both on the same fixtures to keep
them equal. For each task, the `where` paths stand in for the diff.

| Line | Cause | What to do |
|---|---|---|
| `FAIL: <task> declares <feature>, which has no feature file` | The task declares a feature that the map does not have. | Add the feature file before the run, or fix the name. |
| `FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where` | A `where` path is the anchor or is under it, and the task does not declare the feature. | Declare the feature, or remove the path from `where`. |
| `WARN: <task> has no where; touched features cannot be predicted` | The task has no `where` list. | Add a `where` list. |
| `FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell to the feature's cells or declare the feature that drives it` | The task's `cells` has a cell that is not on the `- cells:` line of a feature that the task declares and the map has. | Add the cell to the `- cells:` line of the feature that drives it, or declare that feature. |
| `INFO: the plan has no verification block; feature checks skipped` | The plan names no verify skill. | Nothing. No feature check or cell check is possible. |

The cell check runs after the feature checks, in task order and then in cell order. It
reads the `- cells:` lines at `--base`, and it compares cells in canonical form, so the
spacing does not matter. A task with no `cells` key gets the same findings as before.
The format of the `- cells:` line is in `feature-map.md`.

## Timing with `--time`

`--time` runs each distinct verify command one time. Before it runs a command, it makes
a temporary clone of `--base` outside the repository. It runs the commands in that
clone, and it removes the clone at the end, also after an error or an interrupt. It does
not change the working tree. It replaces `{python}` with the interpreter that runs
gate-plan. When two tasks use the same command, gate-plan reports it against the first
task.

It prints one `INFO:` line before the commands, and then these lines:

| Line | Cause |
|---|---|
| `TIME: <task> <seconds>s <command> (exit <n>)` | The command finished. A suffix `(also T2, T3)` names the other tasks that use it. |
| `TIME: <task> <seconds>s <command> (stopped at the cap)` | The command did not finish. A FAIL follows. |
| `FAIL: <task> <command> did not finish inside <cap> s` | The command ran to the cap. gate-plan stopped its whole process group. |
| `WARN: <task> <command> took <s> s, over 80% of the <cap> s cap` | The command took 80% of the cap or more. |
| `WARN: <task> <command> not timed: it uses a {skill_dir} placeholder` | gate-plan cannot resolve the placeholder, so it does not run the command. |
| `FAIL: <task> <command> breaks the skill-contract command rule (C6): <why>; not run` | The first word is a path (it holds `/` or `\`, or starts with a drive letter) or a bare Python interpreter (a bare `python3`, `python`, `python3.12` or `py`), an argument is an absolute path, or an argument uses a placeholder other than a leading `{python}` or `{skill_dir:<name>}`. Write `{python}` for the interpreter. gate-plan does not run it. |

The exit status of a timed command is shown but not judged. Only a real timeout gives a
FAIL.

`--time` refuses a plan that carries intake items or ideas, with exit 2. No human has
approved the commands of such a plan to run. Run gate-plan without `--time` on that plan
to get the static findings.

## Timing commands with `--cmd`

`--time --cmd <command>` times commands that are not in a plan. The intended use is the
`[checked: <argv>]` command of a spec decision: spec-first-planning's unattended mode runs
each one this way and records its exit code in the grant summary.

```sh
python3 "$SKILL_DIR/assets/forge.py" gate-plan --time --cmd 'git grep -n parse_cell' --cmd '{python} -m unittest -q'
```

- gate-plan splits each `--cmd` string into words with shlex, as spec-first-planning's
  `spec_lint` splits a `[cmd: ...]` hint.
- Each command goes through the same steps as a plan's commands: the C6 command rule, the
  `{python}` substitution, the temporary clone of `--base`, the cap and the kill of the
  process group.
- There is no task, so the task column prints `-`:
  `TIME: - <seconds>s <command> (exit <n>)`. A command that reaches the cap gives
  `FAIL: - <command> did not finish inside <cap> s`.
- The exit status of the command is shown, so you can read it and record it. A non-zero
  exit does not make the run FAIL.
- Only two things give a FAIL: a command that reaches the cap, and a command that breaks
  the skill-contract command rule (C6). For example, `--cmd /bin/true` gives
  `FAIL: - /bin/true breaks the skill-contract command rule (C6): ...; not run`, because
  the first word is an absolute path. Write `true` or `{python}` instead.
- A command with a `{skill_dir}` placeholder gets the WARN "not timed".
- No static check runs, because there is no plan and no feature map to compare.

These are unreadable input (exit 2): `--cmd` together with a plan argument, `--cmd`
without `--time`, a `--cmd` that is empty, and a `--cmd` that shlex cannot split (for
example, an unclosed quote).

## Result and exit codes

The last line is `GATE_PLAN: PASS (<n> findings)` or `GATE_PLAN: FAIL (<n> findings)`.
The count includes WARN lines, so a PASS can have findings.

- exit 0: PASS. No FAIL line.
- exit 1: FAIL. At least one FAIL line.
- exit 2: unreadable input. gate-plan writes the reason to stderr and prints no
  `GATE_PLAN:` line. The causes are a wrong `predicateType`, a stale subject digest, a bad
  envelope, malformed cells in a task (`cells` that is not a list, is empty, has an entry
  that is not a cell or has a cell twice), a `--root` that is not a directory, a
  `verification.skill` that is not a path in the repository, a `--base` that
  is not a commit, no feature map at `--base`, `--cap` without `--time`, a cap that is not
  above 0, a clone that git cannot make, a `TMPDIR` inside the repository, and `--time` on
  an intake or idea plan. With `--cmd`, the causes also include `--cmd` with a plan
argument, `--cmd` without `--time`, and a `--cmd` that is empty or that shlex cannot
split.

## Limits

- **Where is a prediction.** gate-plan reads the task's `where` list, not its diff. A task
  that changes a file outside `where` can touch more anchors at run time.
- **Head anchors are invisible.** gate-plan reads the map at `--base`. It does not see an
  anchor or a feature that a task adds during the run.
- **Timing is a lower bound.** The task's own code does not exist yet, so a command can be
  slower at the task's head. Also, a child process that calls `setsid()` leaves the
  process group, and the cap does not stop it.
- gate-plan does not read the durations of past runs. Past runs do not record them.

## Who runs it

spec-first-planning's unattended mode is the intended caller: it runs gate-plan on the
plan envelope before it shows the grant summary. It also runs each decision's `[checked: ...]` command with `--time --cmd`.
factory-conductor does not run gate-plan
and does not read its result.
