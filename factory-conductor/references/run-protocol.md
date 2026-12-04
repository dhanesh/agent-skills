# Run protocol: the conductor.py reference

`conductor.py` is the factory-conductor's state tool: stdlib Python 3.10+, git 2.31+, one file
beside the vendored skill-contract checker. It needs macOS or Linux; it does not start on
Windows (the run lock uses `fcntl`, and process groups use `setsid`/`killpg`). Every command takes `--root <repo>` (default `.`)
and acts on the newest run under `<root>/.skill-contract/runs/`. This page is the full
reference; SKILL.md holds the protocol an agent follows.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK. The step happened. |
| 3 | A human is needed or the run stopped: a `GATE: ASK`, a `STOP:`, a task sent back for repair (`VERIFY: … fail`, `REVIEW: … fail`) or parked (`PARK:`), a merged run branch that failed its integration re-run (`STOP: integration_red`), or a remote step that asked, failed or is still pending after `finish`. |
| 2 | Refused or invalid: bad input, a task in the wrong status, a finished run, a precondition not met. Argparse usage errors also exit 2. So does `run locked` (see "The run lock and the lease"), which means run the same command again, not park the task. |

The conductor never exits 1. The vendored checker's `check-grant` does exit 1 on a usage
error, but the conductor treats any non-zero checker exit as an ASK (`reason=checker-error`).

An exit 3 does not always mean the run stopped. Read the lines: `STOP:` means it did,
`PARK:` means one task is done for this run, and a bare `VERIFY: <task> fail` or
`REVIEW: <task> fail` means the task goes back to its executor.

## Commands

| Command | Prints | Exits |
|---|---|---|
| `init --plan <envelope> [--budget JSON]` | `RUN: <run-id>`; on stderr, `FAIL:` lines for a refused plan, and a `warning:` when `origin` has no copy of the base branch | 0; 2 invalid plan, budget or branch; 3 `GATE: ASK` |
| `gate --action <class>` | `GATE: COVERED id=… class=… gate=…` or `GATE: ASK reason=…` | 0 covered; 3 ask |
| `next [--max N]` | `READY: <ids>`, nothing, or `STOP: <reason>` | 0; 3 stop; 2 finished |
| `start <task> [--owner ID \| --owner-later]` | `START: <task> <worktree>` (under the evidence gate `--owner` or `--owner-later` is required, exit 2 without either or with both) | 0; 2 not ready, parallel limit, dispatch budget spent with work in flight; 3 gate or stop |
| `owner <task> --owner ID` | `OWNER: <task> <id>`: records the executor of a task started with `--owner-later`, once; `verify` refuses a gated task with no owner | 0; 2 not running, no id, or an owner already recorded |
| `verify <task>` | `VERIFY: <task> ok\|fail <argv>` per command, then `VERIFY: <task> pass <sha>` or `VERIFY: <task> fail` | 0 pass; 3 fail, park or stop; 2 refused |
| `review <task> --verdict pass\|fail [--detail T] [--reviewer ID]` | `REVIEW: <task> pass\|fail` (under the gate `--reviewer` is required; the owner's id is refused, exit 2) | 0 pass; 3 fail or park; 2 refused |
| `evidence <task> --verifier ID` | `EVIDENCE: <task> pass <sha>` or `EVIDENCE: <task> reject <reason> [<feature>\|<feature>:C<n>\|<field>]` (see "Evidence gate") | 0 pass; 3 reject, park or gate; 2 refused (no gate, no passing review) |
| `merge <task>` | `MERGE: <task> <sha>` (under the gate: only with a passing evidence verdict on the pinned sha, whose records still hold) | 0; 3 conflict or no commits (parked), or stop; 2 refused, or a fast-forward git refused with the root unchanged (the task stays `reviewing`) |
| `park <task> --reason R` | `PARK: <task> <reason>` | 0; 2 refused |
| `decision <task> --question Q` | `PARK: <task> new_human_decision` | 0; 2 refused |
| `trail [--out FILE]` | one `TRAIL: <json>` per task (dispatch time, owner, worktree, verified head, reviewer, verdict agent, evidence, merge outcome), `TRAIL_FILE: <path>` with `--out` | 0 |
| `brief verifier <task> --plan <envelope> --base <ref> [--head <ref>] [--root <repo>]` | the verifier brief of SKILL.md for one task of a gated plan. It fills the task id, the head sha (`--head` is `HEAD` by default), the verify skill, the evidence dir, the features, the predicate, the tier slots, and the cell paragraph for a task with `cells`. The features are the declared ones in plan order, then every other feature whose anchor the diff from the merge base of `--base` and the head touches, sorted: the evidence gate's rule, with the feature map at the head and at that merge base. Pass the run branch as `--base`. It leaves the worktree, root and verifier-id slots to the conductor. It needs no run and writes no file | 0; 2 a plan that is unreadable, invalid or stale, an unknown task, a ref that git cannot resolve, a plan with no `verification` block, a malformed `cells`, or a feature map at the head or a diff that git cannot read (the message names the ref) |
| `status` | one `STATUS: <task> <status> [verified_head=<sha>] [review=pass\|fail] [evidence=pass\|reject:<reason>] [owner="…"] [reason=…] [question=…]` per task (`verified_head` only while `reviewing`: the commit awaiting review; `review=` whenever a review is recorded), the budget line (` evidence_gate=on skill=<dir>` or ` evidence_gate=off`, then ` derived=max_dispatches` when `init` derived the cap), the budget note; when a task carries `clauses`, then one `ASSURANCE: <feature> <tier> <clause ids>` line per feature, ending ` @<integration head, 12 characters>` once `finish` re-ran the proofs (see "Evidence gate") | 0 |
| `resume` | `STATUS: run=<id> last_event=<e> at=<t>`, then any `PARK: <task> worktree-missing\|budget_dispatches`, `READY: <ids>`, one `NEXT: <task> <action>` per in-flight task and `NEXT: run next`; or `STOP: <reason>` and `NEXT: run finish`; or `GATE: ASK`, `STOP: grant_ask` and `NEXT: run ask`; on a finished run, `FINISH: <envelope>` and `NEXT: run finish\|done` (or `run ask`) | 0, including a finished run; 3 stopped (now or before) or gate asks |
| `watch` | exactly one line: `REENTRY: disabled`, `no-run`, `done`, `superseded`, `ask`, `waiting-human`, `live`, `not-stalled`, `exhausted`, `started <n> pid=<pid>` or `failed` | 0; 2 `failed` |
| `reentry install\|uninstall\|status` | install: `REENTRY: installed every <n> min`, `REENTRY: disabled`, a `GATE: ASK` line, or `REENTRY: failed`; uninstall: `REENTRY: uninstalled` or `REENTRY: failed`; status: `REENTRY: timer <paths or crontab line\|none>`, `REENTRY: lease <json\|null>`, `REENTRY: count <n>`, `REENTRY: last <event json\|none>` | 0; 3 `disabled` or gate asks (install); 2 `failed`, or no run |
| `finish [--push-cmd JSON] [--pr-cmd JSON] [--retry-remote]` | in a tiered plan first one `INTEGRATION: <fail\|flaky\|unavailable\|stale-mutant\|uncaught> <task> proof <feature>:C<n>` line per proof re-run that did not pass (see "finish"), then `INTEGRATION: pass <sha>`, `INTEGRATION: fail <task> <command>` lines or `INTEGRATION: skipped grant_ask`, `FINISH: <envelope>`, then `STOP: integration_red` or `STOP: grant_ask`, or any `GATE: ASK` or `REMOTE: pending push pr (run finish --retry-remote)`, or `PR: <n> <envelope>` when the PR command printed a PR URL | 0 all done; 3 integration red or skipped, or a remote step asked, failed or is pending; 2 refused, including a run branch that moved since the integration re-run |

### init

Checks, in order: the `--budget` JSON; the envelope (skill-contract C3–C7, fresh subjects, the
`task-plan/v1` kind); the plan's field names (see "Unknown plan fields" below); a schedulable plan (no `depends_on` cycle, no unknown or duplicate task
id, no two ids that differ only in case); at least one verify step per task and a command on
every step (a null or empty one prints `FAIL: task <id> verify step <n> has no command`, exit
2; spec-first-planning writes the command from a criterion's `[cmd: …]` hint); every verify
command against skill-contract C6 (it starts with `{python}`, not `python3`, or a bare program
name, and uses no absolute path); and a git work tree. Then it asks `check-grant --action local_reversible --subject <plan>`, so a
grant covers only the plan it pins. It creates the run branch `factory/<plan-slug>` (the slug is
the plan title, lower-cased, runs of other characters turned into `-`), which must match the
grant's `branch_pattern` and must not exist yet, checks it out in the root, and writes the run
directory. When `refs/remotes/origin/<base>` is absent it prints a stderr `warning:`: the
default PR's `--base` is the base branch, which the conductor never pushes, so push it first
(`git push -u origin <base>`).

**Unknown plan fields.** Right after the envelope check, before any other plan check,
`init` compares each top-level key of the plan and each task key with `KNOWN_PLAN_FIELDS`
in `conductor.py`. A field path is the key's name at the top level (`verification`) and
`tasks[].<name>` for a task key (`tasks[].cells`). It does not look deeper than a task key.
The field registry, [`docs/skill-contract/task-plan-fields.md`](https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/task-plan-fields.md),
lists every known path, says what it does and marks the four gate fields: `verification`,
`tasks[].cells`, `tasks[].min_tier` and `tasks[].clauses`. A test in each skill keeps the
registry and the code the same. The plan's `critical` key, which spec-first-planning writes,
lists the gate fields that the plan uses. A plan that uses none has no `critical` key.

| Case | stderr line | Result |
|---|---|---|
| a path that is not known and that `critical` does not name; one line for each distinct path, however many tasks carry it | `WARN: plan field <path> is unknown to factory-conductor <version>; see https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/task-plan-fields.md and reinstall factory-conductor from https://github.com/dhanesh/agent-skills` | the run starts; the conductor ignores the field. Tell the user, and reinstall factory-conductor before the next run |
| a path in `critical` that is not known, even when no field of the plan sits at that path | `FAIL: plan field <path> is critical and unknown to factory-conductor <version>; see https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/task-plan-fields.md and reinstall factory-conductor from https://github.com/dhanesh/agent-skills` | exit 2 |
| `critical` is not a list of strings (`[]` is accepted) | `FAIL: plan field critical …, got <value>; fix the plan or rewrite it with spec_to_tasks.py --envelope` | exit 2 |

`<version>` is the conductor's own version. After the `FAIL:` lines, stderr has one
``invalid plan: a field the plan marks critical is unknown to this conductor, or `critical` is not a list of strings; see the lines above``
summary line. A refusal exits 2, with no run directory and no branch. Reinstall
factory-conductor from https://github.com/dhanesh/agent-skills (or rewrite the plan, for the
third case), then run `init` again. A plan with no `critical` key and only known fields gets
the same `init` result as before 1.9.0.

