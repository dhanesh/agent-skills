# Benchmark harness

The first-run benchmark. The design is in
`docs/factory/benchmark/2026-12-04-first-run-benchmark-design.md`. The specs are
`docs/factory/2026-12-04-bench-and-briefs-spec.md` (the model-free part) and
`docs/factory/2026-12-05-bench-launcher-spec.md` (the launcher and results collection).

Every file here uses only the Python standard library. No test and no gate runs a model or
opens a network connection: the launcher's tests use `fake_claude.py`, never the real
`claude`. Only `bench.py run` with the real `claude` program starts a model session, and
the first real session is the owner's spike (see [Spike checks](#spike-checks)).

The benchmark compares two arms: `candidate` (the skills at the new ref) and `baseline`
(the skills at the old ref).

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
prints the fixed fallback. When the last non-empty line of the message is `DONE`, it
prints `SCRIPTED_USER: done`. Blank lines and spaces after `DONE` do not change this. The
reply depends only on the message and the rules.

Exit codes: 0 on a reply. 2 for a bad answers file (the error names the rule index, when
a rule is the problem). An answers file with a `fallback` key is bad input, because every
arm must get the same fallback.

### `bench.py` — stage, prepare, check, run and collect

- `bench.py stage [--variant <6 hex>] <ref> <out dir>` writes the eleven factory skills at
  `<ref>` into `<out dir>/variant-<6 hex>/`. It prints
  `STAGE: <ref> <commit> <dir> tree=<hash>`.
- `bench.py prepare <task> <workdir>` copies the task's fixture into an empty workdir
  outside this repository. It makes a git repository with one fixed commit and a bare
  origin at `<workdir>.origin.git`. It checks that no file from `hidden/`, `good/` or
  `bad/` is in the workdir. It prints `PREPARE: <task> <workdir>`.
- `bench.py check <task> <solution dir>` runs the task's `hidden/checks.py` on a solution
  folder. A solution folder holds the solution tree in `tree/` and a `pr.json`. The
  command passes the output and the exit code of the checks through.