**Proof-tier fields.** A task can carry `min_tier` and `clauses`. `init` checks them after it
reads the plan's tasks and before it checks the verify commands and the grant. It refuses
the plan in exactly four cases:

| Case | `FAIL:` line names |
|---|---|
| `min_tier` is not one of the exact strings `proved`, `bounded`, `property` or `runtime` (null too) | `min_tier` |
| `clauses` is not a non-empty list of distinct strings that each match `[a-z][a-z0-9]*(-[a-z0-9]+)*:C[1-9][0-9]*` in full, with the feature part in the task's `features` (null too) | `clauses` |
| the task has only one of the two keys | the missing key |
| the task has either key and the plan has no `verification` block | the key it has |

Each case prints `FAIL: task <id> <field>: <why>` to stderr and exits 2. `init` then
writes no run directory and creates no branch. This check reads the plan only, not a
feature file. A plan with neither key on any task is not affected.

**Ontology cells.** A task can carry `cells`: the `<Name>.<variant> x <surface>` cells of
the spec's ontology that its requirement covers. spec-first-planning's `spec_to_tasks.py`
writes the list from the spec's `[covers: …]` hints. `init` checks it after the tier fields,
and only when they pass. It refuses the plan in two cases:

| Case | `FAIL:` line |
|---|---|
| `cells` is not a non-empty list of distinct cells (null too). A cell is a name (a letter, then letters, digits, `_` or `-`), a dot, a variant, ` x ` and a surface. Two cells are the same when they are equal after runs of whitespace become one space | `FAIL: task <id> cells: <why>` |
| the task has `cells` and the plan has no `verification` block, so no evidence gate checks the cells | `FAIL: task <id> cells: <why>` |

Each case prints its line to stderr and exits 2. `init` then writes no run directory and
creates no branch. A task with no `cells` key is not affected.

**One line for each bad field.** `init` reports the first problem of each bad field: one
`cells` line for each bad task, however many of its cells are bad, and one line for each bad
tier field (`min_tier`, `clauses`), so a task can get two tier lines. A tier problem stops
`init` before it checks cells: a plan with both prints only the tier lines. After the
`FAIL:` lines, stderr has one `invalid plan: ...` summary line. Fix every line, then run
`init` again, because the next run can show problems the first one hid.

For example, in a plan with a `verification` block, task T1 has
`"cells": ["Note x api", "1Note.titled x api"]` (two bad cells), and task T2 has
`"min_tier": "best"` with a valid `clauses`. `init` prints only the tier line:

```text
FAIL: task T2 min_tier: "best" is not one of proved, bounded, property, runtime
```

When T2's `min_tier` is `runtime`, `init` checks the cells and prints one line for T1, which
names its first bad cell:

```text
FAIL: task T1 cells: "Note x api" is not a <Name>.<variant> x <surface> cell (the name a letter, then letters, digits, '_' or '-'); fix it or remove it
```

**Budgets.** The run's budget is `{"max_parallel": 2, "max_repairs_per_task": 2}`, overlaid with the grant's `budget`,
overlaid with `--budget`; then, if `max_dispatches` is still unset, `init` derives it. `--budget` can only tighten: a value above the grant's for the same
key exits 2, and a key the grant does not set can be added. An unknown key in `--budget` exits
2; an unknown key in the grant is warned about, logged as `budget_warning` and dropped.

| Key | Enforced by |
|---|---|
| `wall_clock_min` (when set) | `next`, `start`, `verify`, `review`, `merge`: `STOP: budget_wall_clock` once that many minutes have passed since `init` |
| `max_dispatches` (always; derived when unset) | one dispatch per executor start, per repair send-back, per reviewer; `start` refuses past it, a task that needs one parks with `budget_dispatches`, and `next` stops the run once nothing is in flight. When neither the grant nor `--budget` sets it, `init` sets it to tasks × 2 × (1 + `max_repairs_per_task`), one executor and one reviewer per attempt, or tasks × 3 × (1 + `max_repairs_per_task`) under the evidence gate, which adds one verifier per attempt. A verifier dispatch is spent at each passing review and each redo-able evidence reject. Each `dispatch-*` line `resume` prints spends one too (see "Resume"). Only dispatches the tool records count: a subagent an executor starts itself does not |
| `max_repairs_per_task` (2 by default) | every failing verify or review after the first is a repair; at the cap the task parks with `verify_red_after_repairs` |
| `max_parallel` | `start` refuses past it; `next --max` is clamped to it |
| `max_tokens`, `max_usd` | recorded; enforced only for the metrics `enforce` names (see "Spend metering"). Without `enforce` they are recorded, not enforced: the runtime does not expose usage to the tool |
| `enforce` (opt-in) | `["tokens"]`, `["usd"]` or both, no repeats. `init` refuses (exit 2) a metric whose cap the budget does not set. `--budget` may add a metric, and cannot drop one the grant names. `next`, `start` and `resume` stop the run with `budget_unmetered`, `budget_tokens` or `budget_usd` |

The grant's `stop_on` list is not enforced: it is recorded in the grant, but factory-conductor
1.0.0 applies only its own stop rules (see "Task statuses and stop reasons").

The effective values are recorded in `state.json` and shown by `status`. A derived
`max_dispatches` is listed in `budget_derived`, logged on the `init` event as
`"derived": true` (with `max_dispatches`), and marked `derived=max_dispatches` on the
`status` budget line. A grant or `--budget` value always wins over the derivation, and
`--budget` still cannot loosen a key the grant sets. `wall_clock_min` is enforced only when
set, but the grant's expiry ends every run's gates: at most 7 days from the newest grant that
covers the plan (a newer grant extends it), so cost is always bounded by dispatches and by wall
clock. Because the repair, parallel and dispatch defaults are the conductor's, not the grant's,
`--budget` can raise them when the grant does not set them: a `--budget` `max_dispatches` above
the derived value is accepted when the grant sets none.

### gate

Asks the vendored checker whether the newest grant covers `--action` now, with the newest
run's plan envelope as `--subject`. With no run under the root it passes no subject, so before
`init` check the plan you are about to run with
`contract_check.py check-grant --root <repo> --action local_reversible --subject <plan>`
instead: `conductor gate` could otherwise answer for another plan, or for no plan at all. Every
consequential step calls the gate and proceeds only on `COVERED`. A git older than 2.31
fails closed (`reason=git-too-old`). Later gates do not pin the grant read at `init`: any grant
that covers this plan covers the run.

### next

Stop rules, in order: `budget_wall_clock`; `budget_dispatches` (spent, a task is ready, nothing
in flight); `no_ready_tasks` (nothing ready, nothing in flight). `no_ready_tasks` is also how a
run that proved everything ends. A task is ready when it is `pending` and every task in its
`depends_on` is `proven`; the ready list is capped by the free parallel slots and the dispatches
left, in plan order.

### start

Needs the task `pending` and ready, a free parallel slot and a dispatch left, and a covering
`local_reversible` gate. Creates the worktree `<run>/wt/<task>` on the task branch
`<run_branch>--<task>` (not `<run_branch>/<task>`: git cannot hold a ref under an existing
branch name), cut from the run branch, and logs a `dispatch` of kind `executor`.

### verify

Re-reads the task's verify commands from the pinned plan envelope, which must still hash to the
sha256 recorded at `init`; state.json is never the source of the commands. Then:

- the worktree must be clean and committed: an uncommitted or untracked file fails the verify;
- a command that exits 0 while its test runner reports that no test ran fails its step and
  records `no_tests` (cargo: every `test result:` line shows 0 passed and 0 failed; go: every
  `ok` line says `[no tests to run]`; unittest: `Ran 0 tests`; jest/vitest: `No tests found`;
  mocha: `0 passing` with no failures). pytest needs no rule: it exits 5 when it collects
  nothing. A plan whose filter names no test cannot pass verify, so its repair is a test
  with that name, not a vacuous green;
- the commands run as argv lists (never a shell), with `{python}` resolved, in a fresh isolated
  clone of the worktree's head, checked out with no inherited config, attributes, hooks or
  filters, and removed afterwards;
- a committed symlink whose target is absolute or leaves the tree fails the verify;
- a `{skill_dir:<name>}` that resolves to a skill inside the checkout fails its step with
  `skill-shadow` when a skill of the same frontmatter name is also installed outside the
  checkout (`SKILL_CONTRACT_PATH`, the user's `~/.agents/skills` and `~/.claude/skills`, or
  user-scope plugins). The step does not run. Its record carries `skill_shadow` (`skill`,
  `path`) and its line ends with `(skill-shadow: <name> -> <path>)`. A writer cannot replace
  a pinned checker this way. A project skill with no installed twin still resolves to the
  checkout copy. finish's integration re-run applies the same rule and writes the reason to
  stderr;