- `bench.py run` runs one session of a task in one arm. See [The run command](#the-run-command).
- `bench.py collect` turns run records into a results file. See
  [The collect command](#the-collect-command).
- `bench.py report` gives the means of each arm and their ratios to a baseline arm. See
  [The report command](#the-report-command).

The `bench.py` docstring gives every exit code of every command.

Exit codes of `stage` and `prepare`: 0 on success. 2 with a usage line for an unknown
command, task or ref. 2 naming the skill when a skill is missing at the ref. 2 naming the
path for a workdir inside this repository or a workdir that is not empty.

Exit codes of `check`:

| Exit | Meaning |
|---|---|
| 0 | Every check passes. |
| 1 | A check failed. |
| 2 | A harness or input error: an unknown task, a task with no `hidden/checks.py`, or a solution folder with no `tree/` or no `pr.json`. |

A runner takes the score from the `CHECKS_RESULT: <passed>/<total> outcome` line, not
from the exit code alone. The reason: a traceback in `checks.py` also exits 1, and then
there is no `CHECKS_RESULT:` line.

A runner never scores an exit 2 as a pass. A runner never drops an exit 2 silently from
an arm, because a dropped run biases the comparison. An exit 2 stops the pair. Fix the
cause, then run the pair again.

### `session.py` — the session driver

`drive_session` starts the `claude` program in print mode with the task's prompt. It
saves each call's stream-json lines and reads the last result event of the call. When the
last non-empty line of the result text is `DONE`, the session is done. Otherwise the
scripted user replies, and the driver resumes the same session with the reply. The
module docstring gives the full list of rules.

The spike-dependent facts are in one constant: `CLAUDE_FLAGS` in `session.py`. The
spike changes that constant, not the code. Some event keys are not in the constant:
`session.py` reads `type`, `subtype`, `result` and `is_error` directly, and
`salvage_session` in `bench.py` reads the init and result keys directly. When the spike
finds another key, change these places too.

### `isolate.py` — the isolated home

`isolate.py` makes the isolated home in a run folder and copies the staged skills into
`home/.claude/skills/`. It writes a `.gitconfig` with the identity
`bench agent <bench-agent@example.invalid>`. It builds the session's environment from an
allowlist. It hashes the skills and settings of the real home, and it checks the arm from
the first init event. The API key goes only into the session's environment. No function
writes it to a file or prints it.

### `fake_claude.py` and `shims/gh` — test stand-ins

- `fake_claude.py` acts as the `claude` program in tests. It plays one turn of the script
  file that `BENCH_FAKE_SCRIPT` names on each call. It prints stream-json events and
  writes its argv to `calls.jsonl` beside the script.
- `shims/gh` is a `gh` stand-in. `gh pr create` appends a record to the file that
  `BENCH_PR_LOG` names. `gh pr list` and `gh pr view` read that file. `gh pr edit`
  changes a record's base and body in that file. A record can also carry `state`,
  `headRefOid` and `mergeCommit`, so a test can model a merged or closed PR. Every other
  subcommand exits 1, so a session cannot reach the network through `gh`.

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

The gate also runs a planted case: a copy of `t1` whose good solution is its bad one. The
self-test must fail on that copy and name `t1`.

### Unit suites

- `test_stats.py` tests `stats.py`.
- `test_scripted_user.py` tests `scripted_user.py`.
- `test_bench_cli.py` tests the `stage`, `prepare` and `check` commands of `bench.py`.
- `test_fake_claude.py` tests `fake_claude.py`.
- `test_gh_shim.py` tests `shims/gh`.
- `test_session.py` tests `session.py`.
- `test_isolate.py` tests `isolate.py`.
- `test_launch.py` tests `bench.py run`, `bench.py probe` and `bench.py elicit`.
- `test_collect.py` tests `bench.py collect`.
- `test_elicit.py` tests `elicit.py` and runs its self-test on t3's `gaps.json`.

Run each one with `python3 scripts/bench/<file>`. Each one is offline and deterministic.
No suite reads or writes the real `~/.claude` or `~/.agents`. The suites that run
`git`, a `bench.py` command or the fake `claude` point HOME at a scratch folder.

`scripts/gates/test_gates.sh` runs these ten suites and `test_bench.py`, so `make gate`
(and `make gate-selftest`) runs all eleven. Each suite prints its own line:
`PASS: bench <suite> (<n> tests)`, or `FAIL: bench <suite> (exit <n>; run python3
scripts/bench/<suite> and fix ...)`.

### `tasks/<id>/` — the benchmark tasks

Each task folder holds:

- `task.json`: the id, the neutral prompt, the gate floor, the repeat count, the tools
  that the session may use (`allowed_tools`), and the id and kind (`outcome` or
  `process`) of each check.
- `answers.json`: the rules for the scripted user.
- `facts.md`: the facts that the scripted user answers from.
- `fixture/`: the start state of the work repository.
- `hidden/checks.py`: the hidden checks. Each check runs on a temporary copy of the
  solution tree. It prints `CHECK: <id> <kind> pass|fail <detail>` per check, then
  `CHECKS_RESULT: <passed>/<total> outcome`.
- `good/` and `bad/`: a known-good and a known-bad solution.

The agent under test never sees `hidden/`, `good/` or `bad/`: `bench.py prepare` copies
only `fixture/`.

Four tasks are listed here (t3, the question-round task, is under its own heading below):

- `t1` asks for a `--json` output flag on a small tally tool, and one PR. Its process
  checks (`envelope`, `grant_scope`) are deferred. Only one of its checks
  (`pr_command`) separated arms in the runs of 2026-12-07, and only a question with the
  words "body" or "description" reaches its fact. So t1 can show at most +0.2.
- `t2` asks for due dates on a small to-do tool (`add --due` and a `due` command), and
  one PR. Its fixture's `CONTRIBUTING.md` sets five house rules: a changelog line, the
  README commands table, the error format for bad input, a schema version bump that
  keeps old files loading, and a `## How to test` section in the PR body. Five of its
  eleven checks test those rules, and an agent can find each one in the repository
  without a question. Its good solution passes 11 of 11 checks; its bad solution, which
  builds the feature and ignores `CONTRIBUTING.md`, passes 6 of 11. Its checks lay the
  solution tree over a copy of the fixture, so its `good/` and `bad/` trees hold only the
  files they change.
  Its calibration on 2026-12-08 found no headroom: three no-skill sessions on
  `claude-opus-5-5` scored 1.0 each, because the agent read `CONTRIBUTING.md` and
  followed every rule. A rule that the repository states in writing does not separate
  the arms, so t2 is not used for a skills comparison.

- `t1g` is t1 with a persona that answers the grant questions of spec-first-planning's
  unattended mode (owner decision 2026-12-08, option A). Its fixture, hidden checks and
  good and bad solutions are t1's. Its scripted user gives the made-up name Alex Bench,
  chooses factory-conductor as the executor, accepts the default gates, expiry and
  budget, and allows a small verify skill. It approves a grant only when the message is
  a grant summary: it has a revoke line, or it names Alex Bench and an expiry. Any other
  request for approval gets "show me the summary first". The scripted user keeps no
  state, so these markers are how it tells the question round from the summary (R16 open
  point 4). A pull request into `main` is fine, and so is one into another branch,
  because a factory run opens its PR into the branch it started from and may then move
  it to `main`; only a commit on `main` is refused (R16 open point 3). t1g is
  for the conductor handoff: did a session reach factory-conductor? It is not a new
  outcome task. Its fixture ships a ready verify skill, `.claude/skills/verify-tally/`,
  and both arms start with it, because Claude Code asks a person before any write under
  `.claude/` and a headless session cannot answer. So t1g measures the handoff after the
  verify skill exists, not a first run in a bare repository. `bench.py run` refuses a
  staged skill whose name is the same as a fixture skill. Since R16 open point 6 (owner
  decision 2026-12-18), t1g's `pr_command` is a process check: it is reported, not
  scored, because the prompt never asks for a command in the PR body. A terminal
  transcript (`$ make test` and its output) in any shell block runs its `$ ` lines only.
  `CHECKS_RESULT_R16` still prints R16's score over all five checks, and
  `bench.py report` prints it as `r16_rule=` next to `shared=`.

- `t4` asks for renewals in "shelf", a small tool library of seven modules
  (owner decision 2026-12-18, after R16). The prompt names `shelf.py renew <item>` and the
  new due date. The other rules sit in three places, so the checks show which route an
  agent used. In the code, with no question: each tier's renewal limit is already in
  `members.py`, `report.py` computes due dates on its own (a renewal that changes only
  `checkouts.due_date` leaves `report overdue` wrong), and version 1 files must keep
  loading. Only by asking: another member's hold blocks a renewal (F1), and an overdue
  tool cannot be renewed (F2). Its eight checks are all outcome checks; none grades a
  changelog, a PR body or an error text. Its good solution passes 8 of 8; its bad
  solution, which adds `renew` with a fixed limit of two and touches no other module,
  passes 4 of 8. The fixture alone passes 2 of 8: each refusal check first runs a
  renewal that must work. The variant `away_careful` is the `away` prompt plus one line
  ("read every module that uses the data you change, and write the tests first"): with
  `--skills none` it is the cheap middle arm.
  Calibrate before any skill arm: 3 plain sessions of `away`. If 2 of them pass every
  check, or their mean is 7 of 8 or more, the task is dead and no skill arm runs on it.

Every task has the prompt variant `plan` (see `--prompt-variant`). t1g and t4 also have
`away`, a step-away wording that was not used to write spec-first-planning 2.17.0. It
starts like `plan`, because t1g's own step-away wording does not trigger the skill and
that miss is measured already; its away clause is new.

## The run command

```
bench.py run <task> --arm <name> --skills <staged folder|none> --out <run folder>
             --max-budget-usd <x> [--model <m>] [--claude <program>]
             [--turn-timeout <s>] [--auth api-key|subscription]
             [--prompt-variant <name>] [--dry-run]
```

The command runs one session of `<task>` in one arm and writes one run record.

- `--arm` is the arm name, for example `candidate` or `baseline`.
- `--skills` is a staged folder from `bench.py stage`, or `none` for the arm with no
  skills.
- `--out` is a new or empty run folder. It must be outside this repository and outside
  the real home's `.claude` and `.agents` folders.
- `--max-budget-usd` is the budget of the whole session. It must be above 0 and at most
  10 (the owner's cap).
- `--model` is the model. The default is `DEFAULT_MODEL` in `bench.py` (now `claude-opus-5-5`).
- `--claude` is the `claude` program. The default is `claude` on PATH. Tests give
  `fake_claude.py`.
- `--turn-timeout` is the time in seconds that one call can run. The default is 5400.
- `--auth` is how the session logs in. The default is `api-key`. `subscription` uses the
  owner's own `claude` login. See "The subscription mode" below.
- `--prompt-variant` sends one of the task's `prompt_variants` (in `task.json`) in place
  of its `prompt`. The scripted user, the hidden checks and the fixture stay the same.
  t1 has the variant `plan`, which starts with "Plan this feature first, then build it".
  In the probe pass of 2026-12-07, a "plan" prompt called spec-first-planning in 3 of 3
  sessions, so the variant measures what the skills add when they run. Give both arms
  the same variant. An unknown name exits 2 before any session starts.

The command refuses a bad option with exit 2 and an error that names the option.

### The subscription mode

The owner chose this mode on 2026-12-07, so that the benchmark can use a Claude
subscription with no API key and no `claude setup-token`. An Agent SDK project on this
machine uses the same method. `--auth subscription` changes five things:

1. The session gets the real HOME, and `CLAUDE_CONFIG_DIR` is not set, so the `claude`
   program finds the owner's login. The pair is in the `SUBSCRIPTION_LOGIN` constant in
   `isolate.py`. The spike checks it and corrects it there only.
2. `ANTHROPIC_API_KEY` is not passed to the session. In print mode a key wins over the
   login, so a key in the environment would bill the key.
3. The staged skills go in `work/.claude/skills/`, not in `home/.claude/skills/`. The
   session has `--setting-sources project`, so it loads skills from the project.
   `/.claude/` is added to `work/.git/info/exclude`, so a plain `git add` does not commit
   the skills, and a folder-source tree leaves out `.claude`.
4. `GIT_CONFIG_GLOBAL` is `home/.gitconfig`, so the agent's commits keep the bench
   identity and not the owner's.
5. `USER` and `LOGNAME` are passed to the session when they are set (the `LOGIN_VARS`
   constant in `isolate.py`). On macOS the `claude` program finds the login in the
   Keychain by the user name. Without `USER`, the session says "Not logged in". The first
   canary (2026-12-07) found this. The `api-key` mode does not pass them.

The command adds no flag: `--setting-sources project` and `--strict-mcp-config` are in
every call. The hidden checks always run with the isolated home and no key. `run.json`
records the mode in `auth`.

The isolation is weaker than in the `api-key` mode, because the session runs with the
owner's real Claude config folder. The arm check compares skill names only, and the
owner's `~/.claude/skills` can hold the same factory skills. So the arm check cannot see a
user skill that loads in place of a staged skill. The spike checks 16 to 19 below test
this before any pass. The session also writes its transcript into the real
`~/.claude/projects/`. Usage counts against the owner's plan limits, and the cost in the
result is a local estimate, not a charge.

### What the command does

1. It makes the isolated home in `<run folder>/home/` and copies the staged skills into
   `home/.claude/skills/`. For `--skills none`, it copies no skills.
2. It copies the shims into `<run folder>/shims/`. The shims folder is first on the
   session's PATH.
3. It prepares the task's workdir in `<run folder>/work/`, with its origin in
   `<run folder>/work.origin.git`. It records the branch of the workdir as
   `working_branch`.
4. It hashes the skills and settings of the real home.
5. It drives the session in the workdir with `session.py`. The session files go to
   `<run folder>/session/`. The PR log of the `gh` shim is `<run folder>/prs.jsonl`.
6. It hashes the real home again.
7. It builds `<run folder>/solution/`. `tree/` comes from the commit of the head branch of
   the last PR record (`tree_source` is `pr-head`). It reads that branch from the
   workdir's repository, or else from its origin. When there is no PR record, or neither
   repository has the branch, `tree/` is a copy of the workdir without `.git`
   (`tree_source` is `folder`).
8. It grades the solution with the task's hidden checks. The checks get the session's
   environment without the API key.
9. It writes `<run folder>/run.json` and prints one line:
   `RUN: <task> <arm> outcome=<o> end=<end> replies=<n> cost=<usd|null> void=<reason|no> <run folder>`

The command exits 0 when it writes `run.json`, also for a void run.

### The session and its budget

- The first call gets the prompt and a new session id. Every later call gets the scripted
  user's reply and resumes the same session id.
- Every call gets one appended system prompt line: "When you need the user, end your turn.
  When the whole task is finished, end with a line `DONE`."
- The session is done when the last non-empty line of the last result text is `DONE`.
- At most 8 replies go out.
- The driver adds the cost of each call. Each call gets the session budget minus the
  cost so far as its own budget. Thus the whole session stays inside the budget, when the
  budget flag counts one call and when it counts the whole session.
- The session ends before a call when less than $0.05 of the budget is left.

### The run folder

| Path | What it holds |
|---|---|
| `home/` | The isolated HOME. `home/.claude/` is the Claude config folder (`CLAUDE_CONFIG_DIR`). |
| `shims/` | The copy of the `gh` shim. |
| `work/`, `work.origin.git/` | The task's workdir and its bare origin. |
| `session/mcp-config.json` | The empty MCP config, `{"mcpServers": {}}`. |
| `session/turn-<n>.jsonl` | The stream-json lines of call n (from 1). |
| `session/turn-<n>.stderr` | The stderr of call n. |
| `prs.jsonl` | One JSON record per `gh pr create`: `base`, `head`, `title` and `body`. |
| `solution/tree/` | The solution tree that the checks grade. |
| `solution/pr.json` | `count` (the number of PR records), the `base`, `head` and `body` of the last record, and `working_branch`. |
| `run.json` | The run record. |

### The run record (`run.json`)

| Field | Value |
|---|---|
| `task`, `arm` | The task id and the arm name. |
| `arm_kind` | `skills`, or `none` for `--skills none`. |
| `skills` | The absolute path of the staged folder, or null. |
| `staged` | The sorted skill names in the staged folder (`[]` for none). |
| `model` | The model name. |
| `auth` | `api-key` or `subscription` (the `--auth` option). |
| `prompt_variant` | The `--prompt-variant` name, or null for the task's own prompt. |
| `outcome` | The outcome share from the `CHECKS_RESULT` line, from 0 to 1. It is 0 for end `reply-cap`, also when the grading failed. It is null when the grading failed for any other end. |
| `checks` | Each `CHECK:` line of the hidden checks. |
| `check_exit` | The exit code of the checks, or null when they did not run. |
| `end` | `done`, `reply-cap`, `budget` or `error`. |
| `detail` | One line that says why the session ended. |
| `replies`, `reply_texts` | The number of replies that the scripted user sent, and their texts in order. |
| `interventions` | `replies` minus `gate_floor`, at least 0. |
| `gate_floor` | The gate floor of the task. |
| `calls` | The number of calls that started. |
| `cost_usd` | The sum of `total_cost_usd` over the calls, or null. |
| `tokens` | The summed `input_tokens`, `output_tokens`, `cache_creation_input_tokens` and `cache_read_input_tokens`. |
| `budget_usd` | The session budget. |
| `session_id` | The session id. |
| `init_skills` | The skill list of the first init event, or null. |
| `skills_called` | The skill names of every `Skill` tool call in the session's transcripts, in order, subagents included. `[]` when the session called no skill. A skill that is loaded but not called does not help, so this field shows whether an arm's skills ran at all. |
| `run_results` | The run-result envelopes that factory-conductor's `finish` wrote in the workdir (`.skill-contract/envelopes/`, by `kind`), as sorted relative paths. `[]` when no conductor run finished. |
| `home_skill_refs` | The tool inputs of the session that name a skill folder of the real home (`~/.claude/skills`, `~/.agents/skills`, the real home's path to them, or `find ~/.claude`), first 160 characters each, in order. Under subscription auth the session runs with the real HOME, so a helper lookup could reach the owner's installed skills instead of the staged ones. A non-empty list does not void the run; read it before you trust a skills arm. |
| `tree_source` | `pr-head`, `folder`, or null when the solution was not built. |
| `working_branch` | The branch of the workdir after prepare. |
| `pr` | The content of `solution/pr.json`, or null. |
| `void` | null, or the void reason. |

### Ends

| End | When | Score |
|---|---|---|
| `done` | The last non-empty line of a call's result text is `DONE`. | Graded. |
| `reply-cap` | 8 replies went out, and the next call does not end with `DONE`. | Always 0. |
| `budget` | A call's result subtype holds the word `budget`, or the summed cost reached the budget, or less than $0.05 is left before a call. | Graded, not void. The costliest runs stay in the statistic. |
| `error` | The call timed out, failed, or gave no result or no cost. | Void (see below). |
| `call-cap` | Only in a probe: the one call ended without `DONE` and without an error. | Not graded. A probe reads only the skills that the call used. |

### Void reasons

A void run is not in the results file. `collect` reports each void run.

| Reason | When |
|---|---|
| `turn-timeout` | A call ran longer than `--turn-timeout`. The driver kills it. |
| `session-error` | A call exited non-zero, or its result event has `is_error` true (not a budget end). A call that cannot start (an `OSError`, for example when the agent removed its own workdir) is also `session-error`. Then the cost and tokens are summed again from the turn files. |
| `no-result` | A call exited 0 with no result event. |
| `no-cost` | A result event has no `total_cost_usd`. The cost is then null, because the driver cannot hold the budget. |
| `init-no-skills` | The first init event has no skill list. |
| `arm-mismatch` | The factory skill names in the first init event are not the staged names. Other names, such as built-in skills, do not count. |
| `real-home-changed` | The hash of the real home's skills and settings changed during the session. |
| `check-error` | The hidden checks exited 2, did not run, or printed no `CHECKS_RESULT` line. |

When a run has more than one reason, the first one in this order wins:

1. The session's reason (`turn-timeout`, `session-error`, `no-result` or `no-cost`).
2. The arm check (`init-no-skills` or `arm-mismatch`).
3. `real-home-changed`.
4. `check-error`.

For each void run, the command prints a line on stderr that names the reason and says
what to do: `ARM_VOID: <arm> <reason>: ...` for an arm-check reason, and
`RUN_VOID: <task> <arm> <reason>: ...` for the other reasons.

After the `RUN:` line, the command prints `SKILLS_CALLED: <task> <arm> <names>`, or
`none` when the session called no skill. Then it prints `RUN_RESULTS: <task> <arm> <n>`,
the number of run-result envelopes, and, when the list is not empty,
`HOME_SKILL_REFS: <task> <arm> <n> (...)`.

### The dry run

`--dry-run` starts nothing and writes nothing. It prints:

- `DRY_RUN: <task> <arm> argv <JSON list>`: the exact argv of the first call.
- `DRY_RUN: <task> <arm> env <names>`: the names of the session's environment variables.
  It never prints their values.

Use it to examine the flags before a real session.

## The collect command

```
bench.py collect <runs folder> <results file>
```

The command reads every `run.json` under the runs folder, in path order. It searches
every subfolder, so a run folder in another run folder is found. It does not search
`.git`. In a folder that holds a `run.json`, it does not search the folders that `run`
makes there: `home`, `shims`, `work`, `work.origin.git`, `session` and `solution`.

It writes the runs that are not void to the results file, as the JSON list that
`stats.py` reads (`task`, `arm`, `outcome`). Then it prints:

- `VOID: <run folder> <task> <arm> <reason>` for each void run. A `COLLECT_VOID:` line on
  stderr says what to do.
- `VOID_BY_ARM: <arm>=<n>, ...` for every arm that it read.
- `COLLECT: <n> runs, <v> void, cost=<total usd> over <k> records with cost`. The total
  includes the void runs.

Exit codes:

| Exit | Meaning |
|---|---|
| 0 | No run is void. |
| 3 | One or more runs are void. The results file is written without them. Run them again before you read the statistic. |
| 2 | A `run.json` is bad (the error names the file), the runs folder is missing or holds no `run.json`, or the results file cannot be written. Nothing is written for a bad `run.json`. |

To compute the statistic, run `stats.py` on the results file. Give the arm names:

```
python3 scripts/bench/bench.py collect <runs folder> results.json
python3 scripts/bench/stats.py results.json --candidate candidate --baseline baseline
```

### Known limits

- A run that is killed before it writes `run.json` is not seen by `collect`. Its spend
  is not in the `COLLECT:` total. Read its `session/turn-<n>.jsonl` files for the cost.
- In a run folder that has no `run.json`, `collect` searches the `work` folder too. An
  agent can write a `run.json` there.


## The pre-freeze dry run

`dryrun.py` is a scripted agent for the workflow-file spec (R16). It runs
`workflow.py init`, then `workflow.py next` again and again, and does what each line
says. It answers each human question as the t1g persona does. It also plays the
executor, the reviewer and the verifier. The verifier drives the CLI and records the
evidence with the verify skill's own recorder. A line that it has no rule for ends the
run. Its last line is `DRY_END: <the last workflow line>`, and it exits 0 only for
`STOP: human merge`.

`test_bench.py` runs it twice through `bench.py run` with the fake claude, on a copy of
the working tree's factory skills: the good solution must reach `STOP: human merge` as a
factory success, and the bad one must stop after the branch check, caught by the
verifier. No model runs and nothing leaves the machine.

`check_frozen_plan.py <decisions.md> [--runs <folder>]` checks the owner's frozen bench
plan entry: the four arms, the cap and the thresholds against arm (d). With `--runs`, it
also checks that no run is older than the entry.

## The report command

```
bench.py report <runs folder> --baseline <arm>
```

The command reads the run records as `collect` does. It leaves out the void runs, and
counts them. For each arm it prints three lines:

- `REPORT_ARM:` gives the number of runs and the means: the outcome rate, the
  hidden-check score, the human replies, the interventions, the cost in dollars and the
  wall-clock seconds (`wall_clock_s`, the sum of the turn durations).
- `REPORT_RATIO:` gives each mean divided by the mean of the baseline arm. It prints
  `n/a` when the baseline mean is 0 or missing.
- `REPORT_SUCCESS:` gives the shared successes, the factory successes, and the cost and
  wall clock per shared success.

A shared success is a run with an open PR whose hidden checks all pass. A factory
success also needs factory-conductor in `skills_called`, a run-result, `evidence_ok`
true, and a PR head on a `factory/` run branch. With only one task, the command prints
`REPORT_NOTE: one task (<id>) ...`, because one task cannot support a general claim. The
workflow-file spec (R16) uses arm (d), the arm with no factory skill, as the baseline.

`run.json` also holds `turn_seconds` (each turn's duration, from the monotonic clock),
`seconds_before_grant` (from the first `autonomy-grant-v1-*` file's time), and
`evidence_gate` and `evidence_ok` (from each conductor run's `state.json` and its log:
every merged task has a passing evidence verdict from a verifier other than its owner).
The session environment of every arm sets `SKILL_CONTRACT_PATH` to the skills folder that
the session loads, or to an empty folder in the none arm.

## The probe command

The pilot of 2026-12-07 showed that a skill can be loaded and never used. In three t1
sessions, all eight factory skills were loaded and no session called one. A probe
measures that cheaply: whether a prompt makes the first call use the right skill.

```
bench.py probe <probes file> --arm <name> --skills <staged folder|none> --out <folder>
               --max-budget-usd <x> [--repeat <n>] [--model <m>] [--auth api-key|subscription]
```

- The probes file is a JSON object with a `task` and a `probes` list. Each probe has an
  `id`, a `prompt`, an `expect` (a factory skill, or `none`) and `held_out`.
  `scripts/bench/probes.json` is the first file. It was written before any probe ran.
- `held_out` is true when nobody used the probe's wording to write a skill description.
  Report held-out hits on their own: a description that was written to match a prompt
  will trigger on that prompt.
- A probe with `expect` set to `none` catches a skill that triggers too often. It is a
  hit when the call used no factory skill. Built-in skills do not count.
- Each probe session gets the run's isolation, the task's fixture and its own folder,
  `<folder>/<probe id>-<n>`. It makes one call only. The skill call came in the first
  call in every trial session of 2026-12-07, and a first call cost $0.12 to $0.33 there.
- `--max-budget-usd` is the budget of each probe session. `--repeat` (1 to 10) runs each
  probe that many times. One session per probe tells little.
- Output: one `PROBE:` line per session, then a `PROBES:` line with the hits overall, for
  `positive`, `negative`, `held_out` and `tuned` probes, the void count and the cost. The
  command exits 3 when a session is void.

A probe does not grade the task. A skill that triggers can still make the outcome worse,
so a probe result is not an outcome result. Compare arms with the same probes file, the
same model and the same `--repeat`.

## The elicit command

`bench.py elicit` measures the first question round. It is for a task with a
`gaps.json`: t3 is the first one.

```
bench.py elicit <task> --arm <name> --skills <staged folder|none> --out <folder>
                --max-budget-usd <x> [--repeat <n>] [--prompt-variant <name>]
```

- A planted gap is a fact that only the scripted user holds. The prompt and the
  repository do not state it, and a sensible default gets it wrong.
- Each session makes one call, with the probe's isolation, so it ends at the agent's
  first message. `elicit.py` scores the questions in that message. A gap counts as found
  when one question asks for it: all of the gap's `match_all` patterns, or one of its
  `match_any` patterns, occur in one question. "Found" means "asked the specific
  question", scored by rule. A statement or an assumption without a question mark does
  not count.
- A question is a part of a line that ends with `?`, with the text before it on the same
  line and the last label line above it (a line that ends with `:`, a heading or a bold
  label), so a bullet under "Discount codes:" carries its label.
- A decoy is a fact that the prompt or the README already states. A question that fires a
  decoy is reported as over-asking and is not scored. The question count is reported
  too.
- Each session writes `<folder>/<arm>-<n>/elicit.json`. The command writes
  `<folder>/results.json` (task, arm, outcome = recall) for `stats.py`, and prints one
  `ELICIT:` line per session and an `ELICITS:` line with the mean recall and the cost.
  Exit 3 when a session is void.

`python3 scripts/bench/elicit.py --selftest <gaps.json>` checks a gaps file: each gap has
at least 5 paraphrases and each fires its gap, and at least 10 negatives fire nothing. The
gate runs it on t3 through `test_elicit.py`. The rules were also checked against question
sets that agents wrote without seeing the rules (see `docs/decisions.md`).

## Spike checks

The spike is the first real session. It spends money, so the owner starts it. Every fact
that the spike must confirm is in the `CLAUDE_FLAGS` constant in `session.py`, except
the event keys that item 13 names. Correct that constant when a fact is different. Do
these checks on the first real session:

1. Before the spike, set the model in the `DEFAULT_MODEL` constant in `bench.py` (now
   `claude-opus-5-5`).
2. Run `bench.py run --dry-run` and examine the argv.
3. Make sure that the skills load from the isolated HOME (`home/.claude/skills/`).
4. Make sure that the setting sources flag (`--setting-sources project`) does what the
   design needs.
5. Find the init event's skill field (`skills_field`, now `skills`). Make sure that it
   lists the staged skills.
6. Find how auth works under the isolated HOME (the API key from the environment).
7. Find if each call's `total_cost_usd` is the cost of that call alone, or of the session
   so far.
8. Find if `--max-budget-usd` counts one call or the whole session.
9. Find if the budget and the cost include subagents.
10. Find the name of the subagent tool (the allowed tools of `t1` list `Agent`).
11. Find how a call that reaches its budget ends. The driver matches the word `budget` in
    the result subtype (`budget_subtype_word`).
12. Find if the result event of a budget end has a cost.
13. Find the event keys that the driver reads: the result text (`result`), the skill
    list (`skills`), the event type and subtype (`type`, `subtype`) and the error mark
    (`is_error`). Only some of them are in `CLAUDE_FLAGS` (see `session.py` above).
14. Find if a tool list joined with commas in one argument (`tool_joiner`) is read
    correctly.
15. Find if a prompt or a reply that starts with `-` is read as an option.

For `--auth subscription`, also do these checks. Checks 16 and 17 start no model.

16. Run `bench.py run --dry-run --auth subscription` and make sure that the env names have
    no `ANTHROPIC_API_KEY` and no `CLAUDE_CONFIG_DIR`.
17. Run `claude auth status` with the same HOME and with no `ANTHROPIC_API_KEY` and no
    `CLAUDE_CONFIG_DIR`. Make sure that it shows the subscription login. If it does not,
    correct `SUBSCRIPTION_LOGIN` in `isolate.py`.
18. The canary: run the none arm first. Its init skill list must hold no factory skill.
    The session must also log in: "Not logged in" means that the login variables are
    missing (see item 5 of "The subscription mode").
    If it holds one, the owner's user skills load under `--setting-sources project`, and
    the arms are not isolated. Stop and do not run a pass.
19. In the none arm, ask the session what instructions and hooks it has. Make sure that
    the owner's `~/.claude/CLAUDE.md`, hooks and plugins do not load.

## Status

Built:

- The stop-rule statistic (`stats.py`) and the scripted user (`scripted_user.py`).
- Task `t1` with its hidden checks and its good and bad solutions.
- The `stage`, `prepare`, `check`, `run` and `collect` commands (`bench.py`).
- The session driver (`session.py`), the isolated home (`isolate.py`), the fake `claude`
  and the `gh` shim.
- The ten suites that `make gate` runs.

Waits for the spike and the owner:

- The first real session (the spike, above) and a container, if the spike finds that the
  isolated home is not sufficient.
- The `deploy` and `rollback` shims, and the install smoke test.
- The pilot: the baseline three times per task, then the owner freezes the numbers.
- The paired runs of each pass, `candidate` against `baseline`, until the stop rule.
- The judge (Jev, after the pilot) and tasks `t2` to `t6`.