- each command's process group is killed when it ends (timeout 600 s);
- a commit made while the verify ran fails it;
- the very commit a failed review rejected fails it before any command runs ("no new commit
  since the review failed"), counted like any failing verify: a repair is a new commit.

The commands run with the conductor's environment minus the variables that point git at
another repository; they do not inherit its `GIT_NO_REPLACE_OBJECTS` or `GIT_GRAFT_FILE`.

The clone lives inside the root, at `<root>/.skill-contract/runs/<run-id>/verify/`, and holds
only committed files. Two consequences follow. Ignored files are absent, so dependency
directories such as `node_modules` or `.venv` are not there: a command must install its
dependencies or rely on tooling installed globally. And a lookup that walks up parent
directories (a config file search, say) can reach the root's own files above the clone.

A pass prints `VERIFY: <task> pass <verified_head>`, records that sha, moves the task to
`reviewing` and spends a reviewer dispatch. The reviewer must judge exactly that commit:
`git --no-replace-objects -C <worktree> -c core.fsmonitor=false -c core.hooksPath=/dev/null diff --no-ext-diff --no-textconv --text --no-color <run_branch>...<verified_head>`.
Those flags neutralise the known config, attribute and replace-ref tricks; the §7a assumptions
still apply, because the repository it reads is the executor's. A
fail spends a repair dispatch, or parks the task (`verify_red_after_repairs`,
`budget_dispatches`). A task with no runnable command parks with `unrunnable-verify`; `init`
refuses such a plan, so this is defence in depth.

### review

Records the reviewer's verdict against the verified commit. A fail counts against the same
repair budget as a failing verify and sends the task back.

### merge

Needs a passing verify and a passing review on the same pinned sha, the task branch still at
that sha (otherwise the task goes back to `verifying`, exit 2), and the root on the run branch,
clean, with no merge in progress (a tracked edit in the root exits 2 and leaves the task
`reviewing`). The `--no-ff` merge of the pinned sha, with the Conventional Commits subject `chore(factory): merge task <task>` (a repository that lints commit messages lints these too), runs in an isolated clone; the root then
fetches the merge commit (with `GIT_ALLOW_PROTOCOL=file`, so a planted `insteadOf` cannot
turn the fetch into an `ext::` command) and fast-forwards to it. A fast-forward git refuses
while the root HEAD has not moved (an untracked file in the way, say) logs `merge` with
`reason: "fast-forward refused"`, exits 2 and leaves the task `reviewing`: clear the cause and
run `merge` again. On success the worktree
and task branch are removed. A task whose verified commit adds nothing to the run branch parks
`no-commits` (exit 3), because retrying could not change that. If a merge commit whose second
parent is the pinned sha is already on the run branch's first-parent line (a crash hit between
the root's fast-forward and saving state), `merge` records that commit, logs `merge` with
`recovered: true`, removes the worktree and exits 0. A conflict parks the task `merge-conflict`, leaves the root
untouched and keeps the worktree. A root that moved during the merge (or a fast-forward that left
HEAD anywhere but where it was), or a merge that is not a
two-parent merge of the expected commits, parks `merge-inconsistent` and stops the run with
`new_human_decision`.

### usage

`usage <task> [--dispatch N] --tokens N [--usd X] [--source TEXT]` records the usage of one
dispatch of the task, with trust `claimed`, and prints
`USAGE: <task> dispatch=<n> tokens=<N> usd=<X|-> trust=claimed`. With `--dispatch`, it meters
exactly that dispatch. The dispatch must be the task's, have no entry yet, and be finished.
Without `--dispatch`, it meters the task's latest finished dispatch that has no entry yet.
`status` prints the id of each unmetered dispatch (`STATUS: unmetered <task> dispatch=<n>`).

`usage --file F` reads JSON-lines records `{"task", "dispatch", "tokens", "usd", "source"}`
and applies each one with trust `low` to exactly the dispatch it names. `dispatch` is
required. A bad record prints `PROBLEM: line <n>: <why>` and is skipped; the other records
still apply. These records are bad: not JSON, not an object, NaN or Infinity, a bad figure,
an unknown task, no `dispatch`, a dispatch of another task, a dispatch still in flight, and a
dispatch that has an entry already. So a file that a transform appends to and that is applied
again gives a `PROBLEM:` for each old line. It never meters the wrong dispatch.

`usage <task> --unknown [--dispatch N] --by NAME` records a human's statement that the
dispatch's figures cannot be known. The entry has trust `unknown`, no `tokens` and no `usd`,
and `by` names the human. It prints `USAGE: <task> dispatch=<n> unknown by=<name>`. The
entry clears that dispatch from `budget_unmetered`, also when `usd` is enforced. The totals
leave it out, and `status`, the run result and the PR body count it separately. Only a human
runs it, because it removes the meter from a dispatch.

Exit 0; exit 2 for a refused single entry, bad arguments or a file that cannot be read; exit 3
when the file had a problem record. `tokens` is an integer from 0 to 10^12, and `usd` a
finite number from 0 to 10^9. The run's totals have the same ceilings: an entry that would
take a total past its ceiling is refused, so the envelope never holds Infinity. When `usd` is
enforced, every entry with figures needs a `usd` figure. `usage` works on a stopped run (that
is how a `budget_unmetered` stop is cleared), and refuses a finished run (exit 2). On a
run stopped for good (any stop but `grant_ask` or `budget_unmetered`) it also meters a
dispatch that is still in flight, so that the totals include
work that ended with the stop. Without `--dispatch` it takes the latest finished dispatch
first. Entries go to `state.json` (`usage`, written only once there is one) and to the log as
`usage` events. Nothing is sent anywhere.

### park and decision

`park` records any reason. `decision` records the question and parks with
`new_human_decision`; the run goes on. Both mark every transitive dependent `blocked`. A proven
task cannot be parked.

### resume

Prints the last recorded event, re-checks `local_reversible`, and prints `READY:`, then the
exact next action as `NEXT:` lines (see "Resume" below). It lifts a `grant_ask` stop once a
grant covers the run again, and a `budget_unmetered` stop once every finished dispatch has
its usage (while one is still unmetered it prints `STOP: budget_unmetered` and
`NEXT: run ask`, exit 3). A stop that a crashed `finish` recorded over an earlier one (it
carries `prior`) is first undone to that earlier stop, so a sticky stop such as
`new_human_decision` is never lifted by a renewed grant. While the grant still asks it prints `GATE: ASK`,
`STOP: grant_ask` and `NEXT: run ask` (exit 3): a human renews the grant, then `resume` runs
again. Any other stop stays, and `resume` exits 3 with its `STOP:` line and
`NEXT: run finish`. Like `next`, it records a stop rule that fires (the spend stops,
`budget_wall_clock`, `budget_dispatches`, `no_ready_tasks`), prints `STOP:` and
`NEXT: run finish` (`NEXT: run ask` for `budget_unmetered`), and exits 3.
A `running` or `verifying` task whose worktree is gone parks with `worktree-missing`. Each
`dispatch-*` line spends a dispatch (logged as `dispatch` with `resume: true`); a task past
`max_dispatches` parks with `budget_dispatches` and gets no line. It logs a `resume` event.
On a finished run it prints `FINISH: <envelope>` and exits 0. A pending remote step is gated
first (`push_branch` or `open_pr`, logged): `NEXT: run finish` when it is covered (run
`finish --retry-remote`), `NEXT: run ask` while it asks. `NEXT: run done` when every step is
done or the integration was red, and, for an integration skipped because the grant asked,
`NEXT: run finish` once a grant covers the run again or `NEXT: run ask` until then.

### finish

- **When.** On a run that is not stopped, it refuses while any task is `running`, `verifying`
  or `reviewing`. On a stopped run it first parks those tasks with `in_flight_at_stop`.
- **Integration.** Before the envelope and before any remote step, it re-runs every proven
  task's verify commands on the run branch's head, each task in a fresh isolated checkout of
  that commit, with the same symlink check, command environment and 600 s timeout as
  `verify` (through the same functions). It logs an `integration` event (`head`, `passed`,
  `runs`) and prints `INTEGRATION: pass <sha>`, or one `INTEGRATION: fail <task> <command>`
  per failing command. Two tasks that each passed alone can break each other once merged;
  this is where that shows. A red result records the stop `integration_red` (the reason the
  run had before is kept as `previous`, and a `stop` event is logged), still writes the
  envelope, prints `STOP: integration_red` after `FINISH:` and exits 3: nothing is pushed and
  no PR is opened, and `--retry-remote` refuses the run (exit 2). The run stays finished: a
  human fixes the conflict on the run branch and pushes it by hand, or starts a new run from
  a plan that orders the two tasks (`depends_on`) or merges them.
- **Integration is gated.** The re-run executes the repository's code, so `finish` first asks
  `local_reversible`. On an ASK nothing runs: it prints `INTEGRATION: skipped grant_ask`,
  records `integration: {head, passed: false, skipped: "<the GATE line>", runs: []}`, records
  the stop `grant_ask` (with `previous`), writes the envelope, prints `STOP: grant_ask` and
  exits 3; nothing is pushed. `finish --retry-remote` on such a run re-gates: while the grant
  still asks it prints `STOP: grant_ask` (exit 3) and writes nothing. It re-verifies only the
  head the skip recorded: a run branch that moved since is refused (exit 2, a `push_refused`
  event, "a human must check the new commits"), because no task review covered the new
  commits. Once a grant covers the run it re-runs the integration on that head, logs it, writes a new
  envelope (a new id, whose log prefix covers that `integration` event), keeps the old path
  as `finished.superseded`, and goes on to the push and the PR. A red re-run stops with
  `integration_red` as above.
- **Proof re-runs.** In a tiered plan, once every verify command passed, `finish` re-runs the
  source proof record of each proved, bounded or property clause on the same head: the
  stored argv, with its stored timeout, at the root of a fresh checkout. For bounded and
  property it also applies the record's own `mutant.patch` to a second fresh checkout and
  needs the tool's failure signature there. Each re-run has one outcome, printed as
  `INTEGRATION: <outcome> <task> proof <feature>:C<n>` (in run order, then clause number)
  unless it is `pass`:

  | Outcome | Meaning | Clause tier |
  |---|---|---|
  | `pass` | the proof held on the head, and for bounded and property the mutant was caught | the recorded tier |
  | `fail` | the proof failed, and failed again on one retry | `none`; the run stops `integration_red` |
  | `flaky` | the proof failed, then passed on the retry | `runtime` |
  | `unavailable` | the record cannot be read, its argv is not a runner of its tool, the tool is not on PATH, or the checkout cannot be made | `runtime` |
  | `stale-mutant` | the mutant patch is missing, altered or no longer applies | `runtime` |
  | `uncaught` | the mutant run passed, or did not match the failure signature, twice | `runtime` |

  Only `fail` turns the run red. The re-run writes no record. The `integration` event and
  the envelope's `integration` carry them as `proofs: [{task, clause, tier, tool, argv,
  outcome, mutant_rechecked}]`.
- **Recorded results.** A later plain `finish` reprints the recorded `INTEGRATION:` line(s)
  and never re-runs them. A stop that an earlier, crashed `finish` recorded (it keeps the
  stop it replaced under `prior`) is undone before the next attempt judges the run branch.
- **The envelope.** It writes `run-result/v1` under `.skill-contract/envelopes/` and prints
  `FINISH: <path>`. The subjects pin the plan envelope and the grant. The payload
  (`assets/schemas/run-result.v1.json`) carries each task's status, verify runs in the plan's own
  `{python}` form, review, merge commit, park reason and question, plus the stop, the budget and
  its note, `budget_derived`, the `integration` result (`{head, passed, skipped?, runs:
  [{task, command, ok, returncode}]}`), and the worktrees kept for a human. `log_sha256` is the digest of the log's
  first `log_bytes` bytes, which end with the `finish` event, so it covers the `integration`
  event too. An exit 2 here writes nothing: the plan
  envelope no longer matches its pinned sha256, the grant file is gone, or a task is in flight
  on a run that is not stopped. Report it and stop; a human must restore the plan or the
  grant. There is one passed `verify:<task>`
  assertion per proven task, carrying that task's first verify command, and, when the
  integration re-run ran any command, one `integration:<first 12 of head>` assertion, passed
  or failed, carrying its first failing command (its first command on a pass). A skipped
  re-run gives an `untested` one carrying the first proven task's first command; with no
  proven task there is none. A receiver's `check-envelope --rerun` re-runs only that one
  command, from its own root: not the whole re-run on the merged run branch.
- **Push.** It gates `push_branch`, then runs `--push-cmd`, by default
  `["git","push","-u","origin","{run_branch}"]`, only while the root is on the run branch. The
  allowlist is `git push [--set-upstream|--porcelain|--quiet|-u|-q] <remote> <run_branch>`, with
  a remote name only (not a URL or path), no refspec, no force and no other option. The
  conductor rewrites the branch to the explicit, non-forced refspec
  `<integration head>:refs/heads/<rb>`, so a `remote.<name>.push` mapping cannot retarget it
  and the commit pushed is exactly the one the integration re-run verified. Right before
  each push, on the first `finish` and on `--retry-remote` alike, it refuses (exit 2, a
  `push_refused` log event) when `refs/heads/<rb>` has moved since that re-run. The
  push runs with `GIT_ALLOW_PROTOCOL=file:git:http:https:ssh`, so a planted `insteadOf` cannot
  turn it into an `ext::` command. Hooks are off, so the user's pre-push hooks do not run.
  The envelope write before it is deliberately not gated: a revoked or expired grant still
  lets a run end.
- **Pull request.** It gates `open_pr`, then runs `--pr-cmd`, by default
  `["gh","pr","create","--title","{title}","--base","{base_branch}","--body-file","{body_file}"]`.
  The allowlist is `gh pr create` followed only by `--title {title}`, `--base {base_branch}`
  and `--body-file {body_file}`, in any order, each one time at most. `gh` is the bare
  program name, found on PATH. Any other program, option, `--opt=value` form, `--` or extra
  argument exits 2 with a `--pr-cmd ...` message before any push or PR step. The conductor
  checks the command again right before the PR step runs, on `--retry-remote` too. To stub
  the PR step in a test, put a stub `gh` first on PATH.
  The conductor never pushes the base branch, so it must already be on the remote (`init`
  warns when `origin` has no copy of it).
  Placeholders are whole tokens: `{run_branch}`, `{base_branch}`, `{title}`, `{body_file}`. The
  body lists proven, parked and blocked tasks, the stop, the budget and the budget note. Every
  string from the plan, a reviewer or a parker sits inside an inline code span, so it cannot add
  headings, links, @mentions or closing keywords.
- **The PR envelope.** When the PR command's output holds a URL of the form
  `https://<host>/<owner>/<repo>/pull/<n>`, `finish` writes a second `run-result/v1` envelope
  and prints `PR: <n> <path>`. Its payload is the first payload plus `pr: {"number": n}` and
  `replaces: {id, path, sha256}`, which name the first envelope. Its `wasRevisionOf` names the
  first envelope too. Its subjects and assertions are the first envelope's. The run state then
  points at the new envelope, and keeps the old path as `superseded`. A later `finish`,
  `finish --retry-remote` and `resume` print and read the new envelope. When the output has no
  PR URL, there is no second envelope. `--retry-remote` after a failed PR step writes it once.
- **Remote steps.** The first ASK or failure skips the rest and exits 3. An exit 3 with no
  `GATE:` line means the push or PR command itself failed: its stderr says why, and a
  `--retry-remote` loop will not fix it. A later plain `finish`
  prints the same `FINISH:` line, plus `REMOTE: pending push|pr` and exit 3 while a step is
  pending. `finish --retry-remote` re-gates and runs only the pending steps, and refuses (exit 2)
  if the envelope changed since `finish` wrote it.
- **After finish.** `next`, `start`, `verify`, `review`, `merge`, `park` and `decision`
  refuse with exit 2 ("run finished"). `status` and `gate` still work, `resume` reports what
  is left (see `resume`), `finish` reprints its `INTEGRATION:` and `FINISH:` lines,
  `finish --retry-remote` still runs pending remote steps (and a skipped integration), and
  `init` starts a new run.

### The run lock and the lease

Every command on a run except `init` and `watch` holds an exclusive lock on
`<run>/.lock` (`flock`) while it runs, then renews `<run>/lease.json`. `init` takes no lock
(there is no run to lock yet) but renews the lease too; `watch` never renews it. So two drivers, a
session and an agent `watch` started, never interleave writes to `state.json` or the log.
A command that finds the lock held waits up to 900 s, printing `waiting for the run lock
held by another conductor command…` on stderr once after 2 s, because `verify` and
`finish` hold it while their commands run (up to 600 s each). If the wait runs out it
prints `run locked: another conductor command holds <path>` on stderr and exits 2: run the
same command again; the task is not at fault. The lock is released when its holder exits
or dies (SIGKILL included), and it is not re-entrant: a verify, push or PR command that
calls the conductor on its own run blocks on the run lock until that command's own timeout
(600 s for verify, 300 s for a remote step) kills it, and the step fails.

`lease.json` says who drives the run: `{"holder", "host", "pid", "renewed_at", "n"}`.
- A **session** lease (`holder: "session"`, `pid: null`) is written by any command. It is
  live while `renewed_at` is within `stall_min`, or while a file in an in-flight task's
  worktree (or that worktree's git index or `logs/HEAD`) changed within `stall_min`: an
  executor can work for a long time without calling the conductor. Under the evidence
  gate, while a task is in flight, a file changed within `stall_min` under
  `<root>/<evidence_dir>` or `<root>/.verify-run` counts too: a verifier records there,
  never in the worktree, and the session waiting on it is live.
- A **reentry** lease (`holder: "reentry"`, the agent's `pid` and attempt number `n`) is
  written by `watch` after it starts an agent. It is live exactly while that pid lives on
  this host. No other command takes it over while the pid lives, not even a human's
  `status`: the command renews it as a reentry lease. The agent's own commands keep it too
  (they carry `FACTORY_CONDUCTOR_REENTRY=<n>` in their environment).
- Read-only commands (`status`, `resume`, `trail`, `reentry status`) renew the lease like any other,
  so a human checking in delays re-entry by up to `stall_min`. That errs on the safe side.
- A lease that cannot be read, or whose `renewed_at` is malformed or far in the future, is
  judged by the file's own mtime. A failed lease write prints a `warning:` and never
  changes a command's outcome: `state.json` is the record.

### watch

One re-entry check, for a timer to run every `interval_min`. It prints exactly one
`REENTRY:` line and exits 0, or 2 for `failed`, whatever goes wrong. It takes the run lock
for at most 5 s (a held lock prints `live`: another command is running right now) and never
renews the lease: it is a timer, not a driver. A timer passes `--run <run-id>`: when that
run is missing or finished, watch removes its timer (every kind) and prints
`REENTRY: done`; when a newer run has started under the root, it removes the timer and
prints `REENTRY: superseded` (exit 0 both; a malformed id prints `failed`). Without
`--run`, or for the newest run, the first check that fails decides, in this order:

| Line | When |
|---|---|
| `REENTRY: no-run` | no run under the root |
| `REENTRY: done` | the run is finished (or `--run` names a missing run); `watch` also removes the run's timer (every kind, by run id) |
| `REENTRY: superseded` | `--run` names an unfinished run that a newer run under the root replaced; its timer is removed |
| `REENTRY: waiting-human` | the run is stopped with `grant_ask`, or with `budget_unmetered` (only a human can record the usage a dead session never reported) |
| `REENTRY: exhausted` | the run is stopped with `reentry_exhausted` (every later tick, until `finish`) |
| `REENTRY: ask` | the newest grant does not cover `local_reversible` for this plan (expired, revoked, stale, or invalid: a shell `agent_cmd` makes the whole grant invalid) |
| `REENTRY: disabled` | the covering grant has no valid `reentry` block |
| `REENTRY: live` | the lease is live (see above), or the run lock is held |
| `REENTRY: not-stalled` | the last log event is less than `stall_min` old |
| `REENTRY: exhausted` | `max_reentries` attempts were made: records the stop `reentry_exhausted` (quietly; an earlier stop is kept as `previous`) |
| `REENTRY: started <n> pid=<pid>` | otherwise: agent `n` was started |
| `REENTRY: failed` | the state cannot be read, the attempt cannot be logged, the agent cannot be spawned, its lease cannot be written, or any unexpected error (a one-line reason on stderr) |

Idle time is minutes since the last complete log event's `at`; a stamp in the future (a
clock step) is judged by the log file's mtime instead. Attempts are counted as the distinct
`n` of `reentry` events. Starting an agent goes in this order, so every started agent is
counted and at most one drives the run:
1. log `reentry` with `n`, `ok: null`, the argv with `{prompt}` left unexpanded (no part of
   the prompt reaches the log) and `replaced` (the lease it found);
2. spawn `agent_cmd` with `{prompt}` and `{root}` substituted as whole arguments (never a
   shell), in the root, in its own session, stdin from `/dev/null`, output to
   `<run>/reentry-<n>.log`, with `FACTORY_CONDUCTOR_REENTRY=<n>`;
3. write the reentry lease; if that fails, kill the agent's process group;
4. log `reentry` with `n`, `ok: true` and `pid` (or `ok: false` and `error` on a failed
   spawn or lease).

The resume prompt is fixed in `reentry.py`, never read from a plan or a grant. It tells the
agent to load the skill, run `conductor resume --root <root>` and follow each `NEXT:` line
until `NEXT: run done` or `NEXT: run ask`, and on `run ask` to stop without finishing the
run or asking anyone. The root is shlex-quoted inside backticks, so a root holding a
backtick garbles the prompt's markdown code span (it reaches no shell).

`reentry_exhausted` is a stop like the others: the next driver or a human runs `finish`.
Until then the timer keeps firing and prints `exhausted`; the tick after `finish` prints
`done` and removes the timer.

### reentry

`reentry install|uninstall|status` manages the run's timer, which runs
`<python> <abs path>/conductor.py watch --root <abs root> --run <run-id>` every
`interval_min`, with the PATH `install` ran with (a timer's own PATH is minimal:
launchd `/usr/bin:/bin:/usr/sbin:/sbin`, cron `/usr/bin:/bin`). launchd carries it in the
plist's `EnvironmentVariables`, systemd in an `Environment=` line, cron as
`/usr/bin/env PATH=<captured> …`:
- a launchd agent (macOS), `~/Library/LaunchAgents/io.agent-skills.factory-conductor.<run-id>.plist`,
  loaded with `launchctl bootstrap gui/<uid>`; it runs only while the user is logged in;
- a systemd user timer (Linux, when `systemctl --user` works),
  `~/.config/systemd/user/factory-conductor-<run-id>.{service,timer}`, enabled with
  `enable --now`; it stops at logout unless lingering is on (`loginctl enable-linger`);
- otherwise, if `crontab` exists, a crontab line tagged `# factory-conductor <run-id>`
  (cron cannot express a literal `\%` in a path or the captured PATH, so such an
  install fails; cron's `*/N` fires at the minutes divisible by N within each hour, so an
  `interval_min` that does not divide 60 gives uneven gaps);
  otherwise install prints `REENTRY: failed`.

- **install** needs the newest grant's valid `reentry` block (`REENTRY: disabled`, exit 3,
  without one) and a covering `local_reversible` gate. An ASK prints the `GATE: ASK` line,
  logs the gate and exits 3, but does not stop the run: the timer is auxiliary. It first
  removes any timer this run has under any kind, then writes and loads the new one, logs
  `reentry_timer` (`action: "install"`, `interval_min`, `path`: the captured PATH) and prints
  `REENTRY: installed every <n> min`. An unsupported platform or a loader that fails prints
  `REENTRY: failed` (exit 2) after removing what it wrote; no event is logged.
- **uninstall** removes the run's timer under every kind, by run id (not by the kind this
  host detects now), logs `reentry_timer` (`action: "uninstall"`) and prints
  `REENTRY: uninstalled`. A kind that fails does not stop the others; the errors are
  reported together as `REENTRY: failed` (exit 2).
- **status** prints four lines: `REENTRY: timer` (the installed files or crontab line, or
  `none`), `REENTRY: lease` (the lease as JSON, or `null`), `REENTRY: count` (distinct
  attempts) and `REENTRY: last` (the newest `reentry` event as compact JSON, or `none`).
  `watch` does not log a tick that starts nothing, because a log event per tick would reset
  the idle clock, so `last` is the last attempt, not the last tick.

Tests and the eval set `FACTORY_CONDUCTOR_TIMER_HOME` (a temp home),
`FACTORY_CONDUCTOR_TIMER_DRYRUN=1` (no loader runs) and `FACTORY_CONDUCTOR_TIMER_KIND`
(`launchd`, `systemd` or `cron`), so the real system is never touched.

#### Run on an always-on host

A timer can restart a stalled run only while its machine is on and awake. A laptop that
sleeps or shuts down misses every tick until it wakes. The owner's decision (2026-10-12) is
to document an always-on host rather than offer a hosted timer. Do these steps:

1. Choose the host. Use an always-on Mac (a Mac mini, for example) or a home server. A
   laptop also works if it stays plugged in and awake.
2. Keep a Mac awake. On power, run `caffeinate -s` in a terminal for the length of the run.
   It stops system sleep while it runs, and only on AC power (`man caffeinate`). For a
   lasting setting, run `sudo pmset -c sleep 0`. It turns off system sleep on the charger
   (`man pmset`). You can also set this in System Settings, under Energy or Battery.
3. Stay logged in on a Mac. The launchd agent runs only while you are logged in, so lock the
   screen instead of logging out.
4. On Linux, `install` uses a systemd user timer when `systemctl --user` works, and cron
   otherwise. For the systemd timer, run `loginctl enable-linger <user>`. Linger keeps the
   timer running after you log out.
5. Start the run on that host. Run state lives in the git-ignored
   `<repo>/.skill-contract/runs/<run-id>/` of the machine that ran `init`. It is not
   committed or pushed, so a timer on another machine cannot see the run. Clone the repo on
   the host. Then run `init` and `reentry install` there, from a session whose PATH finds
   the agent and the plan's tools.

## Evidence gate

A plan payload may carry `"verification": {"skill": "<repo-relative verify-<app> dir>",
"evidence_dir": ".verify"}` (`evidence_dir` optional). `init` then requires every task to
carry `features` (a non-empty list of feature-map ids), refuses a skill directory without
`SKILL.md` and `features/`, and makes `<root>/.verify` and `<root>/.verify-run` ignore
themselves. A plan that names `features` on any task without the block is refused (exit 2):
the gate cannot be dropped by leaving the block out.

`evidence <task> --verifier ID` runs on a `reviewing` task whose review passed on its
verified head. Checks, in order; the first that fails is the reject reason:

| # | Check | Reject reason | What happens |
|---|---|---|---|
| 1 | the grant covers `local_reversible` | `GATE: ASK` | stop `grant_ask` (exit 3) |
| 1a | in a tiered plan only (a task carries `min_tier`), for every task: the `## Contract` section of each `<skill>/features/<id>.md` other than `README.md` is the same at the verified head as at the run base (`git merge-base <run branch> <head>`); a file or section on one side only is a change | `contract-changed <first changed id, sorted>` | parked `contract-changed`: a human decides whether the contract moves |
| 1b | in a tiered plan only, for every task: the diff from the run base to the verified head adds no Rust escape hatch: on an added line of a `.rs` file, `assume(` or `admit(` not after an identifier character or `::` (`prop_assume(` and `kani::assume(` pass), or `external_body` inside `#[verifier …]` on the same line; comments and strings are not skipped | `escape-hatch <path>:<line>` (the first hit, in git's path order) | back to `verifying`: a repair, as for `evidence-failed`; the executor can remove the token, and a task that truly needs one spends its repair budget and parks for a human |
| 1c | git can show that diff (the merge base and every `.rs` file in it) | `evidence-diff-unreadable` | parked `evidence-diff-unreadable`: the scan cannot run, so the gate fails closed |
| 2 | a verifier id was given | `verifier-missing` | a verifier dispatch is spent; stays `reviewing` |
| 3 | verifier ≠ the owner recorded at `start` | `writer-is-verifier` | as above |
| 4 | each declared feature has `features/<id>.md` (with a matching `- id:`) at the verified head, read from git | `feature-unmapped <id>` | parked `feature-unmapped` (maintain mode) |
| 5 | the touched set (declared ∪ features whose `- anchors:` the diff `run_branch...head` touches) is not empty | `no-features` | parked `feature-unmapped` |
| 6 | a `.verify/*/<feature>/<head>/` directory exists | `evidence-missing`, or `evidence-stale-sha` when only other heads have one | verifier dispatch |
| 7 | its `evidence.json` is `verify-evidence/v1`, kind `evidence`, this feature | `evidence-malformed` | verifier dispatch |
| 8 | its `sha` equals the head | `evidence-sha-mismatch` | verifier dispatch |
| 9 | its `verifier` equals `--verifier` | `evidence-verifier-mismatch` | verifier dispatch |
| 10 | every artifact exists inside the evidence dir with its sha256 | `evidence-artifact-missing`, `evidence-artifact-altered` | verifier dispatch |
| 11 | `result` is `pass` | `evidence-failed` | back to `verifying`: a repair on the task's repair budget; the record keeps the verifier's `observed` text, `resume` prints `dispatch-repair evidence`, and `verify` refuses the same commit |
| 12 | `<instance>/doctor/<head>/doctor.json` exists, kind `doctor`, same `sha`, `ok: true` | `doctor-missing`, `doctor-red` | verifier dispatch |
| 13 | for a tiered task: `min_tier` and `clauses` in the pinned plan can be read (`state.json` is not read for them) | `tier-field-unreadable <min_tier\|clauses>` | parked `tier-field-unreadable`: no executor can repair a pinned plan |
| 14 | for a tiered task: each clause, in `clauses` order, is met at `min_tier` or a stronger tier (proved > bounded > property > runtime) | `tier-below-required <feature>:C<n>` (the first clause not met) | back to `verifying`: a repair, as for `evidence-failed`; `resume` prints `dispatch-repair evidence`, and `verify` refuses the same commit |
| 15 | for a celled task: `cells` in the pinned plan can be read (`state.json` is not read for it) | `cells-unreadable` | parked `cells-unreadable`: no executor can repair a pinned plan |
| 16 | for a celled task: each cell, in plan order, is listed in the `cells` of the accepted record of at least one touched feature (the record that rows 6 to 12 accepted) | `cell-unproven <cell>` (the first cell not listed) | a new verifier dispatch on the same head, with no repair: cell evidence lives outside the repository, so a repair would force an empty commit. A verifier that cannot drive the cell records a `fail` that names it, and row 11 sends that back as a repair |

Checks 13 and 14 run only when every check before them passes. A clause `<f>:C<n>` is met
at a tier X when one of these is true:

- A file `<evidence dir>/*/<f>/<head>/proof-<tier>-<tool>-C<n>.json` passes the record
  check of rows 7 to 11 for this verifier. Its `tier` field equals the tier in its file
  name, and that tier is X or stronger. Its `tool` is on that tier's list (`proved`:
  verus; `bounded`: kani; `property`: proptest, hypothesis, fast-check, rapid). Its
  `clauses` is `["C<n>"]`. Its stored `argv` starts with one of the tool's runners on the
  runner table (the conductor's copy of verification-skill-forge's, at most one leading
  wrapper such as `uv run` stripped). For `bounded` and `property`, it also holds a non-zero mutant
  exit status and its four mutant artifacts.
- X is `runtime`, and the accepted `evidence.json` for `<f>` exists.

The clause rule: a clause counts at any tier only when the `## Contract` section of
`features/<f>.md` at the verified head defines `C<n>`. A clause that the contract does not
define meets no tier, so it shows as `tier-below-required`.

On a pass, a tiered task's evidence record also keeps `clause_tiers`: the tier each clause
met. `status` and the run-result envelope report it. When at least one task carries
`clauses`, `status` prints one `ASSURANCE: <feature> <tier> <clause ids>` line per feature
after its last `STATUS:` line, in feature-id order. A clause's tier is the strongest tier
that a merged task which names it recorded, or `none`. The feature's tier is the weakest
of its clauses' tiers. The clause ids are the ones at that tier, in numeric order, joined by
commas. Once `finish` re-ran the proofs, a proved, bounded or property clause takes its
tier from its re-run on the integration head (see "finish"), and each line ends with
` @<integration head, 12 characters>`. `finish` itself prints no `ASSURANCE:` line. The
run-result envelope carries the same data as `assurance: [{feature, tier, clauses, proofs,
sha?}]`: `sha` is the integration head (only after the re-run), and `proofs` holds one
`{clause, tier, tool, argv, mutant_rechecked}` per clause of the feature that a task names. A plan where no task carries `clauses` prints no `ASSURANCE:` line, and its
envelope has no `assurance` key.

Checks 15 and 16 run only when every check before them passes, so a task that is both
tiered and celled is judged for its cells last. A record's `cells` come from
verification-skill-forge's `record --cell`. Both sides are compared after runs of
whitespace become one space. Two limits apply:

- A record's cells are the verifier's claim, as its `observed` text is. The gate checks
  that a cell is listed. It does not check that the verifier drove the cell.
- Only one record counts for each touched feature: the first passing record by this
  verifier at the head, in instance-name order. The cells of a second record for the same
  feature, under another instance name, are not combined with it. A verifier records all
  the cells that a feature drove in one record.

**Verifier redos.** A reject with the "verifier dispatch" route (rows 2, 3, 6 to 10, 12
and 16) adds one to the task's `verifier_redos` count. Nothing resets that count. When a
reject takes the count past `max_repairs_per_task` (2 by default), the task parks as
`evidence_redo_exhausted`, and no verifier is dispatched. Below the cap, each redo spends
one dispatch. When `max_dispatches` is spent, the task parks with `budget_dispatches`
first. When the budget sets `enforce` and a spend stop fires, a redo parks the task with
the stop's reason (`budget_unmetered`, `budget_tokens` or `budget_usd`) instead (see
"Spend metering").

Every instance's record for a feature at the head is judged: a well-formed failing record blocks the head whoever recorded it (`evidence-failed`), and otherwise the first passing record by this verifier proves the feature. Records from other verifiers at the same head (a placeholder id, say) do not block a pass and are not cited.

A pass records `tasks.<task>.evidence` (`verdict`, `verifier`, `verified_head`, `features`,
`paths`, `doctor`, `at`) and logs an `evidence` event. `merge` refuses (exit 2) without a
passing verdict on the pinned head; after its grant gate it re-runs checks 4–12 against
the files as they are, and on a failure records the reject and exits 2. A commit after the
verdict makes `merge` clear the review and the evidence ("verify again"). `verify` clears
the evidence on every new proof.

## Independence partition and the trail

`init` logs `partition` on its `init` event: `{mode: evidence|legacy, waves, serialized:
[{task, after, reason}]}`. A pair of tasks with no dependency path is serialized for
`shared files` (their `where` paths overlap), `shared feature <ids>`, or, under the gate
only, `files unknown` (a task names no `where` and is not `independence: "parallel-safe"`).
Each task's `serial_after` lists its predecessors; `ready` offers it only once they are all
`proven`, `parked` or `blocked`. A legacy plan (no gate) keeps its old behaviour: only
overlapping `where` paths or shared features serialize.

`trail` prints the per-unit record; the run-result payload carries the same list as
`trail`, plus `evidence_gate`, and each task's `owner` and `evidence`.

## Spend metering

Opt-in per grant: the budget's `enforce` list. Without it nothing here applies, and `status`,
the run result and the PR body are as before.

- **Dispatch.** One `dispatch` event in the log: an executor `start`, a repair or reviewer
  send-off from `verify` or `review`, a verifier from `review` or `evidence`, or a
  `dispatch-*` line from `resume`. Each carries its ordinal `dispatches`, the dispatch id that
  usage entries name.
- **Finished.** A dispatch is finished once a later `verify`, `review`, `evidence` or `park`
  event names its task: the conductor recorded the outcome of that work. One outcome can
  finish two dispatches: when `resume` hands an in-flight executor out again after a crash,
  the next `verify` finishes both. The new session can report only its own subagent, so the
  older one stays unmetered and the run stops at `budget_unmetered` until a human records it
  (fail closed; the spec's errata say why).
- **Unmetered.** A finished dispatch with no usage entry, or with an entry that has no figure
  for an enforced metric. An `unknown` entry from a human meters its dispatch.
- **The stops.** When a task is ready and nothing is in flight, `next`, `start` and `resume`
  check, before their other stop rules and in this order: `budget_unmetered` (a dispatch is
  unmetered), `budget_tokens` (the claimed tokens are at or above `max_tokens`, when tokens
  are enforced) and `budget_usd` (the claimed usd are at or above `max_usd`, when usd is
  enforced). While work is in flight, `next` prints no `READY:` and `start` refuses (exit 2,
  logged as `dispatch_refused` with the reason).
- **In-flight tasks under a stop.** While a spend stop fires, no repair goes out. A failing
  `verify`, `review` or `evidence` check parks its task with the stop's reason, and so does a
  verifier redo. `resume` parks a task whose `dispatch-executor` or `dispatch-repair` line it
  would print. Only the reviewer and the verifier of each in-flight task's current attempt
  still go out. So the run overshoots a stop by at most two dispatches per in-flight task.
  A crash re-dispatch of a reviewer or verifier by `resume` can add one more each time. A task
  parked this way stays parked, as with `budget_dispatches`. So after a crash that left a
  finished dispatch unmetered, record its usage before `resume`: otherwise `resume` parks
  every task whose executor or repair is still in flight. The check leaves out the
  dispatches that the outcome just recorded finished for that same task. The agent can record
  their usage only after that outcome, so they do not park the task's next step. An older
  unmetered dispatch, of any task, does park it.
- **Lifting.** `resume` lifts `budget_unmetered` once every finished dispatch is metered.
  `budget_tokens` and `budget_usd` stay: claimed spend does not go down. `watch` treats a
  `budget_unmetered` stop as waiting on the human (`REENTRY: waiting-human`), because a
  started agent cannot see the usage of the session that died.
- **Reporting.** `status` prints `STATUS: unmetered <task> dispatch=<n> kind=<kind>` per
  unmetered dispatch, `STATUS: usage tokens=<sum>[/<cap>] usd=<sum|->[/<cap>] entries=<n>
  unmetered=<n> trust=<claimed|low|->[ unknown=<n>]`, and a budget note that names the
  enforced and the recorded caps. `unknown=<n>` appears only when a human attested an entry.
  The run result carries `usage: {tokens, usd, entries, unmetered, unknown, trust}`. Here
  `entries` and `trust` (the weakest one) cover the entries with figures, and `unknown` counts
  the attested entries. The PR body has a `Usage:` line, and a line for the attested entries
  when there are any.
- **Where the figures come from.** Claude Code shows a token count for each subagent, not a
  dollar figure. So an enforced `usd` cap needs a user's transform (`usage --file`) or a
  harness that reports cost.

## Task statuses and stop reasons

Statuses: `pending`, `running` (started), `verifying` (verify failed, awaiting repair),
`reviewing` (verify passed, or review recorded as pass), `proven` (merged), `parked`,
`blocked` (a dependency is parked).

Stop reasons the tool records: `budget_wall_clock` (from `next`, `resume`, `start`, `verify`,
`review` or `merge`), `budget_dispatches` (from `next`, `resume` or `start`), `grant_ask` (a gate ASK in `start`,
`verify`, `merge`, `resume` or `finish`), `new_human_decision` (a `merge-inconsistent` park) and
`no_ready_tasks` (from `next` or `resume`), `integration_red` (from `finish`, when the merged
run branch fails a proven task's own checks), and `reentry_exhausted` (from `watch`, once
`max_reentries` agents have started), and, only when the budget sets `enforce`,
`budget_unmetered`, `budget_tokens` and `budget_usd` (from `next`, `resume` or `start`; see
"Spend metering"). The grant's `stop_on` is not enforced.

Park reasons: `verify_red_after_repairs`, `budget_dispatches`, `unrunnable-verify`,
`no-commits`, `merge-conflict`, `merge-inconsistent`, `new_human_decision`,
`in_flight_at_stop`, `worktree-missing` (from `resume`), `feature-unmapped`,
`tier-field-unreadable`, `contract-changed`, `evidence-diff-unreadable`, `cells-unreadable`
and `evidence_redo_exhausted` (from `evidence`), and any `park --reason` text. A parked task gets no `NEXT:` line from `resume`. `tier-below-required` is not a park
reason: it is a repair.

## The run directory

`<root>/.skill-contract/runs/<run-id>/`, with run id `run-<yyyymmddThhmmssZ>-<6 hex>`. The
conductor writes a `.gitignore` of `*` into `.skill-contract/runs/`, so a run never dirties the
repository and is never committed.

- `state.json`, rewritten atomically on every change: `root`, `run_id`, `plan_envelope`,
  `plan_sha256`, `grant_id`, `run_branch`, `base_branch`, `created_at`, `budget`,
  `budget_derived` (the budget keys `init` derived, e.g. `["max_dispatches"]`), `dispatches`,
  `stopped` (null or `{reason, at, detail?, task?, previous?, prior?}`; `prior` is the full
  stop a `finish` stop replaced, restored by the next `finish`), `finished` (null or
  `{envelope, id, sha256, at, pushed, pr, integration, superseded?}`), `order` (task ids in plan order) and `tasks`. Each task holds
  `status`, `depends_on`, `verify`, `repairs`, `failures`, `branch`, `worktree`, `verify_runs`
  (per command: `command`, `ok`, `returncode`, `stdout_tail`, `stderr_tail`, the last 2000
  characters each), `verified_head`, `review`, `merge_commit`, `park_reason`, `question`.
- `autonomy-log.jsonl`, append-only, one JSON object per line, each with `at` (RFC 3339 UTC)
  and `event`: `init` (with the waves, `max_dispatches` and `derived`), `gate`, `dispatch` (kind `executor`, `repair` or
  `reviewer`; `resume: true` when a `resume` line spent it), `dispatch_refused`, `verify` (each command and its outcome), `review`, `merge`,
  `park`, `decision`, `stop`, `resume`, `budget_warning`, `integration`, `finish`, `push`,
  `push_refused`, `pr`, `reentry` (a `watch` attempt: `n`, `ok` null before the spawn,
  then `true` with `pid` or `false` with `error`), `reentry_timer` (`action` install or
  uninstall).
- `.lock`, the run lock, and `lease.json`, the lease (see "The run lock and the lease").
  Neither is part of the record; `resume` and `finish` never read them.
- `reentry-<n>.log`, the output of the agent attempt `n` that `watch` started.
- `wt/<task>/`, the task worktrees. `verify/` and `merge/` hold the short-lived isolated
  clones (the integration re-run's are `verify/integration-<task>-<sha>`).

## Resume

A crash or a new session loses nothing that was recorded, and the session that resumes needs
no memory of the run: a new session, a `claude --continue`, or a scheduled re-entry all work
the same way. Run `conductor resume` and do what each `NEXT:` line says. It reads state.json,
prints the last event, re-checks the grant, prints `READY:`, then one `NEXT:` line per
in-flight task, in plan order, and one last line for the run. A run resumed after its grant
expired asks (`NEXT: run ask`) and stays stopped until a new grant covers it.

| Line | When | What to do |
|---|---|---|
| `NEXT: <task> dispatch-executor` | `running` | dispatch the executor brief again into the existing worktree, `<root>/.skill-contract/runs/<run-id>/wt/<task>` (not `start`), then `conductor verify <task>` on its report |
| `NEXT: <task> dispatch-repair verify` | `verifying` after a failing verify | send the executor the failing commands and the tails from `tasks.<task>.verify_runs` in `state.json` (read, never written), into the existing worktree, then `conductor verify <task>` on its report |
| `NEXT: <task> dispatch-repair review` | `verifying` after a failed review | send the executor `tasks.<task>.review.detail`, then `conductor verify <task>` on its report |
| `NEXT: <task> dispatch-reviewer <sha>` | `reviewing`, no verdict | dispatch a reviewer on `<sha>`, the verified head, then `conductor review` |
| `NEXT: <task> verify` | `verifying`, last verify passed, no review (merge found the branch moved) | `conductor verify <task>`; nothing is dispatched |
| `NEXT: <task> dispatch-repair evidence` | `verifying` after an `evidence-failed` or `tier-below-required` verdict | send the executor `tasks.<task>.evidence.reason`, `.feature` (for `tier-below-required`, the clause `<feature>:C<n>`) and `.observed` (what the verifier saw), then `conductor verify <task>` on its report; `verify` refuses the commit the evidence failed on (`unchanged since failed evidence`), so the repair is a new commit |
| `NEXT: <task> dispatch-verifier <sha>` | `reviewing`, review pass, evidence gate on, no passing evidence verdict on `<sha>` | dispatch the verifier brief on `<sha>`, then `conductor evidence <task> --verifier <id>` |
| `NEXT: <task> merge` | `reviewing`, verdict pass (and, under the gate, a passing evidence verdict) | `conductor merge <task>`; a merge that already reached the run branch before the crash is found and recorded (`recovered: true` in the log) |
| `NEXT: run next` | work is in flight, or a task is ready | carry on with the loop (`conductor next`) |
| `NEXT: run ask` | the grant asks, now or as a `grant_ask` stop it still does not lift | report it to the user and wait; once they renew the grant, run `conductor resume` again |
| `NEXT: run finish` | the run is stopped for any other reason (its `STOP:` line says why), or nothing is in flight and nothing is ready (resume records that stop, as `next` would) | `conductor finish`; a stopped run prints no task lines, because it takes no further step and `finish` parks its in-flight tasks |
| `FINISH: …`, `NEXT: run finish` | the run is finished and a remote step is pending whose gate covers it (or a skipped integration can now run) | `conductor finish --retry-remote` |
| `FINISH: …`, `NEXT: run ask` | the run is finished, and the pending push or PR (or the skipped integration) is asked by its gate | report it; once the user renews the grant, `conductor resume` again |
| `FINISH: …`, `NEXT: run done` | the run is finished: every step done, or the integration was red | report it; nothing is left to run |
| `PARK: <task> worktree-missing` | `running` or `verifying`, its worktree is gone | nothing: the task is done for this run |
| `PARK: <task> budget_dispatches` | the dispatch this line would spend is past `max_dispatches` | nothing: the task is done for this run |
| `PARK: <task> budget_unmetered`, `budget_tokens` or `budget_usd` | a spend stop fires, and this is a `dispatch-executor` or `dispatch-repair` line (see "Spend metering") | nothing: the task is done for this run |
| no line for the task | `evidence` parked it with `feature-unmapped`, `tier-field-unreadable`, `contract-changed`, `cells-unreadable` or `evidence_redo_exhausted` | nothing: the task is done for this run; report its reason (`tasks.<task>.evidence`) to the human |

Every line starts `NEXT: `, then a task id or `run`, then the action; that grammar is stable
for tools that read it. Each `dispatch-executor`, `dispatch-repair` and `dispatch-reviewer`
line spends one dispatch when `resume` prints it, even when a failed verify already counted
one for the same repair. That is conservative, and intended: every `resume` that asks for a
dispatch spends one, so a session that keeps crashing still runs into the cap. `verify` and
`merge` lines spend none. A task that stays stuck after that is parked
(`conductor park <task> --reason …`), so the run can end.

## Worked example: three tasks, one failing

A plan titled "Add greeting": T1, T2 (depends on T1) and T3 (independent). Its grant covers
`local_reversible`, `push_branch` and `open_pr` on `factory/*`, with budget
`{"max_repairs_per_task": 1, "max_dispatches": 12, "wall_clock_min": 120, "max_usd": 5}`. The
root is on `factory/p`. Output below is from a real run of this version, with the repository
path shortened to `<repo>` and the resolved interpreter to `/usr/bin/python3`.

```text
$ conductor init --plan <repo>/.skill-contract/envelopes/task-plan-v1-20260922T211854Z-19fa38.json
RUN: run-20260922T211854Z-7e841e
$ conductor next
READY: T1 T3
$ conductor start T1
START: T1 <repo>/.skill-contract/runs/run-20260922T211854Z-7e841e/wt/T1
$ conductor start T3
START: T3 <repo>/.skill-contract/runs/run-20260922T211854Z-7e841e/wt/T3
```

Two executors run in parallel. T1 reports DONE. The pass line names the commit the reviewer
must judge:

```text
$ conductor verify T1
VERIFY: T1 ok /usr/bin/python3 -c import os,sys; sys.exit(0 if os.path.exists('t1.txt') else 1)
VERIFY: T1 pass ba427d8c22870ca5ef46eacea2895a95e4bac9c7
$ conductor review T1 --verdict pass --detail "matches R1"
REVIEW: T1 pass
$ conductor merge T1
MERGE: T1 f39ea744f45fa5f788a4b744353e8465af8a998f
```

T3 reports DONE, but its check fails. The conductor spends one repair (this grant caps repairs
at 1), the executor tries again, and the check still fails, so T3 parks:

```text
$ conductor verify T3                                          (exit 3: send it back)
VERIFY: T3 fail /usr/bin/python3 -c import os,sys; sys.exit(0 if os.path.exists('t3.txt') else 1)
VERIFY: T3 fail
$ conductor verify T3                                          (exit 3: done for this run)
VERIFY: T3 fail /usr/bin/python3 -c import os,sys; sys.exit(0 if os.path.exists('t3.txt') else 1)
VERIFY: T3 fail
PARK: T3 verify_red_after_repairs
```

T1 is proven, so T2 is ready:

```text
$ conductor next
READY: T2
$ conductor start T2
START: T2 <repo>/.skill-contract/runs/run-20260922T211854Z-7e841e/wt/T2
$ conductor verify T2
VERIFY: T2 ok /usr/bin/python3 -c import os,sys; sys.exit(0 if os.path.exists('t2.txt') else 1)
VERIFY: T2 pass 074070aa65ddeba650d97205bc61a785e0412a04
$ conductor review T2 --verdict pass --detail ok
REVIEW: T2 pass
$ conductor merge T2
MERGE: T2 52bf22e3013fc203fb897c612f6f2e0a63907c41
$ conductor next                                               (exit 3)
STOP: no_ready_tasks
$ conductor status
STATUS: T1 proven
STATUS: T2 proven
STATUS: T3 parked reason="verify_red_after_repairs"
STATUS: budget {"max_dispatches": 12, "max_parallel": 2, "max_repairs_per_task": 1, "max_usd": 5, "wall_clock_min": 120} dispatches=6
STATUS: budget max_tokens/max_usd recorded, not enforced (the runtime does not expose usage)
$ conductor finish                                             (a stub gh first on PATH)
INTEGRATION: pass 52bf22e3013fc203fb897c612f6f2e0a63907c41
FINISH: <repo>/.skill-contract/envelopes/run-result-v1-20260922T211857Z-e57aa8.json
$ conductor next                                               (exit 2)
run finished: <repo>/.skill-contract/envelopes/run-result-v1-20260922T211857Z-e57aa8.json; start a new run with init
```

Six dispatches: three executors, one repair, two reviewers. `finish` first re-ran T1's and
T2's checks on the merged run branch (its head is T2's merge commit), then pushed
`52bf22e3013fc203fb897c612f6f2e0a63907c41:refs/heads/factory/add-greeting` (the verified head) to a local bare `origin` and
ran the PR step, stubbed here with a `gh` first on PATH, each after its gate said COVERED. T3's worktree and
branch `factory/add-greeting--T3` are kept for the human. A receiver checks the result:

```text
$ python3 "$SKILL_DIR/assets/contract_check.py" check-envelope <repo>/.skill-contract/envelopes/run-result-v1-20260922T211857Z-e57aa8.json --root <repo>
ENVELOPE: FRESH
CLAIM: integration:52bf22e3013f CLAIMED
CLAIM: verify:T1 CLAIMED
CLAIM: verify:T2 CLAIMED
CONTRACT_RESULT: PASS
```

With `--rerun`, the checker re-runs the commands and the claims read `PROVEN`.
